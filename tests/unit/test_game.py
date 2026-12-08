from pathlib import Path

import pytest

from emergence.config import GameConfig
from emergence.engine.game import GameEngine
from emergence.engine.models import Phase, Role

NAMES = [
    "Alice",
    "Victor",
    "Oliver",
    "Maya",
    "Henry",
    "Clara",
    "Felix",
    "Iris",
]

PERSONALITIES = [
    "analytical",
    "manipulative",
    "charismatic",
    "aggressive",
    "paranoid",
    "trusting",
    "reserved",
    "empathetic",
]


def create_game(seed: int = 42) -> GameEngine:
    config = GameConfig.from_file(Path("configs/game.default.json"))
    return GameEngine(config, NAMES, PERSONALITIES, seed)


def test_player_count() -> None:
    game = create_game()

    assert len(game.state.players) == 8


def test_role_distribution() -> None:
    game = create_game()

    roles = [p.role for p in game.state.players.values()]

    assert roles.count(Role.MAFIA) == 2
    assert roles.count(Role.DETECTIVE) == 1
    assert roles.count(Role.DOCTOR) == 1
    assert roles.count(Role.VILLAGER) == 4


def test_all_players_alive() -> None:
    game = create_game()

    assert len(game.state.living_players) == 8
    assert len(game.state.living_mafia) == 2
    assert len(game.state.living_town) == 6


def test_initial_phase() -> None:
    game = create_game()

    assert game.state.phase == Phase.DAY_DISCUSSION
    assert not game.state.is_finished


def test_seed_reproducibility() -> None:
    first = create_game(42)
    second = create_game(42)

    assert first.state == second.state


def test_duplicate_names_rejected() -> None:
    config = GameConfig.from_file(Path("configs/game.default.json"))

    with pytest.raises(ValueError, match="unique"):
        GameEngine(config, ["Alice"] * 8, PERSONALITIES, 42)
