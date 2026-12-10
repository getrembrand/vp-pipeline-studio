"""Taking one frame out of a video, for a model that is given a still."""

import asyncio
from pathlib import Path

from vp_studio.domain.errors import ModelError


async def frame_of_video(video: str, frame_index: int, fps: int, target: Path) -> str:
    """Write frame ``frame_index`` (counted from 0) of ``video`` to ``target`` as an image."""
    target.parent.mkdir(parents=True, exist_ok=True)
    process = await asyncio.create_subprocess_exec(
        "ffmpeg", "-v", "error", "-y", "-ss", f"{frame_index / fps:.6f}", "-i", video,
        "-frames:v", "1", str(target),
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
    )  # fmt: skip
    _, errors = await process.communicate()
    if process.returncode != 0 or not target.is_file():
        raise ModelError(
            f"Frame {frame_index} could not be read from the background video: {last_lines(errors)}"
        )
    return str(target)


def last_lines(output: bytes, count: int = 3) -> str:
    lines = [line.strip() for line in output.decode(errors="replace").splitlines()]
    return " ".join([line for line in lines if line][-count:]) or "no message was given"
