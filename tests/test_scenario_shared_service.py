import unittest
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from app.main import app
from app.services.scenario_service import compute
from app.database import SessionLocal
from app.models.user import User
from app.models.session import UserSession
from app.services.auth_service import hash_session_token


class TestScenarioSharedService(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.db = SessionLocal()

        self.user = self.db.query(User).filter(User.username == "test_scenario_shared_user").first()
        if not self.user:
            self.user = User(
                username="test_scenario_shared_user",
                email="scenarioshared@fieldforesight.org",
                password_hash="fakehash",
                role_id=1,
            )
            self.db.add(self.user)
            self.db.commit()
            self.db.refresh(self.user)

        self.token = "test_scenario_shared_token_abc"
        self.session = self.db.query(UserSession).filter(UserSession.session_token == hash_session_token(self.token)).first()
        if not self.session:
            self.session = UserSession(
                user_id=self.user.id,
                session_token=hash_session_token(self.token),
                expires_at=datetime.now(timezone.utc) + timedelta(days=7),
            )
            self.db.add(self.session)
            self.db.commit()

    def tearDown(self):
        self.db.close()

    def test_identical_numbers_both_paths(self):
        """Confirms REST /api/scenario/ and scenario_service.compute return identical numbers."""
        test_cases = [
            {"crop": "Rice", "region": "Rangpur", "season": "Aus", "variety": "HYV", "cropping_type": "single", "rainfall_adj": -20.0, "temp_adj": 10.0},
            {"crop": "Potato", "region": "Bogra", "season": "Rabi", "variety": "HYV", "cropping_type": "single", "rainfall_adj": 30.0, "temp_adj": -10.0},
            {"crop": "Wheat", "region": "Dinajpur", "season": "Rabi", "variety": "HYV", "cropping_type": "single", "rainfall_adj": 0.0, "temp_adj": 0.0},
        ]

        for tc in test_cases:
            # Direct service call
            direct_res = compute(
                crop=tc["crop"],
                region=tc["region"],
                season=tc["season"],
                variety=tc["variety"],
                cropping_type=tc["cropping_type"],
                rainfall_pct=tc["rainfall_adj"],
                temperature_pct=tc["temp_adj"],
                db=self.db,
            )

            # REST endpoint call
            rest_resp = self.client.post("/api/scenario/", headers={"Authorization": f"Bearer {self.token}"}, json={
                "crop": tc["crop"],
                "region": tc["region"],
                "season": tc["season"],
                "variety": tc["variety"],
                "cropping_type": tc["cropping_type"],
                "rainfall_adjustment_percent": tc["rainfall_adj"],
                "temperature_adjustment_percent": tc["temp_adj"],
            })
            self.assertEqual(rest_resp.status_code, 200)
            rest_data = rest_resp.json()

            # Verify identical figures. Prophet samples the uncertainty
            # intervals on every predict() call, so the point estimate is
            # exact while the bounds may differ by Monte Carlo noise.
            self.assertEqual(direct_res.original_yield, rest_data["original_yield"])
            self.assertEqual(direct_res.adjusted_yield, rest_data["adjusted_yield"])
            bound_delta = 0.1 + abs(direct_res.adjusted_yield) * 0.01
            self.assertAlmostEqual(
                direct_res.lower_bound, rest_data["lower_bound"], delta=bound_delta
            )
            self.assertAlmostEqual(
                direct_res.upper_bound, rest_data["upper_bound"], delta=bound_delta
            )
            self.assertEqual(direct_res.adjustment_applied, rest_data["adjustment_applied"])
            self.assertEqual(direct_res.message, rest_data["message"])


if __name__ == "__main__":
    unittest.main()

