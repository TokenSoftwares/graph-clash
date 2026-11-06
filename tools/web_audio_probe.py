"""Measure audio dropouts in the browser build (needs Playwright: pip install playwright; playwright install).

    python tools/web_audio_probe.py http://127.0.0.1:8000/index.html [chromium|firefox] [seconds]

pygbag's SDL plays audio through a Web Audio ScriptProcessorNode whose callback runs on the
page's main thread, the same thread as the game loop. If a game frame takes longer than one
audio buffer, the callback is late and the browser plays silence (a dropout, heard as
crackle/stutter). This probe wraps createScriptProcessor, records the buffer size and every
callback time, then plays a 6-player bot battle and reports late callbacks.
"""

from __future__ import annotations

import asyncio
import re
import sys

HOOK = """
(() => {
  window.__gcAudio = {buffers: [], times: [], rate: 0, states: []};
  const Ctx = window.AudioContext || window.webkitAudioContext;
  const orig = Ctx.prototype.createScriptProcessor;
  Ctx.prototype.createScriptProcessor = function (size, ins, outs) {
    const node = orig.call(this, size, ins, outs);
    const ctx = this;
    window.__gcAudio.buffers.push(node.bufferSize);
    window.__gcAudio.rate = ctx.sampleRate;
    window.__gcAudio.ctx = ctx;
    const origAdd = node.addEventListener.bind(node);
    node.addEventListener = function (type, fn, opts) {
      if (type === 'audioprocess') {
        return origAdd(type, function (ev) { window.__gcAudio.times.push(performance.now()); return fn.call(this, ev); }, opts);
      }
      return origAdd(type, fn, opts);
    };
    let handler = null;
    Object.defineProperty(node, 'onaudioprocess', {
      configurable: true,
      get() { return handler; },
      set(fn) {
        handler = function (ev) { window.__gcAudio.times.push(performance.now()); return fn.call(this, ev); };
      },
    });
    return node;
  };
})();
"""


async def main(url: str, engine: str, seconds: int) -> None:
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        browser = await getattr(p, engine).launch(headless=True, args=["--autoplay-policy=user-gesture-required"]
                                                  if engine == "chromium" else None)
        page = await browser.new_page(viewport={"width": 1280, "height": 760})
        perf = []
        page.on("console", lambda m: perf.append(m.text) if "[perf]" in m.text else None)
        await page.add_init_script(HOOK)
        sep = "&" if "?" in url else "?"
        await page.goto(url + sep + "debug=1")
        await asyncio.sleep(14)
        state_before = await page.evaluate("window.__gcAudio.ctx ? window.__gcAudio.ctx.state : 'no context yet'")

        async def click(x, y):
            await page.mouse.click(x, y + 20)
            await asyncio.sleep(0.6)

        await click(640, 300)  # first user gesture
        await asyncio.sleep(1.0)
        state_after = await page.evaluate("window.__gcAudio.ctx ? window.__gcAudio.ctx.state : 'no context'")
        await click(640, 358)               # PLAY
        await click(516, 180)               # row 1 -> bot
        await click(516, 240)               # row 2 -> bot
        for _ in range(4):
            await click(381, 579)           # + ADD BOT
        await page.evaluate("window.__gcAudio.times = []")
        n_perf = len(perf)
        await click(1120, 667)              # START MATCH (6 bots)
        await asyncio.sleep(seconds)
        data = await page.evaluate("({times: window.__gcAudio.times, buffers: window.__gcAudio.buffers,"
                                   " rate: window.__gcAudio.rate})")
        await browser.close()

    times, rate = data["times"], data["rate"] or 44100
    size = data["buffers"][0] if data["buffers"] else 0
    expected_ms = 1000 * size / rate if size else 0
    gaps = [b - a for a, b in zip(times, times[1:])]
    late = [g for g in gaps if expected_ms and g > expected_ms * 1.5]
    fps = [float(re.search(r"fps=([\d.]+)", l).group(1)) for l in perf[n_perf:]]
    worst = [int(re.search(r"worst_frame_ms=(\d+)", l).group(1)) for l in perf[n_perf:]]
    print(f"engine={engine} audio context: before click={state_before!r}, after click={state_after!r}")
    print(f"ScriptProcessor buffer={size} frames @ {rate:.0f} Hz = {expected_ms:.1f} ms per callback")
    print(f"callbacks in {seconds}s of 6-bot battle: {len(times)} (expected ~{seconds * 1000 / expected_ms:.0f})"
          if expected_ms else "no audio callbacks recorded")
    if gaps:
        gaps_sorted = sorted(gaps)
        print(f"callback gap ms: median {gaps_sorted[len(gaps) // 2]:.1f}, p99 {gaps_sorted[int(len(gaps) * .99)]:.1f},"
              f" max {gaps_sorted[-1]:.1f}; late (>1.5x buffer, likely audible dropout): {len(late)}"
              f" ({100 * len(late) / len(gaps):.1f}%)")
    if fps:
        print(f"game: fps min {min(fps):.1f}, worst frame {max(worst)} ms")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000/index.html",
                     sys.argv[2] if len(sys.argv) > 2 else "chromium",
                     int(sys.argv[3]) if len(sys.argv) > 3 else 45))
