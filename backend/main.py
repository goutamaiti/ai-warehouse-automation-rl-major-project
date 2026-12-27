"""FastAPI application that runs the live warehouse floor.

Run it with::

    uvicorn backend.main:app

Training and every measured result happen offline, never through an HTTP request.
"""

from __future__ import annotations

import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.fleet import router as fleet_router

#: Comma-separated list of allowed browser origins. The default covers local
#: development; set ALLOWED_ORIGINS to the deployed site's URL in production.
DEFAULT_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173"


def create_app() -> FastAPI:
    app = FastAPI(title="Warehouse simulation API", version="0.2.0")
    origins = [
        origin.strip()
        for origin in os.getenv("ALLOWED_ORIGINS", DEFAULT_ORIGINS).split(",")
        if origin.strip()
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    app.include_router(fleet_router)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        """Liveness probe, also how the site finds a running simulator."""
        return {"status": "ok"}

    return app


app = create_app()
