#!/usr/bin/env bash
set -e

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Clean up any stale backend (8000) or frontend (5173) processes from earlier runs
for PORT in 8000 5173; do
  PIDS=$(lsof -ti :"$PORT" 2>/dev/null || true)
  if [ -n "$PIDS" ]; then
    echo "Stopping previous process on port $PORT..."
    kill -9 $PIDS 2>/dev/null || true
  fi
done

echo "Starting NIFTY 50 Strategy 25K (HeroUI v3 + FastAPI)..."
echo "  Backend:  http://localhost:8000"
echo "  Frontend: http://localhost:5173"
echo "Press Ctrl+C to stop both servers."

cleanup() {
  echo ""
  echo "Stopping servers..."
  kill $BACKEND_PID $FRONTEND_PID 2>/dev/null || true
}
trap cleanup EXIT INT TERM

(
  cd "$ROOT_DIR/backend"
  .venv/bin/uvicorn app.main:app --reload --port 8000
) &
BACKEND_PID=$!

(
  cd "$ROOT_DIR/frontend"
  npm run dev
) &
FRONTEND_PID=$!

wait
