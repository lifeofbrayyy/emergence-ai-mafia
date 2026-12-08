from pathlib import Path
from random import Random
from unittest import TestCase

from emergence.config import GameConfig
from emergence.engine.models import GameResult, Role
from emergence.simulation import Bot, run_game


class TestSimulation(TestCase):
    def setUp(self) -> None:
        self.config = GameConfig.from_file(Path("configs/game.default.json"))

    def test_reproducible_after_another_game(self) -> None:
        first = run_game(self.config, 42)
        run_game(self.config, 43)
        self.assertEqual(first, run_game(self.config, 42))

    def test_hundred_games_finish(self) -> None:
        for seed in range(100):
            with self.subTest(seed=seed):
                report = run_game(self.config, seed)
                self.assertIn(
                    report.result, (GameResult.TOWN_WIN, GameResult.MAFIA_WIN, GameResult.DRAW)
                )
                self.assertTrue(1 <= report.cycles <= self.config.max_cycles)

    def test_one_cycle_limit(self) -> None:
        config = self.config.model_copy(update={"max_cycles": 1})
        self.assertEqual(run_game(config, 7).cycles, 1)

    def test_hidden_roles(self) -> None:
        config = self.config.model_copy(update={"reveal_roles": False})
        for line in run_game(config, 42).transcript:
            if line.startswith("Eliminated "):
                self.assertNotIn("(", line)

    def test_detective_prioritizes_positive_clue(self) -> None:
        bot = Bot("a", Role.DETECTIVE, Random(1))
        bot.clues.update({"b": True, "c": False})
        self.assertEqual(bot.vote(["a", "b", "c", "d"]).target_id, "b")
        self.assertIsNone(bot.vote(["a", "c"]).target_id)

    def test_mafia_avoids_teammates(self) -> None:
        bot = Bot("a", Role.MAFIA, Random(1), frozenset({"a", "b"}))
        self.assertIsNone(bot.vote(["a", "b"]).target_id)
        action = bot.night(["a", "b", "c"], self.config)
        if action is None:
            self.fail("Missing Mafia action")
        self.assertEqual(action.target_id, "c")

    def test_doctor_respects_both_limits(self) -> None:
        config = self.config.model_copy(
            update={"allow_self_protection": False, "allow_repeat_protection": False}
        )
        bot = Bot("a", Role.DOCTOR, Random(1), previous_guard="b")
        action = bot.night(["a", "b"], config)
        if action is None:
            self.fail("Expected an explicit pass")
        self.assertIsNone(action.target_id)

    def test_villager_has_no_night_action(self) -> None:
        bot = Bot("a", Role.VILLAGER, Random(1))
        self.assertIsNone(bot.night(["a", "b"], self.config))
