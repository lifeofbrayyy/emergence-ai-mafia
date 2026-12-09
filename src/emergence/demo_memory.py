"""Developer inspection of one player's actual decision snapshots."""

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from emergence.config import GameConfig
from emergence.perspectives import Observation
from emergence.simulation import run_game


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--player", default="Alice", help="Player name or ID")
    parser.add_argument("--cycle", type=int)
    parser.add_argument("--config", type=Path, default=Path("configs/game.default.json"))
    args = parser.parse_args()
    found = False

    def show(view: Observation) -> None:
        nonlocal found
        if args.player.casefold() not in (view.name.casefold(), view.actor.casefold()):
            return
        if args.cycle is not None and view.cycle != args.cycle:
            return
        found = True
        print(json.dumps(asdict(view), indent=2))

    run_game(GameConfig.from_file(args.config), args.seed, observe=show)
    if not found:
        parser.error("No matching active snapshots. Check the player or try an earlier cycle.")


if __name__ == "__main__":
    main()
