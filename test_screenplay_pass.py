"""Screenplay split pass: dialogue timing floor and director's notes."""

import json
import os

os.environ["TESTING"] = "True"

import pytest

import processor

SHOTS = {
    "shots": [
        {"sentence": "Your mother. I set you on this river in a basket, the day you were born.",
         "audio_type": "dialogue", "speaker": "KUNTI", "duration": 2.0,
         "image_description": "Kunti on the steps"},
        {"sentence": "Karna's face in moonlight", "audio_type": "silence", "speaker": None,
         "duration": 2.5, "image_description": "Karna close-up"},
        {"sentence": "No.", "audio_type": "dialogue", "speaker": "KARNA", "duration": 3.0,
         "image_description": "Karna"},
    ]
}


@pytest.fixture
def captured(monkeypatch):
    seen = {}

    def fake_generate(chatbot, key, quest, *a, **k):
        seen["quest"] = quest
        return "```json\n" + json.dumps(SHOTS) + "\n```"

    monkeypatch.setattr(processor, "generate_data", fake_generate)
    return seen


def test_dialogue_duration_never_shorter_than_speech(captured):
    _, _, _, _, cinematic = processor.split_text_into_sentences_with_styling(
        None, "story", "viral short form social media content"
    )
    # 16 words: 16/3 + 1.5 = 6.83s; the LLM said 2.0
    assert cinematic[0]["duration"] == pytest.approx(16 / 3 + 1.5)
    # silent beats keep the director's timing
    assert cinematic[1]["duration"] == 2.5
    # a longer LLM value for a short line is kept
    assert cinematic[2]["duration"] == 3.0


def test_director_notes_reach_the_screenplay_prompt(captured):
    processor.split_text_into_sentences_with_styling(
        None, "story", "viral short form social media content",
        director_notes="Only Karna and Kunti appear.",
    )
    assert "DIRECTOR'S NOTES" in captured["quest"]
    assert "Only Karna and Kunti appear." in captured["quest"]


def test_no_notes_adds_no_section(captured):
    processor.split_text_into_sentences_with_styling(None, "story", "viral short form social media content")
    assert "DIRECTOR'S NOTES" not in captured["quest"]


@pytest.mark.parametrize("sentence,llm,expected", [
    ("one two three", None, 2.5), ("one two three", "4", 4.0), ("", 1.0, 1.5), ("a b c d e f", "bad", 3.5),
])
def test_dialogue_duration_helper(sentence, llm, expected):
    assert processor._dialogue_duration(sentence, llm) == pytest.approx(expected)


BREAKDOWN = """SHOTS:
1. Hook close-up of water.
2. Wide of the river.
3. Karna kneels before her."""


def _shots(n):
    return {"shots": [{"sentence": f"shot {i}", "audio_type": "silence", "duration": 2,
                       "image_description": f"shot {i}"} for i in range(n)]}


def test_numbered_beats_are_counted():
    assert processor.count_numbered_beats(BREAKDOWN) == 3
    assert processor.count_numbered_beats("A story with no list. 1990 was a year.") == 0


def test_dropped_beats_trigger_one_coverage_retry(monkeypatch):
    calls = []

    def fake_generate(chatbot, key, quest, *a, **k):
        calls.append(quest)
        return "```json\n" + json.dumps(_shots(2 if len(calls) == 1 else 3)) + "\n```"

    monkeypatch.setattr(processor, "generate_data", fake_generate)
    text, *_ = processor.split_text_into_sentences_with_styling(None, BREAKDOWN, "viral short form social media content")
    assert len(calls) == 2
    assert "COVERAGE CHECK" in calls[1] and "3" in calls[1]
    assert len(text) == 3


def test_full_coverage_needs_no_retry(monkeypatch):
    calls = []

    def fake_generate(chatbot, key, quest, *a, **k):
        calls.append(quest)
        return "```json\n" + json.dumps(_shots(3)) + "\n```"

    monkeypatch.setattr(processor, "generate_data", fake_generate)
    processor.split_text_into_sentences_with_styling(None, BREAKDOWN, "viral short form social media content")
    assert len(calls) == 1


def test_worse_retry_is_discarded(monkeypatch):
    calls = []

    def fake_generate(chatbot, key, quest, *a, **k):
        calls.append(quest)
        return "```json\n" + json.dumps(_shots(2 if len(calls) == 1 else 1)) + "\n```"

    monkeypatch.setattr(processor, "generate_data", fake_generate)
    text, *_ = processor.split_text_into_sentences_with_styling(None, BREAKDOWN, "viral short form social media content")
    assert len(text) == 2
