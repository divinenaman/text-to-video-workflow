"""Shared headless-browser helpers.

Every Playwright user in the pipeline (Lottie rendering, image search, the
generic scraper) launches its browser through here so the engine choice and
start/stop hygiene live in one place.

Chromium is the default: ``playwright install chromium`` works the same on
macOS, Linux and Windows, and its headless shell keeps all state in a temp
dir. Override with ``BAASHA_BROWSER=firefox`` or ``BAASHA_BROWSER=webkit``.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from functools import lru_cache
from typing import Any, Iterator, Tuple

from .logger import logging

SUPPORTED_ENGINES = ("chromium", "firefox", "webkit")
DEFAULT_ENGINE = "chromium"

LOTTIE_CDN = "https://cdnjs.cloudflare.com/ajax/libs/lottie-web/5.13.0/lottie.min.js"
LOTTIE_LOCAL_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "lottie.min.js"
)


def _sync_playwright() -> Any:
    from playwright.sync_api import sync_playwright

    return sync_playwright()


def engine_name() -> str:
    """Browser engine from ``BAASHA_BROWSER`` (default: chromium)."""
    name = os.getenv("BAASHA_BROWSER", DEFAULT_ENGINE).strip().lower()
    if name not in SUPPORTED_ENGINES:
        raise ValueError(
            f"BAASHA_BROWSER={name!r} is not supported; use one of {SUPPORTED_ENGINES}"
        )
    return name


def start(headless: bool = True) -> Tuple[Any, Any]:
    """Start Playwright and launch the browser.

    If the launch fails, Playwright is stopped before re-raising. A
    half-started sync Playwright makes every later start in the same thread
    fail with "Sync API inside the asyncio loop", which hides the real error.
    """
    pw = _sync_playwright().start()
    try:
        browser = getattr(pw, engine_name()).launch(headless=headless)
    except BaseException:
        pw.stop()
        raise
    return pw, browser


def stop(pw: Any, browser: Any) -> None:
    """Close the browser, then stop Playwright. Logs instead of raising."""
    if browser is not None:
        try:
            browser.close()
        except Exception as e:
            logging.warning(f"browser.stop: browser close failed: {e}")
    if pw is not None:
        try:
            pw.stop()
        except Exception as e:
            logging.warning(f"browser.stop: playwright stop failed: {e}")


@contextmanager
def session(headless: bool = True) -> Iterator[Any]:
    """Context manager yielding a launched browser, always cleaned up."""
    pw, browser = start(headless=headless)
    try:
        yield browser
    finally:
        stop(pw, browser)


@lru_cache(maxsize=1)
def lottie_script_tag() -> str:
    """``<script>`` tag carrying lottie-web for headless pages.

    Inlines the repo's ``static/lottie.min.js`` so rendering works offline and
    behind proxies; falls back to the CDN when the file is not available
    (e.g. the package is installed outside the repo).
    """
    try:
        with open(LOTTIE_LOCAL_PATH, encoding="utf-8") as f:
            js = f.read()
    except OSError as e:
        logging.warning(f"lottie-web local copy unavailable ({e}); using CDN")
        return f'<script src="{LOTTIE_CDN}"></script>'
    return "<script>" + js.replace("</script", "<\\/script") + "</script>"
