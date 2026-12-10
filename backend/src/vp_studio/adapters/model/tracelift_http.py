"""Adapter for TraceLift (Qwen Image Edit) behind an HTTP API: one background frame in,
one image out.

The calls follow the job shape in ``http_jobs.py`` (Rembrand's proposal, to be confirmed
with the model team) on the resource ``/v1/tracelift/keyframes``.

Sent:      ``KeyframeRequest.model_inputs``: the original background frame (as a still, or
           the video and the frame number) and where to write the keyframe.
Expected:  ``output = {"path": "<the keyframe file>", "frame_index": <frame it shows>,
           "seconds": <how long the model worked on it>}``. ``frame_index`` may be left
           out; the frame that was asked for is then assumed. ``seconds`` may be left out;
           the time the whole call took is then shown instead.

When the model runs on a machine that does not share storage with this one, give
``transfer_dir``: the background frame is then uploaded first, and the keyframe is fetched
into that folder when the job is done (``tools/tracelift/serve.py`` is that service).
"""

from pathlib import Path

import httpx

from vp_studio.adapters.model.frames import frame_of_video
from vp_studio.adapters.model.http_jobs import ModelJobApi
from vp_studio.domain.enums import KeyframeSource
from vp_studio.domain.errors import ModelError
from vp_studio.domain.models import Keyframe
from vp_studio.ports.model_client import KEYFRAME_MODEL_NAME, KeyframeRequest
from vp_studio.ports.progress import ProgressCallback

RESOURCE = "v1/tracelift/keyframes"
FILES = "v1/tracelift/files"


class TraceLiftHttpClient:
    name = f"{KEYFRAME_MODEL_NAME} API"

    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        poll_seconds: float = 2.0,
        timeout_seconds: float = 3600.0,
        transport: httpx.AsyncBaseTransport | None = None,
        transfer_dir: Path | None = None,
        fps: int = 25,
    ) -> None:
        self._transfer_dir = transfer_dir
        self._fps = fps
        if not base_url:
            raise ValueError(
                "VPS_TRACELIFT_API_URL must be set when VPS_KEYFRAME_BACKEND=tracelift."
            )
        self._api = ModelJobApi(
            base_url,
            api_key,
            RESOURCE,
            label=KEYFRAME_MODEL_NAME,
            poll_seconds=poll_seconds,
            timeout_seconds=timeout_seconds,
            transport=transport,
        )

    async def generate_keyframe(
        self, request: KeyframeRequest, on_progress: ProgressCallback
    ) -> Keyframe:
        if self._transfer_dir is not None:
            return await self._generate_elsewhere(request, on_progress, self._transfer_dir)
        output = await self._api.run(request.model_inputs, on_progress)
        return self._keyframe(output, request, str(output.get("path") or ""))

    async def _generate_elsewhere(
        self, request: KeyframeRequest, on_progress: ProgressCallback, folder: Path
    ) -> Keyframe:
        """The model shares no storage with this machine: send the frame, fetch the result."""
        stem = f"{request.job_id}_{request.shot}"
        source = request.background_image or await frame_of_video(
            request.background_video,
            request.frame_index,
            self._fps,
            folder / f"{stem}_background_frame.png",
        )
        await on_progress(0.01, f"Sending the background frame to {KEYFRAME_MODEL_NAME}")
        suffix = Path(source).suffix or ".png"
        sent = await self._api.upload(FILES, f"{stem}_background{suffix}", Path(source))
        inputs = {**request.model_inputs, "background_image": sent, "output_path": None}
        output = await self._api.run(inputs, on_progress)
        name = str(output.get("path") or "")
        if not name:
            raise ModelError(f"{KEYFRAME_MODEL_NAME} finished but named no keyframe file.")
        target = folder / f"{stem}_keyframe{Path(name).suffix or '.png'}"
        await self._api.download(FILES, name, target)
        return self._keyframe(output, request, str(target))

    @staticmethod
    def _keyframe(output: dict[str, object], request: KeyframeRequest, path: str) -> Keyframe:
        if not path:
            raise ModelError(f"{KEYFRAME_MODEL_NAME} finished but named no keyframe file.")
        shown = output.get("frame_index")
        seconds = output.get("seconds")
        return Keyframe(
            generation_seconds=float(seconds) if isinstance(seconds, int | float) else None,
            path=path,
            frame_index=int(shown) if isinstance(shown, int) else request.frame_index,
            source=KeyframeSource.IMAGE_LORA,
        )
