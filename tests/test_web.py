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
