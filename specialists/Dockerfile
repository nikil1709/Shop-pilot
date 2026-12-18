FROM python:3.12-slim
WORKDIR /srv
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu 'torch>=2.8,<3'
RUN pip install --no-cache-dir 'transformers>=5.3,<6' 'peft>=0.19,<1' 'adaption==0.21.0' fastapi uvicorn
COPY worker.py .
CMD ["python", "-m", "uvicorn", "worker:app", "--host", "0.0.0.0", "--port", "8080"]
