"""Browser-build code paths, exercised on desktop by simulating the web environment."""

import json
import threading
import unittest
from unittest import mock

from tests.test_release import get_app  # headless SDL setup

from game import settings as settings_mod  # noqa: E402
from game import web  # noqa: E402
from game.settings import Settings  # noqa: E402


class TestWebSettingsStorage(unittest.TestCase):
    def test_settings_use_local_storage_in_browser(self):
        store = {}
        with mock.patch.object(web, "IS_WEB", True), \
                mock.patch.object(web, "storage_get", side_effect=lambda k: store.get(k)), \
                mock.patch.object(web, "storage_set", side_effect=lambda k, v: store.__setitem__(k, v) or True):
            self.assertEqual(Settings.load(), Settings())          # nothing stored yet -> defaults
            Settings(preview_mode="Off", show_fps=True).save()
            self.assertEqual(json.loads(store["settings"])["preview_mode"], "Off")
            loaded = Settings.load()
            self.assertEqual((loaded.preview_mode, loaded.show_fps), ("Off", True))
            store["settings"] = "{corrupt"
            self.assertEqual(Settings.load(), Settings())

    def test_desktop_never_touches_local_storage(self):
        with mock.patch.object(web, "storage_set") as setter, mock.patch.object(web, "storage_get") as getter:
            Settings.load(path="/nonexistent/settings.json")
            self.assertFalse(setter.called or getter.called)
        self.assertFalse(web.IS_WEB)
        self.assertIsNone(web.storage_get("anything"))
        web.log("no-op on desktop")


class TestThreadlessAudio(unittest.TestCase):
    def test_music_is_built_incrementally_without_threads(self):
        from game.audio import Audio
        get_app()  # mixer initialised by the shared app (dummy driver)

        def no_threads(*a, **k):
            raise RuntimeError("can't start new thread")

        with mock.patch.object(threading.Thread, "start", no_threads):
            audio = Audio(Settings())
        if not audio.ok:
            self.skipTest("no audio device in this environment")
        self.assertIsNotNone(audio._music_steps)
        for _ in range(5000):
            audio.pump(0.01)
            if audio._music_steps is None:
                break
        self.assertIsNone(audio._music_steps)
        self.assertIsNotNone(audio.music)


if __name__ == "__main__":
    unittest.main()


class TestWebStorageFallback(unittest.TestCase):
    def test_blocked_local_storage_falls_back_to_memory(self):
        class Blocked:
            def setItem(self, *a):
                raise RuntimeError("SecurityError: storage disabled")

            def getItem(self, *a):
                raise RuntimeError("SecurityError: storage disabled")

        with mock.patch.object(web, "IS_WEB", True), mock.patch.object(web, "_local_storage", return_value=Blocked()), \
                mock.patch.object(web, "_console") as console, mock.patch.object(web, "_memory_store", {}), \
                mock.patch.object(web, "storage_failed", False):
            self.assertFalse(web.storage_set("settings", '{"show_fps": true}'))
            self.assertEqual(web.storage_get("settings"), '{"show_fps": true}')  # kept for this visit
            web.storage_set("settings", "{}")
            self.assertEqual(console.call_count, 1)  # warned once, not on every save
            Settings(show_fps=True).save()
            self.assertTrue(Settings.load().show_fps)


class TestWebOnlyInterface(unittest.TestCase):
    def test_desktop_controls_hidden_in_browser(self):
        app = get_app()
        from ui.settings_menu import SettingsPanel
        from ui.main_menu import MainMenu
        with mock.patch.object(web, "IS_WEB", True), mock.patch.object(web, "storage_set", return_value=True):
            panel = SettingsPanel(app, lambda: None)
            self.assertIsNone(panel.fullscreen_toggle)
            self.assertFalse(any("Fullscreen" in getattr(w, "label", "") for w in panel.widgets))
            menu = MainMenu(app)
            self.assertNotIn("QUIT", [b.text for b in menu.buttons])
        panel = SettingsPanel(app, lambda: None)
        self.assertIsNotNone(panel.fullscreen_toggle)
        self.assertIn("QUIT", [b.text for b in MainMenu(app).buttons])

    def test_settings_saved_on_every_change_in_browser(self):
        import pygame
        app = get_app()
        from ui.settings_menu import SettingsPanel
        with mock.patch.object(web, "IS_WEB", True), mock.patch.object(app.settings, "save") as save:
            panel = SettingsPanel(app, lambda: None)
            toggle = next(w for w in panel.widgets if getattr(w, "label", "") == "Show FPS")
            panel.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(toggle.rect.right - 10, toggle.rect.centery), button=1))
            self.assertEqual(save.call_count, 1)

    def test_debug_logs_off_unless_requested(self):
        with mock.patch.object(web, "IS_WEB", True), mock.patch.object(web, "DEBUG", False), \
                mock.patch.object(web, "_console") as console:
            web.log("[turn] x")
            web.error("[error] y")
            self.assertEqual([c.args[0] for c in console.call_args_list], ["[error] y"])
