"""DaVinci Resolve through its scripting API.

NOT YET RUN AGAINST A REAL RESOLVE. The method names and signatures follow Blackmagic's
scripting README (checked against a copy dated 24 Jul 2026); the tests drive this adapter
with a fake that mimics them. Three things are assumptions until tried on a real project:

* The clip property names read in ``_PROPERTY_*`` below. The README does not list them.
* Whether ``endFrame`` in ``AppendToTimeline`` is inclusive. ``place_result`` tries one
  reading, checks the placed length, and falls back to the other.
* How a shot maps to its camera track and Unreal take. ``locate_layers`` uses this app's
  own naming rule for those and fails clearly when the files are not there.

Layers follow Whisper's own convention (``domain/whisper_naming.py``): the clip on V1 is
the composite made on stage; its matte and stage background are the same name with COMP
swapped for MATTE or BG; the camera original is the clip in the RAW folder that was
rolling at the same timecode. The result goes on the track above, and V1 is left as it is.
A clip that is not named that way is treated as the plate itself, as before.

Resolve must be running with a project and timeline open, and Preferences > System >
General > "External scripting using" must be set to Local. Set ``RESOLVE_SCRIPT_API``,
``RESOLVE_SCRIPT_LIB`` and ``PYTHONPATH`` as the README describes for the platform.
"""

import asyncio
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from vp_studio.adapters.package.probe import probe
from vp_studio.domain import whisper_naming
from vp_studio.domain.enums import ClipStatus, TimelineSource
from vp_studio.domain.errors import DomainError, InvalidStateError, NotFoundError, StageFailure
from vp_studio.domain.models import (
    Clip,
    LayerSet,
    OutputSpec,
    Resolution,
    ResultClip,
    Timeline,
)
from vp_studio.domain.timecode import frames_to_timecode, timecode_to_frames

ORIGINALS_TRACK = 1
RESULTS_TRACK = 2
_CACHE_SECONDS = 1.0

# Orange and Yellow are Whisper's convention; the rest is this app's choice.
_COLOUR_BY_STATUS: dict[ClipStatus, str] = {
    ClipStatus.MARKED: "Orange",
    ClipStatus.QUEUED: "Yellow",
    ClipStatus.PROCESSING: "Blue",
    ClipStatus.IN_REVIEW: "Purple",
    ClipStatus.APPROVED: "Green",
    ClipStatus.REJECTED: "Pink",
}
_STATUS_BY_COLOUR = {colour: status for status, colour in _COLOUR_BY_STATUS.items()}

_PROPERTY_PATH = "File Path"
_PROPERTY_RESOLUTION = "Resolution"
_PROPERTY_CODEC = "Video Codec"
_PROPERTY_BIT_DEPTH = "Bit Depth"
_PROPERTY_COLOURSPACE = "Input Color Space"
_PROPERTY_CAMERA = "Camera #"
_PROPERTY_SCENE = "Scene"
_PROPERTY_TAKE = "Take"
_PROPERTY_START_TIMECODE = "Start TC"

# Finds the camera original in a folder: (folder, first frame, frame count, fps) -> path.
PlateFinder = Callable[[str, int, int, int], str | None]


class ResolveUnavailableError(DomainError):
    """Resolve is not running, not reachable, or has no project and timeline open."""


def connect() -> Any:
    """Return the scripting API's ``Resolve`` object, or explain why there is none."""
    try:
        import DaVinciResolveScript as scripting  # type: ignore[import-not-found]
    except ImportError as error:
        raise ResolveUnavailableError(
            "Resolve's scripting module was not found. Set RESOLVE_SCRIPT_API, "
            "RESOLVE_SCRIPT_LIB and PYTHONPATH as described in Resolve's scripting README."
        ) from error
    resolve = scripting.scriptapp("Resolve")
    if resolve is None:
        raise ResolveUnavailableError(
            "Could not reach DaVinci Resolve. Start it and set 'External scripting using' "
            "to Local in Preferences > System > General."
        )
    return resolve


class ResolveScriptingGateway:
    description = "Resolve scripting API (current project and timeline)"
    simulated = False

    def __init__(self, resolve: Any, find_plate: PlateFinder | None = None) -> None:
        self._resolve = resolve
        self._find_plate = find_plate or PlateIndex().find
        self._lock = asyncio.Lock()  # the scripting API is used from one thread at a time
        self._notes: dict[str, str] = {}
        self._inputs: dict[str, dict[str, object]] = {}  # the user's corrections, by clip id
        self._results: dict[str, tuple[ResultClip, Any]] = {}  # clip id -> (result, V2 item)
        self._cached: tuple[float, Timeline] | None = None

    # ------------------------------------------------------------------------- port

    async def get_timeline(self) -> Timeline:
        return await self._call(self._read_timeline)

    async def get_clip(self, clip_id: str) -> Clip:
        clip = (await self.get_timeline()).find_clip(clip_id)
        if clip is None:
            raise NotFoundError(f"Clip '{clip_id}' is not on the timeline.")
        return clip

    async def set_clip_status(
        self, clip_id: str, status: ClipStatus, note: str | None = None
    ) -> Clip:
        await self._call(self._write_status, clip_id, status, note)
        return await self.get_clip(clip_id)

    async def locate_layers(self, clip: Clip) -> LayerSet:
        layers = LayerSet(
            raw_plate=clip.source_path,
            matte=clip.matte,
            unreal_take=clip.unreal_take,
            camera_track=clip.camera_track,
        )
        if not layers.raw_plate:
            raise StageFailure(
                f"No camera original was found for {clip.name}: no clip in the RAW folder "
                "covers its timecode."
            )
        missing = [
            path
            for path in (layers.raw_plate, layers.matte, layers.camera_track)
            if not Path(path).is_file()
        ]
        if missing:
            raise StageFailure(f"Layer files not found: {', '.join(missing)}")
        if not layers.unreal_take:
            raise StageFailure(
                f"{clip.name} has no '{_PROPERTY_TAKE}' value to find its Unreal take."
            )
        return layers

    async def place_result(
        self, clip: Clip, output: OutputSpec, job_id: str, version: int
    ) -> ResultClip:
        return await self._call(self._place_result, clip, output, job_id, version)

    async def set_clip_inputs(self, clip_id: str, changes: Mapping[str, object]) -> Clip:
        await self.get_clip(clip_id)  # raises if the clip is not on the timeline
        self._inputs.setdefault(clip_id, {}).update(changes)
        self._cached = None
        return await self.get_clip(clip_id)

    async def load_timeline(self, timeline: Timeline) -> Timeline:
        raise InvalidStateError(
            "The timeline comes from DaVinci Resolve. Set VPS_RESOLVE_BACKEND=simulated "
            "to open a shot folder instead."
        )

    async def remove_result(self, clip_id: str) -> None:
        await self._call(self._remove_result, clip_id)

    async def reset(self) -> Timeline:
        """Forget what this app remembers. Nothing in the Resolve project is changed."""
        self._notes.clear()
        self._inputs.clear()
        self._results.clear()
        self._cached = None
        return await self.get_timeline()

    # -------------------------------------------------------------------- internals

    async def _call(self, function: Any, *args: Any) -> Any:
        async with self._lock:
            return await asyncio.to_thread(function, *args)

    def _open_timeline(self) -> tuple[Any, Any]:
        project = self._resolve.GetProjectManager().GetCurrentProject()
        timeline = project.GetCurrentTimeline() if project else None
        if timeline is None:
            raise ResolveUnavailableError("Open a project and a timeline in DaVinci Resolve.")
        return project, timeline

    def _originals(self, timeline: Any) -> list[Any]:
        items = timeline.GetItemListInTrack("video", ORIGINALS_TRACK) or []
        return [item for item in items if item.GetMediaPoolItem() is not None]

    def _find_item(self, timeline: Any, clip_id: str) -> Any:
        for item in self._originals(timeline):
            if item.GetUniqueId() == clip_id:
                return item
        raise NotFoundError(f"Clip '{clip_id}' is not on the timeline.")

    def _read_timeline(self) -> Timeline:
        if self._cached and time.monotonic() - self._cached[0] < _CACHE_SECONDS:
            return self._cached[1]

        project, timeline = self._open_timeline()
        fps = _frame_rate(timeline.GetSetting("timelineFrameRate"))
        clips = [self._to_clip(item, project, fps) for item in self._originals(timeline)]
        present = {clip.id for clip in clips}
        result = Timeline(
            id=timeline.GetUniqueId(),
            name=timeline.GetName(),
            fps=fps,
            source=TimelineSource.RESOLVE,
            clips=clips,
            results=[entry for clip_id, (entry, _) in self._results.items() if clip_id in present],
        )
        self._cached = (time.monotonic(), result)
        return result

    def _to_clip(self, item: Any, project: Any, fps: int) -> Clip:
        properties = item.GetMediaPoolItem().GetClipProperty() or {}
        clip_id = item.GetUniqueId()
        path = str(properties.get(_PROPERTY_PATH) or "")
        layers = self._stage_layers(path, item, properties, fps)
        return Clip(
            id=clip_id,
            name=Path(item.GetName()).stem,
            set_name=str(properties.get(_PROPERTY_SCENE) or ""),
            scene="none",  # no illustrated preview for real footage
            camera=str(properties.get(_PROPERTY_CAMERA) or ""),
            start_frame=item.GetStart(),
            frame_count=item.GetDuration(),
            resolution=_resolution(properties.get(_PROPERTY_RESOLUTION), project),
            colourspace=str(
                properties.get(_PROPERTY_COLOURSPACE)
                or project.GetSetting("colorSpaceTimeline")
                or "Unknown"
            ),
            codec=str(properties.get(_PROPERTY_CODEC) or "Unknown"),
            bit_depth=_integer(properties.get(_PROPERTY_BIT_DEPTH)),
            **{
                "source_path": path,
                "unreal_take": str(properties.get(_PROPERTY_TAKE) or ""),
                **layers,
                **self._inputs.get(clip_id, {}),
            },
            status=_STATUS_BY_COLOUR.get(item.GetClipColor() or "", ClipStatus.UNTOUCHED),
            note=self._notes.get(clip_id),
        )

    def _stage_layers(
        self, path: str, item: Any, properties: Mapping[str, Any], fps: int
    ) -> dict[str, object]:
        """Plate, matte and stage background of a clip named the way Whisper names a comp."""
        if whisper_naming.layer_of(path) != whisper_naming.COMP:
            return {}
        layers: dict[str, object] = {
            "matte_path": whisper_naming.sibling(path, whisper_naming.MATTE),
            "lumen_path": whisper_naming.sibling(path, whisper_naming.BACKGROUND),
            "source_path": "",  # the comp is not the plate; filled in below when found
        }
        start = str(properties.get(_PROPERTY_START_TIMECODE) or "")
        folder = whisper_naming.raw_folder(path)
        if ":" not in start or folder is None:
            return layers
        first_frame = timecode_to_frames(start.replace(";", ":"), fps) + _source_offset(item)
        layers["source_timecode"] = frames_to_timecode(first_frame, fps)
        plate = self._find_plate(folder, first_frame, item.GetDuration(), fps)
        if plate:
            layers["source_path"] = plate
        return layers

    def _write_status(self, clip_id: str, status: ClipStatus, note: str | None) -> None:
        _, timeline = self._open_timeline()
        item = self._find_item(timeline, clip_id)
        colour = _COLOUR_BY_STATUS.get(status)
        done = item.SetClipColor(colour) if colour else item.ClearClipColor()
        if not done:
            raise StageFailure(f"Resolve refused to change the clip colour of {item.GetName()}.")
        if note:
            self._notes[clip_id] = note
        else:
            self._notes.pop(clip_id, None)
        self._cached = None

    def _place_result(
        self, clip: Clip, output: OutputSpec, job_id: str, version: int
    ) -> ResultClip:
        project, timeline = self._open_timeline()
        imported = project.GetMediaPool().ImportMedia([output.path])
        if not imported:
            raise StageFailure(f"Resolve could not import {output.path}.")
        while timeline.GetTrackCount("video") < RESULTS_TRACK:
            if not timeline.AddTrack("video"):
                raise StageFailure("Resolve could not add video track 2 for the results.")

        self._remove_result(clip.id)  # a newer version replaces the older one
        item = self._append(project.GetMediaPool(), timeline, imported[0], clip, output)
        result = ResultClip(
            clip_id=clip.id,
            job_id=job_id,
            version=version,
            start_frame=item.GetStart(),
            frame_count=item.GetDuration(),
            path=output.path,
        )
        self._results[clip.id] = (result, item)
        self._cached = None
        return result

    def _append(
        self, media_pool: Any, timeline: Any, media: Any, clip: Clip, output: OutputSpec
    ) -> Any:
        """Place ``media`` on V2 at the original's first frame, with exactly its length."""
        lengths: list[int] = []
        for end_frame in (output.frame_count - 1, output.frame_count):
            placed = media_pool.AppendToTimeline(
                [
                    {
                        "mediaPoolItem": media,
                        "startFrame": 0,
                        "endFrame": end_frame,
                        "mediaType": 1,  # video only
                        "trackIndex": RESULTS_TRACK,
                        "recordFrame": clip.start_frame,
                    }
                ]
            )
            if not placed:
                raise StageFailure(f"Resolve could not place {output.path} on V2.")
            item = placed[0]
            if item.GetDuration() == clip.frame_count and item.GetStart() == clip.start_frame:
                return item
            lengths.append(item.GetDuration())
            timeline.DeleteClips([item], False)
        raise StageFailure(
            f"Result did not line up on V2: expected {clip.frame_count} frames at frame "
            f"{clip.start_frame}, Resolve placed {' and '.join(map(str, lengths))} frames."
        )

    def _remove_result(self, clip_id: str) -> None:
        entry = self._results.pop(clip_id, None)
        if entry is None:
            return
        _, timeline = self._open_timeline()
        timeline.DeleteClips([entry[1]], False)
        self._cached = None


class PlateIndex:
    """Finds which camera original was rolling at a given timecode, by reading the files."""

    def __init__(self) -> None:
        self._ranges: dict[str, tuple[int, int] | None] = {}  # path -> (first frame, count)

    def find(self, folder: str, first_frame: int, frame_count: int, fps: int) -> str | None:
        root = Path(folder)
        if not root.is_dir():
            return None
        for path in sorted(root.iterdir()):
            if path.suffix.lower() not in {".mov", ".mxf", ".mp4", ".braw"}:
                continue
            span = self._range(path, fps)
            if span and span[0] <= first_frame and first_frame + frame_count <= span[0] + span[1]:
                return str(path)
        return None

    def _range(self, path: Path, fps: int) -> tuple[int, int] | None:
        key = str(path)
        if key not in self._ranges:
            info = probe(path)
            self._ranges[key] = (
                (timecode_to_frames(info.timecode.replace(";", ":"), fps), info.frame_count)
                if info and info.timecode and info.frame_count
                else None
            )
        return self._ranges[key]


def _source_offset(item: Any) -> int:
    """How many frames into its source file the clip on the timeline starts."""
    for name in ("GetSourceStartFrame", "GetLeftOffset"):
        method = getattr(item, name, None)
        if method is not None:
            try:
                return int(method())
            except (TypeError, ValueError):
                continue
    return 0


def _frame_rate(setting: object) -> int:
    """'25', '23.976' or '29.97 DF' -> the whole number of frames counted per second."""
    return round(float(str(setting).split()[0]))


def _resolution(value: object, project: Any) -> Resolution:
    width, _, height = str(value or "").lower().partition("x")
    if width.strip().isdigit() and height.strip().isdigit():
        return Resolution(width=int(width), height=int(height))
    return Resolution(
        width=_integer(project.GetSetting("timelineResolutionWidth")),
        height=_integer(project.GetSetting("timelineResolutionHeight")),
    )


def _integer(value: object) -> int:
    digits = "".join(character for character in str(value or "") if character.isdigit())
    return int(digits) if digits else 0
