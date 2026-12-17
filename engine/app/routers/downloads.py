"""API routes for download orchestration, SSE telemetry, and Range-enabled file delivery."""

from __future__ import annotations

import json
import mimetypes
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse

from app.models.schemas import BatchZipRequest, DownloadRequest, JobStatus
from app.services.download_manager import download_manager
from app.services.url_parser import UnsafeURLError

router = APIRouter(prefix="/api", tags=["downloads"])


@router.post("/downloads", response_model=JobStatus)
async def create_download_job(req: DownloadRequest) -> JobStatus:
    """Enqueue a download/processing job (with deduplication)."""
    try:
        return await download_manager.enqueue(req)
    except UnsafeURLError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Failed to start download: {exc}") from exc


@router.post("/batch/zip", response_model=JobStatus)
async def create_batch_zip_job(req: BatchZipRequest) -> JobStatus:
    """Bundle multiple carousel slides, album tracks, or playlist items into a ZIP."""
    try:
        return await download_manager.enqueue_batch_zip(req)
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Failed to start batch ZIP: {exc}") from exc


@router.get("/downloads/{job_id}", response_model=JobStatus)
async def get_job_status(job_id: str) -> JobStatus:
    """Poll current status of a download job."""
    job = download_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return job


@router.get("/downloads/{job_id}/events")
async def stream_job_events(job_id: str, request: Request) -> StreamingResponse:
    """Real-time Server-Sent Events (SSE) progress telemetry for a download job."""
    if not download_manager.get_job(job_id):
        raise HTTPException(status_code=404, detail="Job not found.")

    async def event_generator():
        async for status in download_manager.subscribe(job_id):
            if await request.is_disconnected():
                break
            payload = json.dumps(status.model_dump(mode="json"))
            yield f"data: {payload}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/downloads/{job_id}/file")
async def download_job_file(job_id: str) -> FileResponse:
    """Serve the verified media file with HTTP Range (206 Partial Content) support."""
    job = download_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    file_path: Path | None = download_manager.get_job_file(job_id)
    if not file_path:
        raise HTTPException(status_code=404, detail="File not ready or expired.")

    media_type, _ = mimetypes.guess_type(str(file_path))
    encoded_name = quote(file_path.name)
    return FileResponse(
        path=str(file_path),
        media_type=media_type or "application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{encoded_name}",
            "Accept-Ranges": "bytes",
        },
    )
