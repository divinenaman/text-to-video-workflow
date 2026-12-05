"""Auto-casting: gender-known voices beat unknown ones; preferred locale wins."""

from types import SimpleNamespace as V

import pytest

from baasha_pipeline import voice_matcher

VOICES = [
    V(id="gtts", voice_name="Google Text-to-Speech", tags=[], description="default free voice"),
    V(id="en-US-AriaNeural", voice_name="Aria (en-US, Edge)", tags=["female", "en-US"], description="female voice"),
    V(id="en-IN-NeerjaNeural", voice_name="Neerja (en-IN, Edge)", tags=["female", "en-IN"], description="female voice"),
    V(id="en-IN-PrabhatNeural", voice_name="Prabhat (en-IN, Edge)", tags=["male", "en-IN"], description="male voice"),
    V(id="en-US-GuyNeural", voice_name="Guy (en-US, Edge)", tags=["male", "en-US"], description="male voice"),
]
CHARS = [
    {"name": "Karna", "description": "A young man of warrior caste, broad shoulders"},
    {"name": "Kunti", "description": "An older woman, a queen mother in a white sari"},
]


@pytest.fixture(autouse=True)
def no_embeddings(monkeypatch):
    monkeypatch.setattr(voice_matcher.text_embeddings, "embedding_gemini", lambda texts: None)


def test_known_gender_beats_unknown_voice():
    # v4: Karna (male) was cast as gtts because unknown gender counted as a match
    picks = voice_matcher.pick_automatic_voices(CHARS, VOICES, preferred_locale="")
    assert picks["Karna"].id == "en-US-GuyNeural" or picks["Karna"].id == "en-IN-PrabhatNeural"
    assert picks["Karna"].id != "gtts"
    assert picks["Kunti"].id in {"en-US-AriaNeural", "en-IN-NeerjaNeural"}


def test_preferred_locale_wins():
    picks = voice_matcher.pick_automatic_voices(CHARS, VOICES, preferred_locale="en-IN")
    assert picks["Karna"].id == "en-IN-PrabhatNeural"
    assert picks["Kunti"].id == "en-IN-NeerjaNeural"


def test_locale_defaults_from_config(monkeypatch):
    monkeypatch.setitem(voice_matcher.app_config.get(), "tts_voice_locale", "en-IN")
    picks = voice_matcher.pick_automatic_voices(CHARS, VOICES)
    assert picks["Kunti"].id == "en-IN-NeerjaNeural"


def test_unknown_gender_voice_used_only_as_last_resort():
    only = [VOICES[0], VOICES[1]]  # gtts + one female
    picks = voice_matcher.pick_automatic_voices(CHARS, only, preferred_locale="")
    assert picks["Kunti"].id == "en-US-AriaNeural"
    assert picks["Karna"].id == "gtts"
