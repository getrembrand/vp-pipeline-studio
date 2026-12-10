"""Opening a shot folder from disk instead of the demo timeline."""

from fastapi import APIRouter
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from vp_studio.api.deps import PackageServiceDep
from vp_studio.services.package_service import PackagePreview

router = APIRouter(prefix="/package", tags=["package"])


class FolderRequest(BaseModel):
    path: str = Field(min_length=1, max_length=1000)


class SampleInfo(BaseModel):
    path: str | None


@router.get("/sample", response_model=SampleInfo)
async def sample_folder(service: PackageServiceDep) -> SampleInfo:
    return SampleInfo(path=service.sample_path())


@router.post("/inspect", response_model=PackagePreview)
async def inspect_folder(body: FolderRequest, service: PackageServiceDep) -> PackagePreview:
    """Read the folder and report what it holds. Changes nothing."""
    return service.inspect(body.path)


@router.post("/load", response_model=PackagePreview)
async def load_folder(body: FolderRequest, service: PackageServiceDep) -> PackagePreview:
    return await service.load(body.path)


@router.get("/takes", response_model=list[str])
async def known_takes(service: PackageServiceDep) -> list[str]:
    return await service.known_takes()


@router.get("/proxy/{relative_path:path}")
async def proxy(relative_path: str, service: PackageServiceDep) -> FileResponse:
    # A web copy's address carries the time it was made, so the browser may keep it.
    return FileResponse(
        await service.proxy_file(relative_path),
        headers={"Cache-Control": "private, max-age=86400"},
    )


@router.get("/media/{relative_path:path}")
async def media(relative_path: str, service: PackageServiceDep) -> FileResponse:
    return FileResponse(await service.media_file(relative_path))
