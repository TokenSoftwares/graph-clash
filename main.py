"""Graph Clash - an offline, hot-seat equation artillery game.

Run:  python3 main.py
"""

import asyncio
import os
import sys
import warnings

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
warnings.filterwarnings("ignore", message="pkg_resources is deprecated")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main() -> None:
    try:
        import pygame  # noqa: F401
    except ImportError:
        sys.exit("pygame is not installed. Run:  python3 -m pip install -r requirements.txt")
    from game.engine import App

    App().run()


async def web_main() -> None:
    """Entry point for the browser build (pygbag): the loop must yield to the page every frame."""
    from game.engine import App

    await App().run_async()


if sys.platform == "emscripten":
    asyncio.run(web_main())
elif __name__ == "__main__":
    main()
