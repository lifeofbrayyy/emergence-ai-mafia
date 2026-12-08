from emergence.engine.models import GameResult, GameState


def determine_winner(state: GameState) -> GameResult | None:
    """Determine whether either faction has won."""

    mafia_count = len(state.living_mafia)
    town_count = len(state.living_town)

    if mafia_count == 0:
        return GameResult.TOWN_WIN

    if mafia_count >= town_count:
        return GameResult.MAFIA_WIN

    return None
