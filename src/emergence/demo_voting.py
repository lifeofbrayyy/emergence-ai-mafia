"""Run with python -m emergence.demo_voting from the repository root."""

from pathlib import Path

from emergence.config import GameConfig
from emergence.engine.game import GameEngine
from emergence.engine.voting import Vote


def build_demo() -> GameEngine:
    return GameEngine(
        config=GameConfig.from_file(Path("configs/game.default.json")),
        names=["Alice", "Victor", "Oliver", "Maya", "Henry", "Clara", "Felix", "Iris"],
        personalities=[
            "trusting",
            "charismatic",
            "empathetic",
            "analytical",
            "manipulative",
            "aggressive",
            "paranoid",
            "reserved",
        ],
        seed=42,
    )


def main() -> None:
    game = build_demo()
    players = game.state.players
    a, b, c, d, *_ = players
    game.start_day_vote()
    for label, choices in [
        ("Day vote", {a: b, b: a}),
        ("Runoff", {a: b, b: a, c: a, d: a}),
    ]:
        outcome = game.resolve_day_vote(
            [Vote(pid, choices.get(pid)) for pid in players if players[pid].alive]
        )
        print(f"\\n{label}")
        for vote in outcome.votes:
            target = players[vote.target_id].name if vote.target_id is not None else "Abstain"
            print(f"{players[vote.voter_id].name} -> {target}")
        for pid, count in outcome.counts:
            print(f"{players[pid].name} received {count}")
        print("Abstentions", outcome.abstentions)
        if outcome.runoff_candidates:
            print("Runoff between", ", ".join(players[p].name for p in outcome.runoff_candidates))
        elif outcome.eliminated_id is not None:
            print("Eliminated", players[outcome.eliminated_id].name)
    print("Next phase", game.state.phase.value)


if __name__ == "__main__":
    main()
