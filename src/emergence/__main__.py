from pathlib import Path

from emergence.config import GameConfig
from emergence.engine.game import GameEngine


def main() -> None:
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

    game = GameEngine(config, names, personalities, seed=42)

    print("\nEMERGENCE | AI MAFIA")
    print("=" * 48)
    print(f"{'PLAYER':<14}{'ROLE':<16}{'PERSONALITY'}")
    print("-" * 48)

    for player in game.state.players.values():
        print(f"{player.name:<14}{player.role.value:<16}{player.personality_id}")

    print("=" * 48)
    print(f"Living Town:  {len(game.state.living_town)}")
    print(f"Living Mafia: {len(game.state.living_mafia)}")
    print(f"Phase:        {game.state.phase.value}")


if __name__ == "__main__":
    main()
