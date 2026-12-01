"""Application factory. Run with: ``uvicorn vp_studio.main:app --reload``."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from vp_studio import __version__
from vp_studio.api.errors import register_error_handlers
from vp_studio.api.routes import dataset, events, jobs, package, system, timeline
from vp_studio.config import Settings, get_settings
from vp_studio.container import build_container


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        container = build_container(settings)
        app.state.container = container
        container.attention.start()
        yield
        await container.attention.stop()
        await container.jobs.shutdown()

    app = FastAPI(title=settings.app_name, version=__version__, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_error_handlers(app)

    api = APIRouter(prefix="/api")
    for module in (system, timeline, jobs, package, dataset, events):
        api.include_router(module.router)
    app.include_router(api)
    return app


app = create_app()
