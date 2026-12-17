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


def test_env_cookies_b64_fallback(tmp_path, monkeypatch):
    import base64
    from app.config import settings
    from app.services.cookie_vault import has_cookies, materialize_temp_cookies

    sample = "# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t0\tTEST\t123\n"
    encoded = base64.b64encode(sample.encode("utf-8")).decode("ascii")
    monkeypatch.setattr(settings, "cookies_vault_path", tmp_path / "missing.enc")
    monkeypatch.setattr(settings, "cookies_b64", encoded)

    assert has_cookies() is True
    cookie_file = materialize_temp_cookies(tmp_path)
    assert cookie_file is not None and cookie_file.read_text(encoding="utf-8") == sample
