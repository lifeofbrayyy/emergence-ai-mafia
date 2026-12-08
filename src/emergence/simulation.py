"""Bounded offline games. The engine remains responsible for all rule decisions."""

from dataclasses import dataclass, field
from random import Random

from emergence.config import GameConfig
from emergence.engine.game import GameEngine
from emergence.engine.models import GameResult, Phase, Role
from emergence.engine.night import NightAction
from emergence.engine.voting import Vote
from emergence.journal import Journal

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


def run_game(config: GameConfig, seed: int, *, journal: Journal | None = None) -> Report:
    game = build_game(config, seed)
    state = game.state
    players = state.players
    if journal is not None:
        journal.start(state)
    team = frozenset(p.player_id for p in state.living_mafia)
    bots = {
        pid: Bot(
            pid,
            player.role,
            Random(f"bot/{seed}/{player.name}"),
            team if pid in team else frozenset(),
        )
        for pid, player in players.items()
    }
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
            votes = [bots[p].vote(candidates) for p in living()]
            ballot = game.resolve_day_vote(votes)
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
            action = bots[pid].night(roster, config)
            if action is not None:
                actions.append(action)
        night = game.resolve_night(actions)
        if journal is not None:
            journal.night(state, actions, night)
        for action in actions:
            bot = bots[action.actor_id]
            if bot.role == Role.DOCTOR:
                bot.previous_guard = action.target_id
        for clue in night.investigations:
            bots[clue.detective_id].clues[clue.target_id] = clue.is_mafia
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
