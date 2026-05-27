#!/usr/bin/env bash

# Zebvo Passport Dashboard - Stop Script
# Gracefully kills backend and frontend servers using tracked PIDs and port checks

echo "🛑 Shutting down all Zebvo Passport Dashboard servers..."
ROOT_DIR=$(pwd)

# 1. Kill via saved PIDs
if [ -f "$ROOT_DIR/backend.pid" ]; then
    PID=$(cat "$ROOT_DIR/backend.pid")
    echo "Stopping FastAPI Backend (PID: $PID)..."
    kill $PID 2>/dev/null
    rm "$ROOT_DIR/backend.pid"
fi

if [ -f "$ROOT_DIR/frontend.pid" ]; then
    PID=$(cat "$ROOT_DIR/frontend.pid")
    echo "Stopping Next.js Frontend (PID: $PID)..."
    kill $PID 2>/dev/null
    rm "$ROOT_DIR/frontend.pid"
fi

# 2. Cleanup processes binding ports 8000 and 3000 as a fail-safe
echo "🔍 Cleaning up port bindings..."
if command -v taskkill &> /dev/null; then
    # Windows fail-safe cleanup
    for pid in $(netstat -ano | grep 8000 | awk '{print $5}' | sort -u); do
        if [ ! -z "$pid" ] && [ "$pid" -gt 0 ] 2>/dev/null; then
            echo "Killing process $pid binding port 8000..."
            taskkill //F //PID $pid &>/dev/null
        fi
    done
    for pid in $(netstat -ano | grep 3000 | awk '{print $5}' | sort -u); do
        if [ ! -z "$pid" ] && [ "$pid" -gt 0 ] 2>/dev/null; then
            echo "Killing process $pid binding port 3000..."
            taskkill //F //PID $pid &>/dev/null
        fi
    done
else
    # Linux / macOS fail-safe cleanup
    lsof -t -i:8000 | xargs kill -9 2>/dev/null
    lsof -t -i:3000 | xargs kill -9 2>/dev/null
fi

echo "✅ Zebvo Dashboard services cleanly stopped."
