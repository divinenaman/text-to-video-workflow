"""Tests for voice_seed: preloading Edge TTS voices into the voices table."""

import os

os.environ.setdefault("TESTING", "True")  # models.py: sqlite-compatible JSON

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import voice_seed
from baasha_pipeline import voice_matcher
from models import Voice

CATALOG = [
    {
        "ShortName": "en-US-AriaNeural",
        "Gender": "Female",
        "Locale": "en-US",
        "LocaleName": "English (United States)",
        "Personalities": ["Positive", "Confident"],
        "Categories": ["News", "Novel"],
    },
    {
        "ShortName": "en-GB-RyanNeural",
        "Gender": "Male",
        "Locale": "en-GB",
        "LocaleName": "English (United Kingdom)",
        "Personalities": ["Friendly", "Positive"],
        "Categories": ["General"],
    },
    {
        "ShortName": "en-US-AndrewMultilingualNeural",
        "Gender": "Male",
        "Locale": "en-US",
        "LocaleName": "English (United States)",
        "Personalities": ["Warm", "Confident", "Authentic", "Honest"],
        "Categories": ["Conversation", "Copilot"],
    },
    {
        "ShortName": "hi-IN-SwaraNeural",
        "Gender": "Female",
        "Locale": "hi-IN",
        "LocaleName": "Hindi (India)",
        "Personalities": ["Friendly", "Positive"],
        "Categories": ["General"],
    },
]


@pytest.fixture
def session():
    engine = create_engine("sqlite://")
    Voice.__table__.create(engine)
    with Session(engine) as s:
        yield s


def test_rows_only_include_requested_language():
    ids = [r["voice_id"] for r in voice_seed.edge_voice_rows("en", CATALOG)]
    assert ids == ["en-US-AriaNeural", "en-GB-RyanNeural", "en-US-AndrewMultilingualNeural"]
    assert [r["voice_id"] for r in voice_seed.edge_voice_rows("hi-IN", CATALOG)] == ["hi-IN-SwaraNeural"]


def test_unknown_language_yields_no_rows():
    assert voice_seed.edge_voice_rows("xx", CATALOG) == []


def test_row_shape_is_usable_by_tts_and_auto_casting():
    row = voice_seed.edge_voice_rows("en", CATALOG)[0]
    assert row["tts_toolkit"] == "edge_tts"
    assert row["voice_name"] == "Aria (en-US, Edge)"
    assert row["voice_sample"] == ""
    assert "female" in row["tags"] and "confident" in row["tags"] and "news" in row["tags"]
    # voice_matcher infers gender from name/tags/description text
    assert voice_matcher.gender_of(row["description"]) == "female"


def test_multilingual_names_are_readable():
    rows = {r["voice_id"]: r for r in voice_seed.edge_voice_rows("en", CATALOG)}
    assert rows["en-US-AndrewMultilingualNeural"]["voice_name"] == "Andrew Multilingual (en-US, Edge)"


def test_seed_inserts_language_voices(session):
    assert voice_seed.seed_edge_voices(session, Voice, "en", CATALOG) == 3
    stored = {v.id: v for v in session.query(Voice).all()}
    assert set(stored) == {"en-US-AriaNeural", "en-GB-RyanNeural", "en-US-AndrewMultilingualNeural"}
    assert stored["en-GB-RyanNeural"].tts_toolkit == "edge_tts"


def test_seed_is_idempotent(session):
    voice_seed.seed_edge_voices(session, Voice, "en", CATALOG)
    assert voice_seed.seed_edge_voices(session, Voice, "en", CATALOG) == 0
    assert session.query(Voice).count() == 3


def test_seed_never_overwrites_existing_rows(session):
    session.add(Voice("en-US-AriaNeural", "My Aria", "s3://sample", "edge_tts", description="custom"))
    session.add(Voice("custom-id", "Ryan (en-GB, Edge)", "", "gtts", description="clash"))  # name clash
    session.commit()
    inserted = voice_seed.seed_edge_voices(session, Voice, "en", CATALOG)
    assert inserted == 1  # only Andrew; Aria id and Ryan name already taken
    aria = session.get(Voice, "en-US-AriaNeural")
    assert aria.voice_name == "My Aria" and aria.description == "custom"


def test_seeded_voices_support_gender_aware_auto_casting(session, monkeypatch):
    voice_seed.seed_edge_voices(session, Voice, "en", CATALOG)
    # embeddings unavailable offline -> deterministic distinct fallback
    monkeypatch.setattr(voice_matcher.text_embeddings, "embedding_gemini", lambda texts: None)
    chars = [
        {"name": "Maya", "description": "A young woman, an engineer"},
        {"name": "Tom", "description": "An old man, a fisherman"},
    ]
    picks = voice_matcher.pick_automatic_voices(chars, session.query(Voice).all())
    assert picks["Maya"].id == "en-US-AriaNeural"
    assert picks["Tom"].id in {"en-GB-RyanNeural", "en-US-AndrewMultilingualNeural"}


def test_bundled_catalog_has_english_voices_of_both_genders():
    rows = voice_seed.edge_voice_rows("en")
    genders = {voice_matcher.gender_of(r["description"]) for r in rows}
    assert len(rows) >= 20
    assert genders == {"female", "male"}


def test_seed_leaves_no_open_transaction(session):
    # an idle-in-transaction session at API startup holds a lock on voices
    voice_seed.seed_edge_voices(session, Voice, "en", CATALOG)
    assert voice_seed.seed_edge_voices(session, Voice, "en", CATALOG) == 0
    assert not session.in_transaction()
