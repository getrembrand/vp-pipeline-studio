"""What the producer does on the timeline: look at it and mark shots for a fix."""

from collections.abc import AsyncIterator
from pathlib import Path

from vp_studio.adapters.package.frame_pictures import FramePictures
from vp_studio.domain.enums import ClipStatus
from vp_studio.domain.errors import InvalidStateError, NotFoundError
from vp_studio.domain.models import Clip, ClipInputs, ClipPreflight, Timeline
from vp_studio.ports.resolve_gateway import ResolveGateway
from vp_studio.services import preflight
from vp_studio.services.keyframe_store import WEB_SUFFIXES, KeyframeStore, frame_from_name
from vp_studio.services.notifier import Notifier

_MARKABLE = frozenset({ClipStatus.UNTOUCHED, ClipStatus.REJECTED, ClipStatus.APPROVED})
_BUSY = frozenset({ClipStatus.QUEUED, ClipStatus.PROCESSING})
_UNMARKABLE = frozenset({ClipStatus.MARKED, ClipStatus.REJECTED})


class TimelineService:
    def __init__(
        self,
        resolve: ResolveGateway,
        notifier: Notifier,
        keyframes: KeyframeStore,
        frames: FramePictures,
    ) -> None:
        self._frames = frames
        self._resolve = resolve
        self._notifier = notifier
        self._keyframes = keyframes

    async def get(self) -> Timeline:
        return await self._resolve.get_timeline()

    async def preflight(self) -> list[ClipPreflight]:
        """For every shot: are the inputs the pipeline needs in place?"""
        return preflight.check_timeline(await self._resolve.get_timeline())

    async def set_inputs(self, clip_id: str, inputs: ClipInputs) -> ClipPreflight:
        """Correct where a shot's take, matte or camera track is, then check it again."""
        await self._editable(clip_id)
        return await self._apply_inputs(clip_id, inputs)

    async def _apply_inputs(self, clip_id: str, inputs: ClipInputs) -> ClipPreflight:
        clip = await self._resolve.set_clip_inputs(clip_id, self._with_preview(clip_id, inputs))
        timeline = await self._resolve.get_timeline()
        self._notifier.timeline_updated(timeline)
        return preflight.check_clip(timeline, clip)

    async def import_keyframe(
        self,
        clip_id: str,
        filename: str,
        chunks: AsyncIterator[bytes],
        frame_index: int | None,
        *,
        default_frame: int = 0,
        while_waiting: bool = False,
    ) -> ClipPreflight:
        """Take a path-traced still from the user as this shot's keyframe.

        ``frame_index`` counts from 0. When it is not given, it is read from a timecode
        in the file name, and otherwise ``default_frame`` is used. ``while_waiting`` is
        for a job that waits on its keyframe: the shot is busy, but this is the one
        change it is waiting for.
        """
        clip = await (self._resolve.get_clip(clip_id) if while_waiting else self._editable(clip_id))
        timeline = await self._resolve.get_timeline()
        if frame_index is None:
            named = frame_from_name(filename, clip, timeline.fps)
            frame_index = default_frame if named is None else named
        if not 0 <= frame_index < max(clip.frame_count, 1):
            raise InvalidStateError(
                f"Frame {frame_index} is outside {clip.name} (frames 0 to {clip.frame_count - 1})."
            )
        target = await self._keyframes.save(clip, filename, chunks)
        return await self._apply_inputs(
            clip_id, ClipInputs(keyframe_path=str(target), keyframe_frame=frame_index)
        )

    async def choose_keyframe_frame(self, clip_id: str, frame_index: int) -> Clip:
        """Choose which frame of the shot TraceLift makes the keyframe from (counted from 0).

        A still the user gave stays tied to its own frame: this only moves the frame the
        model works from.
        """
        clip = await self._editable(clip_id)
        if not 0 <= frame_index < max(clip.frame_count, 1):
            raise InvalidStateError(
                f"Frame {frame_index} is outside {clip.name} (frames 0 to {clip.frame_count - 1})."
            )
        clip = await self._resolve.set_clip_inputs(clip_id, {"chosen_keyframe_frame": frame_index})
        self._notifier.timeline_updated(await self._resolve.get_timeline())
        return clip

    async def background_frame(self, clip_id: str, frame_index: int) -> Path:
        """A small picture of one frame of the shot's original background video."""
        clip = await self._resolve.get_clip(clip_id)
        if not 0 <= frame_index < max(clip.frame_count, 1):
            raise NotFoundError(
                f"Frame {frame_index} is outside {clip.name} (frames 0 to {clip.frame_count - 1})."
            )
        if not clip.lumen_path:
            raise NotFoundError(f"{clip.name} has no background video.")
        timeline = await self._resolve.get_timeline()
        return await self._frames.picture(clip.lumen_path, frame_index, timeline.fps)

    async def remove_keyframe(self, clip_id: str) -> ClipPreflight:
        clip = await self._editable(clip_id)
        if clip.keyframe_path and self._keyframes.owns(clip.keyframe_path):
            self._keyframes.remove(clip_id)
        return await self.set_inputs(clip_id, ClipInputs(keyframe_path="", keyframe_frame=0))

    async def keyframe_file(self, clip_id: str) -> Path:
        clip = await self._resolve.get_clip(clip_id)
        path = Path(clip.keyframe_path or "")
        if not clip.keyframe_path or not path.is_file():
            raise NotFoundError(f"{clip.name} has no keyframe file.")
        return path

    def clear_uploads(self) -> None:
        self._keyframes.clear()

    async def _editable(self, clip_id: str) -> Clip:
        clip = await self._resolve.get_clip(clip_id)
        if clip.status in _BUSY:
            raise InvalidStateError(f"{clip.name} is being processed and cannot be changed now.")
        return clip

    @staticmethod
    def _with_preview(clip_id: str, inputs: ClipInputs) -> dict[str, object]:
        """The fields to change, plus a URL for the keyframe when a browser can show it."""
        changes: dict[str, object] = inputs.model_dump(exclude_none=True)
        path = inputs.keyframe_path
        if path is not None:
            shown = Path(path).suffix.lower() in WEB_SUFFIXES
            stamp = int(Path(path).stat().st_mtime) if shown and Path(path).is_file() else 0
            url = f"/api/timeline/clips/{clip_id}/keyframe/file?v={stamp}"
            changes["keyframe_url"] = url if shown else ""
        return changes

    async def set_marked(self, clip_id: str, marked: bool) -> Clip:
        """Mark a clip for a fix (Orange) or take the mark off again."""
        clip = await self._resolve.get_clip(clip_id)
        allowed = _MARKABLE if marked else _UNMARKABLE
        if clip.status not in allowed:
            action = "marked" if marked else "unmarked"
            raise InvalidStateError(
                f"{clip.name} cannot be {action} while it is '{clip.status.value}'."
            )

        new_status = ClipStatus.MARKED if marked else await self._status_without_mark(clip)
        clip = await self._resolve.set_clip_status(clip_id, new_status)
        self._notifier.timeline_updated(await self._resolve.get_timeline())
        return clip

    async def _status_without_mark(self, clip: Clip) -> ClipStatus:
        """An unmarked clip is 'approved' if an approved result still sits above it."""
        timeline = await self._resolve.get_timeline()
        has_result = any(result.clip_id == clip.id for result in timeline.results)
        return ClipStatus.APPROVED if has_result else ClipStatus.UNTOUCHED
