from unittest import TestCase

from emergence.demo_voting import build_demo
from emergence.engine.models import Phase
from emergence.engine.voting import Vote, tally


class TestDayVote(TestCase):
    def setUp(self) -> None:
        self.game = build_demo()
        self.state = self.game.state
        self.a, self.b, self.c, *_ = self.state.players
        self.game.start_day_vote()

    def cast(self, choices: dict[str, str]) -> list[Vote]:
        return [Vote(p.player_id, choices.get(p.player_id)) for p in self.state.living_players]

    def tie(self) -> list[Vote]:
        return self.cast({self.a: self.b, self.b: self.a})

    def test_plurality_without_majority(self) -> None:
        result = self.game.resolve_day_vote(self.cast({self.b: self.a}))
        self.assertEqual(result.eliminated_id, self.a)
        self.assertEqual(result.abstentions, 7)
        self.assertFalse(self.state.players[self.a].alive)
        self.assertEqual(self.state.phase, Phase.NIGHT_DISCUSSION)

    def test_all_abstain(self) -> None:
        result = self.game.resolve_day_vote(self.cast({}))
        self.assertIsNone(result.eliminated_id)
        self.assertEqual(self.state.phase, Phase.NIGHT_DISCUSSION)

    def test_runoff(self) -> None:
        first = self.game.resolve_day_vote(self.tie())
        self.assertEqual(set(first.runoff_candidates), {self.a, self.b})
        self.assertEqual(self.state.phase, Phase.DAY_VOTING)
        with self.assertRaises(ValueError):
            self.game.resolve_day_vote(self.cast({self.a: self.c}))
        self.assertEqual(self.state.runoff_candidates, first.runoff_candidates)
        result = self.game.resolve_day_vote(self.cast({self.c: self.b}))
        self.assertTrue(result.was_runoff)
        self.assertEqual(result.eliminated_id, self.b)
        self.assertEqual(self.state.runoff_candidates, ())

    def test_second_tie(self) -> None:
        self.game.resolve_day_vote(self.tie())
        result = self.game.resolve_day_vote(self.tie())
        self.assertIsNone(result.eliminated_id)
        self.assertEqual(len(self.state.living_players), 8)
        self.assertEqual(self.state.phase, Phase.NIGHT_DISCUSSION)

    def test_invalid_round_is_atomic(self) -> None:
        valid = self.tie()
        for bad in (
            valid[:-1],
            valid + valid[:1],
            self.cast({self.a: self.a}),
            self.cast({self.a: "unknown"}),
            [Vote("unknown", None), *valid[1:]],
        ):
            with self.assertRaises(ValueError):
                self.game.resolve_day_vote(bad)
            self.assertEqual(len(self.state.living_players), 8)
            self.assertEqual(self.state.phase, Phase.DAY_VOTING)
            self.assertEqual(self.state.runoff_candidates, ())

    def test_dead_players(self) -> None:
        self.game.eliminate_player(self.a)
        with self.assertRaises(ValueError):
            self.game.resolve_day_vote(self.cast({self.b: self.a}))
        with self.assertRaises(ValueError):
            self.game.resolve_day_vote([*self.cast({}), Vote(self.a, None)])

    def test_wrong_phase(self) -> None:
        with self.assertRaises(ValueError):
            self.game.start_day_vote()
        self.game.resolve_day_vote(self.cast({}))
        with self.assertRaises(ValueError):
            self.game.resolve_day_vote(self.cast({}))

    def test_victory_preserved(self) -> None:
        first, last = self.state.living_mafia
        self.game.eliminate_player(first.player_id)
        voter = self.state.living_town[0].player_id
        self.game.resolve_day_vote(self.cast({voter: last.player_id}))
        self.assertEqual(self.state.phase, Phase.FINISHED)
        self.assertIsNotNone(self.state.result)

    def test_order_independent(self) -> None:
        ballots = self.tie()
        living = frozenset(self.state.players)
        self.assertEqual(tally(ballots, living), tally(ballots[::-1], living))
