"""Adapter for the real Rembrand model API. NOT IMPLEMENTED YET.

Fill in the three methods below once the API contract is known. Suggested shape,
to be confirmed with the model team:

    POST {base_url}/keyframes        -> {"path": ..., "frame_index": ...}
    POST {base_url}/propagations     -> {"id": ...}
    GET  {base_url}/propagations/{id} -> {"state": ..., "progress": 0..1, "output": {...}}
    POST {base_url}/foreground-relights -> {"path": ...}

``propagate`` should submit, then poll and forward progress through ``on_progress``,
and finally return an ``OutputSpec`` describing the file the model wrote. Transport
errors, timeouts and non-success states must be raised as ``ModelError`` so the
pipeline can fail the job cleanly. Ignore ``request.debug_fault``.
"""

from vp_studio.domain.models import Keyframe, OutputSpec
from vp_studio.ports.model_client import (
    ForegroundRelightRequest,
    KeyframeRequest,
    PropagationRequest,
)
from vp_studio.ports.progress import ProgressCallback

_NOT_READY = (
    "The Rembrand model API adapter is not implemented yet. Use VPS_MODEL_BACKEND=simulated."
)


class RembrandHttpModelClient:
    name = "Rembrand model API"

    def __init__(self, base_url: str, api_key: str) -> None:
        if not base_url:
            raise ValueError("VPS_REMBRAND_API_URL must be set when VPS_MODEL_BACKEND=rembrand.")
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key

    async def generate_keyframe(self, request: KeyframeRequest) -> Keyframe:
        raise NotImplementedError(_NOT_READY)

    async def propagate(
        self, request: PropagationRequest, on_progress: ProgressCallback
    ) -> OutputSpec:
        raise NotImplementedError(_NOT_READY)

    async def relight_foreground(
        self, request: ForegroundRelightRequest, on_progress: ProgressCallback
    ) -> str:
        raise NotImplementedError(_NOT_READY)
