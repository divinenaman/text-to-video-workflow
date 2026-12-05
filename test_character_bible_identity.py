"""One identity per person: per-state bible entries share the canonical portrait."""

import os

os.environ["TESTING"] = "True"

import processor

CHARS = [
    {"name": "Karna - Kneeling Riverbank"},
    {"name": "Karna - Face Shock"},
    {"name": "Kunti - Close-up Oil Lamp"},
    {"name": "Karna (child)"},  # an age variant is a separate look
    {"name": "Kunti - Wide Ghat Steps", "url": "s3://user-provided"},
]


def test_state_variants_group_under_first_entry():
    groups = processor.group_state_variants(CHARS)
    assert groups == {0: [1], 2: [4], 3: []}


def test_canonical_portrait_is_copied_to_variants_without_their_own():
    chars = [dict(c) for c in CHARS]
    chars[0]["url"] = "u0"
    chars[2]["url"] = "u2"
    out = processor.propagate_canonical_urls(chars, processor.group_state_variants(chars))
    assert out[1]["url"] == "u0" and out[1]["urls"] == ["u0"]
    assert out[4]["url"] == "s3://user-provided"  # never overwrite a provided ref
    assert chars[1].get("url") is None  # input not mutated
