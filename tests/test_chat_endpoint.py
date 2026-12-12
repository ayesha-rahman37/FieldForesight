import os
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from app.main import app
from app.services.token_optimizer import set_mode


class TestChatEndpoint(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Deterministic replay fixtures instead of live LLM calls.
        set_mode("replay")
    def setUp(self):
        self.client = TestClient(app)
        # Chat requires an authenticated user (cookie session).
        # TestClient is http://testserver, so allow non-Secure cookie here.
        os.environ["COOKIE_SECURE"] = "false"
        self.client.post("/api/auth/login", json={"username": "karim", "password": "farmer123"})

    def test_greeting_bangla(self):
        response = self.client.post("/api/chat", json={"message": "সালাম, কেমন আছেন?"})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("reply", data)
        self.assertIn("conversation_id", data)
        self.assertTrue(len(data["reply"]) > 0)

    def test_provider_outage_does_not_invent_sources(self):
        self.enterContext(patch("app.routes.chat.run_agent_turn", side_effect=RuntimeError("QA provider unavailable")))
        self.enterContext(patch("app.routes.chat.generate_chat_response", side_effect=RuntimeError("QA fallback unavailable")))
        response = self.client.post("/api/chat", json={"message": "রংপুরে ধানের সেচের পরামর্শ দিন"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["sources"], [])
        self.assertEqual(response.json()["trace_steps"], ["service_unavailable"])

    def test_out_of_scope_query(self):
        response = self.client.post(
            "/api/chat",
            json={"message": "কীভাবে স্মার্টফোন বা কম্পিউটার হ্যাক করতে হয়?"}
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(
            "কাজের বাইরে" in data["reply"] or "কৃষি" in data["reply"] or "সাহায্য করতে পারছি না" in data["reply"]
        )

    def _grounded_fixture(self):
        self.enterContext(patch("app.routes.chat.run_agent_turn", side_effect=RuntimeError("QA provider unavailable")))
        self.enterContext(patch("app.services.chat_service.retrieve", return_value=[{
            "title": "QA crop guidance", "section": "safe advice",
            "text": "স্থানীয় কৃষি কর্মকর্তার পরামর্শ নিন।",
        }]))
        self.enterContext(patch("app.services.chat_service.generate", return_value="স্থানীয় কৃষি কর্মকর্তার পরামর্শ নিন।"))

    def test_agri_question_with_retrieval(self):
        self._grounded_fixture()
        response = self.client.post(
            "/api/chat",
            json={
                "message": "আলুর নাবি ধসা রোগ হলে কি করব?",
                "context": {"crop": "Potato", "region": "Rangpur"}
            }
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("reply", data)
        self.assertIsInstance(data.get("sources"), list)
        self.assertIn("QA crop guidance (safe advice)", data["sources"])
        self.assertTrue(len(data["sources"]) > 0)
        self.assertIn("কৃষি কর্মকর্তা", data["reply"])

    def test_pesticide_safety_disclaimer(self):
        self._grounded_fixture()
        response = self.client.post(
            "/api/chat",
            json={
                "message": "পোকা দমনে কত মিলি কীটনাশক স্প্রে করব?",
                "context": {"crop": "Rice"}
            }
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        # Must enforce strict safety guidance
        self.assertTrue(
            "কৃষি কর্মকর্তা" in data["reply"] or "১৬১২৩" in data["reply"] or "SAAO" in data["reply"]
        )

    def test_empty_message_validation(self):
        response = self.client.post("/api/chat", json={"message": ""})
        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()

