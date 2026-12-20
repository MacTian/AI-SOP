#!/bin/bash
# Run AI SOP Monitor — SPA Mode (recommended)
# Builds frontend, then starts backend which serves everything on port 8000.
#
# For frontend dev with hot-reload, use run_dev.sh instead.

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "==================================="
echo "  AI SOP Monitor — SPA Mode"
echo "==================================="

# Build frontend
echo ""
echo "[1/2] Building frontend..."
cd "$PROJECT_DIR/frontend"
npm run build
echo "  ✓ Built → static/"

# Start backend
echo ""
echo "[2/2] Starting backend (serves API + frontend)..."
cd "$PROJECT_DIR"
echo ""
echo "  🌐  http://localhost:8000"
echo "  📖  http://localhost:8000/docs"
echo "  🔌  ws://localhost:8000/ws"
echo ""
echo "  Press Ctrl+C to stop"
echo ""

python3 -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
