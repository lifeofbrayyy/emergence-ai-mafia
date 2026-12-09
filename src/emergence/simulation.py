"""Bounded offline games. The engine remains responsible for all rule decisions."""

from collections.abc import Callable
from dataclasses import dataclass, field
from random import Random

from emergence.config import GameConfig
from emergence.engine.game import GameEngine
from emergence.engine.models import GameResult, Phase, Role
from emergence.engine.night import NightAction
from emergence.engine.voting import Vote
from emergence.journal import Journal
from emergence.perspectives import Memories, Observation

NAMES = ("Alice", "Victor", "Oliver", "Maya", "Henry", "Clara", "Felix", "Iris")
TRAITS = (
    "trusting",
    "charismatic",
    "empathetic",
    "analytical",
    "manipulative",
    "aggressive",
    "paranoid",
    "reserved",
)


@dataclass
class Bot:
    """Each bot sees its own role, known teammates and personal history."""

    actor: str
    role: Role
    rng: Random
    teammates: frozenset[str] = frozenset()
    clues: dict[str, bool] = field(default_factory=dict)
    previous_guard: str | None = None

    def pick(self, options: list[str]) -> str | None:
        return self.rng.choice(options) if options else None

    def vote(self, candidates: list[str]) -> Vote:
        legal = [p for p in candidates if p != self.actor and p not in self.teammates]
        suspects = [p for p in legal if self.clues.get(p)]
        unknown = [p for p in legal if p not in self.clues]
        return Vote(self.actor, self.pick(suspects or unknown))

    def night(self, living: list[str], config: GameConfig) -> NightAction | None:
        others = [p for p in living if p != self.actor]
        if self.role == Role.MAFIA:
            target = self.pick([p for p in others if p not in self.teammates])
        elif self.role == Role.DETECTIVE:
            target = self.pick([p for p in others if p not in self.clues])
        elif self.role == Role.DOCTOR:
            legal = living if config.allow_self_protection else others
            if not config.allow_repeat_protection:
                legal = [p for p in legal if p != self.previous_guard]
            target = self.pick(legal)
        else:
            return None
        return NightAction(self.actor, target)


@dataclass(frozen=True)
class Report:
    seed: int
    result: GameResult
    cycles: int
    transcript: tuple[str, ...]


def build_game(config: GameConfig, seed: int) -> GameEngine:
    count = config.player_count
    names = list(NAMES[:count])
    traits = list(TRAITS[:count])
    for i in range(len(names), count):
        names.append(f"Player {i + 1}")
        traits.append(f"neutral_{i + 1}")
    return GameEngine(config=config, names=names, personalities=traits, seed=seed)


def run_game(
    config: GameConfig,
    seed: int,
    *,
    journal: Journal | None = None,
    observe: Callable[[Observation], None] | None = None,
    override: Callable[[Observation], tuple[bool, str | None]] | None = None,
) -> Report:
    game = build_game(config, seed)
    state = game.state
    players = state.players
    if journal is not None:
        journal.start(state)
    memory = Memories(state, config)
    streams = {p: Random(f"bot/{seed}/{player.name}") for p, player in players.items()}

    def decision(actor: str) -> tuple[Observation, Bot]:
        view = memory.view(actor)
        if observe is not None:
            observe(view)
        policy = Bot(
            actor,
            view.role,
            streams[actor],
            frozenset(view.teammates),
            dict(view.investigations),
            view.previous_guard,
        )
        return view, policy

    lines = [f"Game seed {seed}", "Players | " + ", ".join(p.name for p in players.values())]

    def living() -> list[str]:
        return sorted((p.player_id for p in state.living_players), key=lambda p: players[p].name)

    def announce(victim: str | None) -> None:
        if victim is None:
            lines.append("No elimination.")
            return
        player = players[victim]
        reveal = f" ({player.role.value})" if config.reveal_roles else ""
        lines.append(f"Eliminated {player.name}{reveal}.")

    for _ in range(config.max_cycles):
        if state.phase != Phase.DAY_DISCUSSION:
            raise RuntimeError(f"Expected daytime discussion, got {state.phase}")
        lines.append(f"\nDAY {state.cycle} | {len(living())} alive")
        # Scripted baseline passes on discussion. Collect the entire ballot first.
        if journal is not None:
            journal.day(state.cycle)
        game.start_day_vote()
        for _round in range(2):
            eligible = state.runoff_candidates
            candidates = [p for p in living() if not eligible or p in eligible]
            if eligible:
                lines.append("Runoff | " + ", ".join(players[p].name for p in candidates))
            votes: list[Vote] = []
            for voter in living():
                snapshot, policy = decision(voter)
                handled, target_id = override(snapshot) if override is not None else (False, None)
                votes.append(
                    Vote(snapshot.actor, target_id)
                    if handled
                    else policy.vote(list(snapshot.targets))
                )
            ballot = game.resolve_day_vote(votes)
            memory.ballot(ballot)
            if journal is not None:
                journal.ballot(state, ballot)
            for vote in sorted(ballot.votes, key=lambda v: players[v.voter_id].name):
                target = players[vote.target_id].name if vote.target_id is not None else "abstain"
                lines.append(f"  {players[vote.voter_id].name} -> {target}")
            if not ballot.runoff_candidates:
                announce(ballot.eliminated_id)
                break
        if state.is_finished:
            break
        lines.append(f"\nNIGHT {state.cycle}")
        game.start_night_actions()
        roster = living()
        actions: list[NightAction] = []
        for pid in roster:
            snapshot, policy = decision(pid)
            handled, target_id = override(snapshot) if override is not None else (False, None)
            action = (
                NightAction(snapshot.actor, target_id)
                if handled
                else policy.night(list(snapshot.targets), config)
            )
            if action is not None:
                actions.append(action)
        night = game.resolve_night(actions)
        if journal is not None:
            journal.night(state, actions, night)
        memory.night(actions, night)
        announce(night.public.eliminated_id)
        if state.is_finished:
            break

    if not state.is_finished or state.result is None:
        raise RuntimeError(f"Seed {seed} exceeded the cycle limit without a result.")
    lines.append(f"\nGAME OVER | {state.result.value} | Cycle {state.cycle}")
    lines.append("Survivors | " + ", ".join(players[p].name for p in living()))
    if journal is not None:
        journal.finish(state)
    return Report(seed, state.result, state.cycle, tuple(lines))
