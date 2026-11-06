"""Turn order within a round, and round/match scoring."""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Optional


class TurnManager:
    """Cycles through living players in seat order, starting with a random one."""

    def __init__(self, players: list, rng: Optional[random.Random] = None):
        self.players = players
        self.rng = rng or random.Random()
        self.current_index = -1
        self.turn_number = 0

    def alive(self) -> list:
        return [p for p in self.players if p.alive]

    @property
    def current(self):
        if 0 <= self.current_index < len(self.players):
            return self.players[self.current_index]
        return None

    def start(self):
        alive = self.alive()
        if not alive:
            return None
        first = self.rng.choice(alive)
        self.current_index = self.players.index(first)
        self.turn_number = 1
        return first

    def advance(self):
        """Move to the next living player, skipping eliminated ones."""
        n = len(self.players)
        for step in range(1, n + 1):
            idx = (self.current_index + step) % n
            if self.players[idx].alive:
                self.current_index = idx
                self.turn_number += 1
                return self.players[idx]
        return None

    def round_over(self) -> bool:
        return len(self.alive()) <= 1

    def round_winner(self):
        alive = self.alive()
        return alive[0] if len(alive) == 1 else None

    def hp_leader(self):
        """Surviving player with strictly the most HP, or None on a tie."""
        alive = sorted(self.alive(), key=lambda p: -p.hp)
        if len(alive) == 1 or (len(alive) > 1 and alive[0].hp > alive[1].hp):
            return alive[0]
        return None


@dataclass(frozen=True)
class MatchFormat:
    key: str
    label: str
    max_rounds: int
    target_wins: Optional[int]  # None = fixed length (play every round unless decided early)
    rules: str


MATCH_FORMATS = (
    MatchFormat("single", "Single round", 1, None, "One round. Ties are broken by match stats."),
    MatchFormat("rounds3", "3 Rounds", 3, None,
                "Exactly 3 rounds (ends early once nobody can catch up). Most round wins is champion."),
    MatchFormat("rounds5", "5 Rounds", 5, None,
                "Exactly 5 rounds (ends early once nobody can catch up). Most round wins is champion."),
    MatchFormat("first2", "First to 2 wins", 5, 2,
                "First player to win 2 rounds is champion. Stops after 5 rounds at most."),
)
FORMATS_BY_KEY = {f.key: f for f in MATCH_FORMATS}
DEFAULT_FORMAT = "rounds3"
TIEBREAK_RULE = "Ties: most damage dealt, then most KOs, then most direct hits."
_TIEBREAK_STATS = (("round wins", None), ("damage dealt", "damage_dealt"), ("KOs", "kills"),
                   ("direct hits", "hits"))


def get_format(key) -> MatchFormat:
    return FORMATS_BY_KEY.get(key, FORMATS_BY_KEY[DEFAULT_FORMAT])


@dataclass
class MatchState:
    """Round wins across a match, for one of the fixed-length ``MATCH_FORMATS``."""

    format_key: str
    player_ids: list
    wins: dict = field(default_factory=dict)
    round_number: int = 0
    round_winners: list = field(default_factory=list)

    def __post_init__(self):
        self.format = get_format(self.format_key)
        self.format_key = self.format.key
        for pid in self.player_ids:
            self.wins.setdefault(pid, 0)

    @property
    def max_rounds(self) -> int:
        return self.format.max_rounds

    @property
    def target_wins(self) -> Optional[int]:
        return self.format.target_wins

    @property
    def is_final_round(self) -> bool:
        return self.round_number >= self.max_rounds

    def start_round(self) -> int:
        self.round_number += 1
        return self.round_number

    def record_round(self, winner_id: Optional[int]) -> None:
        self.round_winners.append(winner_id)
        if winner_id is not None:
            self.wins[winner_id] = self.wins.get(winner_id, 0) + 1

    def leaders(self) -> list:
        best = max(self.wins.values()) if self.wins else 0
        return [pid for pid, w in self.wins.items() if w == best]

    def is_over(self) -> bool:
        if self.round_number >= self.max_rounds:
            return True
        if self.target_wins is not None and any(w >= self.target_wins for w in self.wins.values()):
            return True
        # Decided early: the leader's lead can't be caught in the rounds that remain.
        ranked = sorted(self.wins.values(), reverse=True)
        lead = ranked[0] - (ranked[1] if len(ranked) > 1 else 0)
        return lead > self.max_rounds - self.round_number

    def standing_key(self, player) -> tuple:
        return (self.wins.get(player.id, 0),) + tuple(getattr(player, attr) for _, attr in _TIEBREAK_STATS[1:])

    def standings(self, players) -> list:
        """Players ranked by round wins, then the tiebreak statistics (seat order last)."""
        return sorted(players, key=lambda p: tuple(-v for v in self.standing_key(p)))

    def champion(self, players) -> Optional[int]:
        """Winner id once the match is over; None only on a complete tie in every statistic."""
        if not self.is_over() or not players:
            return None
        ranked = self.standings(players)
        if len(ranked) > 1 and self.standing_key(ranked[0]) == self.standing_key(ranked[1]):
            return None
        return ranked[0].id

    def decided_by(self, players) -> Optional[str]:
        """Which statistic separated the champion from the runner-up (None if round wins did)."""
        ranked = self.standings(players)
        if len(ranked) < 2:
            return None
        a, b = self.standing_key(ranked[0]), self.standing_key(ranked[1])
        for (name, _), va, vb in zip(_TIEBREAK_STATS, a, b):
            if va != vb:
                return None if name == "round wins" else f"{name} ({va} vs {vb})"
        return None
