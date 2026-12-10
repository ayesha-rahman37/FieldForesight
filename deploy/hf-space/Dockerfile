FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    OLLAMA_HOST=0.0.0.0:11434

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates zstd \
    && rm -rf /var/lib/apt/lists/* \
    && curl -fsSL https://ollama.com/install.sh | sh

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY wrapper.py entrypoint.sh ./
RUN chmod +x entrypoint.sh && mkdir -p /app/.ollama/models

# Hugging Face Spaces (Docker SDK) contract.
EXPOSE 7860
CMD ["sh", "./entrypoint.sh"]
