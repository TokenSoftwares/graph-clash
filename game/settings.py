"""User settings persisted to ~/.graph_clash/settings.json."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields

from . import web

SETTINGS_PATH = os.path.join(os.path.expanduser("~"), ".graph_clash", "settings.json")
QUALITY_LEVELS = ("Low", "Medium", "High")
PREVIEW_MODES = ("Full", "Partial", "Off")  # mirrors config.PREVIEW_MODES


@dataclass
class Settings:
    master_volume: float = 0.8
    music_volume: float = 0.45
    sfx_volume: float = 0.8
    fullscreen: bool = False
    graphics_quality: str = "High"
    screen_shake: bool = True
    particles: bool = True
    preview_mode: str = "Full"  # trajectory preview used by every match (Full | Partial | Off)
    damage_numbers: bool = True
    show_fps: bool = False

    @classmethod
    def load(cls, path: str = SETTINGS_PATH) -> "Settings":
        s = cls()
        try:
            if web.IS_WEB and path == SETTINGS_PATH:
                raw = web.storage_get("settings")
                data = json.loads(raw) if raw else {}
            else:
                with open(path, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
        except (OSError, ValueError):
            return s
        if not isinstance(data, dict):
            return s
        for f in fields(cls):
            if f.name in data and isinstance(data[f.name], type(getattr(s, f.name))):
                setattr(s, f.name, data[f.name])
            elif f.name in data and isinstance(getattr(s, f.name), float) and isinstance(data[f.name], int):
                setattr(s, f.name, float(data[f.name]))
        for name in ("master_volume", "music_volume", "sfx_volume"):
            setattr(s, name, max(0.0, min(1.0, getattr(s, name))))
        if s.graphics_quality not in QUALITY_LEVELS:
            s.graphics_quality = "High"
        if "preview_mode" not in data and data.get("trajectory_preview") is False:
            s.preview_mode = "Off"  # migrate the pre-1.1 on/off setting
        if s.preview_mode not in PREVIEW_MODES:
            s.preview_mode = "Full"
        return s

    def save(self, path: str = SETTINGS_PATH) -> None:
        if web.IS_WEB and path == SETTINGS_PATH:
            web.storage_set("settings", json.dumps(asdict(self)))
            return
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(asdict(self), fh, indent=2)
        except OSError:
            pass  # settings are a convenience; never crash over them
