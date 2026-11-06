"""Base class for screens (menus, battle, practice...)."""

from __future__ import annotations


class Scene:
    def __init__(self, app):
        self.app = app

    def on_enter(self) -> None:
        pass

    def handle_event(self, event) -> None:
        pass

    def update(self, dt: float) -> None:
        pass

    def draw(self, surf) -> None:
        pass
