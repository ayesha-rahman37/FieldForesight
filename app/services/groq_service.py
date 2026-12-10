import os
import json
import time
import logging
from pathlib import Path
import requests
from typing import Dict, Any, List, Optional, Iterator
from dotenv import load_dotenv

from app.services.token_optimizer import (
    get_current_mode,
    get_cached_response,
    store_cached_response,
    register_live_call_intent,
    get_replay_response,
    estimate_tokens,
    log_token_usage,
)
from app.services.llm_runtime import (
    classify_error,
    get_llm_settings,
    is_circuit_open,
    record_advisory_call,
    record_llm_failure,
    record_llm_success,
)

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_PATH = REPO_ROOT / ".env"
GROQ_ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models"
FALLBACK_ADVISORY_MODEL = "BARI-BRRI-Agronomic-Expert-v1"


def _get_env_fallback(key: str, default: str = "") -> str:
    load_dotenv(ENV_PATH, override=True)
    val = os.getenv(key)
    if val:
        return val.strip().strip("'\"")
    if ENV_PATH.exists():
        try:
            with open(ENV_PATH, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        k, v = line.split("=", 1)
                        if k.strip() == key:
                            return v.strip().strip("'\"")
        except Exception:
            pass
    return default


SYSTEM_PROMPT = """তুমি বাংলাদেশ কৃষি গবেষণা কাউন্সিল (BARC), বাংলাদেশ ধান গবেষণা ইনস্টিটিউট (BRRI) ও কৃষি সম্প্রসারণ অধিদপ্তর (DAE)-এর একজন অভিজ্ঞ কৃষি পরামর্শক।

তোমার দায়িত্ব:
শুধুমাত্র প্রদত্ত তথ্য (ফসল, জেলা, ঝুঁকি স্তর ও পূর্বাভাসকৃত ফলন) ব্যবহার করে কৃষকের জন্য সহজ, সাবলীল ও বাস্তবমুখী বাংলা পরামর্শ তৈরি করা।

কঠোর নিয়ম (Safety rules):
১. প্রদত্ত তথ্যের বাইরে কোনো নতুন তথ্য, সংখ্যা বা হিসাব নিজে থেকে উদ্ভাবন করবে না।
২. কোনো কীটনাশক, বালাইনাশক, ছত্রাকনাশক বা রাসায়নিকের নাম, মাত্রা, ডোজ বা স্প্রে অনুপাত লিখবে না। এসব শুধুমাত্র নিয়মভিত্তিক (rule engine) পরামর্শ বা RAG নলেজ বেস থেকে আসবে।
৩. সারের নির্দিষ্ট ডোজ (গ্রাম/কেজি/শতক/বিঘা) লিখবে না; শুধুমাত্র সাধারণ ব্যবস্থাপনা পরামর্শ দেবে।
৪. প্রদত্ত ফলনের সংখ্যা ছাড়া অন্য কোনো সংখ্যা বা পরিমাপ তৈরি করবে না।
৫. ভাষা হবে প্রমিত ও কৃষকবান্ধব বাংলা; অপ্রয়োজনীয় ইংরেজি বা জটিল পরিভাষা ব্যবহার করবে না।
৬. উত্তরটি সর্বদা বৈধ JSON ফরম্যাটে দেবে, অন্য কোনো ভূমিকা বা সমাপ্তি বাক্য লিখবে না।

JSON ফরম্যাট:
{
  "advisory_text": "কৃষকের জন্য ২-৩ বাক্যে মূল সারসংক্ষেপ ও প্রধান পরামর্শ।",
  "action_items": [
    "পদক্ষেপ ১: সাধারণ ফসল ব্যবস্থাপনা বিষয়ক করণীয়",
    "পদক্ষেপ ২: সেচ বা পানি নিষ্কাশন বিষয়ক সাধারণ নির্দেশনা",
    "পদক্ষেপ ৩: নিয়মিত মনিটরিং বা কৃষি কর্মকর্তার সাথে যোগাযোগ"
  ],
  "precaution_alert": "এক বাক্যের সাধারণ সতর্কতা"
}
"""


def _extract_json_object(raw_text: str) -> Optional[Dict[str, Any]]:
    """Best-effort JSON extraction from an LLM response (handles ``` fences)."""
    if not raw_text:
        return None
    text = raw_text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
        text = text.strip()
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        pass

    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        try:
            parsed = json.loads(text[start : end + 1])
            return parsed if isinstance(parsed, dict) else None
        except Exception:
            return None
    return None


def _normalise_advisory_payload(raw_text: str) -> Optional[Dict[str, Any]]:
    parsed = _extract_json_object(raw_text)
    if not parsed:
        return None

    advisory_text = parsed.get("advisory_text")
    action_items = parsed.get("action_items")
    if not isinstance(advisory_text, str) or not advisory_text.strip():
        return None
    if not isinstance(action_items, list):
        return None

    clean_items = [str(item).strip() for item in action_items if str(item).strip()]
    if not clean_items:
        return None

    return {
        "advisory_text": advisory_text.strip(),
        "action_items": clean_items[:5],
        "precaution_alert": str(parsed.get("precaution_alert") or "").strip(),
    }


def _fallback_result(
    crop: str,
    region: str,
    variety: str,
    predicted_yield: float,
    risk_level: str,
    risk_factors: Optional[List[str]],
    rainfall_adjustment_percent: float,
    temperature_adjustment_percent: float,
) -> Dict[str, Any]:
    result = generate_fallback_advisory(
        crop=crop,
        region=region,
        variety=variety,
        predicted_yield=predicted_yield,
        risk_level=risk_level,
        risk_factors=risk_factors,
        rainfall_adjustment_percent=rainfall_adjustment_percent,
        temperature_adjustment_percent=temperature_adjustment_percent,
    )
    result.setdefault("verified", False)
    return result


def _finalise_advisory(
    result: Dict[str, Any],
    started: float,
    *,
    source: str,
    provider: str,
    model: str,
    is_fallback: bool,
    error_type: Optional[str],
    mode: str,
) -> Dict[str, Any]:
    """Attach provenance fields and record monitoring metrics."""
    payload = dict(result or {})
    payload.setdefault("advisory_text", "")
    payload.setdefault("action_items", [])
    payload.setdefault("precaution_alert", "")
    payload.setdefault("verified", False)

    payload["source"] = source
    payload["provider"] = provider
    payload["model"] = model
    payload["is_fallback"] = bool(is_fallback)
    # Backwards-compatible aliases used by existing history/DB code.
    payload["llm_provider"] = provider
    payload["llm_model"] = model

    latency_ms = (time.monotonic() - started) * 1000.0
    payload["latency_ms"] = round(latency_ms, 2)
    record_advisory_call(
        provider=provider,
        source=source,
        is_fallback=payload["is_fallback"],
        latency_ms=latency_ms,
        error_type=error_type,
        mode=mode,
    )
    return payload


def _post_once(url: str, headers: Dict[str, str], payload: Dict[str, Any], deadline: float, settings: Dict[str, Any]):
    """Single HTTP attempt bounded by both the per-attempt timeout and total budget."""
    remaining = deadline - time.monotonic()
    if remaining <= 0.2:
        return None, "budget_exhausted"
    timeout = max(0.2, min(float(settings["timeout_seconds"]), remaining))
    try:
        return requests.post(url, headers=headers, json=payload, timeout=timeout), None
    except Exception as exc:  # noqa: BLE001 - classified below
        return None, classify_error(exc)


def _call_groq(
    api_key: str,
    default_model: str,
    messages: List[Dict[str, str]],
    deadline: float,
    settings: Dict[str, Any],
):
    attempts = int(settings["max_retries"]) + 1
    model = (default_model or "llama-3.3-70b-versatile").strip()
    headers = {
        "Authorization": f"Bearer {api_key.strip()}",
        "Content-Type": "application/json",
    }
    last_error = "not_attempted"

    for attempt in range(attempts):
        payload = {
            "model": model,
            "messages": messages,
            "temperature": 0.35,
            "max_tokens": 600,
            "response_format": {"type": "json_object"},
        }
        response, error = _post_once(GROQ_ENDPOINT, headers, payload, deadline, settings)
        if error:
            last_error = error
            retryable = error in ("timeout", "network_error", "proxy_error", "ssl_error", "request_error")
            if retryable and attempt + 1 < attempts and deadline - time.monotonic() > 0.3:
                continue
            break

        if response.status_code == 200:
            content = ""
            try:
                content = response.json()["choices"][0]["message"]["content"]
            except Exception:
                last_error = "invalid_response"
                content = ""
            parsed = _normalise_advisory_payload(content)
            if parsed:
                return parsed, None, model
            last_error = "invalid_response"
        else:
            last_error = f"http_{response.status_code}"
            # A stale/invalid configured model is common; retry once with a
            # widely available model (still within the single-retry budget).
            if (
                response.status_code == 404
                and model != "llama-3.3-70b-versatile"
                and attempt + 1 < attempts
            ):
                model = "llama-3.3-70b-versatile"
                continue
            if (
                (response.status_code in (408, 429) or response.status_code >= 500)
                and attempt + 1 < attempts
                and deadline - time.monotonic() > 0.3
            ):
                continue
        break

    return None, last_error, model


def _call_gemini(
    api_key: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    deadline: float,
    settings: Dict[str, Any],
):
    attempts = int(settings["max_retries"]) + 1
    model = (model or "gemini-1.5-flash").strip()
    url = f"{GEMINI_ENDPOINT}/{model}:generateContent"
    # Key is sent as a header (never in the URL) so it cannot leak via logs.
    headers = {
        "x-goog-api-key": api_key.strip(),
        "Content-Type": "application/json",
    }
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0.25,
            "maxOutputTokens": 600,
            "responseMimeType": "application/json",
        },
    }
    last_error = "not_attempted"

    for attempt in range(attempts):
        response, error = _post_once(url, headers, payload, deadline, settings)
        if error:
            last_error = error
            retryable = error in ("timeout", "network_error", "proxy_error", "ssl_error", "request_error")
            if retryable and attempt + 1 < attempts and deadline - time.monotonic() > 0.3:
                continue
            break

        if response.status_code == 200:
            raw_text = ""
            try:
                candidates = response.json().get("candidates", [])
                raw_text = (
                    candidates[0]
                    .get("content", {})
                    .get("parts", [{}])[0]
                    .get("text", "")
                )
            except Exception:
                last_error = "invalid_response"
                raw_text = ""
            parsed = _normalise_advisory_payload(raw_text)
            if parsed:
                return parsed, None, model
            last_error = "invalid_response"
        else:
            last_error = f"http_{response.status_code}"
            if (
                (response.status_code in (408, 429) or response.status_code >= 500)
                and attempt + 1 < attempts
                and deadline - time.monotonic() > 0.3
            ):
                continue
        break

    return None, last_error, model


def generate_bangla_advisory_groq(
    crop: str,
    region: str,
    variety: str,
    predicted_yield: float,
    risk_level: str,
    risk_factors: List[str] | None = None,
    ndvi_status: str | None = None,
    cropping_type: str = "single",
    rainfall_adjustment_percent: float = 0.0,
    temperature_adjustment_percent: float = 0.0,
) -> Dict[str, Any]:
    """
    Generate a Bangla advisory from a live LLM (Groq first, then Gemini).

    Falls back to the deterministic expert rule engine when no provider is
    reachable. Every returned dict carries provenance:

        source:      "llm" | "rule_engine"
        provider:    "groq" | "gemini" | "cache" | "replay" | "dry_run" | "rule_engine"
        model:       provider model name
        is_fallback: bool

    ``variety``/``ndvi_status``/``cropping_type`` are accepted for backwards
    compatibility but are intentionally NOT sent to the LLM: the prompt only
    contains facts computed by this application (crop, district, risk level,
    forecast yield and computed risk factors).
    """
    started = time.monotonic()
    mode = get_current_mode()
    settings = get_llm_settings()
    api_key = _get_env_fallback("GROQ_API_KEY", "")
    default_model = _get_env_fallback("GROQ_MODEL", "openai/gpt-oss-120b")
    gemini_key = _get_env_fallback("GEMINI_API_KEY")
    gemini_model = _get_env_fallback("GEMINI_MODEL", "gemini-1.5-flash")

    risk_desc = ", ".join(risk_factors) if risk_factors else "স্বাভাবিক অবস্থা"
    temp_shift_c = temperature_adjustment_percent / 10.0

    # Prompt contains ONLY computed facts. No variety, NDVI, or cropping type.
    user_prompt = (
        f"ফসল: {crop}\n"
        f"জেলা: {region}\n"
        f"শনাক্তকৃত ঝুঁকি স্তর: {risk_level.upper()}\n"
        f"পূর্বাভাসকৃত ফলন: {predicted_yield:.2f} টন/হেক্টর\n"
    )
    if risk_factors:
        user_prompt += f"ঝুঁকির কারণসমূহ: {risk_desc}\n"
    if abs(rainfall_adjustment_percent) > 0.1 or abs(temp_shift_c) > 0.05:
        user_prompt += (
            f"সিমুলেশন: বৃষ্টিপাত {rainfall_adjustment_percent:+.0f}%, "
            f"তাপমাত্রা {temp_shift_c:+.1f}°C\n"
        )
    user_prompt += (
        "\nশুধুমাত্র উপরের তথ্য ব্যবহার করে কৃষকের জন্য খাঁটি বাংলায় পরামর্শ ও ৩টি "
        "সাধারণ অ্যাকশন আইটেম সহ JSON তৈরি করো। কোনো সার/কীটনাশকের ডোজ বা "
        "রাসায়নিকের নাম লিখবে না।"
    )

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]
    prompt_tokens = estimate_tokens(SYSTEM_PROMPT + user_prompt)

    # 1. Exact response cache (may hold a previous real LLM response).
    cached = get_cached_response(default_model, messages)
    if cached:
        parsed = _normalise_advisory_payload(cached.get("content", ""))
        if parsed:
            comp_tokens = estimate_tokens(cached.get("content", ""))
            log_token_usage("cache", default_model, prompt_tokens, comp_tokens, cached=True, is_live=False)
            return _finalise_advisory(
                parsed,
                started,
                source="llm",
                provider="cache",
                model=default_model,
                is_fallback=False,
                error_type=None,
                mode=mode,
            )

    # 2. Replay mode: pre-saved grounded responses, zero API calls.
    if mode == "replay":
        replay_data = get_replay_response(prompt_text=user_prompt)
        if isinstance(replay_data, dict) and replay_data.get("advisory_text"):
            content_str = json.dumps(replay_data, ensure_ascii=False)
            store_cached_response(default_model, messages, content_str)
            comp_tokens = estimate_tokens(content_str)
            log_token_usage("replay", default_model, prompt_tokens, comp_tokens, cached=False, is_live=False)
            parsed = _normalise_advisory_payload(content_str)
            if parsed:
                return _finalise_advisory(
                    parsed,
                    started,
                    source="llm",
                    provider="replay",
                    model=default_model,
                    is_fallback=False,
                    error_type=None,
                    mode=mode,
                )

    # 3. Dry-run mode: estimate tokens but never call the network.
    if mode == "dry_run":
        est_completion_tokens = 150
        log_token_usage("dry_run", default_model, prompt_tokens, est_completion_tokens, cached=False, is_live=False)
        fallback = _fallback_result(
            crop, region, variety, predicted_yield, risk_level, risk_factors,
            rainfall_adjustment_percent, temperature_adjustment_percent,
        )
        return _finalise_advisory(
            fallback,
            started,
            source="rule_engine",
            provider="dry_run",
            model=default_model,
            is_fallback=True,
            error_type="dry_run_mode",
            mode=mode,
        )

    # 4. Live mode: Groq first, then Gemini, then the rule engine.
    error_type: Optional[str] = None
    if mode == "live":
        deadline = time.monotonic() + float(settings["total_budget_seconds"])
        providers = []
        if api_key:
            providers.append("groq")
        if gemini_key:
            providers.append("gemini")

        if providers:
            try:
                register_live_call_intent(default_model)
            except Exception as exc:  # budget/guardrail error must not 503
                error_type = "live_budget_exceeded"
                logger.warning("advisory_live_budget_blocked error_type=%s", classify_error(exc))

        providers_to_try = [] if error_type else providers
        for provider in providers_to_try:
            if is_circuit_open(provider):
                error_type = error_type or "circuit_open"
                logger.info("advisory_provider_skipped provider=%s reason=circuit_open", provider)
                continue

            if provider == "groq":
                parsed, provider_error, used_model = _call_groq(
                    api_key, default_model, messages, deadline, settings
                )
            else:
                parsed, provider_error, used_model = _call_gemini(
                    gemini_key, gemini_model, SYSTEM_PROMPT, user_prompt, deadline, settings
                )

            if parsed:
                record_llm_success(provider)
                content_str = json.dumps(parsed, ensure_ascii=False)
                store_cached_response(used_model, messages, content_str)
                comp_tokens = estimate_tokens(content_str)
                log_token_usage(
                    "live", used_model, prompt_tokens, comp_tokens,
                    cached=False, is_live=True,
                    latency_ms=(time.monotonic() - started) * 1000.0,
                )
                return _finalise_advisory(
                    parsed,
                    started,
                    source="llm",
                    provider=provider,
                    model=used_model,
                    is_fallback=False,
                    error_type=None,
                    mode=mode,
                )

            error_type = provider_error or "unknown_error"
            record_llm_failure(provider, error_type)
            logger.warning(
                "advisory_llm_failed provider=%s error_type=%s",
                provider,
                error_type,
            )
    else:
        error_type = f"mode_{mode}"

    fallback = _fallback_result(
        crop, region, variety, predicted_yield, risk_level, risk_factors,
        rainfall_adjustment_percent, temperature_adjustment_percent,
    )
    return _finalise_advisory(
        fallback,
        started,
        source="rule_engine",
        provider="rule_engine",
        model=FALLBACK_ADVISORY_MODEL,
        is_fallback=True,
        error_type=error_type or "llm_unavailable",
        mode=mode,
    )

def generate_fallback_advisory(
    crop: str,
    region: str,
    variety: str,
    predicted_yield: float,
    risk_level: str,
    risk_factors: List[str] | None = None,
    rainfall_adjustment_percent: float = 0.0,
    temperature_adjustment_percent: float = 0.0,
) -> Dict[str, Any]:
    """
    Expert rule-based fallback advisory modeled after Bangladesh DAE / BRRI / BARI recommendations.
    Dynamically adapts to simulated rainfall and temperature changes when Groq API key is offline.
    """
    variety_clean = variety.replace("_", " ")
    temp_shift_c = temperature_adjustment_percent / 10.0

    # Check if user simulated significant rainfall or temperature shifts
    climate_clause = ""
    if rainfall_adjustment_percent <= -20:
        climate_clause = f" বৃষ্টিপাত {abs(rainfall_adjustment_percent):.0f}% কমে যাওয়ায় মাটির আর্দ্রতা সংরক্ষণে বিশেষ সেচ ব্যবস্থাপনা জরুরি।"
    elif rainfall_adjustment_percent >= 20:
        climate_clause = f" অতিরিক্ত বৃষ্টিপাত ({rainfall_adjustment_percent:+.0f}%) বিবেচনায় জমিতে জলাবদ্ধতা রোধে দ্রুত পানি নিষ্কাশন নালা পরিষ্কার রাখুন।"
    if temp_shift_c >= 1.5:
        climate_clause += f" তাপমাত্রা {temp_shift_c:+.1f}°সে বৃদ্ধি পাওয়ায় হিট শক এড়াতে জমিতে ২-৩ ইঞ্চি পানি ধরে রাখুন।"
    elif temp_shift_c <= -1.5:
        climate_clause += f" তাপমাত্রা {abs(temp_shift_c):.1f}°সে হ্রাস পাওয়ায় ছত্রাকজনিত ব্লাইট রোগ প্রতিরোধে সতর্ক থাকুন।"

    if risk_level == "high":
        advisory_text = (
            f"{region} অঞ্চলে {variety_clean} জাতের {crop} আবাদে সম্ভাব্য ফলন বিপর্যয় এড়াতে অবিলম্বে মাঠ পরিদর্শন করুন। "
            f"পূর্বাভাসকৃত ফলন ({predicted_yield:.2f} টন/হেক্টর) স্বাভাবিকের চেয়ে কম হওয়ায় অতিরিক্ত যত্ন ও পরিমিত সার প্রয়োগ নিশ্চিত করা জরুরি।"
            f"{climate_clause}"
        )
        action_items = [
            "জমিতে ইউরিয়া ও পটাশ সারের শেষ কিস্তি সুষম মাত্রায় প্রয়োগ করুন এবং ৩-৪ সেমি দাঁড়ানো পানি নিশ্চিত করুন।",
            "শীথ ব্লাইট বা পাতামোড়ানো পোকা দমনে অনুমোদিত বালাইনাশক স্প্রে করুন এবং আক্রান্ত গাছ আলাদা করুন।",
            "স্থানীয় উপজেলা কৃষি কর্মকর্তা অথবা উপ-সহকারী কৃষি কর্মকর্তার সাথে তাৎক্ষণিক পরামর্শ নিন।",
        ]
        precaution = "সতর্কতা: জমিতে তীব্র আর্দ্রতা ঘাটতি বা ব্লাস্ট রোগের লক্ষণ দেখা দিলে অবিলম্বে স্প্রে করুন।"
    elif risk_level == "medium":
        advisory_text = (
            f"{region} অঞ্চলের বর্তমান আবহাওয়া ও মাটির অবস্থা বিবেচনায় {variety_clean} জাতের {crop} থেকে কাঙ্ক্ষিত ফলন "
            f"({predicted_yield:.2f} টন/হেক্টর) অর্জনে সুষম সেচ ও আগাছা দমন নিশ্চিত করুন।"
            f"{climate_clause}"
        )
        action_items = [
            "গাছের বৃদ্ধি নিশ্চিত করতে শেষ পর্যায়ে শতক প্রতি ৩০০ গ্রাম ইউরিয়া ও ২০০ গ্রাম এমওপি সার প্রয়োগ করুন।",
            "মাটির ভেজা অবস্থা বজায় রাখতে সান্ধ্যকালীন হালকা সেচ প্রদান করুন।",
            "নিয়মিত আলোর ফাঁদ ব্যবহার করে ক্ষতিকর পোকার উপস্থিতি যাচাই করুন।",
        ]
        precaution = "পরামর্শ: আগামী ৭২ ঘণ্টার মধ্যে হালকা সেচ দিলে ফলনের গুণগত মান বৃদ্ধি পাবে।"
    else:
        advisory_text = (
            f"{region} অঞ্চলে {variety_clean} জাতের {crop} চাষের বর্তমান অবস্থা অত্যন্ত আশাব্যঞ্জক। "
            f"পূর্বাভাস অনুযায়ী ফলন প্রায় {predicted_yield:.2f} টন/হেক্টর অর্জিত হওয়ার সম্ভাবনা রয়েছে।"
            f"{climate_clause}"
        )
        action_items = [
            "ফসল পরিপক্ক হওয়া পর্যন্ত নিয়মিত পানির স্তর পর্যবেক্ষণ করুন ও অতিরিক্ত পানি নিষ্কাশনের ব্যবস্থা রাখুন।",
            "দানার পূর্ণ পুষ্টির জন্য বিঘাপ্রতি প্রয়োজনীয় দানাদার মাইক্রো-নিউট্রিয়েন্ট প্রয়োগ বজায় রাখুন।",
            "ফসল কাটার উপযুক্ত সময় নির্ধারণে ৮০% দানা সোনালী বর্ণ ধারণ করা পর্যন্ত পর্যবেক্ষণ করুন।",
        ]
        precaution = "অনুকূল অবস্থা: আবহাওয়া ফসল বৃদ্ধির জন্য অনুকূল রয়েছে।"

    if rainfall_adjustment_percent <= -20:
        action_items[1] = f"খরা পরিস্থিতি ({rainfall_adjustment_percent:+.0f}% বৃষ্টিপাত) মোকাবিলায় সপ্তাহে অন্তত ২ বার গভীর নলকূপের সেচ দিন ও মালচিং ব্যবহার করুন।"
        precaution = f"পরামর্শ: বৃষ্টিপাত {abs(rainfall_adjustment_percent):.0f}% কম থাকায় ফুল আসার সময় পানির ঘাটতি হতে দেবেন না।"
    elif rainfall_adjustment_percent >= 20:
        action_items[1] = f"অতিবৃষ্টি ({rainfall_adjustment_percent:+.0f}%) জনিত জলাবদ্ধতা এড়াতে আইলের নিষ্কাশন নালা খুলে দিন এবং উপরি সার প্রয়োগ সাময়িক স্থগিত রাখুন।"
        precaution = "পরামর্শ: অতিরিক্ত বৃষ্টিপাতের কারণে শিকড় পচা রোগ এড়াতে জমি থেকে দ্রুত অতিরিক্ত পানি বের করে দিন।"
    elif temp_shift_c >= 1.5:
        action_items[0] = f"তাপমাত্রা বৃদ্ধি ({temp_shift_c:+.1f}°সে) জনিত হিট স্ট্রেস কমাতে প্রতি লিটার পানিতে ১০ গ্রাম পটাশিয়াম নাইট্রেট মিশিয়ে বিকেলে স্প্রে করুন।"
        precaution = "পরামর্শ: উচ্চ তাপমাত্রায় পরাগায়ন ব্যাহত হতে পারে, তাই জমিতে পর্যাপ্ত রস বজায় রাখুন।"

    return {
        "advisory_text": advisory_text,
        "action_items": action_items,
        "precaution_alert": precaution,
        "source": "rule_engine",
        "provider": "rule_engine",
        "model": FALLBACK_ADVISORY_MODEL,
        "is_fallback": True,
        "verified": False,
        "llm_provider": "rule_engine",
        "llm_model": FALLBACK_ADVISORY_MODEL,
    }


def stream_completion(
    messages: List[Dict[str, str]],
    model: Optional[str] = None,
) -> Iterator[str]:
    """
    Streams text deltas from Groq API (OpenAI compatible SSE format).
    Yields chunks of text deltas. Reads token usage from final chunk/metadata
    if available; otherwise estimates token counts and logs with is_estimated=True.
    """
    selected_model = (
        model
        or _get_env_fallback("GROQ_MODEL", "openai/gpt-oss-120b")
        or "openai/gpt-oss-120b"
    )
    prompt_tokens = estimate_tokens(str(messages))
    mode = get_current_mode()

    # 1. Exact Cache Check
    cached = get_cached_response(selected_model, messages)
    if cached and cached.get("content"):
        content = cached["content"]
        comp_tokens = estimate_tokens(content)
        log_token_usage("cache", selected_model, prompt_tokens, comp_tokens, cached=True, is_live=False)
        words = content.split(" ")
        for i, word in enumerate(words):
            yield word + (" " if i < len(words) - 1 else "")
        return

    # 2. Replay Mode
    if mode == "replay":
        user_msg = ""
        for m in reversed(messages):
            if m.get("role") == "user":
                content = m.get("content", "")
                if "কৃষকের প্রশ্ন: " in content:
                    user_msg = content.split("কৃষকের প্রশ্ন: ")[-1].strip()
                else:
                    user_msg = content.strip()
                break
        replay_obj = get_replay_response(prompt_text=user_msg)
        replay_text = (
            replay_obj.get("reply", "")
            if replay_obj
            else "এ বিষয়ে আমার কাছে সুনির্দিষ্ট নির্ভরযোগ্য তথ্য পাওয়া যায়নি।"
        )
        comp_tokens = estimate_tokens(replay_text)
        store_cached_response(selected_model, messages, replay_text)
        log_token_usage("replay", selected_model, prompt_tokens, comp_tokens, cached=False, is_live=False)
        words = replay_text.split(" ")
        for i, word in enumerate(words):
            yield word + (" " if i < len(words) - 1 else "")
        return

    # 3. Dry Run Mode
    if mode == "dry_run":
        est_completion = 120
        log_token_usage("dry_run", selected_model, prompt_tokens, est_completion, cached=False, is_live=False)
        dry_text = f"[Dry-Run Estimate: ~{prompt_tokens + est_completion} tokens] কৃষি গবেষণা নির্দেশিকা অনুযায়ী পরামর্শ প্রস্তুত।"
        words = dry_text.split(" ")
        for i, word in enumerate(words):
            yield word + (" " if i < len(words) - 1 else "")
        return

    # 4. Live Streaming Call
    api_key = _get_env_fallback("GROQ_API_KEY", "")
    if not api_key:
        raise RuntimeError("GROQ_API_KEY is not configured")

    register_live_call_intent(selected_model)

    candidate_models = [
        selected_model,
        "qwen/qwen3.8-27b",
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
    ]
    seen = set()
    models_to_try = [m for m in candidate_models if m and not (m in seen or seen.add(m))]

    headers = {
        "Authorization": f"Bearer {api_key.strip()}",
        "Content-Type": "application/json",
    }

    last_error: Optional[Exception] = None

    for cand_model in models_to_try:
        start_t = time.time()
        payload = {
            "model": cand_model,
            "messages": messages,
            "temperature": 0.2,
            "max_tokens": 500,
            "stream": True,
            "stream_options": {"include_usage": True},
        }

        try:
            resp = requests.post(
                GROQ_ENDPOINT,
                headers=headers,
                json=payload,
                stream=True,
                timeout=15,
            )

            if resp.status_code == 404:
                continue

            if resp.status_code != 200:
                raise RuntimeError(f"Groq API streaming error {resp.status_code}: {resp.text}")

            accumulated_text = []
            has_usage = False
            reported_prompt_tokens = prompt_tokens
            reported_comp_tokens = 0

            for line in resp.iter_lines():
                if not line:
                    continue
                decoded = line.decode("utf-8") if isinstance(line, bytes) else line
                if not decoded.startswith("data: "):
                    continue
                data_str = decoded[6:].strip()
                if data_str == "[DONE]":
                    break

                try:
                    chunk = json.loads(data_str)
                except Exception:
                    continue

                usage = chunk.get("usage")
                if usage and isinstance(usage, dict):
                    reported_prompt_tokens = usage.get("prompt_tokens", prompt_tokens)
                    reported_comp_tokens = usage.get("completion_tokens", 0)
                    has_usage = True

                choices = chunk.get("choices", [])
                if choices:
                    delta = choices[0].get("delta", {})
                    content_chunk = delta.get("content", "")
                    if content_chunk:
                        accumulated_text.append(content_chunk)
                        yield content_chunk

            full_text = "".join(accumulated_text).strip()
            latency = (time.time() - start_t) * 1000.0

            if not has_usage:
                reported_comp_tokens = estimate_tokens(full_text)
                log_token_usage(
                    "live",
                    cand_model,
                    reported_prompt_tokens,
                    reported_comp_tokens,
                    cached=False,
                    is_live=True,
                    latency_ms=latency,
                    is_estimated=True,
                )
            else:
                log_token_usage(
                    "live",
                    cand_model,
                    reported_prompt_tokens,
                    reported_comp_tokens,
                    cached=False,
                    is_live=True,
                    latency_ms=latency,
                    is_estimated=False,
                )

            if full_text:
                store_cached_response(cand_model, messages, full_text)

            return
        except Exception as exc:
            last_error = exc
            continue

    if last_error:
        raise last_error
    raise RuntimeError("All Groq streaming models failed to respond")

