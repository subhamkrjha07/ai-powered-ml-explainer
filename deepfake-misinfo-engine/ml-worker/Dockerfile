FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY worker.py .
RUN mkdir -p /app/uploads /app/weights

CMD ["celery", "-A", "worker.celery_app", "worker", "--loglevel=info", "--queues=ml_inference"]
