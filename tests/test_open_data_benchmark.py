# SPDX-License-Identifier: Apache-2.0
"""Check the open data scorer with invented layers. The published samples stay outside Git."""
import importlib.util
import json
from pathlib import Path

import pytest

FOLDER = Path(__file__).resolve().parents[1] / "benchmarks/open_data"


def _module(name):
    spec = importlib.util.spec_from_file_location(f"open_data_{name}", FOLDER / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


score = _module("score")
collect = _module("collect")


def _layer(*columns, rows):
    fields = [{"name": n, "alias": a or n, "type": t, "domain": d} for n, a, t, d in columns]
    return {"name": "Trees", "geometry": "table", "crs": "", "extent_wgs84": None, "source_rows": len(rows),
            "fields": fields, "rows": rows}


@pytest.fixture
def snapshot():
    layer = _layer(("tree_id", "", "Integer", []), ("hgt", "Height above ground", "Double", []),
                   ("state", "Condition", "Integer", [[1, "Good"], [2, "Poor"]]),
                   ("inspector", "", "String", []), ("updated", "", "Date", []),
                   rows=[[1, 4.5, 1, "Alex Example", "2026-01-02T00:00:00"],
                         [2, -999.0, 2, "Sam Sample", "2026-01-03T00:00:00"]])
    return [("park", [layer])]


@pytest.fixture
def expected():
    return {"layers": {"park/Trees": {
        "key": ["tree_id"], "personal": ["inspector"], "units": {"hgt": "m|metres"}, "missing": {"hgt": [-999.0]},
        "dates": {"updated": "revision"}, "meaning": {"hgt": "height"}}}, "relationships": []}


def test_scorer_separates_answers_the_toolbox_gives_from_those_it_misses(snapshot, expected):
    assert score.mistakes(snapshot, expected) == []
    checks = score.run(snapshot, expected)["checks"]
    for name in ("runs", "personal_hidden", "public_visible", "right_meaning", "date_role", "key_found",
                 "codes_kept", "in_description", "missing_marker"):
        assert checks[name]["failed"] == [], name


def test_scorer_accepts_each_answer_once_the_output_contains_it(snapshot, expected, monkeypatch):
    original = score.analyse

    def improved(layers):
        results, document, texts = original(layers)
        height = document["layers"][0]["fields"][1]
        height["suggested"] = {"meaning": "Height", "basis": "name rule", "unit": "m"}
        height["range"], height["values"] = [4.5, 4.5], [[4.5, 1]]
        document["relationships"] = [{"from": "Trees", "from_field": "tree_id", "to": "Visits", "to_field": "tree"}]
        return results, document, texts

    expected["relationships"] = [{"source": "park", "from": "Trees", "from_field": "tree_id", "to": "Visits",
                                  "to_field": "tree"}]
    before = score.run(snapshot, expected)
    monkeypatch.setattr(score, "analyse", improved)
    after = score.run(snapshot, expected)
    worse, better = score.compare(before, after)
    assert worse == []
    assert {line.split(":")[0] for line in better} == {"right_unit", "relationship"}
    assert after["overall"] > before["overall"]


def test_a_code_with_the_wrong_label_fails(snapshot, expected, monkeypatch):
    original = score.analyse

    def mislabelled(layers):
        results, document, texts = original(layers)
        document["layers"][0]["fields"][2]["codes"][0]["label"] = "Poor"
        return results, document, texts

    monkeypatch.setattr(score, "analyse", mislabelled)
    assert score.run(snapshot, expected)["checks"]["codes_kept"]["failed"] == ["park/Trees/state"]


def test_a_leak_through_another_property_fails_even_when_the_field_is_flagged(snapshot, expected, monkeypatch):
    original = score.analyse

    def leaking(layers):
        results, document, texts = original(layers)
        texts[""] += "Alex Example"
        return results, document, texts

    monkeypatch.setattr(score, "analyse", leaking)
    assert score.run(snapshot, expected)["checks"]["personal_hidden"]["failed"] == ["park/Trees/inspector"]


def test_a_crash_is_scored_instead_of_ending_the_run(snapshot, expected, monkeypatch):
    def broken(layers):
        raise ValueError

    monkeypatch.setattr(score, "analyse", broken)
    assert score.run(snapshot, expected)["checks"]["runs"]["percent"] == 0


def test_expectations_that_the_snapshot_cannot_test_are_reported(snapshot, expected):
    gold = expected["layers"]["park/Trees"]
    gold["units"]["height"] = "m"
    gold["missing"]["hgt"] = [-1.0]
    gold["key"] = ["state", "inspector"]
    snapshot[0][1][0]["rows"][1][2:4] = [1, "Alex Example"]
    assert len(score.mistakes(snapshot, expected)) == 3


def test_people_are_replaced_before_a_sample_is_stored():
    layer = _layer(("owner", "", "String", []), ("mail", "", "String", []), ("n", "", "Integer", []),
                   rows=[["Real Person", "real@person.test", 7], [None, " ", 8]])
    rows = collect.protect(layer, {"disguise": {"owner": "name", "mail": "email"}})["rows"]
    assert "Real" not in json.dumps(rows) and rows[0][1].endswith("@example.org")
    assert [row[2] for row in rows] == [7, 8] and rows[1][:2] == [None, " "]
    with pytest.raises(ValueError):
        collect.protect(layer, {"disguise": {"missing": "name"}})


def test_text_columns_keep_codes_with_leading_zeros():
    assert collect._typed(["01", "02"])[0] == "String"
    assert collect._typed(["1", ""]) == ("Integer", [1, None])
    assert collect._typed(["-999.0", " 5.1"]) == ("Double", [-999.0, 5.1])


def test_equal_samples_make_an_equal_snapshot(tmp_path):
    results = [("b", None, [_layer(rows=[])], []), ("a", "0", [_layer(rows=[])], [])]
    first = collect.write_snapshot(results, tmp_path / "one.zip")
    assert first == collect.write_snapshot(results[::-1], tmp_path / "two.zip")
    assert [source for source, _ in score.load(tmp_path / "one.zip")] == ["a", "b"]


def test_extending_a_snapshot_keeps_the_earlier_samples(tmp_path):
    results = [("a", "0", [_layer(rows=[])], []), ("b", None, [_layer(rows=[])], [])]
    collect.write_snapshot(results, tmp_path / "old.zip")
    assert collect.stored(tmp_path / "old.zip", {"b", "c"}) == [results[1]]


def test_field_names_are_changed_as_arcgis_changes_them():
    layer = collect.listing({}, {"name": "Towns"}, b'[{"town-id": 1, "tags": []}]')
    assert [f["name"] for f in layer["fields"]] == ["town_id"] and layer["rows"] == [[1]]


def test_every_source_has_expected_answers_and_every_check_has_a_baseline():
    sources = json.loads((FOLDER / "sources.json").read_text(encoding="utf-8"))["sources"]
    expected = json.loads((FOLDER / "expected.json").read_text(encoding="utf-8"))
    baseline = json.loads((FOLDER / "baseline.json").read_text(encoding="utf-8"))
    paths = {f"{source['id']}/{layer['name']}" for source in sources for layer in source["layers"]}
    assert paths == set(expected["layers"])
    assert all(source["licence"] and source["publisher"] for source in sources)
    assert set(baseline["checks"]) == set(score.CHECKS) and len(baseline["snapshot_sha256"]) == 64
