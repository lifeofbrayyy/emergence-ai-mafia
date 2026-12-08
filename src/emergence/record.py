"""Record scripted games in new directories, or verify the original baseline."""

import argparse
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from emergence.config import GameConfig
from emergence.engine.models import GameResult
from emergence.journal import Journal
from emergence.replay import replay
from emergence.simulation import Report, run_game


def record(config: GameConfig, seed: int, directory: Path) -> Report:
    journal = Journal(directory, config, seed)
    report = run_game(config, seed, journal=journal)
    replay(directory)
    return report


def baseline(config: GameConfig) -> None:
    counts: Counter[GameResult] = Counter()
    cycles = 0
    for seed in range(1000):
        plain = run_game(config, seed)
        with TemporaryDirectory() as tmp:
            saved = record(config, seed, Path(tmp) / "game")
        if saved != plain:
            raise ValueError(f"Recording changed the report for seed {seed}")
        counts[saved.result] += 1
        cycles += saved.cycles
        if (seed + 1) % 100 == 0:
            print(f"Verified {seed + 1}/1000", flush=True)
    mean = f"{cycles / 1000:.2f}"
    print(
        f"Town {counts[GameResult.TOWN_WIN]} | Mafia {counts[GameResult.MAFIA_WIN]} | Mean cycles {mean}"
    )
    if counts[GameResult.TOWN_WIN] != 189 or counts[GameResult.MAFIA_WIN] != 811 or mean != "2.79":
        raise ValueError("Recorded and unrecorded games agree, but the original aggregate changed.")
    print("All reports match with recording on and off. Original aggregate reproduced.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--games", type=int, default=1)
    parser.add_argument(
        "--out", type=Path, help="New directory. Existing recordings are never overwritten."
    )
    parser.add_argument("--config", type=Path, default=Path("configs/game.default.json"))
    parser.add_argument(
        "--verify-baseline", action="store_true", help="Check seeds 0-999 using temporary files"
    )
    args = parser.parse_args()
    config = GameConfig.from_file(args.config)
    if args.verify_baseline:
        baseline(config)
        return
    if args.games < 1:
        parser.error("--games must be positive")
    root = args.out or Path("runs") / f"seed-{args.seed}-{uuid4().hex[:8]}"
    if root.exists():
        parser.error(f"{root} already exists. Choose a new folder.")
    if args.games > 1:
        root.mkdir(parents=True)
    for seed in range(args.seed, args.seed + args.games):
        directory = root if args.games == 1 else root / f"seed-{seed}"
        report = record(config, seed, directory)
        print(f"{directory} | {report.result.value} | {report.cycles} cycles")


if __name__ == "__main__":
    main()
