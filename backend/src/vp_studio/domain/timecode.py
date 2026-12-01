"""Non-drop-frame timecode helpers."""


def frames_to_timecode(frame: int, fps: int) -> str:
    """Convert an absolute frame number to ``HH:MM:SS:FF``."""
    if fps <= 0:
        raise ValueError("fps must be positive")
    if frame < 0:
        raise ValueError("frame must not be negative")
    seconds, frames = divmod(frame, fps)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}:{frames:02d}"


def timecode_to_frames(timecode: str, fps: int) -> int:
    """Convert ``HH:MM:SS:FF`` (or ``;FF``) to an absolute frame number."""
    parts = timecode.replace(";", ":").split(":")
    if len(parts) != 4 or not all(part.isdigit() for part in parts):
        raise ValueError(f"'{timecode}' is not a timecode. Use HH:MM:SS:FF.")
    hours, minutes, seconds, frames = map(int, parts)
    return (hours * 3600 + minutes * 60 + seconds) * fps + frames
