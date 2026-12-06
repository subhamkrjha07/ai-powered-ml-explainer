FROM python:3.12-slim

WORKDIR /app

COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY ml ./ml
COPY database ./database
COPY backend ./backend

RUN python ml/train_model.py

EXPOSE 5000
WORKDIR /app/backend
CMD ["python", "app.py"]
