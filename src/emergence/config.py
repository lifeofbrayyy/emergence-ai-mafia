from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator


class GameConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    mafia: int = Field(ge=1)
    detectives: int = Field(ge=0, le=1)
    doctors: int = Field(ge=0, le=1)
    villagers: int = Field(ge=0)

    max_cycles: int = Field(ge=1)
    reveal_roles: bool
    allow_self_protection: bool
    allow_repeat_protection: bool

    @property
    def player_count(self) -> int:
        return self.mafia + self.detectives + self.doctors + self.villagers

    @model_validator(mode="after")
    def validate_balance(self) -> "GameConfig":
        town_count = self.player_count - self.mafia

        if self.mafia >= town_count:
            raise ValueError("Mafia cannot start at or above parity.")

        return self

    @classmethod
    def from_file(cls, path: Path) -> "GameConfig":
        return cls.model_validate_json(
            path.read_text(encoding="utf-8-sig")
        )