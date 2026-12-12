"""Central honesty gate for farmer-facing items.

Every farmer-facing item (alert, action, advisory line, checklist item,
vegetation/driver label) must carry the same schema:

    id, text_bn, text_en, source_doc, trigger_inputs, verified

An item is shown only when:
- ``source_doc`` is a non-empty string (where the text/number came from), AND
- ``trigger_inputs`` is present and non-empty (the live farmer inputs
  that produced it, e.g. predicted_yield, forecast day values, plan dates).

Items failing the gate are dropped at the API response layer and the
drop is logged with the item id. General-information items (not based
on the farmer's data) may only be shown in a clearly labelled general
section by the frontend; they still require a ``source_doc``.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Iterable, List, Tuple

logger = logging.getLogger(__name__)


def make_item(
    item_id: str,
    *,
    text_bn: str | None = None,
    text_en: str | None = None,
    source_doc: str | None = None,
    trigger_inputs: Dict[str, Any] | None = None,
    verified: bool = False,
    **extra: Any,
) -> Dict[str, Any]:
    item: Dict[str, Any] = {
        "id": item_id,
        "text_bn": text_bn,
        "text_en": text_en,
        "source_doc": source_doc,
        "trigger_inputs": trigger_inputs or {},
        "verified": bool(verified),
    }
    item.update(extra)
    return item


def _trigger_inputs_present(trigger_inputs: Any) -> bool:
    if isinstance(trigger_inputs, dict):
        return any(value is not None for value in trigger_inputs.values())
    if isinstance(trigger_inputs, (list, tuple)):
        return any(value is not None for value in trigger_inputs)
    return trigger_inputs is not None


def passes_gate(item: Dict[str, Any]) -> bool:
    source_doc = item.get("source_doc")
    if not isinstance(source_doc, str) or not source_doc.strip():
        return False
    return _trigger_inputs_present(item.get("trigger_inputs"))


def filter_farmer_items(
    items: Iterable[Dict[str, Any]], context: str = ""
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Drop items missing source_doc/trigger_inputs; log each drop by id."""
    kept: List[Dict[str, Any]] = []
    dropped: List[str] = []
    for item in items:
        if passes_gate(item):
            kept.append(item)
        else:
            dropped.append(str(item.get("id", "<unknown>")))
            logger.warning(
                "honesty_gate drop context=%s id=%s source_doc=%r trigger_inputs=%r",
                context or "unknown",
                item.get("id", "<unknown>"),
                item.get("source_doc"),
                item.get("trigger_inputs"),
            )
    return kept, dropped


def annotate(item: Dict[str, Any], source_doc: str, trigger_inputs: Dict[str, Any]) -> Dict[str, Any]:
    """Attach gate fields to an existing item dict (single source of truth)."""
    item["source_doc"] = source_doc
    item["trigger_inputs"] = trigger_inputs
    item.setdefault("verified", False)
    return item
