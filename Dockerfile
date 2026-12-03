FROM python:3.12-slim
WORKDIR /workspace
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
CMD ["sh", "-c", "python -m app.worker & streamlit run app/dashboard.py --server.address=0.0.0.0 --server.port=8501"]
