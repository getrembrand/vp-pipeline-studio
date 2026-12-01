"""A stand-in for Resolve's scripting objects, with the method names of the real API."""

from typing import Any


class FakeMediaPoolItem:
    def __init__(self, properties: dict[str, str]) -> None:
        self._properties = properties

    def GetClipProperty(self, name: str | None = None) -> Any:
        return self._properties if name is None else self._properties.get(name, "")


class FakeTimelineItem:
    _next_id = 0

    def __init__(self, name: str, start: int, duration: int, media: FakeMediaPoolItem) -> None:
        FakeTimelineItem._next_id += 1
        self.unique_id = f"item-{FakeTimelineItem._next_id}"
        self.name, self.start, self.duration, self.media = name, start, duration, media
        self.colour = ""

    def GetUniqueId(self) -> str:
        return self.unique_id

    def GetName(self) -> str:
        return self.name

    def GetStart(self) -> int:
        return self.start

    def GetDuration(self) -> int:
        return self.duration

    def GetMediaPoolItem(self) -> FakeMediaPoolItem:
        return self.media

    def GetClipColor(self) -> str:
        return self.colour

    def SetClipColor(self, colour: str) -> bool:
        self.colour = colour
        return True

    def ClearClipColor(self) -> bool:
        self.colour = ""
        return True


class FakeTimeline:
    def __init__(self, fps: str = "25") -> None:
        self.tracks: list[list[FakeTimelineItem]] = [[]]
        self.fps = fps

    def GetUniqueId(self) -> str:
        return "timeline-1"

    def GetName(self) -> str:
        return "Offline edit"

    def GetSetting(self, name: str) -> str:
        return {"timelineFrameRate": self.fps}[name]

    def GetTrackCount(self, _kind: str) -> int:
        return len(self.tracks)

    def AddTrack(self, _kind: str) -> bool:
        self.tracks.append([])
        return True

    def GetItemListInTrack(self, _kind: str, index: int) -> list[FakeTimelineItem]:
        return list(self.tracks[index - 1])

    def DeleteClips(self, items: list[FakeTimelineItem], _ripple: bool = False) -> bool:
        for track in self.tracks:
            track[:] = [item for item in track if item not in items]
        return True


class FakeMediaPool:
    def __init__(self, timeline: FakeTimeline, end_frame_inclusive: bool) -> None:
        self._timeline = timeline
        self._inclusive = end_frame_inclusive
        self.imported: list[str] = []

    def ImportMedia(self, paths: list[str]) -> list[FakeMediaPoolItem]:
        self.imported += paths
        return [FakeMediaPoolItem({"File Path": path}) for path in paths]

    def AppendToTimeline(self, clip_infos: list[dict[str, Any]]) -> list[FakeTimelineItem]:
        placed = []
        for info in clip_infos:
            duration = info["endFrame"] - info["startFrame"] + (1 if self._inclusive else 0)
            item = FakeTimelineItem("result", info["recordFrame"], duration, info["mediaPoolItem"])
            self._timeline.tracks[info["trackIndex"] - 1].append(item)
            placed.append(item)
        return placed


class FakeProject:
    def __init__(self, timeline: FakeTimeline, end_frame_inclusive: bool) -> None:
        self.timeline = timeline
        self.media_pool = FakeMediaPool(timeline, end_frame_inclusive)

    def GetCurrentTimeline(self) -> FakeTimeline:
        return self.timeline

    def GetMediaPool(self) -> FakeMediaPool:
        return self.media_pool

    def GetSetting(self, name: str) -> str:
        return {
            "colorSpaceTimeline": "Rec.709 Gamma 2.4",
            "timelineResolutionWidth": "1920",
            "timelineResolutionHeight": "1080",
        }[name]


class FakeResolve:
    """Entry object: ``GetProjectManager().GetCurrentProject()``."""

    def __init__(self, end_frame_inclusive: bool = True) -> None:
        self.timeline = FakeTimeline()
        self.project = FakeProject(self.timeline, end_frame_inclusive)

    def add_shot(self, name: str, start: int, duration: int, **properties: str) -> FakeTimelineItem:
        media = FakeMediaPoolItem({"File Path": f"/rushes/{name}", **properties})
        item = FakeTimelineItem(name, start, duration, media)
        self.timeline.tracks[0].append(item)
        return item

    def GetProjectManager(self) -> "FakeResolve":
        return self

    def GetCurrentProject(self) -> FakeProject:
        return self.project
