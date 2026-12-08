import random

from emergence.config import GameConfig
from emergence.engine.models import GameResult, GameState, Phase, PlayerState, Role
from emergence.engine.night import NightAction, NightResult, plan_night
from emergence.engine.rules import determine_winner
from emergence.engine.voting import Vote, VoteResult, tally


class GameEngine:
    def __init__(
        self,
        config: GameConfig,
        names: list[str],
        personalities: list[str],
        seed: int,
    ) -> None:
        self.config = config
        self.seed = seed

        self.state = self._initialize_game(names, personalities)

        self._night_config = config
        self._night_seed = int(seed) if seed is not None else 0
        self._previous_guards: dict[str, str] = {}
        self._mafia_chat: dict[str, str | None] = {}
        self._night_roles: dict[str, Role] = {}

    def _initialize_game(
        self,
        names: list[str],
        personalities: list[str],
    ) -> GameState:
        if len(names) != self.config.player_count:
            raise ValueError("Player count does not match configuration.")

        if len(personalities) != len(names):
            raise ValueError("Each player needs a personality.")

        if len(set(names)) != len(names):
            raise ValueError("Player names must be unique.")

        roles = (
            [Role.MAFIA] * self.config.mafia
            + [Role.DETECTIVE] * self.config.detectives
            + [Role.DOCTOR] * self.config.doctors
            + [Role.VILLAGER] * self.config.villagers
        )

        role_rng = random.Random(f"{self.seed}:roles")
        personality_rng = random.Random(f"{self.seed}:personalities")

        shuffled_personalities = personalities.copy()

        role_rng.shuffle(roles)
        personality_rng.shuffle(shuffled_personalities)

        players: dict[str, PlayerState] = {}

        for index, name in enumerate(names):
            player_id = f"player_{index + 1:02d}"

            players[player_id] = PlayerState(
                player_id=player_id,
                name=name,
                personality_id=shuffled_personalities[index],
                role=roles[index],
            )

        return GameState(
            players=players,
            phase=Phase.DAY_DISCUSSION,
        )

    def eliminate_player(self, player_id: str) -> None:
        """Eliminate a living player and evaluate victory conditions."""

        if self.state.is_finished:
            raise ValueError("The game has already ended.")

        if player_id not in self.state.players:
            raise ValueError(f"Unknown player: {player_id}")

        player = self.state.players[player_id]

        if not player.alive:
            raise ValueError(f"{player.name} has already been eliminated.")

        player.alive = False

        self._check_victory()

    def _check_victory(self) -> None:
        """Check whether the game should end."""

        result = determine_winner(self.state)

        if result is not None:
            self._end_game(result)

    def _end_game(self, result: GameResult) -> None:
        """Transition the game into its terminal state."""

        self.state.result = result
        self.state.phase = Phase.FINISHED

    def start_day_vote(self) -> None:
        if self.state.phase != Phase.DAY_DISCUSSION or self.state.is_finished:
            raise ValueError("Voting must start during daytime discussion.")
        self.state.runoff_candidates = ()
        self.state.phase = Phase.DAY_VOTING

    def resolve_day_vote(self, votes: list[Vote]) -> VoteResult:
        """Validate the whole round before applying any changes."""
        if self.state.phase != Phase.DAY_VOTING or self.state.is_finished:
            raise ValueError("No daytime vote is open.")
        result = tally(
            votes,
            frozenset(p.player_id for p in self.state.living_players),
            self.state.runoff_candidates,
        )
        if result.eliminated_id is not None:
            self.eliminate_player(result.eliminated_id)
        self.state.runoff_candidates = result.runoff_candidates
        if not result.runoff_candidates and not self.state.is_finished:
            self.state.phase = Phase.NIGHT_DISCUSSION
        return result

    def _require_night_phase(self, phase: Phase) -> None:
        if self.state.is_finished or self.state.phase != phase:
            raise ValueError("Wrong phase for this night operation.")

    def mafia_message(self, actor_id: str, message: str | None) -> None:
        """One optional private contribution per living Mafia member. None passes."""
        self._require_night_phase(Phase.NIGHT_DISCUSSION)
        if actor_id not in {p.player_id for p in self.state.living_mafia}:
            raise ValueError("Only living Mafia can contribute.")
        if actor_id in self._mafia_chat:
            raise ValueError("Already contributed this night.")
        if message is not None and (not isinstance(message, str) or not message.strip()):
            raise ValueError("Provide text or pass with None.")
        self._mafia_chat[actor_id] = message

    def mafia_messages_for(self, player_id: str) -> tuple[tuple[str, str], ...]:
        if self.state.phase not in (Phase.NIGHT_DISCUSSION, Phase.NIGHT_ACTIONS):
            raise ValueError("No active night.")
        if player_id not in {p.player_id for p in self.state.living_mafia}:
            raise ValueError("Private Mafia discussion.")
        return tuple((p, text) for p, text in self._mafia_chat.items() if text is not None)

    def start_night_actions(self) -> None:
        """Close discussion. Unused speaking opportunities count as passes."""
        self._require_night_phase(Phase.NIGHT_DISCUSSION)
        self._night_roles = {p.player_id: p.role for p in self.state.living_players}
        self.state.phase = Phase.NIGHT_ACTIONS

    def resolve_night(self, actions: list[NightAction]) -> NightResult:
        self._require_night_phase(Phase.NIGHT_ACTIONS)
        if self._night_roles != {p.player_id: p.role for p in self.state.living_players}:
            raise ValueError("Roster changed after night actions opened.")
        result, guards = plan_night(
            self._night_roles,
            actions,
            self._previous_guards,
            self._night_config,
            self._night_seed,
            self.state.cycle,
        )
        victim = result.public.eliminated_id
        if victim is not None:
            self.eliminate_player(victim)
        else:
            self._check_victory()
        self._previous_guards = guards
        self._mafia_chat.clear()
        self._night_roles.clear()
        if not self.state.is_finished:
            if self.state.cycle >= self._night_config.max_cycles:
                self._end_game(GameResult.DRAW)
            else:
                self.state.cycle += 1
                self.state.phase = Phase.DAY_DISCUSSION
        return result
