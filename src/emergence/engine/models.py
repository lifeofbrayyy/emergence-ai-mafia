
from dataclasses import dataclass
from enum import Enum


class Faction(str, Enum):
    TOWN = "town"
    MAFIA = "mafia"


class Role(str, Enum):
    MAFIA = "mafia"
    DETECTIVE = "detective"
    DOCTOR = "doctor"
    VILLAGER = "villager"

    @property
    def faction(self) -> Faction:
        if self == Role.MAFIA:
            return Faction.MAFIA

        return Faction.TOWN


class Phase(str, Enum):
    INITIALIZATION = "initialization"
    DAY_DISCUSSION = "day_discussion"
    DAY_VOTING = "day_voting"
    NIGHT_DISCUSSION = "night_discussion"
    NIGHT_ACTIONS = "night_actions"
    FINISHED = "finished"


class GameResult(str, Enum):
    TOWN_WIN = "town_win"
    MAFIA_WIN = "mafia_win"
    DRAW = "draw"
    ABORTED = "aborted"


@dataclass
class PlayerState:
    player_id: str
    name: str
    personality_id: str
    role: Role
    alive: bool = True

    @property
    def faction(self) -> Faction:
        return self.role.faction


@dataclass
class GameState:
    players: dict[str, PlayerState]
    phase: Phase = Phase.INITIALIZATION
    cycle: int = 1
    result: GameResult | None = None

    @property
    def living_players(self) -> list[PlayerState]:
        return [
            player
            for player in self.players.values()
            if player.alive
        ]

    @property
    def living_mafia(self) -> list[PlayerState]:
        return [
            player
            for player in self.living_players
            if player.faction == Faction.MAFIA
        ]

    @property
    def living_town(self) -> list[PlayerState]:
        return [
            player
            for player in self.living_players
            if player.faction == Faction.TOWN
        ]

    @property
    def is_finished(self) -> bool:
        return self.result is not None