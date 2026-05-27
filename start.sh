#!/bin/bash
source /home/sithortodox/moex-env/bin/activate
export DATABASE_URL="postgresql://moex:moex123@localhost:5432/moex_bonds"
export API_URL="http://127.0.0.1:8001"
cd /home/sithortodox/moex-bond-platform-new

echo "Starting API on port 8001..."
uvicorn backend.main:app --host 127.0.0.1 --port 8001 &
API_PID=$!

echo "Starting Streamlit on port 8501..."
streamlit run frontend/app.py --server.port 8501 --server.address 127.0.0.1 --server.headless true --server.enableCORS false --server.enableXsrfProtection false --browser.gatherUsageStats false &
ST_PID=$!

echo "API PID: $API_PID, Streamlit PID: $ST_PID"
echo "API: http://127.0.0.1:8001/docs"
echo "App: http://127.0.0.1:8501"
echo "Press Ctrl+C to stop"

wait
