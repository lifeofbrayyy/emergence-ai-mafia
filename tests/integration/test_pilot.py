import json
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from emergence.config import GameConfig
from emergence.gemini_policy import Budget, answer, cost, request_for, validate
from emergence.journal import Journal
from emergence.perspectives import Observation
from emergence.pilot import Pilot
from emergence.replay import replay
from emergence.simulation import run_game


class TestPilot(TestCase):
    def setUp(self) -> None:
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "pilot"
        self.config = GameConfig.from_file(Path("configs/game.default.json"))
        views: list[Observation] = []
        run_game(self.config, 42, observe=views.append)
        self.view = views[0]
        self.choice = {
            "action": "vote",
            "target": "PASS",
            "explanation": "No evidence yet.",
            "confidence": 0.2,
        }
        self.budget = Budget(Decimal("0.01"), 1)
        self.journal = Journal(self.folder, self.config, 42)

    def test_reject_invalid(self) -> None:
        for bad in [
            {"action": "protect"},
            {"target": self.view.actor},
            {"confidence": True},
            {"confidence": 1.1},
            {"extra": "injected"},
            {"explanation": ""},
        ]:
            with self.assertRaises(ValueError):
                validate(self.view, json.dumps(self.choice | bad))

    def test_pass(self) -> None:
        self.assertIsNone(validate(self.view, json.dumps(self.choice)).target)

    def test_no_seed_or_other_roles(self) -> None:
        prompt = json.loads(request_for(self.view)["contents"][0]["parts"][0]["text"])
        self.assertNotIn("seed", prompt)
        self.assertNotIn("players", prompt)
        self.assertEqual(prompt["actor"], self.view.actor)

    def test_budget_block(self) -> None:
        with self.assertRaises(ValueError):
            Budget(Decimal(0), 1).reserve(b"request")

    def test_usage_includes_thinking(self) -> None:
        self.budget.reserve(b"x")
        self.budget.settle(
            {
                "promptTokenCount": 100,
                "totalTokenCount": 160,
                "candidatesTokenCount": 20,
                "thoughtsTokenCount": 40,
            }
        )
        self.assertEqual(self.budget.estimated, cost(100, 60))
        with self.assertRaises(ValueError):
            self.budget.reserve(b"x")

    def test_blocked_output(self) -> None:
        with self.assertRaises(ValueError):
            answer({"candidates": [{"finishReason": "MAX_TOKENS"}]})

    def test_offline_never_calls_provider(self) -> None:
        with patch("emergence.pilot.post", side_effect=AssertionError):
            pilot = Pilot("Alice", False, True, self.budget, self.journal)
            run_game(self.config, 42, override=pilot.choose, journal=self.journal)
        self.assertGreater(pilot.decisions, 0)
        self.assertEqual(self.budget.calls, 0)
        self.assertTrue(replay(self.folder))

    def test_single_mocked_generation(self) -> None:
        response = {
            "candidates": [
                {"finishReason": "STOP", "content": {"parts": [{"text": json.dumps(self.choice)}]}}
            ],
            "usageMetadata": {"promptTokenCount": 100, "totalTokenCount": 150},
        }
        with (
            patch("emergence.pilot.key_from_environment", return_value="dummy"),
            patch("emergence.pilot.post", return_value=response) as send,
        ):
            pilot = Pilot("Alice", True, False, self.budget, self.journal)
            run_game(self.config, 42, override=pilot.choose, journal=self.journal)
        send.assert_called_once()
        self.assertTrue(replay(self.folder))
        metrics = json.loads((self.folder / "metrics.json").read_text(encoding="utf-8"))
        self.assertEqual(metrics["api_calls"], 1)
        self.assertGreater(metrics["cost_usd"], 0)

    def test_timeout_keeps_reservation(self) -> None:
        with (
            patch("emergence.pilot.key_from_environment", return_value="dummy"),
            patch("emergence.pilot.post", side_effect=TimeoutError) as send,
        ):
            pilot = Pilot(self.view.actor, True, False, self.budget, self.journal)
            with self.assertRaises(TimeoutError):
                pilot.choose(self.view)
        send.assert_called_once()
        self.assertGreater(self.budget.pending, 0)

    def test_invalid_paid_reply_is_counted_and_rejected(self) -> None:
        response = {
            "candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "{}"}]}}],
            "usageMetadata": {"promptTokenCount": 100, "totalTokenCount": 110},
        }
        with (
            patch("emergence.pilot.key_from_environment", return_value="dummy"),
            patch("emergence.pilot.post", return_value=response) as send,
        ):
            pilot = Pilot(self.view.actor, True, False, self.budget, self.journal)
            with self.assertRaises(ValueError):
                pilot.choose(self.view)
        send.assert_called_once()
        self.assertEqual(pilot.decisions, 0)
        self.assertEqual(self.budget.estimated, cost(100, 10))
