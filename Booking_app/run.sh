#!/bin/bash
# Chạy đồng thời:
#   - Backend  (FastAPI, cổng 8000)
#   - Frontend Đặt vé / Passenger (Vite, cổng 5173)
#   - Frontend Quản trị / Admin    (Vite, cổng 5174)  ← port riêng
# Yêu cầu: MySQL đang chạy với database QuanLyBay (xem ../Setup_App_DB.sql).
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
PYTHON="$DIR/../.venv/bin/python"
[ -x "$PYTHON" ] || PYTHON=python3

echo "Starting Backend..."
(cd "$DIR/backend" && "$PYTHON" -m uvicorn main:app --reload --port 8000) &

echo "Starting Passenger Frontend (5173)..."
(cd "$DIR/frontend" && npm run dev) &

echo "Starting Admin Frontend (5174)..."
(cd "$DIR/frontend" && npm run dev:admin) &

echo "Backend:           http://localhost:8000 (API docs: http://localhost:8000/docs)"
echo "Trang Đặt vé:      http://localhost:5173"
echo "Trang Quản trị:    http://localhost:5174"
wait
