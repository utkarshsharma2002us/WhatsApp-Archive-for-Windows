@echo off
echo Starting WhatsApp Archive Worker and Dashboard...
start "WhatsApp Archive Worker" python -m app.worker
start "WhatsApp Archive Dashboard" python -m streamlit run app/dashboard.py --server.address=127.0.0.1 --server.port=8501

