#!/usr/bin/env bash

# Zebvo Passport Dashboard - Local Concurrent Background Launch Script
# Starts both Next.js frontend and FastAPI backend in the background

echo "🚀 Starting Zebvo Passport Dashboard Services..."
ROOT_DIR=$(pwd)

# ----------------------------------------------------
# 1. Start FastAPI Backend
# ----------------------------------------------------
echo "🐍 Preparing FastAPI Backend..."
cd "$ROOT_DIR/backend" || exit 1

# Automatically create virtual environment if not present
if [ ! -d "venv" ]; then
    echo "📦 Virtual environment 'venv' not found. Creating it..."
    python -m venv venv
fi

# Activate virtual environment
if [ -f "venv/Scripts/activate" ]; then
    source venv/Scripts/activate
else
    source venv/bin/activate
fi

echo "📥 Installing/Verifying backend dependencies..."
pip install --upgrade pip
pip install -r requirements.txt

echo "🔌 Launching FastAPI server on port 8000 in the background..."
# Run uvicorn inside the activated venv redirecting output to backend.log
nohup uvicorn app.main:app --port 8000 > backend.log 2>&1 &
BACKEND_PID=$!
echo $BACKEND_PID > "$ROOT_DIR/backend.pid"
echo "✅ Backend started with PID $BACKEND_PID. Logs: backend/backend.log"

# Give the backend a couple of seconds to initialize
sleep 2

# ----------------------------------------------------
# 2. Start Next.js Frontend
# ----------------------------------------------------
echo "⚛️ Preparing Next.js Frontend..."
cd "$ROOT_DIR/frontend" || exit 1

# Check if node_modules exists, install if missing
if [ ! -d "node_modules" ]; then
    echo "📥 Installing frontend node modules..."
    npm install
fi

echo "💻 Launching Next.js development server in the background..."
# Run Next.js server in the background redirecting output to frontend.log
nohup npm run dev > frontend.log 2>&1 &
FRONTEND_PID=$!
echo $FRONTEND_PID > "$ROOT_DIR/frontend.pid"
echo "✅ Frontend started with PID $FRONTEND_PID. Logs: frontend/frontend.log"

echo "--------------------------------------------------------"
echo "🎉 Zebvo Passport Dashboard is starting up!"
echo "🌐 Next.js Dashboard: http://localhost:3000"
echo "🔌 FastAPI Backend:  http://localhost:8000"
echo "🛑 To stop all services cleanly, run: ./stop.sh"
echo "--------------------------------------------------------"
