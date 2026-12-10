---
title: FieldForesight Ollama qwen2.5:3b
emoji: 🌾
colorFrom: green
colorTo: yellow
sdk: docker
app_port: 7860
pinned: false
---

# FieldForesight Ollama fallback (qwen2.5:3b)

Authenticated wrapper around a local `ollama serve` running **qwen2.5:3b**
(open-weight, CPU). Used by the FieldForesight backend only as a fallback
after Groq/Gemini.

## Required Space secret

- `OLLAMA_API_KEY` — long random key. Generation endpoints
  (`/api/chat`, `/api/generate`, `/v1/chat/completions`, `/api/tags`)
  reject requests without `X-API-Key` / `Authorization: Bearer <key>`
  (401), and fail closed (503) when the secret is unset.
- Optional: `OLLAMA_MODEL=qwen2.5:3b` (default), `WRAPPER_RATE_PER_MIN=20`.

## Endpoints

- `GET /health` — liveness + model name (no auth, returns no secrets)
- `POST /api/chat`, `POST /api/generate`, `POST /v1/chat/completions` — authenticated proxy to Ollama

## Backend configuration (FieldForesight `.env`)

```
OLLAMA_URL=https://<your-space>.hf.space
OLLAMA_MODEL=qwen2.5:3b
OLLAMA_API_KEY=<same secret as the Space>
OLLAMA_TIMEOUT=120
```

Notes: free CPU Spaces are slow (first token in seconds; large contexts
can exceed client timeouts — keep prompts small, which the backend does).
The model is pulled at container start; restarts on the free tier lose
the cache and re-download (~2GB).

## Local run (same code)

```bash
docker build -t ff-ollama-wrapper deploy/hf-space
docker run -p 7860:7860 -e OLLAMA_API_KEY=dev-secret ff-ollama-wrapper
curl -H "X-API-Key: dev-secret" -H 'Content-Type: application/json' \
  -d '{"model":"qwen2.5:3b","messages":[{"role":"user","content":"hi"}],"stream":false}' \
  http://localhost:7860/api/chat
```
