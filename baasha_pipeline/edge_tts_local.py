"""Free neural TTS via Microsoft Edge's online voices (``edge-tts``).

No API key. Returns word-level timepoints, so subtitles line up without a
speech-to-text pass. Unofficial service: callers must keep a fallback (the
pipeline falls back to gTTS when :func:`tts` returns ``(None, None)``).

Voices: pass an Edge voice short name (e.g. ``en-US-AriaNeural``; list them
with ``edge-tts --list-voices``) or anything else to get the language default.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import ssl
from typing import Any, Coroutine, List, Optional, Tuple

import aiohttp

from .logger import logging

TICKS_PER_SECOND = 10_000_000  # Edge reports offsets/durations in 100 ns units

DEFAULT_VOICES = {
    "en": "en-US-AriaNeural",
    "hi": "hi-IN-SwaraNeural",
    "es": "es-ES-ElviraNeural",
    "fr": "fr-FR-DeniseNeural",
    "de": "de-DE-KatjaNeural",
    "pt": "pt-BR-FranciscaNeural",
    "ja": "ja-JP-NanamiNeural",
}

Timepoints = List[Tuple[str, float, float]]


def _communicate_cls() -> Any:
    import edge_tts

    return edge_tts.Communicate


def _use_system_trust() -> bool:
    """Make edge-tts verify TLS against the OS trust store.

    edge-tts pins certifi's CA bundle, which lacks the root that corporate
    TLS-inspecting proxies (e.g. Zscaler) re-sign traffic with. The OS store
    has it. Scoped to edge-tts only; the rest of the process is untouched.
    """
    try:
        import truststore
        from edge_tts import communicate
    except ImportError as e:
        logging.warning(f"edge_tts: cannot switch to system trust store: {e}")
        return False
    if not hasattr(communicate, "SSL_CTX"):
        logging.warning("edge_tts: unsupported edge-tts version, cannot set SSL context")
        return False
    communicate.SSL_CTX = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    return True


def resolve_voice(voice: Optional[str], lang: Optional[str] = "en") -> str:
    """Edge voice short name for ``voice``, else the default for ``lang``."""
    if voice and voice.endswith("Neural") and voice.count("-") >= 2:
        return voice
    base = (lang or "en").split("-")[0].lower()
    return DEFAULT_VOICES.get(base, DEFAULT_VOICES["en"])


async def _synthesize(text: str, voice: str) -> Tuple[bytes, Timepoints]:
    communicate = _communicate_cls()(text, voice, boundary="WordBoundary")
    audio = bytearray()
    timepoints: Timepoints = []
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio.extend(chunk["data"])
        elif chunk["type"] == "WordBoundary":
            start = chunk["offset"] / TICKS_PER_SECOND
            end = (chunk["offset"] + chunk["duration"]) / TICKS_PER_SECOND
            timepoints.append((chunk["text"], start, end))
    return bytes(audio), timepoints


def _run(coro: Coroutine[Any, Any, Any]) -> Any:
    """Run a coroutine from sync code, even if this thread already has a loop."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


def tts(
    text: str, outfile: str, voice: Optional[str] = None, lang: Optional[str] = "en"
) -> Tuple[Optional[str], Optional[Timepoints]]:
    """Synthesize ``text`` to ``outfile`` (mp3).

    Returns ``(outfile, [(word, start_s, end_s), ...])``, or ``(None, None)``
    on failure so the caller can fall back. Retries once; a TLS verification
    failure is retried against the OS trust store.
    """
    voice_name = resolve_voice(voice, lang)
    for attempt in range(2):
        try:
            audio, timepoints = _run(_synthesize(text, voice_name))
            if not audio:
                raise RuntimeError("edge-tts returned no audio")
            with open(outfile, "wb") as f:
                f.write(audio)
            return outfile, timepoints
        except aiohttp.ClientConnectorCertificateError as e:
            if attempt == 0 and _use_system_trust():
                logging.info("edge_tts: TLS verify failed, retrying with system trust store")
                continue
            logging.error(f"edge_tts: TLS verification failed for voice {voice_name}: {e}")
            break
        except Exception as e:
            logging.warning(
                f"edge_tts: attempt {attempt + 1}/2 failed for voice {voice_name}: {e}"
            )
    return None, None
