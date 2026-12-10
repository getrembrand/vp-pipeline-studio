"""Adapter for the video model (LTX Ripple) behind an HTTP API: look propagation and
foreground relight.

The calls follow the job shape in ``http_jobs.py`` (Rembrand's proposal, to be confirmed
with the model team).

``/v1/propagations``
    Sent:      ``PropagationRequest.model_inputs``: the keyframe, the original background
               video and where to write the new one.
    Expected:  ``output = {"path": "<the new background video>", "seconds": <how long the
               model worked on it>}``. ``seconds`` may be left out; the time the whole
               call took is then shown instead. The file is then
               measured from this machine for the delivery checks. When it cannot be read
               from here, it is described by what the model reports (``start_frame``,
               ``frame_count``, ``fps``, ``width``, ``height``, ``colourspace``, ``codec``,
               ``bit_depth``), and by what was asked for where the model says nothing.

``/v1/foreground-relights``
    Sent:      every field of ``ForegroundRelightRequest``.
    Expected:  ``output = {"path": "<the relit plate>"}``.
"""

from typing import Any

import httpx

from vp_studio.adapters.model.http_jobs import ModelJobApi
from vp_studio.adapters.model.output import measured_output
from vp_studio.domain.errors import ModelError
from vp_studio.domain.models import OutputSpec, Resolution
from vp_studio.ports.model_client import ForegroundRelightRequest, PropagationRequest
from vp_studio.ports.progress import ProgressCallback

PROPAGATIONS = "v1/propagations"
FOREGROUND_RELIGHTS = "v1/foreground-relights"


class RembrandHttpModelClient:
    name = "Rembrand model API"

    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        poll_seconds: float = 2.0,
        timeout_seconds: float = 3600.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not base_url:
            raise ValueError("VPS_REMBRAND_API_URL must be set when VPS_MODEL_BACKEND=rembrand.")

        def api(resource: str, label: str) -> ModelJobApi:
            return ModelJobApi(
                base_url,
                api_key,
                resource,
                label=label,
                poll_seconds=poll_seconds,
                timeout_seconds=timeout_seconds,
                transport=transport,
            )

        self._propagations = api(PROPAGATIONS, "The video model")
        self._relights = api(FOREGROUND_RELIGHTS, "The foreground relight model")

    async def propagate(
        self, request: PropagationRequest, on_progress: ProgressCallback
    ) -> OutputSpec:
        output = await self._propagations.run(request.model_inputs, on_progress)
        path = _path(output, "The video model")
        seconds = output.get("seconds")
        took = float(seconds) if isinstance(seconds, int | float) else None
        measured = measured_output(path, request)
        if measured is not None:
            return measured.model_copy(update={"generation_seconds": took})
        return OutputSpec(
            generation_seconds=took,
            path=path,
            start_frame=int(output.get("start_frame", request.start_frame)),
            frame_count=int(output.get("frame_count", request.frame_count)),
            fps=int(output.get("fps", request.fps)),
            resolution=Resolution(
                width=int(output.get("width", request.resolution.width)),
                height=int(output.get("height", request.resolution.height)),
            ),
            colourspace=str(output.get("colourspace", request.colourspace)),
            codec=str(output.get("codec", request.codec)),
            bit_depth=int(output.get("bit_depth", request.bit_depth)),
        )

    async def relight_foreground(
        self, request: ForegroundRelightRequest, on_progress: ProgressCallback
    ) -> str:
        output = await self._relights.run(request.model_dump(mode="json"), on_progress)
        return _path(output, "The foreground relight model")


def _path(output: dict[str, Any], label: str) -> str:
    path = output.get("path")
    if not path:
        raise ModelError(f"{label} finished but named no output file.")
    return str(path)
