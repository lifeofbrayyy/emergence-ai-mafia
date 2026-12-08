import random

from emergence.config import GameConfig
from emergence.engine.models import GameResult, GameState, Phase, PlayerState, Role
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
