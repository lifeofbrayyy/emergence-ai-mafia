"""Run a single offline game or summarize consecutive seeds."""

import argparse
from collections import Counter
from pathlib import Path

from emergence.config import GameConfig
from emergence.engine.models import GameResult
from emergence.simulation import run_game


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42, help="First seed (default 42)")
    parser.add_argument("--games", type=int, default=1)
    parser.add_argument("--config", type=Path, default=Path("configs/game.default.json"))
    args = parser.parse_args()
    if args.games < 1:
        parser.error("--games must be positive")
    config = GameConfig.from_file(args.config)
    if args.games == 1:
        print("\n".join(run_game(config, args.seed).transcript))
        return
    counts: Counter[GameResult] = Counter()
    cycles = 0
    for seed in range(args.seed, args.seed + args.games):
        try:
            report = run_game(config, seed)
        except Exception as exc:
            raise RuntimeError(f"Batch stopped at seed {seed}") from exc
        counts[report.result] += 1
        cycles += report.cycles
    print(f"Scripted games | {args.games} | Seeds {args.seed} through {args.seed + args.games - 1}")
    for result in GameResult:
        n = counts[result]
        print(f"{result.value:16} {n:6}  {n / args.games:7.2%}")
    print(f"Mean cycles | {cycles / args.games:.2f}")


if __name__ == "__main__":
    main()
