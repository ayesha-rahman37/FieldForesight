"""Phase 3 parity snapshots: consumer outputs for fixed sample contexts.

Written BEFORE the Phase 3 rewiring; must stay green after it except
for differences traced to Phase 0 findings (documented in the Phase 3
report). No live LLM/external calls: advisory uses rule-built path.
"""

from types import SimpleNamespace

from app.routes.advisory_risk import AdvisoryGenerateRequest, _compute_advisory
from app.services.langgraph_agent import safety_guardrail_node


class _FakeQuery:
    def __init__(self, first_value=None, all_value=None):
        self._first = first_value
        self._all = all_value if all_value is not None else []

    def filter(self, *a, **k):
        return self

    def join(self, *a, **k):
        return self

    def order_by(self, *a, **k):
        return self

    def limit(self, *a, **k):
        return self

    def first(self):
        return self._first

    def all(self):
        return self._all


class _FakeDB:
    """Returns a team-provisional RiskThreshold row (the DB limits are the
    only yield-alert limits after H-R1 removed the code defaults)."""

    def query(self, model):
        if getattr(model, "__name__", "") == "RiskThreshold":
            row = SimpleNamespace(low_threshold=4.2, medium_threshold=3.4, high_threshold=2.8)
            return _FakeQuery(first_value=row, all_value=[])
        return _FakeQuery(first_value=None, all_value=[])

    def add(self, obj):
        pass

    def commit(self):
        pass

    def rollback(self):
        pass


def _advisory(monkeypatch, **kw):
    monkeypatch.delenv("ADVISORY_FREE_TEXT_ENABLED", raising=False)
    req = AdvisoryGenerateRequest(**kw)
    return _compute_advisory(req=req, db=_FakeDB(), current_user=None, persist=False)


def test_snapshot_healthy_potato_neutral(monkeypatch):
    res = _advisory(
        monkeypatch,
        crop="Potato", region="Dhaka", variety="BARI_ALU_7",
        predicted_yield=21.86, lower_bound=21.5, upper_bound=22.2,
        days_since_sowing=45,
    )
    assert res.advisory_text == "এই মুহূর্তে কোনো বিশেষ পরামর্শ নেই।"
    assert res.action_items == []
    assert all(a.id != "alert-general-pest" for a in res.warning_alerts)


def test_snapshot_critical_rice_alert(monkeypatch):
    res = _advisory(
        monkeypatch,
        crop="Rice", region="Dhaka", variety="HYV",
        predicted_yield=2.0, lower_bound=1.9, upper_bound=2.1,
    )
    alert = next(a for a in res.warning_alerts if a.id == "alert-yield-critical")
    assert "2.00" in alert.description_en
    assert "2.80" in alert.description_en  # team-provisional DB threshold row (H-R1)
    # Grounded-advisory spec: card text comes only from matched rules.
    # No season/forecast in this context -> no matched rule -> neutral
    # line + NO LLM call; the DB-threshold alert still lists as warning.
    assert res.advisory_text == "এই মুহূর্তে কোনো বিশেষ পরামর্শ নেই।"
    assert res.advisory_rule_items == []


def test_snapshot_guardrail_appends_safety_warning():
    state = {"messages": [SimpleNamespace(content="আমি কীটনাশক স্প্রে করতে চাই, ডোজ বলুন")]}
    out = safety_guardrail_node(state)
    assert out["messages"]
    text = out["messages"][0].content
    assert "16123" in text or "১৬১২৩" in text
    assert "উপ-সহকারী কৃষি কর্মকর্তা" in text or "SAAO" in text
