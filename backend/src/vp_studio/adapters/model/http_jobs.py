"""Shared client for a model API that works as "send a job, then ask how it is going".

Both model adapters use it. The shape below is Rembrand's proposal and is not agreed with
the model team yet; when the real contract differs, this file is the one to change.

    POST   {base_url}/{resource}        body: the request as JSON   -> {"id": "..."}
    GET    {base_url}/{resource}/{id}   -> {"state": "queued" | "running" | "succeeded" | "failed",
                                            "progress": 0..1, "message": "...",
                                            "output": {...}, "error": "..."}
    DELETE {base_url}/{resource}/{id}   sent when the job is cancelled here

The key, when one is set, is sent as ``Authorization: Bearer <key>``. Files are named by
path, so the model must see the same storage as this application. When it does not, the
two calls below carry the files (``tools/tracelift/serve.py`` answers them):

    PUT    {base_url}/{files}/{name}    body: the file              -> {"path": "<name>"}
    GET    {base_url}/{files}/{name}    -> the file
"""

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import suppress
from pathlib import Path
from typing import Any

import httpx

from vp_studio.domain.errors import ModelError
from vp_studio.ports.progress import ProgressCallback

_SUCCEEDED = "succeeded"
_FAILED = "failed"
_REQUEST_TIMEOUT_SECONDS = 30.0
_TRANSFER_TIMEOUT_SECONDS = 300.0
Sleep = Callable[[float], Awaitable[None]]


class ModelJobApi:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        resource: str,
        *,
        label: str,
        poll_seconds: float = 2.0,
        timeout_seconds: float = 3600.0,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._resource = resource.strip("/")
        self._label = label
        self._poll_seconds = poll_seconds
        self._timeout_seconds = timeout_seconds
        self._transport = transport
        self._sleep = sleep

    async def run(self, payload: dict[str, Any], on_progress: ProgressCallback) -> dict[str, Any]:
        """Send one job, follow it to the end and return its ``output``."""
        async with self._client(_REQUEST_TIMEOUT_SECONDS) as client:
            created = await self._call(client, "POST", f"/{self._resource}", json=payload)
            job_id = created.get("id")
            if not job_id:
                raise ModelError(f"{self._label} accepted the request but gave no job id.")
            try:
                return await self._follow(client, str(job_id), on_progress)
            except asyncio.CancelledError:
                with suppress(Exception):  # best effort: the job is being abandoned anyway
                    await client.delete(f"/{self._resource}/{job_id}")
                raise

    async def upload(self, files: str, name: str, source: Path) -> str:
        """Give the model a file it cannot read itself. Returns the name it knows it by."""
        async with self._client(_TRANSFER_TIMEOUT_SECONDS) as client:
            answer = await self._call(
                client, "PUT", f"/{files.strip('/')}/{name}", content=source.read_bytes()
            )
        return str(answer.get("path") or name)

    async def download(self, files: str, name: str, target: Path) -> None:
        """Fetch a file the model wrote where this application cannot read it."""
        async with self._client(_TRANSFER_TIMEOUT_SECONDS) as client:
            try:
                response = await client.get(f"/{files.strip('/')}/{name}")
                response.raise_for_status()
            except httpx.HTTPError as error:
                raise ModelError(f"{self._label}'s file could not be fetched: {error}") from error
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(response.content)

    def _client(self, timeout: float) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self._base_url,
            headers=self._headers,
            timeout=timeout,
            transport=self._transport,
        )

    async def _follow(
        self, client: httpx.AsyncClient, job_id: str, on_progress: ProgressCallback
    ) -> dict[str, Any]:
        waited = 0.0
        while True:
            status = await self._call(client, "GET", f"/{self._resource}/{job_id}")
            state = str(status.get("state", "")).lower()
            if state == _SUCCEEDED:
                output = status.get("output")
                if not isinstance(output, dict):
                    raise ModelError(f"{self._label} finished but described no output.")
                return output
            if state == _FAILED:
                reason = status.get("error") or "no reason given"
                raise ModelError(f"{self._label} failed: {reason}")
            progress = min(max(float(status.get("progress") or 0.0), 0.0), 0.99)
            await on_progress(progress, str(status.get("message") or f"{self._label}: {state}"))
            if waited >= self._timeout_seconds:
                minutes = round(self._timeout_seconds / 60)
                raise ModelError(f"{self._label} did not finish within {minutes} minutes.")
            await self._sleep(self._poll_seconds)
            waited += self._poll_seconds

    async def _call(
        self, client: httpx.AsyncClient, method: str, url: str, **kwargs: Any
    ) -> dict[str, Any]:
        try:
            response = await client.request(method, url, **kwargs)
            response.raise_for_status()
            body = response.json()
        except httpx.HTTPStatusError as error:
            code = error.response.status_code
            raise ModelError(f"{self._label} answered with HTTP {code}.") from error
        except httpx.HTTPError as error:
            raise ModelError(f"{self._label} could not be reached: {error}") from error
        except ValueError as error:
            raise ModelError(f"{self._label} sent an answer that is not JSON.") from error
        if not isinstance(body, dict):
            raise ModelError(f"{self._label} sent an answer in an unexpected shape.")
        return body
