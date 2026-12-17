"""FastAPI entry point for the Carbon Media Engine."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routers import analyze, downloads, system
from app.services.cleanup import cleanup_loop


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.ensure_dirs()
    stop_event = asyncio.Event()
    sweeper_task = asyncio.create_task(cleanup_loop(stop_event))
    try:
        yield
    finally:
        stop_event.set()
        await sweeper_task


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(analyze.router)
app.include_router(downloads.router)
app.include_router(system.router)


@app.get("/")
async def root() -> dict:
    return {"service": settings.app_name, "status": "running"}
