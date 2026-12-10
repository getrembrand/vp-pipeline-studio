"""TraceLift run on this machine: one of the per-scene Qwen-Image-2.1 LoRAs.

The model code is the model team's (``tools/tracelift/run_lora.py``); this adapter starts
``tools/tracelift/run_keyframe.py``, the same inference for a single frame, in the model's
own Python environment and reads its progress. One LoRA is trained per scene, so the shot's
set decides which one is used: see ``models/tracelift/loras.json``.

Given:     the original background at the keyframe's frame (a still, or that frame taken
           from the background video).
Returned:  a 1920x1056 PNG. The model crops 12 px off the top and bottom of a 1080p frame.

Needs one NVIDIA GPU with at least 48 GB. On a smaller one the script stops and says so.
"""

import asyncio
import json
from pathlib import Path

from vp_studio.adapters.model.frames import frame_of_video, last_lines
from vp_studio.domain.enums import KeyframeSource
from vp_studio.domain.errors import ModelError
from vp_studio.domain.models import Keyframe
from vp_studio.ports.model_client import (
    KEYFRAME_MODEL_ENGINE,
    KEYFRAME_MODEL_NAME,
    KeyframeRequest,
)
from vp_studio.ports.progress import ProgressCallback

LORA_MAP = "loras.json"
_LOADING = 0.1  # the share of the bar before the first denoising step


class QwenLoraKeyframeClient:
    name = f"{KEYFRAME_MODEL_NAME} ({KEYFRAME_MODEL_ENGINE}) on this machine"

    def __init__(
        self,
        *,
        python: Path,
        runner: Path,
        lora_dir: Path,
        base_model_dir: Path,
        output_dir: Path,
        timeout_seconds: float = 3600.0,
        fps: int = 25,
    ) -> None:
        self._python = python
        self._runner = runner
        self._lora_dir = lora_dir
        self._base_model_dir = base_model_dir
        self._output_dir = output_dir
        self._timeout = timeout_seconds
        self._fps = fps

    async def generate_keyframe(
        self, request: KeyframeRequest, on_progress: ProgressCallback
    ) -> Keyframe:
        lora = self._lora_for(request)
        if not self._python.is_file():
            raise ModelError(
                f"The model's Python environment is not set up: no file at {self._python}. "
                "Run tools/tracelift/setup.sh, or set VPS_TRACELIFT_PYTHON."
            )
        self._output_dir.mkdir(parents=True, exist_ok=True)
        stem = f"{request.job_id}_{request.shot}"
        source = request.background_image or await frame_of_video(
            request.background_video,
            request.frame_index,
            self._fps,
            self._output_dir / f"{stem}_background_frame.png",
        )
        output = self._output_dir / f"{stem}_keyframe.png"

        await on_progress(0.02, f"{KEYFRAME_MODEL_NAME} is starting with {lora.name}")
        command = [
            str(self._python), str(self._runner),
            "--lora", str(lora),
            "--input", source,
            "--out", str(output),
            "--models", str(self._base_model_dir),
        ]  # fmt: skip
        try:
            await asyncio.wait_for(self._run(command, on_progress), self._timeout)
        except TimeoutError as error:
            raise ModelError(
                f"{KEYFRAME_MODEL_NAME} did not finish within {self._timeout:.0f} seconds."
            ) from error
        if not output.is_file():
            raise ModelError(f"{KEYFRAME_MODEL_NAME} finished but wrote no keyframe file.")
        return Keyframe(
            path=str(output), frame_index=request.frame_index, source=KeyframeSource.IMAGE_LORA
        )

    def _lora_for(self, request: KeyframeRequest) -> Path:
        """The LoRA trained on the shot's scene. There is no general one to fall back on."""
        listing = self._lora_dir / LORA_MAP
        try:
            by_set = json.loads(listing.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise ModelError(f"The list of LoRAs could not be read: {listing}") from error
        file_name = by_set.get(request.set_name) if request.set_name else None
        if not file_name:
            raise ModelError(
                f"No LoRA is listed for this shot's set ('{request.set_name or 'not known'}'). "
                f"{KEYFRAME_MODEL_NAME} has one LoRA per scene. Add the set to {listing}, "
                "or import a path-traced still."
            )
        lora = self._lora_dir / "loras" / str(file_name)
        if not lora.is_file():
            raise ModelError(f"The LoRA for this shot's set is not on this machine: {lora}")
        return lora

    async def _run(self, command: list[str], on_progress: ProgressCallback) -> None:
        process = await asyncio.create_subprocess_exec(
            *command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        errors_task = asyncio.ensure_future(_read_all(process.stderr))
        try:
            assert process.stdout is not None
            async for raw in process.stdout:
                await _report(raw.decode(errors="replace").strip(), on_progress)
            code = await process.wait()
        except BaseException:
            # Cancelled or timed out: the model must not keep the GPU.
            if process.returncode is None:
                process.kill()
                await process.wait()
            raise
        finally:
            errors = await errors_task
        if code != 0:
            raise ModelError(f"{KEYFRAME_MODEL_NAME} stopped: {last_lines(errors)}")


async def _report(line: str, on_progress: ProgressCallback) -> None:
    kind, _, rest = line.partition(" ")
    if kind == "PHASE":
        await on_progress(0.05, f"{KEYFRAME_MODEL_NAME}: {rest}")
    elif kind == "STEP":
        try:
            step, total = (int(part) for part in rest.split())
        except ValueError:
            return
        fraction = _LOADING + (0.98 - _LOADING) * step / max(total, 1)
        await on_progress(fraction, f"{KEYFRAME_MODEL_NAME}: step {step} of {total}")


async def _read_all(stream: asyncio.StreamReader | None) -> bytes:
    return await stream.read() if stream is not None else b""
