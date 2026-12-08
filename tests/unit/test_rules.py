from pathlib import Path

import pytest

from emergence.config import GameConfig
from emergence.engine.game import GameEngine
from emergence.engine.models import GameResult, Phase
from emergence.engine.rules import determine_winner


@pytest.fixture
def game() -> GameEngine:
    config = GameConfig.from_file(Path("configs/game.default.json"))

    names = [
        "Alice",
        "Victor",
        "Oliver",
        "Maya",
        "Henry",
        "Clara",
        "Felix",
        "Iris",
    ]

    personalities = [
        "analytical",
        "manipulative",
        "charismatic",
        "aggressive",
        "paranoid",
        "trusting",
        "reserved",
        "empathetic",
    ]

    return GameEngine(config, names, personalities, seed=42)


def test_no_initial_winner(game: GameEngine) -> None:
    assert determine_winner(game.state) is None


def test_eliminate_player(game: GameEngine) -> None:
    player = game.state.living_town[0]

    game.eliminate_player(player.player_id)

    assert not player.alive
    assert len(game.state.living_players) == 7


def test_town_wins(game: GameEngine) -> None:
    for player in game.state.living_mafia:
        game.eliminate_player(player.player_id)

    assert game.state.result == GameResult.TOWN_WIN
    assert game.state.phase == Phase.FINISHED
    assert game.state.is_finished


def test_mafia_wins_at_parity(game: GameEngine) -> None:
    for player in game.state.living_town[:4]:
        game.eliminate_player(player.player_id)

    assert len(game.state.living_town) == 2
    assert len(game.state.living_mafia) == 2
    assert game.state.result == GameResult.MAFIA_WIN
    assert game.state.phase == Phase.FINISHED


def test_game_continues_after_one_mafia_dies(game: GameEngine) -> None:
    player = game.state.living_mafia[0]

    game.eliminate_player(player.player_id)

    assert game.state.result is None
    assert not game.state.is_finished


def test_cannot_eliminate_dead_player(game: GameEngine) -> None:
    player = game.state.living_town[0]

    game.eliminate_player(player.player_id)

    with pytest.raises(ValueError, match="already been eliminated"):
        game.eliminate_player(player.player_id)


def test_cannot_eliminate_unknown_player(game: GameEngine) -> None:
    with pytest.raises(ValueError, match="Unknown player"):
        game.eliminate_player("player_99")


def test_cannot_eliminate_after_game_ends(game: GameEngine) -> None:
    for player in game.state.living_mafia:
        game.eliminate_player(player.player_id)

    survivor = game.state.living_town[0]

    with pytest.raises(ValueError, match="already ended"):
        game.eliminate_player(survivor.player_id)

    assert survivor.alive
