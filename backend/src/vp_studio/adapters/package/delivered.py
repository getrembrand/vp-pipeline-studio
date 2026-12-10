"""Reads a shot folder in the layout Rembrand delivers: one folder per shot.

    <package>/
      <shot name>/
        plate/      the filmed plate
        matte/      the on-set matte (white = background)
        comp/       the composite recorded on set (not used: the app makes its own)
        lumen/      <shot>_lumen.mov, _lumen_depth.mov, _lumen_normal.mov
        pathtrace/  the path-traced video of the same frames
        keyframe/   one still of every pass; "<...>_pathtrace.png" is the keyframe
        unreal/     <shot>_camera_track.csv, <shot>_unreal_render_info.json
        shot.json   in a minimal folder, in place of unreal/: fps, frames, keyframe_frame

Needed by the pipeline: plate, matte, lumen/<shot>_lumen.mov and keyframe/<..>_lumen.png.
Handed back while the models are placeholders: keyframe/<..>_pathtrace.png and pathtrace/.

The path-traced video is what the model is being trained to produce, so the simulation
hands it back as the model's output. Nothing here is required: gaps show in pre-flight.
"""

import json
from pathlib import Path
from typing import Any
from urllib.parse import quote

from vp_studio.adapters.package.loader import (
    MEDIA_URL_PREFIX,
    LoadedPackage,
    ShotMedia,
    files_in,
)
from vp_studio.adapters.package.probe import probe
from vp_studio.domain.enums import TimelineSource
from vp_studio.domain.models import Clip, Resolution, Timeline
from vp_studio.domain.timecode import timecode_to_frames

_DEFAULT_FPS = 25
_TIMELINE_START = "01:00:00:00"
_WEB_STILLS = {".png", ".jpg", ".jpeg", ".webp"}


def is_delivered_layout(root: Path) -> bool:
    return any((path / "plate").is_dir() for path in root.iterdir() if path.is_dir())


def load_delivered(root: Path) -> LoadedPackage:
    root = root.resolve()
    shot_dirs = sorted(p for p in root.iterdir() if p.is_dir() and (p / "plate").is_dir())
    infos = [_render_info(shot_dir) for shot_dir in shot_dirs]
    fps = next((int(info["fps"]) for info in infos if info.get("fps")), _DEFAULT_FPS)

    clips: list[Clip] = []
    media: dict[str, ShotMedia] = {}
    next_frame = timecode_to_frames(_TIMELINE_START, fps)
    for index, (shot_dir, info) in enumerate(zip(shot_dirs, infos, strict=True), start=1):
        clip, shot_media = _read_shot(root, shot_dir, info, f"clip_{index:02d}", next_frame)
        clips.append(clip)
        media[clip.id] = shot_media
        next_frame = clip.end_frame

    timeline = Timeline(
        id=f"pkg_{root.name}",
        name=root.name,
        fps=fps,
        clips=clips,
        source=TimelineSource.PACKAGE,
        package_root=str(root.resolve()),
    )
    notes = [
        "Shots are placed one after another from 01:00:00:00. The folder has no edit, "
        "so their real places on a timeline are not known.",
        "The path-traced video of a shot is handed back as the model's output. The model "
        "itself is simulated. A shot without that video stops at the model step.",
        "V1 original and the V2 result are both composited by this app: the plate over "
        "the Lumen render, and over the model's output. The on-set comp is not used.",
    ]
    takes = sorted({clip.unreal_take for clip in clips if clip.unreal_take})
    return LoadedPackage(timeline=timeline, notes=notes, takes=takes, media=media)


def _read_shot(
    root: Path, shot_dir: Path, info: dict[str, Any], clip_id: str, start_frame: int
) -> tuple[Clip, ShotMedia]:
    name = shot_dir.name
    plate = _find(shot_dir / "plate", "plate") or _first(shot_dir / "plate")
    matte = _first(shot_dir / "matte")
    pathtrace = _first(shot_dir / "pathtrace")
    camera = _find(shot_dir / "unreal", "camera_track.csv") or _find(shot_dir / "unreal", "camera")
    keyframe = _keyframe_still(shot_dir / "keyframe")
    camera_in_take = bool(_dig(info, "camera", "recorded_in_take"))
    plate_info = probe(plate) if plate else None

    frame_count = (plate_info.frame_count if plate_info else None) or int(
        _dig(info, "delivered_range", "frames") or 0
    )
    keyframe_frame = int(_dig(info, "keyframe", "frame_index_in_videos") or 0)
    sources = {
        "plate": plate,
        "lumen": _find(shot_dir / "lumen", "_lumen.mov"),
        "depth": _find(shot_dir / "lumen", "_lumen_depth.mov"),
        "normals": _find(shot_dir / "lumen", "_lumen_normal.mov"),
        "matte": matte,
        "result": pathtrace,
    }
    clip = Clip(
        id=clip_id,
        name=name,
        set_name=str(_dig(info, "lumen", "map") or "").rsplit("/", 1)[-1],
        scene="none",
        camera=name.split("_", 1)[0],
        start_frame=start_frame,
        frame_count=frame_count,
        resolution=Resolution(
            width=plate_info.width if plate_info else 0,
            height=plate_info.height if plate_info else 0,
        ),
        colourspace=plate_info.colourspace if plate_info else "Unknown",
        codec=plate_info.codec if plate_info else "Unknown",
        bit_depth=(plate_info.bit_depth if plate_info else 0) or 0,
        source_path=str(plate or shot_dir / "plate"),
        source_timecode=plate_info.timecode if plate_info else None,
        unreal_take=str(info.get("take_sequence") or ""),
        matte_path=str(matte or shot_dir / "matte"),
        camera_track_path=(
            "the take's own tracked camera"
            if camera_in_take and not camera
            else str(camera or shot_dir / "unreal")
        ),
        camera_in_take=camera_in_take,
        keyframe_path=str(keyframe) if keyframe else None,
        keyframe_frame=keyframe_frame,
        screen=str(info.get("screen") or "green"),
        keyframe_url=_media_url(root, keyframe) if keyframe else None,
        background_frame_path=_optional(_find(shot_dir / "keyframe", "_lumen.png")),
        model_output_path=str(pathtrace) if pathtrace else None,
        lumen_path=str(sources["lumen"]) if sources["lumen"] else None,
        real_footage=True,
        depth_path=str(sources["depth"]) if sources["depth"] else None,
        normals_path=str(sources["normals"]) if sources["normals"] else None,
        stills_source=f"the shot folder ({name})",
        videos_source=f"web copies of the files in the shot folder ({name})",
    )
    shot_media = ShotMedia(
        shot=name,
        sources={view: str(path) for view, path in sources.items() if path},
        plate=str(plate) if plate else None,
        poster_frame=min(keyframe_frame, max(frame_count - 1, 0)),
        screen=str(info.get("screen") or "green"),
    )
    return clip, shot_media


def _render_info(shot_dir: Path) -> dict[str, Any]:
    """What is known about a shot besides its files.

    A minimal folder gives it in ``<shot>/shot.json``; a full delivery gives it in
    ``unreal/<shot>_unreal_render_info.json``. Both are returned in the delivery's shape.
    """
    short = _read_json(shot_dir / "shot.json")
    if short:
        return {
            "fps": short.get("fps"),
            "delivered_range": {"frames": short.get("frames")},
            "keyframe": {"frame_index_in_videos": short.get("keyframe_frame")},
            "lumen": {"map": short.get("set")},
            "screen": short.get("screen"),
        }
    path = _find(shot_dir / "unreal", "render_info.json")
    return _read_json(path) if path else {}


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _dig(data: dict[str, Any], *keys: str) -> Any:
    value: Any = data
    for key in keys:
        value = value.get(key) if isinstance(value, dict) else None
    return value


def _keyframe_still(folder: Path) -> Path | None:
    """The path-traced still at delivery size, not the larger render-size copy."""
    candidates = [
        path
        for path in files_in(folder)
        if path.suffix.lower() in _WEB_STILLS and path.stem.lower().endswith("_pathtrace")
    ]
    return next(iter(candidates), None)


def _optional(path: Path | None) -> str | None:
    return str(path) if path else None


def _first(folder: Path) -> Path | None:
    return next(iter(files_in(folder)), None)


def _find(folder: Path, ending: str) -> Path | None:
    return next((path for path in files_in(folder) if path.name.lower().endswith(ending)), None)


def _media_url(root: Path, path: Path) -> str:
    return MEDIA_URL_PREFIX + quote(path.relative_to(root).as_posix())
