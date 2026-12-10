"""Small pictures of single frames of a shot's background video, for the browser.

Choosing a keyframe on the timeline shows the frame under the pointer. A whole video is
too much to fetch for that, so one frame is cut out, made small, and kept for next time.
"""

import asyncio
import hashlib
from pathlib import Path

from vp_studio.adapters.model.frames import last_lines
from vp_studio.domain.errors import NotFoundError

WIDTH = 640


class FramePictures:
    def __init__(self, root: Path) -> None:
        self._root = root

    async def picture(self, video: str, frame_index: int, fps: int) -> Path:
        """A JPEG of frame ``frame_index`` (counted from 0) of ``video``."""
        source = Path(video)
        if not source.is_file():
            raise NotFoundError(f"There is no background video at {video}.")
        # A changed video gets new pictures: its time of change is part of the name.
        stamp = f"{source.resolve()}:{source.stat().st_mtime_ns}"
        folder = self._root / hashlib.sha1(stamp.encode()).hexdigest()[:16]
        target = folder / f"{frame_index:06d}.jpg"
        if target.is_file():
            return target
        folder.mkdir(parents=True, exist_ok=True)
        # Written beside the target and then renamed, so a half-written file is never served.
        partial = folder / f"{frame_index:06d}.{id(self):x}.part.jpg"
        process = await asyncio.create_subprocess_exec(
            "ffmpeg", "-v", "error", "-y", "-ss", f"{frame_index / fps:.6f}", "-i", video,
            "-frames:v", "1", "-vf", f"scale={WIDTH}:-2", "-q:v", "4", str(partial),
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
        )  # fmt: skip
        _, errors = await process.communicate()
        if process.returncode != 0 or not partial.is_file():
            partial.unlink(missing_ok=True)
            raise NotFoundError(
                f"Frame {frame_index} could not be read from the background video: "
                f"{last_lines(errors)}"
            )
        partial.replace(target)
        return target
