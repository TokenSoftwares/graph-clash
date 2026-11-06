"""Match configuration produced by the player setup screen."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from . import config


@dataclass
class ParticipantConfig:
    name: str
    color: tuple
    is_bot: bool = False


@dataclass
class MatchConfig:
    participants: list = field(default_factory=list)
    map_key: str = "classic"          # classic | mountain | chaos | random
    format: str = "rounds3"           # key in turn_manager.MATCH_FORMATS
    ai_difficulty: str = "Medium"
    preview: str = "Full"             # Full | Partial | Off
    turn_timer: int = 0               # seconds, 0 = off
    randomize: bool = True            # random obstacle layouts each round
    seed: Optional[int] = None

    @staticmethod
    def default() -> "MatchConfig":
        colors = config.PLAYER_COLORS
        return MatchConfig(participants=[
            ParticipantConfig("Player 1", colors[0][1]),
            ParticipantConfig("Player 2", colors[1][1]),
        ])
