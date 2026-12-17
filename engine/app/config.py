"""Application configuration and binary auto-discovery."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the FastAPI media engine."""

    model_config = SettingsConfigDict(
        env_prefix="MEDIA_ENGINE_",
        env_file=".env",
        extra="ignore",
    )

    app_name: str = "Carbon Media Engine"
    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "https://techie-jatin.github.io",
    ]

    base_dir: Path = Path(__file__).resolve().parent.parent
    temp_dir: Path = Path(__file__).resolve().parent.parent / "tmp_jobs"
    data_dir: Path = Path(__file__).resolve().parent.parent / "data"
    cookies_vault_path: Path = Path(__file__).resolve().parent.parent / "data" / "cookies.enc"
    vault_key_path: Path = Path(__file__).resolve().parent.parent / "data" / ".vault.key"
    history_db_path: Path = Path(__file__).resolve().parent.parent / "data" / "history.db"

    job_ttl_seconds: int = 600  # 10 minutes
    analyze_cache_ttl_seconds: int = 600  # 10 minutes
    max_concurrent_jobs: int = 4
    max_playlist_items: int = 50
    min_free_disk_bytes: int = 256 * 1024 * 1024  # 256 MiB (safe for cloud ephemeral disks)

    spotify_client_id: Optional[str] = None
    spotify_client_secret: Optional[str] = None
    pot_provider_url: str = "http://127.0.0.1:4416"
    proxy_url: Optional[str] = None
    cookies_b64: Optional[str] = None
    cookies_txt: Optional[str] = None

    def ensure_dirs(self) -> None:
        """Create required temporary and persistent directories."""
        self.temp_dir.mkdir(parents=True, exist_ok=True)
        self.data_dir.mkdir(parents=True, exist_ok=True)

    def js_runtimes_config(self) -> dict[str, dict]:
        """Return installed JS runtime config for yt-dlp EJS (prefers Deno, falls back to Node)."""
        runtimes: dict[str, dict] = {}
        if self.find_binary("deno"):
            runtimes["deno"] = {}
        if self.find_binary("node"):
            runtimes["node"] = {}
        return runtimes or {"deno": {}, "node": {}}

    @staticmethod
    def find_binary(name: str) -> Optional[str]:
        """Locate an executable in engine/bin, PATH, or common Windows WinGet locations."""
        local_bin = Path(__file__).resolve().parent.parent / "bin" / (f"{name}.exe" if os.name == "nt" else name)
        if local_bin.exists():
            return str(local_bin)

        found = shutil.which(name)
        if found:
            return found

        if os.name == "nt":
            winget_root = Path.home() / "AppData/Local/Microsoft/WinGet/Packages"
            if winget_root.exists():
                for candidate in winget_root.rglob(f"{name}.exe"):
                    return str(candidate)
        return None


settings = Settings()
settings.ensure_dirs()
