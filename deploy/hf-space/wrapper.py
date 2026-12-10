"""Authenticated wrapper API for the Ollama model on Hugging Face Spaces.

Exposes the subset of the Ollama API that FieldForesight's backend uses
(/api/chat, /api/generate, /api/tags, OpenAI-compatible
/v1/chat/completions) on port 7860, proxied to the local `ollama serve`
process. EVERY generation endpoint requires the API key
(X-API-Key or Authorization: Bearer) compared in constant time; there is
no public unauthenticated generation endpoint. If OLLAMA_API_KEY is not
set in the Space secrets, generation endpoints fail closed (503).
"""

import os
import time
from collections import defaultdict, deque
from hmac import compare_digest

import requests
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse

OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
API_KEY = os.environ.get("OLLAMA_API_KEY", "").strip()
MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:3b").strip() or "qwen2.5:3b"
RATE_PER_MIN = int(os.environ.get("WRAPPER_RATE_PER_MIN", "20"))

app = FastAPI(title="FieldForesight Ollama Wrapper")

_hits = defaultdict(deque)


def _rate_ok(client: str) -> bool:
    now = time.time()
    q = _hits[client]
    while q and q[0] < now - 60:
        q.popleft()
    if len(q) >= RATE_PER_MIN:
        return False
    q.append(now)
    return True


def _require_key(x_api_key: str | None, authorization: str | None, request: Request) -> None:
    if not API_KEY:
        raise HTTPException(status_code=503, detail="wrapper API key not configured")
    presented = (x_api_key or "").strip()
    if not presented and (authorization or "").lower().startswith("bearer "):
        presented = authorization[7:].strip()
    if not presented or not compare_digest(presented.encode(), API_KEY.encode()):
        raise HTTPException(status_code=401, detail="invalid or missing API key")
    client = request.client.host if request.client else "unknown"
    if not _rate_ok(client):
        raise HTTPException(status_code=429, detail="rate limit exceeded")


@app.get("/health")
def health():
    try:
        r = requests.get(f"{OLLAMA_HOST}/api/tags", timeout=5)
        return {"status": "ok" if r.status_code == 200 else "degraded", "model": MODEL}
    except Exception:
        return JSONResponse(status_code=503, content={"status": "down", "model": MODEL})


@app.get("/api/tags")
def tags(x_api_key: str | None = Header(None), authorization: str | None = Header(None), request: Request = None):
    _require_key(x_api_key, authorization, request)
    try:
        r = requests.get(f"{OLLAMA_HOST}/api/tags", timeout=10)
        return JSONResponse(status_code=r.status_code, content=r.json())
    except Exception:
        raise HTTPException(status_code=503, detail="ollama unavailable")


async def _proxy(path: str, request: Request, x_api_key: str | None, authorization: str | None):
    _require_key(x_api_key, authorization, request)
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="invalid JSON body")
    payload.setdefault("model", MODEL)
    if "coder" in str(payload.get("model", "")).lower():
        payload["model"] = MODEL
    try:
        r = requests.post(f"{OLLAMA_HOST}{path}", json=payload, timeout=300)
    except Exception:
        raise HTTPException(status_code=503, detail="ollama unavailable")
    try:
        content = r.json()
    except Exception:
        content = {"error": "bad upstream response"}
    return JSONResponse(status_code=r.status_code, content=content)


@app.post("/api/chat")
async def chat(request: Request, x_api_key: str | None = Header(None), authorization: str | None = Header(None)):
    return await _proxy("/api/chat", request, x_api_key, authorization)


@app.post("/api/generate")
async def generate(request: Request, x_api_key: str | None = Header(None), authorization: str | None = Header(None)):
    return await _proxy("/api/generate", request, x_api_key, authorization)


@app.post("/v1/chat/completions")
async def openai_chat(request: Request, x_api_key: str | None = Header(None), authorization: str | None = Header(None)):
    return await _proxy("/v1/chat/completions", request, x_api_key, authorization)
