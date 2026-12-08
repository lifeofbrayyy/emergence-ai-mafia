"""Read a saved game offline. Public playback is the default."""

import argparse
import json
from pathlib import Path

from emergence.journal import Data, checksum, digest

FIELDS = {
    "GameStarted": {"players"},
    "RoleAssigned": {"role", "personality"},
    "DayStarted": set(),
    "VotesRevealed": {"votes", "runoff", "tied"},
    "DayResolved": {"eliminated", "role"},
    "NightStarted": set(),
    "NightAction": {"role", "target"},
    "InvestigationDelivered": {"target", "mafia"},
    "NightResolved": {"eliminated", "role"},
    "GameEnded": {"result"},
}
PRIVATE = {"RoleAssigned", "NightAction", "InvestigationDelivered"}


def replay(directory: Path, spectator: bool = False, through: int | None = None) -> list[str]:
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    if manifest["schema_version"] != 1 or manifest["status"] != "complete":
        raise ValueError("Incomplete recording or unsupported version")
    path = directory / "events.jsonl"
    metrics = json.loads((directory / "metrics.json").read_text(encoding="utf-8"))
    if (
        checksum(path) != manifest["events_sha256"]
        or digest(metrics) != manifest["metrics_hash"]
        or digest(manifest["config"]) != manifest["config_hash"]
    ):
        raise ValueError("Recording checksum mismatch")
    rows = path.read_text(encoding="utf-8").splitlines()
    if len(rows) != manifest["events"] or not rows:
        raise ValueError("Missing events")
    names: dict[str, str] = {}
    roles: dict[str, str] = {}
    alive: set[str] = set()
    lines: list[str] = []
    revision = cycle = 0
    for seq, raw in enumerate(rows, 1):
        event: Data = json.loads(raw)
        kind = event["event_type"]
        data = event["payload"]
        actor = event["actor_id"]
        private = kind in PRIVATE
        if (
            event["seq"] != seq
            or event["run_id"] != manifest["run_id"]
            or event["schema_version"] != 1
            or event["game_revision"] < revision
            or event["cycle"] < cycle
            or kind not in FIELDS
            or set(data) != FIELDS[kind]
            or event["visibility"] != ("actor" if private else "public")
            or event["recipient_ids"] != ([actor] if private else [])
            or (private and actor not in names)
            or (not private and actor is not None)
            or (kind == "GameStarted") != (seq == 1)
            or (kind == "GameEnded") != (seq == len(rows))
        ):
            raise ValueError(f"Invalid event {seq}")
        revision, cycle = event["game_revision"], event["cycle"]
        text = ""
        if kind == "GameStarted":
            names = data["players"]
            alive = set(names)
            text = "Players | " + ", ".join(sorted(names.values()))
        elif kind == "RoleAssigned":
            roles[actor] = data["role"]
            text = f"Private | {names[actor]} is {roles[actor]}"
        elif kind == "DayStarted":
            text = f"DAY {cycle} | {len(alive)} alive"
        elif kind == "VotesRevealed":
            if set(data["votes"]) != alive:
                raise ValueError("Incomplete ballot")
            text = "Runoff votes" if data["runoff"] else "Votes"
            for voter, target in data["votes"].items():
                choice = names[target] if target is not None else "abstain"
                text += f"\n      {names[voter]} -> {choice}"
            if data["tied"]:
                text += "\n      Runoff | " + ", ".join(names[p] for p in data["tied"])
        elif kind in ("DayResolved", "NightResolved"):
            pid = data["eliminated"]
            text = "No elimination."
            if pid is not None:
                alive.remove(pid)
                text = f"Eliminated {names[pid]}"
                if manifest["config"]["reveal_roles"] and data["role"] is not None:
                    text += f" ({data['role']})"
        elif kind == "NightStarted":
            text = f"NIGHT {cycle}"
        elif kind == "NightAction":
            choice = names[data["target"]] if data["target"] is not None else "pass"
            text = f"Private | {names[actor]} ({data['role']}) -> {choice}"
        elif kind == "InvestigationDelivered":
            finding = "Mafia" if data["mafia"] else "non-Mafia"
            text = f"Private | {names[actor]} learned {names[data['target']]} is {finding}"
        elif kind == "GameEnded":
            result = data["result"]
            final = {"alive": sorted(alive), "roles": roles, "cycle": cycle, "result": result}
            if digest(final) != manifest["final_hash"] or metrics["result"] != result:
                raise ValueError("Reconstructed outcome differs from engine")
            text = f"GAME OVER | {result} | Cycle {cycle}\nSurvivors | "
            text += ", ".join(sorted(names[p] for p in alive))
        if (spectator or not private) and (through is None or seq <= through):
            lines.append(f"[{seq}] {text}")
    return lines


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--spectator", action="store_true", help="Reveal roles and private actions")
    parser.add_argument("--through", type=int, help="Stop display at this event number")
    args = parser.parse_args()
    try:
        print("\n".join(replay(args.directory, args.spectator, args.through)))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        parser.error(f"Cannot replay recording: {exc}")


if __name__ == "__main__":
    main()
