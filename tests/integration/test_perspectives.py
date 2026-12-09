from dataclasses import asdict, replace
from pathlib import Path
from unittest import TestCase

from emergence.config import GameConfig
from emergence.engine.models import Phase, Role
from emergence.perspectives import Memories, Observation
from emergence.simulation import build_game, run_game


class TestPerspectives(TestCase):
    def setUp(self) -> None:
        self.config = GameConfig.from_file(Path("configs/game.default.json"))
        self.game = build_game(self.config, 42)
        self.state = self.game.state
        self.memory = Memories(self.state, self.config)
        self.a, self.b = [p.player_id for p in self.state.living_mafia]
        self.v, self.w, *_ = [
            p.player_id for p in self.state.living_players if p.role == Role.VILLAGER
        ]
        self.d = next(p.player_id for p in self.state.living_players if p.role == Role.DETECTIVE)

    def test_teammates(self) -> None:
        self.assertEqual(self.memory.view(self.a).teammates, (self.b,))
        self.assertEqual(self.memory.view(self.v).teammates, ())

    def test_hidden_role_swap(self) -> None:
        before = self.memory.view(self.v)
        a = self.state.players[self.a]
        d = self.state.players[self.d]
        self.state.players[self.a] = replace(a, role=d.role)
        self.state.players[self.d] = replace(d, role=a.role)
        self.assertEqual(before, self.memory.view(self.v))

    def test_beliefs_are_private_and_separate(self) -> None:
        self.memory.suspect(self.v, self.w, 0.9)
        self.memory.note(self.v, "PRIVATE_MARKER")
        self.assertEqual(self.memory.view(self.v).investigations, ())
        self.assertEqual(self.memory.view(self.w).beliefs, ())
        self.assertNotIn("PRIVATE_MARKER", str(asdict(self.memory.view(self.w))))

    def test_single_game_scope(self) -> None:
        self.memory.note(self.v, "old game")
        fresh = Memories(self.state, self.config)
        self.assertEqual(fresh.view(self.v).notes, ())

    def test_claim_does_not_become_fact(self) -> None:
        before = self.memory.view(self.v)
        self.memory.speech(self.a, "I am the Detective.")
        after = self.memory.view(self.v)
        self.assertEqual(before.public_history, ())
        self.assertTrue(after.public_history)
        self.assertEqual(after.investigations, ())

    def test_private_chat(self) -> None:
        self.state.phase = Phase.NIGHT_DISCUSSION
        self.memory.speech(self.a, "SECRET_CHAT", mafia_only=True)
        self.assertIn("SECRET_CHAT", str(self.memory.view(self.b).private_history))
        self.assertNotIn("SECRET_CHAT", str(self.memory.view(self.v)))
        with self.assertRaises(ValueError):
            self.memory.speech(self.v, "hello", mafia_only=True)

    def test_runoff_targets(self) -> None:
        self.game.start_day_vote()
        self.state.runoff_candidates = (self.v, self.w)
        self.assertEqual(self.memory.view(self.v).targets, (self.w,))

    def test_eliminated_cannot_act(self) -> None:
        self.game.eliminate_player(self.v)
        with self.assertRaises(ValueError):
            self.memory.view(self.v)

    def test_hidden_elimination(self) -> None:
        memory = Memories(self.state, self.config.model_copy(update={"reveal_roles": False}))
        memory.outcome("Day 1", self.a)
        self.assertNotIn("mafia", str(memory.view(self.v).public_history).lower())

    def test_live_views(self) -> None:
        views: list[Observation] = []
        self.assertEqual(run_game(self.config, 42, observe=views.append), run_game(self.config, 42))
        self.assertTrue(any(v.public_history for v in views))
        for view in views:
            if view.role != Role.DETECTIVE:
                self.assertEqual(view.investigations, ())
            if view.role != Role.DOCTOR:
                self.assertIsNone(view.previous_guard)
            if view.role != Role.MAFIA:
                self.assertEqual(view.teammates, ())
            if view.action == "vote":
                self.assertNotIn(view.actor, view.targets)
            if view.cycle == 1 and view.action == "vote" and view.revision == 0:
                self.assertEqual(view.public_history, ())

    def test_detective_results_reach_later_turns(self) -> None:
        views: list[Observation] = []
        for seed in range(10):
            run_game(self.config, seed, observe=views.append)
        self.assertTrue(any(v.investigations for v in views))
        self.assertTrue(any(v.previous_guard is not None for v in views))
