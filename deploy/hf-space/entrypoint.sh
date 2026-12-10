#!/bin/sh
# Start local ollama, pull the model once, then serve the authenticated
# wrapper API on port 7860 (Hugging Face Spaces Docker contract).
set -e

export OLLAMA_HOST="${OLLAMA_HOST:-0.0.0.0:11434}"
export OLLAMA_MODELS="${OLLAMA_MODELS:-/app/.ollama/models}"
mkdir -p "$OLLAMA_MODELS"

ollama serve &
OLLAMA_PID=$!

echo "waiting for ollama..."
for i in $(seq 1 60); do
  if curl -fsS http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
    break
  fi
  sleep 2
done

MODEL="${OLLAMA_MODEL:-qwen2.5:3b}"
echo "pulling model ${MODEL} (first start downloads ~2GB)..."
ollama pull "$MODEL"

echo "starting wrapper API on port 7860..."
exec uvicorn wrapper:app --host 0.0.0.0 --port 7860
