import unittest

from app.services.agriculture_scope import (
    farmer_query_hints,
    farmer_retrieval_query,
    is_clearly_outside_agriculture,
    looks_like_banglish,
)


class FarmerLanguageTest(unittest.TestCase):
    def test_banglish_queries_get_search_synonyms(self):
        examples = {
            "amar dhaner pata holud hoise, ki kormu?": "ধান",
            "alu te pani kobe dibo": "সেচ",
            "shorisha te poka lagse": "সরিষা",
            "vutta te yuria kobe deya lagbe": "ইউরিয়া",
        }
        for query, hint in examples.items():
            with self.subTest(query=query):
                self.assertIn(hint, farmer_query_hints(query))
                self.assertTrue(farmer_retrieval_query(query).startswith(query + "\n"))

    def test_banglish_is_not_treated_as_english(self):
        self.assertTrue(looks_like_banglish("amar dhaner pata holud hoise, ki kormu?"))
        self.assertTrue(looks_like_banglish("alu te pani kobe dibo"))
        self.assertFalse(looks_like_banglish("When should I water my potatoes?"))

    def test_colloquial_bengali_gets_symptom_hint(self):
        self.assertIn("ফসলের পাতা রোগ", farmer_query_hints("আমার গাছের পাতা পুইড়া যাইতেছে"))

    def test_unrelated_request_remains_out_of_scope(self):
        self.assertTrue(is_clearly_outside_agriculture("explain spacecraft navigation"))
        self.assertEqual(farmer_query_hints("What is the capital of France?"), "")


class FarmerFallbackRoutingTest(unittest.TestCase):
    def test_fallback_retrieves_banglish_without_changing_original_prompt(self):
        from unittest.mock import patch
        from app.services.chat_service import prepare_context

        query = "amar dhaner pata holud hoise, ki kormu?"
        with patch("app.services.chat_service.retrieve", return_value=[]) as retrieve:
            result = prepare_context(query)
        self.assertIsNone(result["early_reply"])
        self.assertIn(query, result["messages"][-1]["content"])
        self.assertIn("ধান", retrieve.call_args.kwargs["query"])

    def test_fallback_clarifies_ambiguous_input_without_fetching(self):
        from unittest.mock import patch
        from app.services.chat_service import prepare_context

        with patch("app.services.chat_service.retrieve") as retrieve:
            result = prepare_context("এটার কী হইছে?")
        self.assertIn("কোন ফসল", result["early_reply"])
        retrieve.assert_not_called()
