"""Version 1 local spectator records. Raw files contain hidden information."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from emergence.config import GameConfig
from emergence.engine.models import GameState
from emergence.engine.night import NightAction, NightResult
from emergence.engine.voting import VoteResult

Data = dict[str, Any]


def encode(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value: object) -> str:
    return hashlib.sha256(encode(value).encode()).hexdigest()


def checksum(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path: Path, data: Data) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf-8")
    tmp.replace(path)


class Journal:
    def __init__(self, directory: Path, config: GameConfig, seed: int) -> None:
        directory.mkdir(parents=True, exist_ok=False)
        self.directory = directory
        self.path = directory / "events.jsonl"
        self.run_id = uuid4().hex
        self.seq = 0
        self.revision = 0
        self.reveal = config.reveal_roles
        rules = config.model_dump(mode="json")
        self.manifest: Data = {
            "schema_version": 1,
            "run_id": self.run_id,
            "seed": seed,
            "policy": "scripted-v1",
            "config": rules,
            "config_hash": digest(rules),
            "status": "incomplete",
        }
        save(directory / "manifest.json", self.manifest)
        self.usage: dict[str, object] = {}

    def emit(
        self,
        kind: str,
        cycle: int,
        phase: str,
        payload: Data,
        visibility: str = "public",
        actor: str | None = None,
    ) -> None:
        self.seq += 1
        event = {
            "schema_version": 1,
            "run_id": self.run_id,
            "seq": self.seq,
            "game_revision": self.revision,
            "cycle": cycle,
            "phase": phase,
            "event_type": kind,
            "visibility": visibility,
            "actor_id": actor,
            "recipient_ids": [actor] if visibility == "actor" else [],
            "timestamp": datetime.now(UTC).isoformat(),
            "payload": payload,
        }
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(encode(event) + "\n")

    def start(self, state: GameState) -> None:
        roster = {pid: p.name for pid, p in state.players.items()}
        self.emit("GameStarted", 1, "initialization", {"players": roster})
        for pid, p in state.players.items():
            self.emit(
                "RoleAssigned",
                1,
                "initialization",
                {"role": p.role.value, "personality": getattr(p, "personality_id", None)},
                "actor",
                pid,
            )

    def day(self, cycle: int) -> None:
        self.revision += 1
        self.emit("DayStarted", cycle, "day_discussion", {})

    def ballot(self, state: GameState, result: VoteResult) -> None:
        self.revision += 1
        cycle = state.cycle
        votes = {v.voter_id: v.target_id for v in result.votes}
        self.emit(
            "VotesRevealed",
            cycle,
            "day_voting",
            {"votes": votes, "runoff": result.was_runoff, "tied": list(result.runoff_candidates)},
        )
        if not result.runoff_candidates:
            pid = result.eliminated_id
            role = state.players[pid].role.value if pid is not None and self.reveal else None
            self.emit("DayResolved", cycle, "day_voting", {"eliminated": pid, "role": role})

    def night(self, state: GameState, actions: list[NightAction], result: NightResult) -> None:
        self.revision += 1
        cycle = result.public.cycle
        self.emit("NightStarted", cycle, "night_discussion", {})
        for action in actions:
            pid = action.actor_id
            self.emit(
                "NightAction",
                cycle,
                "night_actions",
                {"role": state.players[pid].role.value, "target": action.target_id},
                "actor",
                pid,
            )
        for clue in result.investigations:
            self.emit(
                "InvestigationDelivered",
                cycle,
                "night_actions",
                {"target": clue.target_id, "mafia": clue.is_mafia},
                "actor",
                clue.detective_id,
            )
        role = result.public.revealed_role
        self.emit(
            "NightResolved",
            cycle,
            "night_actions",
            {"eliminated": result.public.eliminated_id, "role": role.value if role else None},
        )

    def finish(self, state: GameState) -> None:
        if state.result is None:
            raise ValueError("Cannot finalize a running game")
        self.revision += 1
        result = state.result.value
        self.emit("GameEnded", state.cycle, "finished", {"result": result})
        final = {
            "alive": sorted(p.player_id for p in state.living_players),
            "roles": {pid: p.role.value for pid, p in state.players.items()},
            "cycle": state.cycle,
            "result": result,
        }
        metrics: dict[str, object] = {
            "result": result,
            "cycles": state.cycle,
            "survivors": len(state.living_players),
            "api_calls": 0,
            "cost_usd": 0,
        }
        metrics.update(self.usage)
        save(self.directory / "metrics.json", metrics)
        self.manifest.update(
            status="complete",
            events=self.seq,
            events_sha256=checksum(self.path),
            final_hash=digest(final),
            metrics_hash=digest(metrics),
        )
        save(self.directory / "manifest.json", self.manifest)
