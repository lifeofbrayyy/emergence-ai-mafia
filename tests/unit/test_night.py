from dataclasses import asdict
from pathlib import Path
from unittest import TestCase

from emergence.config import GameConfig
from emergence.demo_night import open_night
from emergence.demo_voting import build_demo
from emergence.engine.game import GameEngine
from emergence.engine.models import GameResult, Phase, Role
from emergence.engine.night import NightAction, NightResult, plan_night


class TestNight(TestCase):
    def setUp(self) -> None:
        self.game = build_demo()
        self.config = GameConfig.from_file(Path("configs/game.default.json"))
        self.bind_roles()
        open_night(self.game)

    def bind_roles(self) -> None:
        self.roles = {p.player_id: p.role for p in self.game.state.living_players}
        self.m, self.n = self.ids(Role.MAFIA)
        (self.d,) = self.ids(Role.DOCTOR)
        (self.i,) = self.ids(Role.DETECTIVE)
        self.v, self.w, *_ = self.ids(Role.VILLAGER)

    def ids(self, role: Role) -> list[str]:
        return [p for p, r in self.roles.items() if r == role]

    def batch(self, choices: dict[str, str]) -> list[NightAction]:
        return [NightAction(p, choices.get(p)) for p in (self.m, self.n, self.i, self.d)]

    def play(self, choices: dict[str, str]) -> NightResult:
        self.game.start_night_actions()
        return self.game.resolve_night(self.batch(choices))

    def test_pass_and_advance(self) -> None:
        self.assertIsNone(self.play({}).public.eliminated_id)
        self.assertEqual(self.game.state.phase, Phase.DAY_DISCUSSION)
        self.assertEqual(self.game.state.cycle, 2)

    def test_protection_hides_cause(self) -> None:
        public = self.play({self.m: self.v, self.d: self.v}).public
        self.assertEqual(asdict(public), {"cycle": 1, "eliminated_id": None, "revealed_role": None})

    def test_dead_detective_gets_no_clue(self) -> None:
        result = self.play({self.m: self.i, self.i: self.m})
        self.assertEqual(result.public.eliminated_id, self.i)
        self.assertIsNone(result.clue_for(self.i))

    def test_protected_detective_gets_private_clue(self) -> None:
        result = self.play({self.m: self.i, self.d: self.i, self.i: self.n})
        clue = result.clue_for(self.i)
        if clue is None:
            self.fail("Expected a private Detective result.")
        self.assertTrue(clue.is_mafia)
        self.assertIsNone(result.clue_for(self.d))

    def test_investigation_uses_start_roster(self) -> None:
        result = self.play({self.m: self.v, self.i: self.v})
        clue = result.clue_for(self.i)
        if clue is None:
            self.fail("Expected a private Detective result.")
        self.assertFalse(clue.is_mafia)
        self.assertFalse(self.game.state.players[self.v].alive)

    def test_tie_order_independent(self) -> None:
        acts = self.batch({self.m: self.v, self.n: self.w})
        first = plan_night(self.roles, acts, {}, self.config, 42, 1)
        self.assertEqual(first, plan_night(self.roles, acts[::-1], {}, self.config, 42, 1))
        self.assertIn(first[0].public.eliminated_id, (self.v, self.w))

    def test_invalid_actions_allow_retry(self) -> None:
        self.game.start_night_actions()
        valid = self.batch({})
        for bad in [
            valid[:-1],
            valid + valid[:1],
            valid + [NightAction(self.v, None)],
            self.batch({self.m: self.n}),
            self.batch({self.i: self.i}),
            self.batch({self.d: "unknown"}),
        ]:
            with self.assertRaises(ValueError):
                self.game.resolve_night(bad)
            self.assertEqual(self.game.state.phase, Phase.NIGHT_ACTIONS)
            self.assertEqual(len(self.game.state.living_players), 8)
        self.game.resolve_night(valid)

    def test_repeat_and_pass_reset(self) -> None:
        self.play({self.d: self.v})
        open_night(self.game)
        with self.assertRaises(ValueError):
            self.play({self.d: self.v})
        self.game.resolve_night(self.batch({}))
        open_night(self.game)
        self.play({self.d: self.v})

    def test_rule_switches(self) -> None:
        cfg = self.config.model_copy(
            update={
                "allow_self_protection": False,
                "allow_repeat_protection": True,
                "reveal_roles": False,
            }
        )
        with self.assertRaises(ValueError):
            plan_night(self.roles, self.batch({self.d: self.d}), {}, cfg, 1, 1)
        result, _ = plan_night(
            self.roles, self.batch({self.d: self.v, self.m: self.w}), {self.d: self.v}, cfg, 1, 2
        )
        self.assertEqual(result.public.eliminated_id, self.w)
        self.assertIsNone(result.public.revealed_role)

    def test_self_protection(self) -> None:
        self.assertIsNone(self.play({self.m: self.d, self.d: self.d}).public.eliminated_id)

    def test_chat_access_and_expiration(self) -> None:
        self.game.mafia_message(self.m, "private")
        self.assertEqual(self.game.mafia_messages_for(self.n), ((self.m, "private"),))
        with self.assertRaises(ValueError):
            self.game.mafia_messages_for(self.i)
        with self.assertRaises(ValueError):
            self.game.mafia_message(self.m, None)
        with self.assertRaises(ValueError):
            self.game.mafia_message(self.d, "private")
        self.play({})
        open_night(self.game)
        self.assertEqual(self.game.mafia_messages_for(self.n), ())

    def test_phase_guards(self) -> None:
        with self.assertRaises(ValueError):
            self.game.resolve_night(self.batch({}))
        self.play({})
        with self.assertRaises(ValueError):
            self.game.start_night_actions()

    def test_dead_actor_and_target(self) -> None:
        self.play({self.m: self.i})
        open_night(self.game)
        self.game.start_night_actions()
        with self.assertRaises(ValueError):
            self.game.resolve_night(self.batch({}))
        with self.assertRaises(ValueError):
            self.game.resolve_night(
                [a for a in self.batch({self.m: self.i}) if a.actor_id != self.i]
            )
        self.game.resolve_night([a for a in self.batch({}) if a.actor_id != self.i])

    def capped_game(self) -> GameEngine:
        return GameEngine(
            config=self.config.model_copy(update={"max_cycles": 1}),
            names=["Alice", "Victor", "Oliver", "Maya", "Henry", "Clara", "Felix", "Iris"],
            personalities=[
                "trusting",
                "charismatic",
                "empathetic",
                "analytical",
                "manipulative",
                "aggressive",
                "paranoid",
                "reserved",
            ],
            seed=42,
        )

    def test_draw_after_last_night(self) -> None:
        self.game = self.capped_game()
        self.bind_roles()
        open_night(self.game)
        self.play({})
        self.assertEqual(self.game.state.result, GameResult.DRAW)
        self.assertEqual(self.game.state.phase, Phase.FINISHED)

    def test_parity_beats_draw(self) -> None:
        self.game = self.capped_game()
        self.bind_roles()
        for p in self.ids(Role.VILLAGER)[1:]:
            self.game.eliminate_player(p)
        open_night(self.game)
        self.play({self.m: self.v})
        self.assertEqual(self.game.state.result, GameResult.MAFIA_WIN)
        self.assertEqual(self.game.state.phase, Phase.FINISHED)
