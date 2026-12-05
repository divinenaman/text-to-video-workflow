"""Dialogue speakers must map to character-bible entries so voices get cast."""

import os

os.environ["TESTING"] = "True"

import server

BIBLE = ["Karna - Kneeling Riverbank", "Karna - Face Shock", "Kunti - Close-up Oil Lamp",
         "King Ravana", "story-grid-0", "crop-1"]


def test_state_variants_map_to_first_entry():
    # v4: speakers "Karna"/"Kunti" vs per-state entries -> nobody got a voice
    got = server.match_speakers_to_characters({"Karna", "Kunti"}, BIBLE)
    assert got == {"Karna": "Karna - Kneeling Riverbank", "Kunti": "Kunti - Close-up Oil Lamp"}


def test_case_insensitive():
    assert server.match_speakers_to_characters({"KUNTI"}, BIBLE) == {"KUNTI": "Kunti - Close-up Oil Lamp"}


def test_exact_and_title_suffix_matches_still_work():
    got = server.match_speakers_to_characters({"King Ravana", "Ravana"}, BIBLE)
    assert got == {"King Ravana": "King Ravana", "Ravana": "King Ravana"}


def test_parenthetical_base_name():
    assert server.match_speakers_to_characters({"Karna"}, ["Karna (young)"]) == {"Karna": "Karna (young)"}


def test_unknown_or_ambiguous_suffix_is_unmapped():
    assert server.match_speakers_to_characters({"Arjuna"}, BIBLE) == {}
    assert server.match_speakers_to_characters({"Ravana"}, ["King Ravana", "Old Ravana"]) == {}
