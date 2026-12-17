FROM denoland/deno:bin-2.3.1 AS deno_bin

FROM node:22-slim AS pot_builder
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && git clone --depth 1 https://github.com/Brainicism/bgutil-ytdlp-pot-provider.git /opt/bgutil \
    && cd /opt/bgutil/server \
    && npm ci \
    && npx tsc

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    aria2 \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY --from=deno_bin /deno /usr/local/bin/deno
COPY --from=pot_builder /usr/local/bin/node /usr/local/bin/node
COPY --from=pot_builder /opt/bgutil/server /opt/bgutil

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt \
    && pip install --no-cache-dir -U --pre yt-dlp

COPY app ./app

EXPOSE 8000

CMD ["sh", "-c", "node /opt/bgutil/build/main.js --host 127.0.0.1 --port 4416 & sleep 1 && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
