# CARBON — Universal Media Analyzer & Download Engine

Minimalist pure-black (`#000000`) media analyzer and download suite for **YouTube**, **Instagram**, **Facebook**, **Spotify**, and **Pinterest**.

## Architecture
- `frontend/` — Next.js 15 + TypeScript + Tailwind CSS v4 (static export hosted permanently on **GitHub Pages**)
- `engine/` — Python FastAPI + `yt-dlp` + `Deno` + `ffmpeg`/`ffprobe` + `aria2` + `mutagen` (Dockerized for 24/7 cloud hosting)

## Permanent 24/7 Cloud Setup (No Local Server Required)

### 1. Deploy Backend (`engine/`) to Render (or Railway)
- **Render (1-Click Blueprint):** Connect `https://github.com/techie-jatin/CARBON` on [Render](https://render.com) → **New + → Blueprint** (auto-detects `render.yaml` + `engine/Dockerfile`). Copy your permanent URL (e.g. `https://carbon-media-engine.onrender.com`).
- **Railway:** Create a new project from GitHub repo `techie-jatin/CARBON`, set **Root Directory** to `engine` (uses `engine/railway.json` + `engine/Dockerfile`), and generate a public domain.

### 2. Connect Permanent Backend to GitHub Pages
1. In GitHub repo **Settings → Secrets and variables → Actions → Variables**, create variable `ENGINE_URL` with your Render/Railway URL (e.g. `https://carbon-media-engine.onrender.com`).
2. In **Settings → Pages → Build and deployment**, set **Source** to **GitHub Actions**.
3. Run **Actions → Deploy CARBON Frontend to GitHub Pages** (`https://techie-jatin.github.io/CARBON/` will automatically connect to your 24/7 server).

## Run Locally (Optional)

```powershell
.\start.ps1
```
