"""Ollama open-weight fallback tests (fully mocked; no real model/network).

Covers: client retry-once/timeout/missing-config/coder-refusal; grounded
advisory Groq/Gemini-down -> Ollama success and invented-content ->
verbatim rulebook; chat generate Groq/Gemini-down -> Ollama success and
Ollama-down -> rule-based local fallback; no matched rules -> no call.
"""

import json

import pytest
import requests

from app.services import grounded_advisory_service as gas
from app.services import ollama_service as ollama
from tests.test_grounded_advisory import CTX, RULES


class _Resp:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload or {}

    def json(self):
        return self._payload


@pytest.fixture(autouse=True)
def _ollama_env(monkeypatch):
    monkeypatch.setenv("OLLAMA_URL", "http://ollama.test:11434")
    monkeypatch.setenv("OLLAMA_MODEL", "qwen2.5:3b")
    monkeypatch.setenv("OLLAMA_API_KEY", "test-secret-key")
    monkeypatch.setenv("OLLAMA_TIMEOUT", "5")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    yield


def _patch_post(monkeypatch, responses):
    calls = {"n": 0, "payloads": []}

    def fake_post(url, headers=None, json=None, timeout=None):
        calls["n"] += 1
        calls["payloads"].append(json)
        item = responses[min(calls["n"] - 1, len(responses) - 1)]
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(requests, "post", fake_post)
    return calls


# ---------------------------------------------------------------- client
def test_ollama_chat_success(monkeypatch):
    calls = _patch_post(monkeypatch, [_Resp(200, {"message": {"content": " hello "}})])
    out = ollama.ollama_chat([{"role": "user", "content": "hi"}])
    assert out == "hello"
    assert calls["n"] == 1
    assert calls["payloads"][0]["model"] == "qwen2.5:3b"
    assert calls["payloads"][0]["stream"] is False


def test_ollama_retries_once_on_500_then_succeeds(monkeypatch):
    calls = _patch_post(monkeypatch, [
        _Resp(500, {}),
        _Resp(200, {"message": {"content": "ok"}}),
    ])
    assert ollama.ollama_chat([{"role": "user", "content": "hi"}]) == "ok"
    assert calls["n"] == 2


def test_ollama_timeout_returns_none_after_one_retry(monkeypatch):
    calls = _patch_post(monkeypatch, [requests.exceptions.Timeout("t")])
    assert ollama.ollama_chat([{"role": "user", "content": "hi"}]) is None
    assert calls["n"] == 2  # initial + exactly one retry


def test_ollama_4xx_no_retry(monkeypatch):
    calls = _patch_post(monkeypatch, [_Resp(401, {})])
    assert ollama.ollama_chat([{"role": "user", "content": "hi"}]) is None
    assert calls["n"] == 1


def test_missing_ollama_url_app_still_works(monkeypatch):
    monkeypatch.delenv("OLLAMA_URL", raising=False)
    assert ollama.ollama_chat([{"role": "user", "content": "hi"}]) is None
    assert ollama.ollama_generate("hi") is None
    status = ollama.ollama_status()
    assert status["configured"] is False
    assert status["reachable"] is False
    assert "test-secret-key" not in json.dumps(status)


def test_coder_model_refused_to_general_default(monkeypatch):
    monkeypatch.setenv("OLLAMA_MODEL", "qwen2.5-coder:3b")
    assert ollama.ollama_model() == "qwen2.5:3b"


def test_ollama_status_never_exposes_key_or_url(monkeypatch):
    def fake_get(url, headers=None, timeout=None):
        assert "test-secret-key" not in url
        return _Resp(200, {"models": [{"name": "qwen2.5:3b"}]})

    monkeypatch.setattr(requests, "get", fake_get)
    status = ollama.ollama_status()
    assert status["reachable"] is True
    blob = json.dumps(status)
    assert "test-secret-key" not in blob
    assert "ollama.test" not in blob  # URL never exposed


# ---------------------------------------------------------------- advisory
VALID_OLLAMA_JSON = json.dumps(
    {
        "do_items": [{"text": "৩০ ডিগ্রির বেশি তাপমাত্রা হলে সতর্ক থাকুন।", "rule_ids": ["C-T5"]}],
        "dont_items": [],
    },
    ensure_ascii=False,
)


def test_advisory_cloud_down_ollama_success(monkeypatch):
    # No GROQ/GEMINI keys (autouse fixture) -> _call_llm returns None.
    monkeypatch.setattr(
        ollama, "ollama_chat",
        lambda messages, **kw: VALID_OLLAMA_JSON,
    )
    out = gas.generate_grounded_advisory(RULES, CTX)
    assert out["provider"] == "ollama"
    assert out["model"] == "qwen2.5:3b"
    assert out["is_fallback"] is False
    assert out["source"] == "llm"


def test_advisory_ollama_invented_number_verbatim(monkeypatch):
    bad = json.dumps(
        {"do_items": [{"text": "Apply 999 kg/ha of something.", "rule_ids": ["A-F5"]}], "dont_items": []},
        ensure_ascii=False,
    )
    monkeypatch.setattr(ollama, "ollama_chat", lambda messages, **kw: bad)
    out = gas.generate_grounded_advisory(RULES, CTX)
    assert out["provider"] == "rule_engine"
    assert out["is_fallback"] is True
    assert out["model"] == "matched-rules-verbatim"


def test_advisory_ollama_invented_rule_id_verbatim(monkeypatch):
    bad = json.dumps(
        {"do_items": [{"text": "৩০ ডিগ্রির বেশি তাপমাত্রা হলে সতর্ক থাকুন।", "rule_ids": ["X-99"]}], "dont_items": []},
        ensure_ascii=False,
    )
    monkeypatch.setattr(ollama, "ollama_chat", lambda messages, **kw: bad)
    out = gas.generate_grounded_advisory(RULES, CTX)
    assert out["is_fallback"] is True


def test_advisory_no_rules_no_ollama_call(monkeypatch):
    called = {"n": 0}

    def _boom(messages, **kw):
        called["n"] += 1
        return VALID_OLLAMA_JSON

    monkeypatch.setattr(ollama, "ollama_chat", _boom)
    with pytest.raises(ValueError):
        gas.generate_grounded_advisory([], CTX)
    assert called["n"] == 0


def test_advisory_ollama_down_verbatim(monkeypatch):
    monkeypatch.setattr(ollama, "ollama_chat", lambda messages, **kw: None)
    out = gas.generate_grounded_advisory(RULES, CTX)
    assert out["is_fallback"] is True
    assert out["provider"] == "rule_engine"


# ---------------------------------------------------------------- chat
def test_chat_cloud_down_ollama_success(monkeypatch):
    from app.services import chat_service
    # This provider test must not alter global mode or use the real response cache.

    monkeypatch.setattr(chat_service, "get_current_mode", lambda: "live")
    monkeypatch.setattr(chat_service, "get_cached_response", lambda *args: None)
    monkeypatch.setattr(chat_service, "store_cached_response", lambda *args: None)
    monkeypatch.setattr(
        ollama, "ollama_chat",
        lambda messages, **kw: "Ollama উত্তর: ধানের ব্লাস্ট রোগে নির্দেশিকা মেনে চলুন।",
    )
    out = chat_service.generate(
        messages=[{"role": "user", "content": "ধান ব্লাস্ট রোগ"}],
        retrieved_chunks=[{"text": "ধান ব্লাস্ট নির্দেশিকা"}],
    )
    assert out.startswith("Ollama উত্তর")


def test_chat_ollama_down_rule_fallback(monkeypatch):
    from app.services import chat_service
    # This provider test must not alter global mode or use the real response cache.

    monkeypatch.setattr(chat_service, "get_current_mode", lambda: "live")
    monkeypatch.setattr(chat_service, "get_cached_response", lambda *args: None)
    monkeypatch.setattr(chat_service, "store_cached_response", lambda *args: None)
    monkeypatch.setattr(ollama, "ollama_chat", lambda messages, **kw: None)
    out = chat_service.generate(
        messages=[{"role": "user", "content": "ধান ব্লাস্ট রোগ"}],
        retrieved_chunks=[{"text": "ধান ব্লাস্ট নির্দেশিকা অনুযায়ী ব্যবস্থা নিন"}],
    )
    # Local rule-based fallback includes retrieved guideline text.
    assert "ধান ব্লাস্ট নির্দেশিকা" in out
