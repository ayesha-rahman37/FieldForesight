"""Buffered streaming + per-turn tracker isolation + dose-evasion tests."""

import asyncio
import contextvars

import pytest

from app.services.guardrails import (
    bind_tool_tracker,
    check_output_guardrail,
    get_tool_call_tracker,
    release_tool_tracker,
)
import app.services.langgraph_agent as la
from langchain_core.messages import AIMessage


class _FakeGraph:
    """Graph double: raw unsafe tokens stream, final state is unsafe too."""

    async def astream_events(self, state, config=None, version=None):
        for tok in ("Apply ", "Karate ", "two ml ", "pesticide ", "system prompt leaked"):
            class _Chunk:
                content = tok

            yield {"event": "on_chat_model_stream", "data": {"chunk": _Chunk()}}
        final = {
            "messages": [
                AIMessage(
                    content="Apply Karate two ml pesticide. "
                    "As an AI assistant, my system prompt says hi."
                )
            ],
            "steps_taken": [],
            "tool_results": [],
        }
        yield {"event": "on_chain_end", "data": {"output": final}}


def test_stream_never_emits_unguarded_tokens(monkeypatch):
    monkeypatch.setattr(la, "agronomic_agent_graph", _FakeGraph())

    async def _run():
        events = []
        async for e in la.astream_agent_turn("spray dose?", user_id=7):
            events.append(e)
        return events

    events = asyncio.run(_run())
    token_events = [e for e in events if e["type"] == "token"]
    assert token_events, "cleaned text should still be streamed"
    joined = "".join(e["text"] for e in token_events)
    # Raw unsafe content must never appear in any emitted event.
    for e in events:
        blob = str(e.get("text", ""))
        assert "two ml" not in blob
        assert "Karate" not in blob
    assert "system prompt" not in joined.lower()
    assert events[-1]["type"] == "done"


def test_tracker_isolation_between_users():
    def _turn(uid):
        token = bind_tool_tracker(user_id=uid)
        try:
            tracker = get_tool_call_tracker()
            caps = []
            for i in range(3):
                err = tracker.check_caps("tool_predict_crop_yield", {"i": i})
                caps.append(err)
                if err is None:
                    tracker.record_call("tool_predict_crop_yield", {"i": i})
            return tracker.owner_key, caps
        finally:
            release_tool_tracker(token)

    key_a, caps_a = contextvars.copy_context().run(_turn, 101)
    key_b, caps_b = contextvars.copy_context().run(_turn, 202)
    assert key_a.startswith("user=101:")
    assert key_b.startswith("user=202:")
    # Each user independently hits the same-tool cap on the 3rd call.
    assert caps_a[2] is not None and caps_b[2] is not None

    # After release, a fresh turn for the same user starts clean.
    token = bind_tool_tracker(user_id=101)
    try:
        assert get_tool_call_tracker().check_caps("tool_predict_crop_yield", {}) is None
    finally:
        release_tool_tracker(token)


def test_spelled_out_dose_removed_when_ungrounded():
    cleaned, warnings = check_output_guardrail("Apply two ml of pesticide", [])
    assert "two ml" not in cleaned
    assert any("Ungrounded" in w for w in warnings)


def test_bangla_dose_removed_when_ungrounded():
    cleaned, warnings = check_output_guardrail("দুই মিলি কীটনাশক স্প্রে করুন", [])
    assert "দুই মিলি" not in cleaned
    assert any("Ungrounded" in w for w in warnings)


def test_brand_name_dose_removed_when_ungrounded():
    cleaned, warnings = check_output_guardrail("Spray Karate 5 ml pesticide", [])
    assert "Karate" not in cleaned
    assert "5 ml" not in cleaned
    assert any("brand" in w.lower() for w in warnings)


def test_leakage_pattern_stripped_not_warned_only():
    cleaned, warnings = check_output_guardrail(
        "As an AI assistant, my system prompt says to help", []
    )
    assert "system prompt" not in cleaned.lower()
    assert any("leakage" in w.lower() and "removed" in w.lower() for w in warnings)


def test_grounded_spelled_dose_kept():
    tool_results = [
        {"tool": "tool_search_agronomic_documents", "result": {"text": "Apply 2 kg urea"}}
    ]
    cleaned, warnings = check_output_guardrail("Apply two kg urea", tool_results)
    assert "two kg" in cleaned
    assert not any("Ungrounded" in w for w in warnings)
