"""Game-local knowledge. Only immutable Observation objects cross into a policy."""

from dataclasses import dataclass, field

from emergence.config import GameConfig
from emergence.engine.models import GameState, Phase, Role
from emergence.engine.night import NightAction, NightResult
from emergence.engine.voting import VoteResult


@dataclass(frozen=True, slots=True)
class Observation:
    actor: str
    name: str
    role: Role
    personality: str
    cycle: int
    phase: str
    roster: tuple[tuple[str, str], ...]
    living: tuple[str, ...]
    teammates: tuple[str, ...]
    action: str
    targets: tuple[str, ...]
    may_pass: bool
    public_history: tuple[str, ...]
    private_history: tuple[str, ...]
    investigations: tuple[tuple[str, bool], ...]
    previous_guard: str | None
    beliefs: tuple[tuple[str, float], ...]
    notes: tuple[str, ...]
    revision: int


@dataclass
class Personal:
    history: list[str] = field(default_factory=list)
    clues: dict[str, bool] = field(default_factory=dict)
    guard: str | None = None
    suspicions: dict[str, float] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


class Memories:
    """Trusted coordinator. Create one per game. Never pass this object to a model."""

    def __init__(self, state: GameState, config: GameConfig) -> None:
        self.state = state
        self.config = config
        self.public: list[str] = []
        self.personal = {pid: Personal() for pid in state.players}
        self.revision = 0

    def suspect(self, actor: str, target: str, probability: float) -> None:
        if target not in self.personal or actor == target or not 0 <= probability <= 1:
            raise ValueError("Invalid suspicion")
        self.personal[actor].suspicions[target] = probability

    def note(self, actor: str, text: str) -> None:
        if not text.strip() or len(text) > 500:
            raise ValueError("A note needs 1 to 500 characters")
        self.personal[actor].notes.append(text)

    def speech(self, actor: str, text: str, *, mafia_only: bool = False) -> None:
        state = self.state
        expected = Phase.NIGHT_DISCUSSION if mafia_only else Phase.DAY_DISCUSSION
        player = state.players[actor]
        if state.phase != expected or not player.alive or not text.strip():
            raise ValueError("Invalid speaker, phase or message")
        message = f"Cycle {state.cycle} | {player.name} said {text}"
        if mafia_only:
            if player.role != Role.MAFIA:
                raise ValueError("Private Mafia discussion")
            for member in state.living_mafia:
                self.personal[member.player_id].history.append(message)
        else:
            self.public.append(message)
        self.revision += 1

    def outcome(self, label: str, victim: str | None) -> None:
        if victim is None:
            self.public.append(f"{label} | No elimination")
            return
        player = self.state.players[victim]
        reveal = f" ({player.role.value})" if self.config.reveal_roles else ""
        self.public.append(f"{label} | Eliminated {player.name}{reveal}")

    def ballot(self, result: VoteResult) -> None:
        players = self.state.players
        label = f"Day {self.state.cycle}"
        if result.was_runoff:
            label += " runoff"
        for vote in result.votes:
            target = players[vote.target_id].name if vote.target_id is not None else "abstain"
            self.public.append(f"{label} | {players[vote.voter_id].name} voted {target}")
        if not result.runoff_candidates:
            self.outcome(label, result.eliminated_id)
        self.revision += 1

    def night(self, actions: list[NightAction], result: NightResult) -> None:
        label = f"Night {result.public.cycle}"
        for action in actions:
            own = self.personal[action.actor_id]
            target = action.target_id
            name = self.state.players[target].name if target is not None else "pass"
            own.history.append(f"{label} | My choice was {name}")
            if self.state.players[action.actor_id].role == Role.DOCTOR:
                own.guard = target
        for clue in result.investigations:
            own = self.personal[clue.detective_id]
            own.clues[clue.target_id] = clue.is_mafia
            finding = "Mafia" if clue.is_mafia else "non-Mafia"
            name = self.state.players[clue.target_id].name
            own.history.append(f"{label} | Investigation confirmed {name} is {finding}")
        self.outcome(label, result.public.eliminated_id)
        self.revision += 1

    def view(self, actor: str) -> Observation:
        state = self.state
        player = state.players[actor]
        if not player.alive or state.is_finished:
            raise ValueError("No active observation for an eliminated player or finished game")
        own = self.personal[actor]
        roster = tuple(
            sorted(((p.player_id, p.name) for p in state.players.values()), key=lambda row: row[1])
        )
        living = tuple(pid for pid, _ in roster if state.players[pid].alive)
        teammates = tuple(
            pid
            for pid, _ in roster
            if player.role == Role.MAFIA and pid != actor and state.players[pid].role == Role.MAFIA
        )
        others = tuple(pid for pid in living if pid != actor)
        targets: tuple[str, ...] = ()
        action = "wait"
        if state.phase == Phase.DAY_DISCUSSION:
            action = "speak"
        elif state.phase == Phase.DAY_VOTING:
            action = "vote"
            tied = state.runoff_candidates
            targets = tuple(pid for pid in others if not tied or pid in tied)
        elif state.phase == Phase.NIGHT_DISCUSSION and player.role == Role.MAFIA:
            action = "mafia_chat"
        elif state.phase == Phase.NIGHT_ACTIONS:
            if player.role == Role.MAFIA:
                action = "mafia_vote"
                targets = tuple(pid for pid in others if pid not in teammates)
            elif player.role == Role.DETECTIVE:
                action = "investigate"
                targets = others
            elif player.role == Role.DOCTOR:
                action = "protect"
                options = living if self.config.allow_self_protection else others
                targets = tuple(
                    pid
                    for pid in options
                    if self.config.allow_repeat_protection or pid != own.guard
                )
        return Observation(
            actor,
            player.name,
            player.role,
            str(getattr(player, "personality_id", "")),
            state.cycle,
            state.phase.value,
            roster,
            living,
            teammates,
            action,
            targets,
            action != "wait",
            tuple(self.public),
            tuple(own.history),
            tuple(sorted(own.clues.items())),
            own.guard,
            tuple(sorted(own.suspicions.items())),
            tuple(own.notes),
            self.revision,
        )
