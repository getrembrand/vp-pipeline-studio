"""Reads a shot folder from disk and turns it into a timeline.

The folder layout is the one asked for in the demo-package request:

    <package>/
      manifest.json            optional: {"name", "fps", "start_timecode", "shots": [order]}
      shots/<shot name>/
        01_plate/              the filmed plate (first file found)
        02_matte/              the foreground matte
        03_unreal/             the camera track; the take name comes from 09_meta.json
        04_lumen/              Lumen render or a still of it
        05_keyframe/           file names containing "path" or "lora"/"image"; the "path"
                               one is the shot's path-traced keyframe
        06_model/              model output, same naming as the keyframes
        08_comp/               file names containing "v1"/"original" or "v2"/"result"
        09_meta.json           optional: set, camera, timecode_in, frame_count, resolution,
                               colourspace, codec, bit_depth, unreal_take,
                               keyframe_frame (counted from 0)

Nothing here is required to load: a shot with gaps still appears on the timeline, and the
pre-flight check says what is missing. Only pictures a browser can show (JPEG, PNG, WebP,
MP4, WebM) become previews.
"""

import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import quote

from pydantic import BaseModel

from vp_studio.adapters.package.probe import MediaInfo, probe
from vp_studio.domain.enums import ClipStatus, TimelineSource
from vp_studio.domain.errors import DomainError
from vp_studio.domain.models import Clip, Resolution, Timeline

MEDIA_URL_PREFIX = "/api/package/media/"
_STILL_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}
_VIDEO_SUFFIXES = {".mp4", ".webm"}
_DEFAULT_FPS = 25
_DEFAULT_START = "01:00:00:00"
_UNKNOWN = "Unknown"


class PackageError(DomainError):
    """The folder cannot be read as a shot package at all."""


class ShotMedia(BaseModel):
    """Files of one shot that a browser cannot show as they are, by view name."""

    shot: str
    sources: dict[str, str]
    plate: str | None = None
    poster_frame: int = 0  # the frame the still of each view is taken from
    screen: str = "green"  # the stage screen colour behind the actors: "green" or "blue"


class LoadedPackage(BaseModel):
    timeline: Timeline
    notes: list[str]  # things the user should know, none of which stop the import
    takes: list[str]  # every Unreal take named in the package, for the "fix" list
    media: dict[str, ShotMedia] = {}  # by clip id; web copies are made when it is opened


def load_package(folder: str) -> LoadedPackage:
    root = Path(folder).expanduser()
    if not root.is_dir():
        raise PackageError(f"'{folder}' is not a folder on this machine.")
    shots_dir = root / "shots"
    shot_dirs = sorted(path for path in shots_dir.glob("*") if path.is_dir())
    if not shot_dirs:
        from vp_studio.adapters.package.delivered import is_delivered_layout, load_delivered

        if is_delivered_layout(root):
            return load_delivered(root)
        raise PackageError(
            f"No shots found. Expected one folder per shot inside '{shots_dir}', "
            f"or shot folders that each hold a 'plate' folder inside '{root}'."
        )

    notes: list[str] = []
    manifest = _read_json(root / "manifest.json", notes)
    fps = int(manifest.get("fps") or _DEFAULT_FPS)
    order = [str(name) for name in manifest.get("shots") or []]
    shot_dirs.sort(key=lambda path: order.index(path.name) if path.name in order else len(order))

    next_frame = _timecode_to_frames(str(manifest.get("start_timecode") or _DEFAULT_START), fps)
    clips: list[Clip] = []
    for index, shot_dir in enumerate(shot_dirs, start=1):
        clip = _read_shot(root, shot_dir, f"clip_{index:02d}", next_frame, fps, notes)
        clips.append(clip)
        next_frame = clip.end_frame

    timeline = Timeline(
        id=f"pkg_{root.name}",
        name=str(manifest.get("name") or root.name),
        fps=fps,
        clips=clips,
        source=TimelineSource.PACKAGE,
        package_root=str(root.resolve()),
    )
    takes = sorted({clip.unreal_take for clip in clips if clip.unreal_take})
    takes += [take for take in map(str, manifest.get("unreal_takes") or []) if take not in takes]
    return LoadedPackage(timeline=timeline, notes=notes, takes=takes)


def _optional(path: Path | None) -> str | None:
    return str(path) if path else None


def _read_shot(
    root: Path, shot_dir: Path, clip_id: str, default_start: int, fps: int, notes: list[str]
) -> Clip:
    name = shot_dir.name
    meta = _read_json(shot_dir / "09_meta.json", notes)
    plate = _first_file(shot_dir / "01_plate")
    info = probe(plate) if plate else None

    frame_count = _frame_count(name, meta, info, notes)
    start = meta.get("timecode_in")
    stills, videos = _previews(root, shot_dir)
    keyframe = next(
        (path for path in files_in(shot_dir / "05_keyframe") if "path" in path.stem.lower()), None
    )
    start_frame = _timecode_to_frames(str(start), fps) if start else default_start
    return Clip(
        id=clip_id,
        name=name,
        set_name=str(meta.get("set") or ""),
        scene="none",
        camera=str(meta.get("camera") or ""),
        start_frame=start_frame,
        frame_count=frame_count,
        resolution=_resolution(meta.get("resolution"), info),
        colourspace=str(meta.get("colourspace") or _UNKNOWN),
        codec=str(meta.get("codec") or (info.codec if info else _UNKNOWN)),
        bit_depth=int(meta.get("bit_depth") or (info.bit_depth if info else 0) or 0),
        source_path=str(plate or shot_dir / "01_plate"),
        unreal_take=str(meta.get("unreal_take") or ""),
        matte_path=str(_first_file(shot_dir / "02_matte") or shot_dir / "02_matte"),
        camera_track_path=str(_first_file(shot_dir / "03_unreal") or shot_dir / "03_unreal"),
        lumen_path=_optional(_first_file(shot_dir / "04_lumen")),
        keyframe_path=str(keyframe) if keyframe else None,
        keyframe_frame=_keyframe_frame(meta, keyframe, start_frame, frame_count, fps),
        keyframe_url=stills.get("keyframe_path_traced") if keyframe else None,
        status=ClipStatus.MARKED if meta.get("marked") else ClipStatus.UNTOUCHED,
        stills=stills,
        stills_source=f"the shot folder ({shot_dir.relative_to(root)})" if stills else None,
        videos=videos,
        videos_source=f"the shot folder ({shot_dir.relative_to(root)})" if videos else None,
    )


_TIMECODE_IN_NAME = re.compile(r"(?<!\d)(\d{2})[-_.:](\d{2})[-_.:](\d{2})[-_.:](\d{2})(?!\d)")


def _keyframe_frame(
    meta: dict[str, Any], keyframe: Path | None, start_frame: int, frame_count: int, fps: int
) -> int:
    """Which frame of the shot the keyframe shows: 09_meta.json, then a timecode in the
    file name, then the first frame."""
    stated = meta.get("keyframe_frame")
    if isinstance(stated, int) and stated >= 0:
        return stated
    for match in _TIMECODE_IN_NAME.findall(keyframe.name if keyframe else ""):
        index = _timecode_to_frames(":".join(match), fps) - start_frame
        if 0 <= index < frame_count:
            return index
    return 0


def _frame_count(name: str, meta: dict[str, Any], info: MediaInfo | None, notes: list[str]) -> int:
    stated = int(meta.get("frame_count") or 0)
    measured = info.frame_count if info else None
    if stated and measured and stated > measured:
        notes.append(f"{name}: 09_meta.json says {stated} frames, the plate has {measured}.")
    return stated or measured or 0


def _resolution(value: object, info: MediaInfo | None) -> Resolution:
    width, _, height = str(value or "").lower().partition("x")
    if width.strip().isdigit() and height.strip().isdigit():
        return Resolution(width=int(width), height=int(height))
    return Resolution(width=info.width if info else 0, height=info.height if info else 0)


def _previews(root: Path, shot_dir: Path) -> tuple[dict[str, str], dict[str, str]]:
    """Map the files a browser can show to the view names the screens use."""
    stills: dict[str, str] = {}
    videos: dict[str, str] = {}

    def add(view: str, path: Path) -> None:
        url = MEDIA_URL_PREFIX + quote(path.relative_to(root).as_posix())
        suffix = path.suffix.lower()
        if suffix in _STILL_SUFFIXES:
            stills.setdefault(view, url)
        elif suffix in _VIDEO_SUFFIXES:
            videos.setdefault(view, url)

    for path in files_in(shot_dir / "01_plate"):
        add("plate", path)
    for path in files_in(shot_dir / "04_lumen"):
        add("lumen", path)
    for folder, view in (("05_keyframe", "keyframe"), ("06_model", "result")):
        for path in files_in(shot_dir / folder):
            lowered = path.stem.lower()
            if "path" in lowered:
                add(f"{view}_path_traced", path)
            elif "lora" in lowered or "image" in lowered:
                add(f"{view}_image_lora", path)
    for path in files_in(shot_dir / "08_comp"):
        lowered = path.stem.lower()
        if "v1" in lowered or "original" in lowered:
            add("comp_v1", path)
        elif "v2" in lowered or "result" in lowered:
            add("comp_v2", path)
    return stills, videos


def files_in(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.is_file() and not p.name.startswith("."))


def _first_file(folder: Path) -> Path | None:
    return next(iter(files_in(folder)), None)


def _read_json(path: Path, notes: list[str]) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        notes.append(f"{path.name} could not be read and was ignored: {error}")
        return {}
    if not isinstance(data, dict):
        notes.append(f"{path.name} was ignored: it must hold a JSON object.")
        return {}
    return data


def _timecode_to_frames(timecode: str, fps: int) -> int:
    parts = timecode.replace(";", ":").split(":")
    if len(parts) != 4 or not all(part.isdigit() for part in parts):
        raise PackageError(f"'{timecode}' is not a timecode. Use HH:MM:SS:FF.")
    hours, minutes, seconds, frames = map(int, parts)
    return (hours * 3600 + minutes * 60 + seconds) * fps + frames
