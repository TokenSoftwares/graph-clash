"""Screen shake."""

from __future__ import annotations

import math
import random


class Camera:
    def __init__(self, settings=None):
        self.settings = settings
        self.intensity = 0.0
        self.time = 0.0
        self.offset = (0, 0)

    def shake(self, intensity: float) -> None:
        if self.settings is not None and not self.settings.screen_shake:
            return
        self.intensity = max(self.intensity, intensity)

    def update(self, dt: float) -> None:
        self.time += dt
        self.intensity = max(0.0, self.intensity - dt * 30.0)
        if self.intensity <= 0.01:
            self.offset = (0, 0)
            return
        i = self.intensity
        self.offset = (int(math.sin(self.time * 71) * i + random.uniform(-i, i) * 0.3),
                       int(math.cos(self.time * 53) * i + random.uniform(-i, i) * 0.3))
