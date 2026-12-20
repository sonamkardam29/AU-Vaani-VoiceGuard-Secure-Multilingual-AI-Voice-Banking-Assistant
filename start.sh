#!/usr/bin/env bash
set -euo pipefail

echo "=== AU Vaani + VoiceGuard (Team VoxGuard) ==="
if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env from .env.example"
fi

python3 -m pip install -r requirements.txt --quiet

if [ ! -f frontend/dist/index.html ]; then
  (cd frontend && npm install && npm run build)
fi

exec python3 -m uvicorn backend.main:app --host 0.0.0.0 --port "${PORT:-8000}"
