"""Opening a shot folder: look at it first, then put its shots on the timeline."""

import asyncio
from pathlib import Path

from pydantic import BaseModel

from vp_studio.adapters.package.loader import LoadedPackage, PackageError, load_package
from vp_studio.adapters.package.proxies import ProxyBuilder
from vp_studio.domain.enums import TimelineSource
from vp_studio.domain.errors import NotFoundError
from vp_studio.domain.models import ClipPreflight, Timeline
from vp_studio.ports.resolve_gateway import ResolveGateway
from vp_studio.services import preflight
from vp_studio.services.job_service import JobService
from vp_studio.services.notifier import Notifier


class PackagePreview(BaseModel):
    """What opening a folder would put on the timeline. Nothing has changed yet."""

    path: str
    name: str
    fps: int
    shots: list[ClipPreflight]
    notes: list[str]


class PackageService:
    def __init__(
        self,
        resolve: ResolveGateway,
        jobs: JobService,
        notifier: Notifier,
        sample_dir: Path,
        allowed_root: Path | None,
        proxies: ProxyBuilder,
    ) -> None:
        self._proxies = proxies
        self._resolve = resolve
        self._jobs = jobs
        self._notifier = notifier
        self._sample_dir = sample_dir
        self._allowed_root = allowed_root
        self._takes: list[str] = []

    def sample_path(self) -> str | None:
        """The sample folder shipped with the app, if it has been built."""
        if not self._sample_dir.is_dir():
            return None
        has_shots = (self._sample_dir / "shots").is_dir() or any(
            (path / "plate").is_dir() for path in self._sample_dir.iterdir() if path.is_dir()
        )
        return str(self._sample_dir) if has_shots else None

    def inspect(self, folder: str) -> PackagePreview:
        return self._preview(self._read(folder))

    async def load(self, folder: str) -> PackagePreview:
        """Replace the timeline with the folder's shots. Running jobs are stopped."""
        package = self._read(folder)
        # Making web copies of the videos can take a while the first time.
        package.notes.extend(
            await asyncio.to_thread(self._proxies.build, package, package.timeline.fps)
        )
        await self._jobs.clear()
        await self._resolve.load_timeline(package.timeline)
        self._takes = package.takes
        self._notifier.reset()
        return self._preview(package)

    async def reopen(self) -> bool:
        """Read the open folder again, so its shots are as they were right after it was
        opened: no jobs, no marks, no results. False when no folder is open."""
        timeline = await self._resolve.get_timeline()
        if timeline.package_root is None:
            return False
        await self.load(timeline.package_root)
        return True

    async def known_takes(self) -> list[str]:
        """Unreal takes the user can pick from when a shot has none."""
        timeline = await self._resolve.get_timeline()
        on_timeline = {clip.unreal_take for clip in timeline.clips if clip.unreal_take}
        loaded = self._takes if timeline.source is TimelineSource.PACKAGE else []
        return sorted(on_timeline | set(loaded))

    async def media_file(self, relative_path: str) -> Path:
        """A preview file of the loaded package. Never a path outside its folder."""
        timeline: Timeline = await self._resolve.get_timeline()
        if timeline.package_root is None:
            raise NotFoundError("No shot folder is open.")
        root = Path(timeline.package_root)
        target = (root / relative_path).resolve()
        # A shot folder may be a link to where the shot really lives, so that place counts too.
        allowed = [root, *(child.resolve() for child in root.iterdir() if child.is_dir())]
        inside = any(target.is_relative_to(folder) for folder in allowed)
        if not inside or not target.is_file():
            raise NotFoundError(f"'{relative_path}' is not a file in the open shot folder.")
        return target

    async def proxy_file(self, relative_path: str) -> Path:
        """A web copy made for the open shot folder. Never a path outside its folder."""
        timeline = await self._resolve.get_timeline()
        root = self._proxies.folder(timeline.id).parent.resolve()
        target = (root / relative_path).resolve()
        if timeline.package_root is None or not target.is_relative_to(root / timeline.id):
            raise NotFoundError("No web copy with that name for the open shot folder.")
        if not target.is_file():
            raise NotFoundError("No web copy with that name for the open shot folder.")
        return target

    def _read(self, folder: str) -> LoadedPackage:
        root = Path(folder.strip()).expanduser()
        allowed = self._allowed_root
        if allowed is not None and not root.resolve().is_relative_to(allowed.resolve()):
            raise PackageError(f"Shot folders must be inside '{allowed}' (VPS_IMPORT_ROOT).")
        return load_package(str(root))

    @staticmethod
    def _preview(package: LoadedPackage) -> PackagePreview:
        timeline = package.timeline
        return PackagePreview(
            path=timeline.package_root or "",
            name=timeline.name,
            fps=timeline.fps,
            shots=preflight.check_timeline(timeline),
            notes=package.notes,
        )
