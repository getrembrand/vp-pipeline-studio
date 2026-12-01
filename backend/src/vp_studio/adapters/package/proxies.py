"""Makes copies of a shot folder's videos that a browser can play.

Delivered files are ProRes, which browsers cannot show. For each view this writes a
1280x720 H.264 clip with every frame a keyframe (so any frame can be shown exactly) and a
still of one frame. It also makes the two composites: the plate over the Lumen render
(V1, the original) and the plate over the model's output (V2, the result), both through
the matte. They are real composites, but plain ones: a green despill and nothing else.
No edge work, no grade. A composite recorded on set is not used, since a real shot may
not come with one.

Copies are kept outside the shot folder and reused until a source file changes.
"""

import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

from vp_studio.adapters.package.loader import LoadedPackage, ShotMedia
from vp_studio.domain.models import Clip

PROXY_URL_PREFIX = "/api/package/proxy/"
_SIZE = "1280:720"
# Every copy is written as plain Rec.709 with its pixel values unchanged. Some delivered
# files are tagged HLG; a browser darkens a clip with that tag but not a still, so the same
# frame would look different paused and playing. Nothing is tone mapped here.
_AS_709 = "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709"
_TO_YUV = f"scale={_SIZE}:out_color_matrix=bt709,format=yuv420p,{_AS_709}"
_RECIPE = "r3"  # part of each file name: change it when the recipe changes
_ENCODE = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-g", "1", "-an",
           "-movflags", "+faststart"]  # fmt: skip
_TIMEOUT_SECONDS = 300
# The app's Matte view shows the foreground in white; the delivered matte is the reverse.
_VIEW_FILTERS = {"matte": f"negate,{_TO_YUV}"}
_COMP_FILTER = (
    f"[0:v]scale={_SIZE},despill=type=green,format=gbrp[fg];"
    f"[1:v]scale={_SIZE},format=gbrp[bg];[2:v]scale={_SIZE},format=gbrp[matte];"
    f"[fg][bg][matte]maskedmerge,{_TO_YUV}[out]"
)
# The composite a view shows, and the background the plate is put over.
_COMPOSITES = {"comp_v1": "lumen", "comp_v2": "result"}
# The stand-in model returns the same file whichever keyframe the user chose.
_RESULT_VIEWS = ("result_path_traced", "result_image_lora")


class ProxyBuilder:
    def __init__(self, root: Path) -> None:
        self._root = root

    def folder(self, timeline_id: str) -> Path:
        return self._root / timeline_id

    def build(self, package: LoadedPackage, fps: int) -> list[str]:
        """Make the copies for every shot and point the clips at them. Returns notes."""
        if not package.media:
            return []
        if shutil.which("ffmpeg") is None:
            return ["ffmpeg is not installed, so the shots have no pictures in the app."]

        folder = self.folder(package.timeline.id)
        jobs: list[tuple[Clip, str, Path, list[str], list[Path]]] = []
        for clip in package.timeline.clips:
            media = package.media.get(clip.id)
            if media is None:
                continue
            target_dir = folder / media.shot
            target_dir.mkdir(parents=True, exist_ok=True)
            for view, source in media.sources.items():
                filters = _VIEW_FILTERS.get(view, _TO_YUV)
                command = ["-i", source, "-vf", filters, *_ENCODE]
                target = target_dir / f"{view}.{_RECIPE}.mp4"
                jobs.append((clip, view, target, command, [Path(source)]))
            # Both composites are made here, the same way: V1 over the Lumen render,
            # V2 over the model's output. No composite is taken from the folder.
            for view, background in _COMPOSITES.items():
                comp = _comp_inputs(media, background)
                if comp is None:
                    continue
                command = [
                    *(arg for path in comp for arg in ("-i", str(path))),
                    "-filter_complex", _COMP_FILTER, "-map", "[out]", *_ENCODE,
                ]  # fmt: skip
                jobs.append((clip, view, target_dir / f"{view}.{_RECIPE}.mp4", command, comp))

        with ThreadPoolExecutor(max_workers=4) as pool:
            done = list(pool.map(lambda job: _encode(job[2], job[3], job[4]), jobs))

        failed: list[str] = []
        for (clip, view, target, _command, _sources), ok in zip(jobs, done, strict=True):
            media = package.media[clip.id]
            still = target.with_suffix(".jpg")
            if not ok or not _poster(target, still, media.poster_frame, fps):
                failed.append(f"{media.shot} {view}")
                continue
            for name in _RESULT_VIEWS if view == "result" else (view,):
                clip.videos[name] = _url(package.timeline.id, target, folder)
                clip.stills[name] = _url(package.timeline.id, still, folder)
        if failed:
            return [f"No web copy could be made for: {', '.join(failed)}."]
        return []


def _comp_inputs(media: ShotMedia, background: str) -> list[Path] | None:
    """Plate, background and matte, in the order the composite filter expects."""
    paths = [media.plate, media.sources.get(background), media.sources.get("matte")]
    return [Path(path) for path in paths if path] if all(paths) else None


def _encode(target: Path, arguments: list[str], sources: list[Path]) -> bool:
    if _fresh(target, sources):
        return True
    partial = target.with_name(f"{target.stem}.partial{target.suffix}")
    if not _run(["ffmpeg", "-loglevel", "error", "-y", *arguments, str(partial)]):
        partial.unlink(missing_ok=True)
        return False
    partial.replace(target)
    return True


def _poster(video: Path, still: Path, frame: int, fps: int) -> bool:
    if _fresh(still, [video]):
        return True
    return _run([
        "ffmpeg", "-loglevel", "error", "-y", "-ss", f"{frame / fps:.4f}", "-i", str(video),
        "-frames:v", "1", "-q:v", "3", str(still),
    ])  # fmt: skip


def _fresh(target: Path, sources: list[Path]) -> bool:
    if not target.is_file() or target.stat().st_size == 0:
        return False
    made = target.stat().st_mtime
    return all(source.is_file() and source.stat().st_mtime <= made for source in sources)


def _run(command: list[str]) -> bool:
    try:
        subprocess.run(command, capture_output=True, timeout=_TIMEOUT_SECONDS, check=True)
    except (subprocess.SubprocessError, OSError):
        return False
    return True


def _url(timeline_id: str, path: Path, folder: Path) -> str:
    stamp = int(path.stat().st_mtime)
    relative = quote(path.relative_to(folder).as_posix())
    return f"{PROXY_URL_PREFIX}{quote(timeline_id)}/{relative}?v={stamp}"
