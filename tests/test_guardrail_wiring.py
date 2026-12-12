"""Wiring tests for guardrail fixes: policy registry sync, timeout,
core error sanitization, input-guardrail routing, safety-node order.
(LangGraph import needs the container env; guarded with importorskip.)
"""

import json
import time

import pytest

pytest.importorskip("langchain_core")

from app.services import guardrails as gr  # noqa: E402


def test_every_registered_agent_tool_has_a_policy():
    from app.services.agent_tools import ALL_AGENT_TOOLS

    names = {t.name for t in ALL_AGENT_TOOLS}
    assert names <= set(gr.TOOL_POLICIES), names - set(gr.TOOL_POLICIES)
    assert "tool_get_rulebook_rules" in names
    policy = gr.TOOL_POLICIES["tool_get_rulebook_rules"]
    assert policy.read_only is True and policy.trust == gr.ToolTrust.HIGH


def test_rulebook_rule_id_pattern():
    for good in ("A-F3", "K-B1", "SAL-1", "SIM-D", "G-Y1a", ""):
        args = gr.validate_tool_arguments("tool_get_rulebook_rules", {"rule_id": good})
        assert args["rule_id"] == good
    for bad in ("DROP TABLE users", "A-F3; DELETE", "not a rule", "AI"):
        with pytest.raises(gr.ValidationError):
            gr.validate_tool_arguments("tool_get_rulebook_rules", {"rule_id": bad})


def test_wrapper_enforces_timeout(monkeypatch):
    monkeypatch.setattr(gr, "TOOL_TIMEOUT_SECONDS", 0.2)

    def slow(crop="Rice"):
        time.sleep(2)
        return "{}"

    wrapped = gr.create_safe_tool_wrapper(slow, "tool_query_agricultural_knowledge_graph")
    out = json.loads(wrapped(crop="Rice"))
    assert out["status"] == "tool_error"
    assert "timed out" in out["message"]


def test_agent_tool_cores_do_not_leak_exception_text(monkeypatch):
    from app.services import agent_tools as at

    def boom(**kwargs):
        raise RuntimeError("connection to db.internal:5432 failed at /srv/app/secret.py")

    monkeypatch.setattr(at, "get_prediction", boom)
    out = at._predict_crop_yield_core(crop="Rice", region="Dhaka", season="Aus")
    assert "db.internal" not in out and "/srv/app" not in out
    assert "tool_error" in out


def test_input_guardrail_block_routes_to_end():
    from app.services.langgraph_agent import route_after_input_guardrail

    assert route_after_input_guardrail({"steps_taken": ["Input Guardrail: Blocked"]}) == "__end__"
    assert route_after_input_guardrail({"steps_taken": ["Input Guardrail: Passed"]}) == "agent"
    assert route_after_input_guardrail({}) == "agent"


def test_safety_node_runs_output_guardrail_before_disclaimer():
    from langchain_core.messages import AIMessage

    from app.services.langgraph_agent import safety_guardrail_node

    state = {
        "messages": [AIMessage(content="Apply 5 kg/ha of urea for best yield.")],
        "tool_results": [],
    }
    out = safety_guardrail_node(state)
    text = out["messages"][0].content
    # Ungrounded dosage replaced by the output guardrail…
    assert "5 kg/ha" not in text
    # …and the disclaimer appears exactly once (not duplicated).
    assert text.count("১৬১২৩") == 1
