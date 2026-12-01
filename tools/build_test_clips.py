"""Make short test clips from the Bekasi stills, so the review player has video to play.

These are NOT footage and NOT model output. Each clip is one still from the project decks,
held for the length of the shot, with the frame number and timecode burned into a bar at
the bottom. The counter is the only thing that moves: it is there to prove that playback,
scrubbing and single-frame stepping land on the right frame.

Clips are written next to the stills as H.264 MP4 with every frame a keyframe, so a browser
can seek to any frame exactly. Replace them with real shot files when those arrive.

Run with a Python that has Pillow, plus ``ffmpeg`` with libx264:

    python tools/build_test_clips.py
"""

import json
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "frontend" / "public"
SEED = ROOT / "backend" / "src" / "vp_studio" / "seed" / "timeline.json"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
VIEWS = {"comp_v1": "V1 ORIGINAL", "comp_v2": "V2 RESULT"}
BAR_HEIGHT = 26


def timecode(frame: int, fps: int) -> str:
    seconds, frames = divmod(frame, fps)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}:{frames:02d}"


def build_clip(still: Path, target: Path, label: str, start_frame: int, count: int, fps: int) -> None:
    base = Image.open(still).convert("RGB")
    base = base.crop((0, 0, base.width - base.width % 2, base.height - base.height % 2))
    font = ImageFont.truetype(FONT, 14)
    encoder = subprocess.Popen(
        [
            "ffmpeg", "-loglevel", "error", "-y",
            "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{base.width}x{base.height}", "-r", str(fps), "-i", "-",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
            "-g", "1",  # every frame a keyframe: exact seeking
            "-movflags", "+faststart", str(target),
        ],
        stdin=subprocess.PIPE,
    )
    assert encoder.stdin is not None
    for index in range(count):
        frame = base.copy()
        draw = ImageDraw.Draw(frame)
        top = frame.height - BAR_HEIGHT
        draw.rectangle((0, top, frame.width, frame.height), fill=(0, 0, 0))
        text = (
            f"TEST CLIP (held still)  {label}  "
            f"frame {index + 1:03d}/{count}  {timecode(start_frame + index, fps)}"
        )
        draw.text((10, top + 5), text, font=font, fill=(255, 255, 255))
        # A tick that crosses the bar once over the clip, so motion is visible at a glance.
        x = round(index / max(count - 1, 1) * (frame.width - 4))
        draw.rectangle((x, top, x + 3, top + 2), fill=(245, 154, 208))
        encoder.stdin.write(frame.tobytes())
    encoder.stdin.close()
    if encoder.wait() != 0:
        raise RuntimeError(f"ffmpeg failed for {target}")


def main() -> None:
    timeline = json.loads(SEED.read_text(encoding="utf-8"))
    fps = timeline["fps"]
    for clip in timeline["clips"]:
        for view, label in VIEWS.items():
            still_url = clip.get("stills", {}).get(view)
            if not still_url:
                continue
            still = PUBLIC / still_url.lstrip("/")
            target = still.with_suffix(".mp4")
            build_clip(still, target, label, clip["start_frame"], clip["frame_count"], fps)
            print(f"{clip['name']} {view}: {target.relative_to(ROOT)} ({target.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
