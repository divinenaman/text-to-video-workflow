"""Lottie scenes are composed only on the image-grid path; lottie must imply it."""

import os

os.environ["TESTING"] = "True"

import pytest

import server


@pytest.mark.parametrize("engine", ["lottie", "lottie/rig"])
def test_lottie_forces_grid_path(engine):
    # without it the draft fell through to diffusion image generation
    assert server.uses_image_grid(None, engine) is True
    assert server.uses_image_grid(False, engine) is True


def test_image_engine_keeps_request_choice():
    assert server.uses_image_grid(None, "image") is False
    assert server.uses_image_grid(True, "image") is True
