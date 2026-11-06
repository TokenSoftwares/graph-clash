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


@dataclass
class MatchState:
    """Round wins across a match. ``rounds_total`` is 'best of N'."""

    rounds_total: int
    player_ids: list
    wins: dict = field(default_factory=dict)
    round_number: int = 0
    round_winners: list = field(default_factory=list)

    def __post_init__(self):
        self.rounds_total = max(1, int(self.rounds_total))
        for pid in self.player_ids:
            self.wins.setdefault(pid, 0)

    @property
    def target_wins(self) -> int:
        return self.rounds_total // 2 + 1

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
        if any(w >= self.target_wins for w in self.wins.values()):
            return True
        if self.round_number >= self.rounds_total:
            leaders = self.leaders()
            return len(leaders) == 1 and self.wins[leaders[0]] > 0
        return False

    def is_sudden_death(self) -> bool:
        return self.round_number > self.rounds_total

    def champion(self) -> Optional[int]:
        if not self.is_over():
            return None
        leaders = self.leaders()
        return leaders[0] if len(leaders) == 1 else None
