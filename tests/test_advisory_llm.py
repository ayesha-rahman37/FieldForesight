import json
import os
import time
import unittest
from unittest.mock import MagicMock, patch

import requests

from app.services import token_optimizer
from app.services.groq_service import generate_bangla_advisory_groq
from app.services.llm_runtime import (
    get_advisory_metrics,
    is_circuit_open,
    reset_advisory_metrics,
    reset_circuit_breaker,
)

_ENV_KEYS = (
    "LLM_TIMEOUT_SECONDS",
    "LLM_MAX_RETRIES",
    "LLM_CIRCUIT_BREAKER_SECONDS",
    "LLM_TOTAL_BUDGET_SECONDS",
)

_ADVISORY_JSON = {
    "advisory_text": "এই ফসলের জন্য সাধারণ ব্যবস্থাপনা পরামর্শ প্রযোজ্য।",
    "action_items": ["পদক্ষেপ এক", "পদক্ষেপ দুই", "পদক্ষেপ তিন"],
    "precaution_alert": "নিয়মিত মনিটরিং করুন।",
}


def _fake_env(values):
    def _inner(key, default=""):
        return values.get(key, default)

    return _inner


class AdvisoryLLMTest(unittest.TestCase):
    def setUp(self):
        self._saved_env = {k: os.environ.get(k) for k in _ENV_KEYS}
        for key in _ENV_KEYS:
            os.environ.pop(key, None)

        token_optimizer.reset_live_counter()
        token_optimizer._memory_cache.clear()
        reset_circuit_breaker()
        reset_advisory_metrics()
        token_optimizer.set_mode("live")

        self.addCleanup(self._restore_env)

    def _restore_env(self):
        for key, value in self._saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def _patches(self, env_values, post):
        mock_post = post if isinstance(post, MagicMock) else MagicMock(side_effect=post)
        return [
            patch("app.services.groq_service._get_env_fallback", side_effect=_fake_env(env_values)),
            patch("app.services.groq_service.get_cached_response", return_value=None),
            patch("app.services.groq_service.store_cached_response"),
            patch("app.services.groq_service.log_token_usage"),
            patch("app.services.groq_service.register_live_call_intent", return_value=1),
            patch("app.services.groq_service.requests.post", new=mock_post),
        ]

    def _run_with(self, env_values, post):
        patches = self._patches(env_values, post)
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        return generate_bangla_advisory_groq(
            crop="Rice",
            region="Sylhet",
            variety="HYV",
            predicted_yield=3.5,
            risk_level="low",
            risk_factors=[],
            rainfall_adjustment_percent=0.0,
            temperature_adjustment_percent=0.0,
        )

    @staticmethod
    def _groq_ok_response():
        resp = MagicMock()
        resp.status_code = 200
        resp.json.return_value = {
            "choices": [{"message": {"content": json.dumps(_ADVISORY_JSON, ensure_ascii=False)}}]
        }
        return resp

    # 1. LLM success -> is_fallback False
    def test_llm_success_returns_not_fallback(self):
        result = self._run_with(
            {"GROQ_API_KEY": "fake-key", "GROQ_MODEL": "test-groq", "GEMINI_API_KEY": ""},
            MagicMock(return_value=self._groq_ok_response()),
        )

        self.assertFalse(result["is_fallback"])
        self.assertEqual(result["source"], "llm")
        self.assertEqual(result["provider"], "groq")
        self.assertEqual(result["model"], "test-groq")
        self.assertFalse(result["verified"])
        self.assertEqual(result["advisory_text"], _ADVISORY_JSON["advisory_text"])
        self.assertEqual(len(result["action_items"]), 3)
        self.assertFalse(is_circuit_open("groq"))

    # 2. LLM failure -> is_fallback True, fallback advisory still present
    def test_llm_failure_returns_fallback(self):
        def _fail(*args, **kwargs):
            raise requests.exceptions.ConnectionError("Network is unreachable")

        mock_post = MagicMock(side_effect=_fail)
        result = self._run_with(
            {"GROQ_API_KEY": "fake-key", "GROQ_MODEL": "test-groq", "GEMINI_API_KEY": ""},
            mock_post,
        )

        self.assertTrue(result["is_fallback"])
        self.assertEqual(result["source"], "rule_engine")
        self.assertEqual(result["provider"], "rule_engine")
        self.assertEqual(result["model"], "BARI-BRRI-Agronomic-Expert-v1")
        self.assertTrue(result["advisory_text"].strip())
        self.assertGreaterEqual(len(result["action_items"]), 1)

        # One attempt + at most one retry for the single configured provider.
        self.assertEqual(mock_post.call_count, 2)
        self.assertTrue(is_circuit_open("groq"))

    # 3. Timeout triggers fallback within the configured limit
    def test_timeout_triggers_fallback_within_limit(self):
        os.environ["LLM_TIMEOUT_SECONDS"] = "0.05"
        os.environ["LLM_TOTAL_BUDGET_SECONDS"] = "0.35"
        os.environ["LLM_MAX_RETRIES"] = "1"
        os.environ["LLM_CIRCUIT_BREAKER_SECONDS"] = "0"

        def _timeout(*args, **kwargs):
            time.sleep(float(kwargs.get("timeout", 0.05)))
            raise requests.exceptions.Timeout("simulated timeout")

        started = time.monotonic()
        result = self._run_with(
            {"GROQ_API_KEY": "fake-key", "GROQ_MODEL": "test-groq", "GEMINI_API_KEY": ""},
            _timeout,
        )
        elapsed = time.monotonic() - started

        self.assertTrue(result["is_fallback"])
        self.assertLess(elapsed, 2.0)
        self.assertTrue(result["advisory_text"].strip())

    # 4. Circuit breaker skips the provider after a recent failure
    def test_circuit_breaker_skips_llm_after_failure(self):
        def _fail(*args, **kwargs):
            raise requests.exceptions.ConnectionError("Network is unreachable")

        mock_post = MagicMock(side_effect=_fail)
        env = {"GROQ_API_KEY": "fake-key", "GROQ_MODEL": "test-groq", "GEMINI_API_KEY": ""}

        first = self._run_with(env, mock_post)
        self.assertTrue(first["is_fallback"])
        self.assertTrue(is_circuit_open("groq"))
        self.assertGreaterEqual(mock_post.call_count, 1)

        mock_post.reset_mock()
        started = time.monotonic()
        second = self._run_with(env, mock_post)
        elapsed = time.monotonic() - started

        self.assertTrue(second["is_fallback"])
        self.assertEqual(mock_post.call_count, 0, "circuit breaker should skip the network call")
        # No network call happens (breaker open); keep a loose bound so
        # slow CI machines do not flake.
        self.assertLess(elapsed, 2.0)

        metrics = get_advisory_metrics(hours=24)
        self.assertGreaterEqual(metrics["total_calls"], 2)
        self.assertGreaterEqual(metrics["fallback_calls"], 2)
        self.assertGreaterEqual(metrics["by_error_type"].get("circuit_open", 0), 1)

    # 5. Prompt contains only computed facts and the safety instruction
    def test_prompt_is_grounded_and_forbids_invented_dosages(self):
        captured = {}

        def _capture(*args, **kwargs):
            captured.update(kwargs.get("json") or {})
            return self._groq_ok_response()

        self._run_with(
            {"GROQ_API_KEY": "fake-key", "GROQ_MODEL": "test-groq", "GEMINI_API_KEY": ""},
            _capture,
        )

        messages = captured.get("messages", [])
        system_prompt = messages[0]["content"]
        user_prompt = messages[1]["content"]

        self.assertIn("ফসল: Rice", user_prompt)
        self.assertIn("জেলা: Sylhet", user_prompt)
        self.assertIn("ঝুঁকি স্তর: LOW", user_prompt)
        self.assertIn("3.50", user_prompt)
        self.assertNotIn("অনুমোদিত জাত", user_prompt)
        self.assertIn("নিজে থেকে উদ্ভাবন করবে না", system_prompt)
        self.assertIn("ডোজ", system_prompt)


if __name__ == "__main__":
    unittest.main()
