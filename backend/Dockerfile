FROM python:3.13-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000
CMD ["sh", "-c", "python -m seed.seed_db --if-empty && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
