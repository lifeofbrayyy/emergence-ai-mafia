"""Offline night rules. Only PublicNight may be broadcast to all players."""

import random
from collections import Counter
from dataclasses import dataclass

from emergence.config import GameConfig
from emergence.engine.models import Role


@dataclass(frozen=True, slots=True)
class NightAction:
    actor_id: str
    target_id: str | None  # Explicit pass. The engine derives the action from the role.


@dataclass(frozen=True, slots=True)
class PublicNight:
    cycle: int
    eliminated_id: str | None
    revealed_role: Role | None


@dataclass(frozen=True, slots=True)
class Investigation:
    detective_id: str
    target_id: str
    is_mafia: bool


@dataclass(frozen=True, slots=True)
class NightResult:
    """Keep clues private. Broadcast only the public field."""

    public: PublicNight
    investigations: tuple[Investigation, ...]

    def clue_for(self, player_id: str) -> Investigation | None:
        return next((c for c in self.investigations if c.detective_id == player_id), None)


def plan_night(
    roles: dict[str, Role],
    actions: list[NightAction],
    previous: dict[str, str],
    config: GameConfig,
    seed: int,
    cycle: int,
) -> tuple[NightResult, dict[str, str]]:
    """Check the entire batch without changing the engine or advancing its RNG."""
    required = {p for p, r in roles.items() if r in (Role.MAFIA, Role.DOCTOR, Role.DETECTIVE)}
    seen: set[str] = set()
    votes: Counter[str] = Counter()
    guards: dict[str, str] = {}
    checks: dict[str, str] = {}
    for action in actions:
        if not isinstance(action, NightAction):
            raise ValueError("Expected NightAction.")
        actor, target = action.actor_id, action.target_id
        if not isinstance(actor, str) or actor not in required or actor in seen:
            raise ValueError("Unknown, ineligible or duplicate night actor.")
        seen.add(actor)
        if target is None:
            continue
        if not isinstance(target, str) or target not in roles:
            raise ValueError("Target must be alive.")
        if roles[actor] == Role.MAFIA:
            if roles[target] == Role.MAFIA:
                raise ValueError("Mafia cannot target Mafia.")
            votes[target] += 1
        elif roles[actor] == Role.DOCTOR:
            if actor == target and not config.allow_self_protection:
                raise ValueError("Self-protection is disabled.")
            if previous.get(actor) == target and not config.allow_repeat_protection:
                raise ValueError("Consecutive protection is disabled.")
            guards[actor] = target
        else:
            if actor == target:
                raise ValueError("Detectives cannot investigate themselves.")
            checks[actor] = target
    if seen != required:
        raise ValueError("Every living special role must act or explicitly pass.")
    victim = None
    if votes:
        high = max(votes.values())
        tied = sorted(p for p, count in votes.items() if count == high)
        chosen = random.Random(f"mafia/{seed}/{cycle}").choice(tied)
        if chosen not in guards.values():
            victim = chosen
    clues = tuple(
        Investigation(actor, target, roles[target] == Role.MAFIA)
        for actor, target in sorted(checks.items())
        if actor != victim
    )
    reveal = roles[victim] if victim is not None and config.reveal_roles else None
    return NightResult(PublicNight(cycle, victim, reveal), clues), guards
