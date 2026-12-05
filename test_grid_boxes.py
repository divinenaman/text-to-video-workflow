"""Panel boxes from the vision LLM come in loose shapes; none may crash the grid."""

import os

os.environ["TESTING"] = "True"

import pytest

import processor


@pytest.mark.parametrize(
    "val",
    [
        {"box_2d": [10, 20, 500, 480]},
        {"box": ["10", "20", "500", "480"]},
        {"box_2d": [[10, 20], [500, 480]]},  # nested pairs crashed int() on a list
        [10.0, 20.0, 500.0, 480.0],
    ],
)
def test_box_shapes_normalize_to_four_ints(val):
    assert processor._box_coords(val) == [10, 20, 500, 480]


@pytest.mark.parametrize("val", [{}, {"box_2d": [1, 2]}, "panel", {"box": ["a", "b", "c", "d"]}, None])
def test_unusable_boxes_are_skipped(val):
    assert processor._box_coords(val) is None
