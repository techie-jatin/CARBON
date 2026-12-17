# CARBON — Universal Media Analyzer & Download Engine

Minimalist pure-black (`#000000`) media analyzer and download suite for **YouTube**, **Instagram**, **Facebook**, **Spotify**, and **Pinterest**.

## Architecture
- `frontend/` — Next.js 15 + TypeScript + Tailwind CSS v4 (supports static export for GitHub Pages)
- `engine/` — Python FastAPI + `yt-dlp` + `ffmpeg`/`ffprobe` + `mutagen` extraction & muxing engine

> **Note on GitHub Pages:** GitHub Pages hosts the static frontend UI (`https://techie-jatin.github.io/CARBON/`). Because `yt-dlp` and `ffmpeg` require server-side execution, run `engine/` locally (`http://127.0.0.1:8000`) or host `engine/` on a server and set its URL inside **Engine & Cookies → Engine API Endpoint**.

## Run Locally (Windows)

```powershell
.\start.ps1
```

Then open `http://localhost:3000`.

## GitHub Pages Setup
1. Push `main` to `https://github.com/techie-jatin/CARBON.git`.
2. In GitHub repository **Settings → Pages → Build and deployment**, set **Source** to **GitHub Actions**.
3. The included workflow `.github/workflows/deploy-pages.yml` automatically builds and publishes `frontend/out` to GitHub Pages.
