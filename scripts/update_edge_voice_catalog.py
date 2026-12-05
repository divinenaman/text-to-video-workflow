"""Refresh baasha_pipeline/data/edge_voices.json from the live Edge voice list.

The catalog is bundled so the API can seed voices at startup without network
access. Re-run this when Microsoft adds or retires voices:

  python scripts/update_edge_voice_catalog.py
"""

from __future__ import annotations

import asyncio
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "baasha_pipeline", "data", "edge_voices.json")


def compact(voice: dict) -> dict:
    tag = voice.get("VoiceTag") or {}
    return {
        "ShortName": voice["ShortName"],
        "Gender": voice["Gender"],
        "Locale": voice["Locale"],
        "LocaleName": voice.get("LocaleName", voice["Locale"]),
        "Personalities": list(tag.get("VoicePersonalities") or []),
        "Categories": list(tag.get("ContentCategories") or []),
    }


def main() -> int:
    try:
        import truststore  # OS trust store: works behind TLS-inspecting proxies

        truststore.inject_into_ssl()
    except ImportError:
        pass
    import edge_tts

    voices = asyncio.run(edge_tts.list_voices())
    catalog = sorted((compact(v) for v in voices), key=lambda v: (v["Locale"], v["ShortName"]))
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(catalog, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print(f"wrote {len(catalog)} voices to {os.path.relpath(OUT, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
