"""API smoke tests for health, SSRF rejection, and filename sanitization."""

from fastapi.testclient import TestClient

from app.main import app
from app.utils.sanitize import sanitize_filename

client = TestClient(app)


def test_health_endpoint():
    resp = client.get("/api/system/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert "yt_dlp_version" in data
    assert data["binaries"]["ffmpeg"] is True
    assert data["binaries"]["ffprobe"] is True
    assert data["binaries"]["node"] is True


def test_analyze_rejects_disallowed_and_private_urls():
    r1 = client.post("/api/analyze", json={"url": "http://127.0.0.1:8000/test"})
    assert r1.status_code == 400

    r2 = client.post("/api/analyze", json={"url": "https://example.com/video.mp4"})
    assert r2.status_code == 400


def test_sanitize_filename_handles_emojis_and_traversal():
    assert sanitize_filename("../../CON") == "_CON"
    cleaned = sanitize_filename('Amazing 🔥 Video: Part 1/2? <Test>')
    assert "/" not in cleaned
    assert ":" not in cleaned
    assert "<" not in cleaned
    assert len(cleaned) > 0
