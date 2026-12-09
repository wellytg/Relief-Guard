FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    GRADIO_SERVER_NAME=0.0.0.0 \
    GRADIO_SERVER_PORT=8080 \
    RG_BACKEND=watsonx \
    DEMO_OFFLINE=0 \
    PIP_NO_CACHE_DIR=1 \
    RG_SPACY_MODEL=en_core_web_sm

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Small spaCy NER model for Presidio PII stripping (~13 MB). The large model (~400 MB) pushed the
# image past the free registry quota. If the model is missing, Gate 1 uses its regex fallback.
RUN python -m spacy download en_core_web_sm

COPY . .

EXPOSE 8080

CMD ["python", "-m", "ui.app"]
