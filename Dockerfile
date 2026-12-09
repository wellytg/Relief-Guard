FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    GRADIO_SERVER_NAME=0.0.0.0 \
    GRADIO_SERVER_PORT=8080 \
    RG_BACKEND=watsonx \
    DEMO_OFFLINE=0

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Optional full spaCy NER PII model (~560 MB); if skipped, Gate 1 uses regex fallback.
RUN python -m spacy download en_core_web_lg

COPY . .

EXPOSE 8080

CMD ["python", "-m", "ui.app"]
