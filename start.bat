@echo off
setlocal
echo === AU Vaani + VoiceGuard (Team VoxGuard) ===
if not exist .env (
  copy .env.example .env >nul
  echo Created .env from .env.example
)

echo [1/3] Checking Python dependencies...
python -m pip install -r requirements.txt --quiet

if not exist frontend\dist\index.html (
  echo [2/3] Building React frontend...
  pushd frontend
  call npm install
  call npm run build
  popd
) else (
  echo [2/3] Frontend dist/ already built.
)

echo [3/3] Starting FastAPI server at http://localhost:8000 ...
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
