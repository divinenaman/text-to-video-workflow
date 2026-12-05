"""Preload free Edge TTS voices into the ``voices`` table.

Runs at API startup so voice pickers and automatic voice casting
(``baasha_pipeline.voice_matcher``) work on a fresh database. Only voices for
the configured TTS language are added: auto-casting has no language filter,
so mixing languages would let it cast, say, a Hindi voice for English lines.

Insert-only: existing rows (same id or same voice_name) are never modified.
The catalog is bundled (``baasha_pipeline/data/edge_voices.json``); refresh it
with ``python scripts/update_edge_voice_catalog.py``.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional

EDGE_TOOLKIT = "edge_tts"
CATALOG_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "baasha_pipeline", "data", "edge_voices.json"
)


def load_catalog(path: str = CATALOG_PATH) -> List[Dict[str, Any]]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _display_name(short_name: str, locale: str) -> str:
    # en-US-AndrewMultilingualNeural -> "Andrew Multilingual (en-US, Edge)"
    stem = short_name[len(locale) + 1 :] if short_name.startswith(locale + "-") else short_name
    stem = re.sub(r"Neural$", "", stem)
    stem = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", stem)
    return f"{stem} ({locale}, Edge)"


def _row(voice: Dict[str, Any]) -> Dict[str, Any]:
    gender = str(voice.get("Gender") or "").lower()
    personalities = [p.lower() for p in voice.get("Personalities") or []]
    categories = [c.lower() for c in voice.get("Categories") or []]
    description = f"{gender} voice, {voice.get('LocaleName') or voice['Locale']}."
    if personalities:
        description += f" Personality: {', '.join(personalities)}."
    if categories:
        description += f" Suited to: {', '.join(categories)}."
    return {
        "voice_id": voice["ShortName"],
        "voice_name": _display_name(voice["ShortName"], voice["Locale"]),
        "voice_sample": "",
        "tts_toolkit": EDGE_TOOLKIT,
        "tags": [t for t in [gender, voice["Locale"], *personalities, *categories] if t],
        "description": description,
    }


def edge_voice_rows(
    lang: Optional[str], catalog: Optional[List[Dict[str, Any]]] = None
) -> List[Dict[str, Any]]:
    """Voice rows for every catalog voice whose locale matches ``lang`` (e.g. "en")."""
    base = (lang or "en").split("-")[0].lower()
    voices = load_catalog() if catalog is None else catalog
    return [_row(v) for v in voices if v["Locale"].split("-")[0].lower() == base]


def seed_edge_voices(
    session: Any,
    voice_model: Any,
    lang: Optional[str],
    catalog: Optional[List[Dict[str, Any]]] = None,
) -> int:
    """Insert missing Edge voices for ``lang``. Returns how many were added."""
    rows = edge_voice_rows(lang, catalog)
    if not rows:
        return 0
    existing = session.query(voice_model.id, voice_model.voice_name).all()
    taken_ids = {r[0] for r in existing}
    taken_names = {r[1] for r in existing}
    added = 0
    for row in rows:
        if row["voice_id"] in taken_ids or row["voice_name"] in taken_names:
            continue
        session.add(voice_model(**row))
        taken_ids.add(row["voice_id"])
        taken_names.add(row["voice_name"])
        added += 1
    session.commit()  # also ends the read transaction when nothing was added
    return added
