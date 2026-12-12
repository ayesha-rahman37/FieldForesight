"""Grounded LLM advisory: text written ONLY from matched rulebook rules.

Spec (user, this task):
- LLM input = matched enabled rules (id, advice text, condition values),
  forecast values, crop, district, season, plan stage, model yield +
  reliability label. NO matched rule -> the LLM is never called.
- LLM output = JSON {do_items, dont_items}, each {text, rule_ids} with
  ids drawn only from the input.
- Code validation before anything is shown:
  * every number in the text must appear in the input;
  * every item must cite >= 1 input rule id;
  * any chemical/pesticide/fertilizer name or dose not present in the
    matched rule text rejects the output.
- On ANY failure (parse, validation, provider error): return the rules'
  own advice text VERBATIM — never the LLM's wording.
- Prompt rules: only the given rules, add no advice/number/product,
  weather expressed as "possibility", keep it short.

Yield numbers always come from the model/computation; the LLM only
places them into sentences.
"""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Any, Dict, List, Optional

logger = logging.getLogger("fieldforesight.grounded_advisory")

_BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")
_DOSAGE_RE = re.compile(
    r"\d+(?:\.\d+)?\s*(?:kg|g|mg|ml|l|lt|liter|ppm|ppb|%)\s*(?:(?:per|/)\s*(?:ha|hectare|acre|bigha|liter|l|ml))?",
    re.IGNORECASE,
)

# Chemical / fertilizer vocabulary (EN word-boundary, BN substring).
_CHEMICAL_TERMS_EN = [
    "pesticide", "fungicide", "insecticide", "herbicide", "bactericide",
    "urea", "dap", "mop", "tsp", "ssp", "carbofuran", "chlorpyrifos",
    "mancozeb", "imidacloprid", "glyphosate", "potash", "phosphate",
]
_CHEMICAL_TERMS_BN = [
    "কীটনাশক", "ছত্রাকনাশক", "পেস্টিসাইড", "বালাইনাশক", "ইনসেক্টিসাইড",
    "হারবিসাইড", "ব্যাকটেরিসাইড", "ইউরিয়া", "সার", "পটাশ", "ফসফেট",
]

_SYSTEM_PROMPT = (
    "You rewrite ONLY the given matched agronomic rules into short Bangla "
    "do/don't items for a farmer. Hard rules:\n"
    "- Use only the given rules. Add NO new advice, NO new numbers, NO "
    "product or chemical names that are not literally in the rule text.\n"
    "- Weather/forecast statements must say possibility (সম্ভাবনা), never certainty.\n"
    "- Keep each item to one short sentence.\n"
    "- Output ONLY JSON: {\"do_items\":[{\"text\":\"...\",\"rule_ids\":[\"...\"]}],"
    "\"dont_items\":[{\"text\":\"...\",\"rule_ids\":[\"...\"]}]}.\n"
    "- Every item must cite rule_ids copied exactly from the input rules."
)

_NO_LLM = "__GROUNDED_NO_LLM_RESPONSE__"


def _numbers_in(text: str) -> List[float]:
    return [float(x) for x in _NUMBER_RE.findall(str(text).translate(_BN_DIGITS))]


def _allowed_numbers(rules: List[Dict[str, Any]], ctx: Dict[str, Any]) -> set:
    haystacks = []
    for rule in rules:
        haystacks.append(str(rule.get("advice_en") or ""))
        haystacks.append(str(rule.get("advice_bn") or ""))
        haystacks.append(str(rule.get("condition_text") or ""))
        haystacks.append(json.dumps(rule.get("condition_values") or [], ensure_ascii=False))
    haystacks.append(json.dumps(ctx.get("forecast") or {}, ensure_ascii=False))
    haystacks.append(json.dumps(ctx.get("yield") or {}, ensure_ascii=False))
    if ctx.get("days_since_sowing") is not None:
        haystacks.append(str(ctx["days_since_sowing"]))
    allowed = set()
    for h in haystacks:
        allowed.update(round(n, 2) for n in _numbers_in(h))
    return allowed


def _rule_texts(rules: List[Dict[str, Any]]) -> str:
    parts = []
    for rule in rules:
        parts.append(str(rule.get("advice_en") or ""))
        parts.append(str(rule.get("advice_bn") or ""))
        parts.append(str(rule.get("condition_text") or ""))
    return "\n".join(parts).lower()


def _chemical_violation(text: str, rule_text_lower: str) -> Optional[str]:
    low = text.lower()
    for term in _CHEMICAL_TERMS_EN:
        if re.search(rf"\b{re.escape(term)}\b", low) and term not in rule_text_lower:
            return term
    for term in _CHEMICAL_TERMS_BN:
        if term in text and term.lower() not in rule_text_lower:
            return term
    # Dosage-shaped number+unit not present (normalized) in rule text.
    for m in _DOSAGE_RE.findall(text):
        norm = re.sub(r"\s+", " ", m.strip().lower())
        if norm not in rule_text_lower:
            return f"dosage:{norm}"
    return None


def validate_grounded_output(
    payload: Any,
    rules: List[Dict[str, Any]],
    ctx: Dict[str, Any],
) -> Optional[Dict[str, List[Dict[str, Any]]]]:
    """Return {do_items, dont_items} if every check passes, else None."""
    if not isinstance(payload, dict):
        return None
    input_ids = {r.get("id") for r in rules}
    allowed_nums = _allowed_numbers(rules, ctx)
    rule_text_lower = _rule_texts(rules)

    cleaned: Dict[str, List[Dict[str, Any]]] = {"do_items": [], "dont_items": []}
    for key in ("do_items", "dont_items"):
        raw_items = payload.get(key)
        if raw_items is None:
            raw_items = []
        if not isinstance(raw_items, list):
            return None
        for item in raw_items:
            if not isinstance(item, dict):
                return None
            text = str(item.get("text") or "").strip()
            ids = item.get("rule_ids") or []
            if not text or not ids:
                return None  # every item needs text + at least one rule id
            if not all(i in input_ids for i in ids):
                return None  # ids must come from the input
            for n in _numbers_in(text):
                if round(n, 2) not in allowed_nums and not any(abs(n - a) < 0.01 for a in allowed_nums):
                    return None  # invented number
            if _chemical_violation(text, rule_text_lower):
                return None  # invented chemical/dose
            cleaned[key].append({"text": text, "rule_ids": list(ids)})

    if not cleaned["do_items"] and not cleaned["dont_items"]:
        return None
    return cleaned


def _enrich(items: List[Dict[str, Any]], kind: str, rules_by_id: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for item in items:
        sources, verified = [], False
        for rid in item["rule_ids"]:
            rule = rules_by_id.get(rid) or {}
            src = rule.get("source") or {}
            entry = {"name": src.get("name") or rid, "url": src.get("url")}
            if entry not in sources:
                sources.append(entry)
            verified = verified or bool(rule.get("verified"))
        out.append({
            "kind": kind,
            "text": item["text"],
            "rule_ids": list(item["rule_ids"]),
            "sources": sources,
            "verified": verified,
        })
    return out


def verbatim_advisory(rules: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Fallback: the rules' own advice text, verbatim, cited per rule."""
    rules_by_id = {r.get("id"): r for r in rules}
    items = []
    for rule in rules:
        text = (rule.get("advice_bn") or rule.get("advice_en") or "").strip()
        if text:
            items.append({"text": text, "rule_ids": [rule.get("id")]})
    return {
        "items": _enrich(items, "do", rules_by_id),
        "source": "rule_engine",
        "provider": "rule_engine",
        "model": "matched-rules-verbatim",
        "is_fallback": True,
    }


def _call_llm(prompt_user: str) -> tuple[Optional[str], str, str]:
    """One bounded Groq attempt (env model), then one Gemini attempt.

    Returns (text, provider, model). Circuit breaker honored/recorded
    via llm_runtime. Raises nothing.
    """
    from app.services.llm_runtime import (
        get_llm_settings,
        is_circuit_open,
        record_llm_failure,
        record_llm_success,
    )

    settings = get_llm_settings()
    timeout = float(settings.get("timeout_seconds") or 8.0)

    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    groq_model = os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b").strip()
    if groq_key and not is_circuit_open("groq"):
        try:
            import requests

            resp = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
                json={
                    "model": groq_model,
                    "messages": [
                        {"role": "system", "content": _SYSTEM_PROMPT},
                        {"role": "user", "content": prompt_user},
                    ],
                    "temperature": 0.2,
                    "max_tokens": 700,
                },
                timeout=timeout,
            )
            if resp.status_code == 200:
                content = (resp.json().get("choices", [{}])[0].get("message", {}).get("content") or "").strip()
                if content:
                    record_llm_success("groq")
                    return content, "groq", groq_model
            record_llm_failure("groq", f"http_{resp.status_code}")
        except Exception as exc:  # noqa: BLE001 - grounded fallback handles it
            logger.warning("grounded advisory groq call failed: %s", type(exc).__name__)
            record_llm_failure("groq", type(exc).__name__)

    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    gemini_model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
    if gemini_key and not is_circuit_open("gemini"):
        try:
            import requests

            resp = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{gemini_model}:generateContent?key={gemini_key}",
                headers={"Content-Type": "application/json"},
                json={
                    "contents": [{"parts": [{"text": _SYSTEM_PROMPT + "\n\n" + prompt_user}]}],
                    "generationConfig": {"temperature": 0.2, "maxOutputTokens": 700},
                },
                timeout=timeout,
            )
            if resp.status_code == 200:
                parts = resp.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
                content = "".join(p.get("text", "") for p in parts).strip()
                if content:
                    record_llm_success("gemini")
                    return content, "gemini", gemini_model
            record_llm_failure("gemini", f"http_{resp.status_code}")
        except Exception as exc:  # noqa: BLE001
            logger.warning("grounded advisory gemini call failed: %s", type(exc).__name__)
            record_llm_failure("gemini", type(exc).__name__)

    return None, "none", ""


def _extract_json_object(text: str) -> Optional[Dict[str, Any]]:
    if not text:
        return None
    cleaned = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        parsed = json.loads(cleaned[start:end + 1])
    except (json.JSONDecodeError, TypeError):
        return None
    return parsed if isinstance(parsed, dict) else None


def generate_grounded_advisory(
    rules: List[Dict[str, Any]],
    ctx: Dict[str, Any],
) -> Dict[str, Any]:
    """LLM advisory strictly from matched rules; verbatim on any failure.

    ``ctx`` keys: crop, district, season, stage_id, days_since_sowing,
    forecast (dict), yield ({predicted_yield_t_ha, lower_bound_t_ha,
    upper_bound_t_ha, reliability_label}).
    Callers must NOT call this with zero rules (no LLM call then).
    """
    if not rules:
        raise ValueError("generate_grounded_advisory requires >=1 matched rule")

    rules_by_id = {r.get("id"): r for r in rules}
    llm_rules = [
        {
            "id": r.get("id"),
            "advice_en": r.get("advice_en"),
            "advice_bn": r.get("advice_bn"),
            "condition_text": r.get("condition_text"),
            "condition_values": r.get("condition_values") or [],
        }
        for r in rules
    ]
    payload = {
        "crop": ctx.get("crop"),
        "district": ctx.get("district"),
        "season": ctx.get("season"),
        "stage_id": ctx.get("stage_id"),
        "forecast": ctx.get("forecast") or {},
        "yield": ctx.get("yield") or {},
        "rules": llm_rules,
    }
    prompt_user = (
        "Rewrite with ONLY this JSON input. Answer in JSON only.\n"
        + json.dumps(payload, ensure_ascii=False)
    )

    raw, provider, model = _call_llm(prompt_user)
    parsed = _extract_json_object(raw or "")
    validated = validate_grounded_output(parsed, rules, ctx) if parsed else None

    if validated is None:
        # Open-weight fallback: same matched rules only, same JSON schema,
        # and the SAME validation below. Any failure -> verbatim rulebook.
        try:
            from app.services.ollama_service import ollama_chat, ollama_model

            ora_raw = ollama_chat(
                [
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {"role": "user", "content": prompt_user},
                ],
                temperature=0.2,
                json_mode=True,
                max_tokens=700,
            )
        except Exception as exc:  # noqa: BLE001 - verbatim fallback handles it
            logger.warning("grounded advisory ollama call failed: %s", type(exc).__name__)
            ora_raw = None
        if ora_raw:
            ora_parsed = _extract_json_object(ora_raw)
            if ora_parsed:
                ora_validated = validate_grounded_output(ora_parsed, rules, ctx)
                if ora_validated is not None:
                    validated = ora_validated
                    provider, model = "ollama", ollama_model()

    if validated is None:
        logger.warning("grounded advisory rejected (provider=%s); showing verbatim rules", provider)
        return verbatim_advisory(rules)

    items = (
        _enrich(validated["do_items"], "do", rules_by_id)
        + _enrich(validated["dont_items"], "dont", rules_by_id)
    )
    return {
        "items": items,
        "source": "llm",
        "provider": provider,
        "model": model,
        "is_fallback": False,
    }
