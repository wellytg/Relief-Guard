FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    GRADIO_SERVER_NAME=0.0.0.0 \
    GRADIO_SERVER_PORT=8080 \
    RG_BACKEND=watsonx \
    DEMO_OFFLINE=0 \
    PIP_NO_CACHE_DIR=1 \
    RG_SPACY_MODEL=en_core_web_lg

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt requirements-dev.txt ./
# Dev tools (pytest) included so the tests can be run inside the container
RUN pip install --no-cache-dir -r requirements-dev.txt

# Both spaCy models for Presidio PII stripping. Order: RG_SPACY_MODEL > en_core_web_lg > en_core_web_sm > regex.
# lg is ~445 MB installed (Standard registry plan; app memory at least 2 GB).
RUN python -m spacy download en_core_web_lg && python -m spacy download en_core_web_sm

COPY . .

EXPOSE 8080

CMD ["python", "-m", "ui.app"]
