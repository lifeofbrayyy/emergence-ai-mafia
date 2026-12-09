"""One selected player, offline by default. Decisions are private spectator data."""

import argparse
import json
from dataclasses import asdict
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import uuid4

from emergence.config import GameConfig
from emergence.gemini_policy import (
    INPUT_RATE,
    MODEL,
    OUTPUT_RATE,
    Budget,
    Data,
    answer,
    key_from_environment,
    post,
    request_for,
    validate,
)
from emergence.journal import Journal, save
from emergence.perspectives import Observation
from emergence.replay import replay
from emergence.simulation import run_game


class Pilot:
    def __init__(
        self, player: str, live: bool, whole_game: bool, budget: Budget, journal: Journal
    ) -> None:
        self.player = player.casefold()
        self.live = live
        self.whole_game = whole_game
        self.budget = budget
        self.journal = journal
        self.decisions = 0
        self.key = key_from_environment() if live else ""

    def audit(self, event: Data) -> None:
        with (self.journal.directory / "decisions.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(event) + "\n")
        self.journal.usage.update(
            api_calls=self.budget.calls,
            cost_usd=float(self.budget.estimated),
            input_tokens=self.budget.inputs,
            output_tokens=self.budget.outputs,
            unresolved_reservation_usd=str(self.budget.pending),
            cost_basis="standard list estimate",
        )
        save(self.journal.directory / "usage.json", self.journal.usage)

    def choose(self, view: Observation) -> tuple[bool, str | None]:
        matches = [
            pid for pid, name in view.roster if self.player in (pid.casefold(), name.casefold())
        ]
        if len(matches) != 1:
            raise ValueError("Choose exactly one player by name or ID.")
        if matches[0] != view.actor:
            return False, None
        if view.action == "wait" or (self.decisions and not self.whole_game):
            return False, None
        request = request_for(view)
        body = json.dumps(request, separators=(",", ":")).encode()
        context = {
            "actor": view.actor,
            "cycle": view.cycle,
            "phase": view.phase,
            "revision": view.revision,
        }
        if self.live:
            self.budget.reserve(body)
            self.audit({**context, "status": "dispatch_reserved"})
            data = post(body, self.key)
            self.budget.settle(data["usageMetadata"])
            self.audit(
                {
                    **context,
                    "status": "usage",
                    "version": data.get("modelVersion"),
                    "usage": data["usageMetadata"],
                }
            )
            text = answer(data)
        else:
            if self.decisions == 0:
                print("OFFLINE | First request preview (private)")
                print(json.dumps(request, indent=2))
            text = json.dumps(
                {
                    "action": view.action,
                    "target": view.targets[0] if view.targets else "PASS",
                    "explanation": "Offline test. Select the first legal target, otherwise pass.",
                    "confidence": 0.0,
                }
            )
        choice = validate(view, text)
        self.decisions += 1
        self.audit({**context, "status": "validated", "choice": asdict(choice)})
        print("PRIVATE |", view.name, json.dumps(asdict(choice)))
        return True, choice.target


def dollars(text: str) -> Decimal:
    try:
        return Decimal(text)
    except InvalidOperation as exc:
        raise argparse.ArgumentTypeError("Use a dollar amount such as 0.01") from exc


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--player", default="Alice", help="Name or player ID")
    parser.add_argument("--live", action="store_true", help="Send private observations to Google")
    parser.add_argument(
        "--whole-game", action="store_true", help="Control this player beyond the opening vote"
    )
    parser.add_argument("--budget-usd", type=dollars, default=Decimal("0.01"))
    parser.add_argument("--max-calls", type=int, default=1)
    args = parser.parse_args()
    if not args.budget_usd.is_finite() or args.budget_usd < 0 or args.max_calls < 1:
        parser.error("Provide a finite nonnegative budget and a positive call limit")
    config = GameConfig.from_file(Path("configs/game.default.json"))
    directory = Path("runs") / f"pilot-{args.seed}-{uuid4().hex[:8]}"
    journal = Journal(directory, config, args.seed)
    budget = Budget(args.budget_usd, args.max_calls)
    journal.manifest.update(
        policy="gemini-pilot" if args.live else "offline-pilot",
        player=args.player,
        whole_game=args.whole_game,
        model=MODEL if args.live else None,
        budget_usd=str(budget.limit),
        max_calls=budget.max_calls,
        rates_per_million=[str(INPUT_RATE), str(OUTPUT_RATE)],
        pricing_checked="2026-12-08",
    )
    save(directory / "manifest.json", journal.manifest)
    print("Private recording", directory, flush=True)
    print(
        "LIVE Gemini" if args.live else "OFFLINE mock",
        "| Whole game" if args.whole_game else "| Opening vote only, then scripted",
    )
    try:
        pilot = Pilot(args.player, args.live, args.whole_game, budget, journal)
        report = run_game(config, args.seed, journal=journal, override=pilot.choose)
        if not pilot.decisions:
            raise ValueError("No matching player. Check --player.")
        replay(directory)
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        AttributeError,
        RuntimeError,
    ) as exc:
        journal.manifest.update(status="aborted", unresolved_reservation_usd=str(budget.pending))
        save(directory / "manifest.json", journal.manifest)
        print(
            "Stopped. No retry. Estimated USD", budget.estimated, "Unresolved USD", budget.pending
        )
        if isinstance(exc, ValueError) and not isinstance(
            exc, (UnicodeError, json.JSONDecodeError)
        ):
            parser.error(str(exc))
        parser.error(f"{type(exc).__name__} during pilot. Check connection and response format.")
    print("\n".join(report.transcript))
    print(f"Calls {budget.calls} | Standard price estimate ${budget.estimated:.7f}")
    print(f"Replay with python -m emergence.replay {directory} --spectator")


if __name__ == "__main__":
    main()
