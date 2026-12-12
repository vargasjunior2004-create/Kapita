"""FastAPI application entrypoint."""

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import RequestResponseEndpoint

from app.api.v1.router import router as v1_router
from app.core.config import settings


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings.validate_production()

    application = FastAPI(title=settings.app_name, debug=settings.app_debug)

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def protect_response_headers(
        request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    application.include_router(v1_router, prefix=settings.api_v1_prefix)
    if settings.frontend_dist_dir:
        application.mount(
            "/", StaticFiles(directory=settings.frontend_dist_dir, html=True), name="frontend"
        )
    return application


app = create_app()
