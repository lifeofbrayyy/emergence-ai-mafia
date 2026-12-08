import random

from emergence.config import GameConfig
from emergence.engine.models import GameState, Phase, PlayerState, Role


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