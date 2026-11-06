"""Release-candidate check of the exact itch.io upload (web.zip) in real browsers.

    python tools/web_rc_check.py /path/to/unzipped/web.zip/folder-served-at-URL  [chromium|firefox]

Usage: unzip build/.../web.zip into a folder, serve it (python3 -m http.server 8010), then
    python tools/web_rc_check.py http://127.0.0.1:8010 chromium

pygbag's page only loads the itch.io package (.apk) when its hostname contains ".itch.zone",
so the browser is pointed at http://gc.itch.zone/ and every request is answered from the local
server. Checks: start-up, console noise, settings persistence, How to Play, a 6-player battle
with typed human shots, audio buffer and click-to-start, blocked storage, and a cross-origin iframe
embed like itch.io's. Requires Playwright (pip install playwright; playwright install).
"""

from __future__ import annotations

import asyncio
import json
import re
import sys
import time

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from web_audio_probe import HOOK  # noqa: E402

ITCH = "http://gc.itch.zone"
SHOTS = __import__("os").path.join(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__))), "build", "rc_screenshots")


async def itch_context(browser, local: str):
    ctx = await browser.new_context(viewport={"width": 1300, "height": 800})

    async def handler(route):
        url = route.request.url.replace(ITCH, local, 1)
        try:
            resp = await route.fetch(url=url)
            await route.fulfill(response=resp)
        except Exception:
            await route.abort()

    await ctx.route(f"{ITCH}/**", handler)
    return ctx


class Page:
    def __init__(self, page):
        self.page, self.logs = page, []
        page.on("console", lambda m: self.logs.append((time.time(), m.text)))

    def game_logs(self, since=0):
        return [l for _, l in self.logs[since:] if l.startswith("[") and "JavaScript" not in l and "GL Driver" not in l]

    async def wait(self, pattern, timeout=150, since=0):
        end = time.time() + timeout
        while time.time() < end:
            for _, l in self.logs[since:]:
                if re.search(pattern, l):
                    return l
            await asyncio.sleep(0.25)
        return None

    async def origin(self):
        return await self.page.evaluate("(() => { const r = document.getElementById('canvas').getBoundingClientRect();"
                                        " return [r.x, r.y, r.width / 1280]; })()")

    async def click(self, x, y, pause=0.6):
        ox, oy, k = await self.origin()
        await self.page.mouse.click(ox + x * k, oy + y * k)
        await asyncio.sleep(pause)


async def run(local: str, engine: str) -> dict:
    from playwright.async_api import async_playwright
    out = {}
    __import__("os").makedirs(SHOTS, exist_ok=True)
    async with async_playwright() as p:
        browser = await getattr(p, engine).launch(headless=True)

        # 1. Default URL: game starts, console has no diagnostics
        ctx = await itch_context(browser, local)
        pg = Page(await ctx.new_page())
        t0 = time.time()
        await pg.page.goto(f"{ITCH}/index.html")
        await asyncio.sleep(16)
        out["default_console"] = [l for l in pg.game_logs() if not l.startswith("[storage]")]
        await pg.page.screenshot(path=f"{SHOTS}/{engine}_menu.png")
        await ctx.close()

        # 2. Debug URL: start-up time, settings, How to Play, 6-player battle, audio
        ctx = await itch_context(browser, local)
        await ctx.add_init_script(HOOK)
        pg = Page(await ctx.new_page())
        t0 = time.time()
        await pg.page.goto(f"{ITCH}/index.html?debug=1")
        first = await pg.wait(r"\[perf\]")
        out["first_perf_s"] = round(time.time() - t0, 1) if first else None
        out["audio_before_click"] = await pg.page.evaluate("window.__gcAudio.ctx ? window.__gcAudio.ctx.state : 'none'")
        await pg.click(640, 300)
        out["audio_after_click"] = await pg.page.evaluate("window.__gcAudio.ctx ? window.__gcAudio.ctx.state : 'none'")
        out["audio_buffer"] = await pg.page.evaluate("[window.__gcAudio.buffers, window.__gcAudio.rate]")
        await pg.click(640, 562, 1.0)                 # SETTINGS
        await pg.click(865, 503)                      # Show FPS
        await pg.click(870, 419)                      # Trajectory preview -> next
        stored = json.loads(await pg.page.evaluate("localStorage.getItem('graph_clash.settings') || '{}'"))
        out["saved_without_done"] = {k: stored.get(k) for k in ("show_fps", "preview_mode")}
        n = len(pg.logs)
        await pg.page.reload()
        await pg.wait(r"\[perf\]", since=n)
        stored = json.loads(await pg.page.evaluate("localStorage.getItem('graph_clash.settings') || '{}'"))
        out["after_reload"] = {k: stored.get(k) for k in ("show_fps", "preview_mode")}
        await pg.click(640, 300)
        n = len(pg.logs)
        await pg.click(640, 494, 5.0)                 # HOW TO PLAY
        out["howto_perf"] = [l for _, l in pg.logs[n:] if "[perf]" in l][:1]
        await pg.page.keyboard.press("Escape")
        await asyncio.sleep(1.5)
        await pg.click(640, 358, 1.0)                 # PLAY
        await pg.click(516, 240)                      # seat 2 -> bot
        for _ in range(4):
            await pg.click(381, 579)                  # + ADD BOT
        n = len(pg.logs)
        await pg.click(1120, 667)                     # START MATCH (1 human + 5 bots)
        out["human_turn"] = bool(await pg.wait(r"\[turn\] Player 1 human", 240, since=n))
        await asyncio.sleep(1.5)
        await pg.page.keyboard.type("sinx", delay=50)
        await asyncio.sleep(0.4)
        await pg.page.screenshot(path=f"{SHOTS}/{engine}_error_hint.png")
        for _ in range(4):
            await pg.page.keyboard.press("Backspace")
        await pg.page.keyboard.type("0.3*x", delay=50)
        await pg.page.keyboard.press("Enter")
        out["human_shot"] = await pg.wait(r"\[shot\] Player 1", 30, since=n)
        n = len(pg.logs)
        await asyncio.sleep(60)
        perf = [l for _, l in pg.logs[n:] if "[perf]" in l]
        fps = [float(re.search(r"fps=([\d.]+)", l).group(1)) for l in perf]
        worst = [int(re.search(r"worst_frame_ms=(\d+)", l).group(1)) for l in perf]
        out["battle_fps_min_avg"] = (min(fps), round(sum(fps) / len(fps), 1)) if fps else None
        out["battle_worst_frames"] = sorted(worst, reverse=True)[:4]
        out["battle_shots"] = len([1 for _, l in pg.logs[n:] if "[shot]" in l])
        out["errors"] = [l[:200] for _, l in pg.logs if "[error]" in l][:3]
        await pg.page.screenshot(path=f"{SHOTS}/{engine}_battle.png")
        await ctx.close()

        # 3. Storage blocked
        ctx = await itch_context(browser, local)
        await ctx.add_init_script("Storage.prototype.setItem = function(){ throw new DOMException('blocked','SecurityError'); };")
        pg = Page(await ctx.new_page())
        await pg.page.goto(f"{ITCH}/index.html")
        await asyncio.sleep(16)
        await pg.click(640, 300)
        await pg.click(640, 562, 1.0)
        await pg.click(865, 503)
        await pg.click(640, 631, 1.0)
        await pg.click(640, 358, 1.5)
        out["storage_blocked_console"] = pg.game_logs()
        out["storage_blocked_errors"] = [l for l in pg.game_logs() if l.startswith("[error]")]
        await ctx.close()

        # 4. Cross-origin iframe embed, like itch.io
        ctx = await itch_context(browser, local)
        page = await ctx.new_page()
        await page.route("http://embed.example/**", lambda r: r.fulfill(
            content_type="text/html",
            body=f'<html><body style="margin:0;background:#222"><iframe id="g" src="{ITCH}/index.html" '
                 'width="1280" height="720" style="border:0" allow="autoplay; fullscreen"></iframe></body></html>'))
        await page.goto("http://embed.example/game")
        await asyncio.sleep(18)
        frame = page.frames[1]
        cb = await frame.evaluate("(() => { const r = document.getElementById('canvas').getBoundingClientRect();"
                                  " return [r.x, r.y, r.width / 1280]; })()")
        box = await page.locator("#g").bounding_box()

        async def fclick(x, y):
            await page.mouse.click(box["x"] + cb[0] + x * cb[2], box["y"] + cb[1] + y * cb[2])
            await asyncio.sleep(0.8)

        await fclick(640, 300)
        await fclick(640, 426)                         # PRACTICE
        await asyncio.sleep(1.5)
        for _ in range(6):
            await page.keyboard.press("Backspace")
        await page.keyboard.type("3*sin(x/2)", delay=40)
        await asyncio.sleep(0.8)
        await page.screenshot(path=f"{SHOTS}/{engine}_iframe_practice.png")
        await page.keyboard.press("Escape")
        await asyncio.sleep(1.5)
        await fclick(640, 562)
        await fclick(865, 503)
        await fclick(640, 631)
        stored = await frame.evaluate("localStorage.getItem('graph_clash.settings')")
        out["iframe_settings_saved"] = json.loads(stored).get("show_fps") if stored else None
        await ctx.close()
        await browser.close()
    return out


if __name__ == "__main__":
    result = asyncio.run(run(sys.argv[1].rstrip("/"), sys.argv[2] if len(sys.argv) > 2 else "chromium"))
    for k, v in result.items():
        print(f"{k}: {v}")
