"""Grid judge reports from vision LLMs are often slightly malformed JSON."""

import os

os.environ["TESTING"] = "True"

import processor


def test_fenced_json_parses():
    out = '```json\n{"consistency_score": 82, "panels": []}\n```'
    assert processor.parse_judge_report(out)["consistency_score"] == 82


def test_missing_comma_is_repaired():
    # verification pass scored 0: "Expecting ',' delimiter"
    out = '```json\n{"consistency_score": 74 "panels": [{"panel_index": 1, "status": "FAIL"}]}\n```'
    report = processor.parse_judge_report(out)
    assert report["consistency_score"] == 74
    assert report["panels"][0]["status"] == "FAIL"


def test_unparseable_output_reports_failure():
    report = processor.parse_judge_report("the grid looks fine")
    assert report["consistency_score"] == 0
    assert report["holistic_critique"] == "Failed to parse judge output."
