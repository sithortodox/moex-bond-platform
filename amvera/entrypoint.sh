#!/bin/bash
set -e

cd /app

# Start FastAPI in background
uvicorn backend.main:app --host 127.0.0.1 --port 8000 &
API_PID=$!
echo "FastAPI started (PID: $API_PID)"

# Start Streamlit in background
streamlit run frontend/app.py \
    --server.port 8501 \
    --server.address 127.0.0.1 \
    --server.headless true \
    --server.enableCORS false \
    --server.enableXsrfProtection false \
    --browser.gatherUsageStats false &
ST_PID=$!
echo "Streamlit started (PID: $ST_PID)"

# Start nginx in foreground
echo "Starting nginx on port 80..."
nginx -g 'daemon off;'
