# SPDX-License-Identifier: Apache-2.0
"""Interchange and privacy checks using small, hand-authored profiles."""
import hashlib
import json
from datetime import date, datetime, time
from decimal import Decimal

import pytest

from metadata_author import profile

STAMP = date(2026, 2, 7)
PATH = "Inventory\\Assets"


def snapshot(field, **attributes):
    info = dict(name=PATH, fields=[field], crs="Local survey (WKID 32630)", **attributes)
    return profile.profile_doc("Parks", [info], {PATH: 0}, "006", STAMP, {"owner": "Map team"})


def test_wire_bytes_and_visible_keys():
    answers = {"x": "caf\u00e9", "a": 1}
    expected = '{\n "a": 1,\n "x": "caf\u00e9"\n}\n'.encode()
    assert profile.dumps(answers).encode() == expected
    assert profile.answers_digest(answers) == hashlib.sha256(expected).hexdigest()
    assert profile.answers_digest(answers) != hashlib.sha256(expected.rstrip()).hexdigest()
    record = snapshot({"name": "category", "personal": False, "type": "String"}, notes=["opaque"], query="opaque")
    assert record["profiled"] == "2026-02-07" and record["format"] == 1
    layer, = record["layers"]
    assert (layer["id"], layer["name"], layer["wkid"]) == (0, PATH, 32630)
    assert "opaque" not in json.dumps(record)


@pytest.mark.parametrize("flag", [True, None])
def test_no_cached_content_without_explicit_clearance(flag):
    restricted = {"name": "editor", "type": "Date", "alias": "Editor", "rows": 2, "filled": 2,
                      "range": [STAMP, STAMP], "values": [["opaque", 2]], "stats": {"median": 1}, "distinct": 1, "longest": 5,
                      "suggested": {"basis": "name rule", "private": "opaque"}}
    if flag:
        restricted["personal"] = True
    entry = snapshot(restricted)
    safe, = entry["layers"][0]["fields"]
    assert not {"values", "range", "stats", "distinct", "longest"}.intersection(safe)
    assert "opaque" not in json.dumps(entry)
    assert entry["time_span"] is None


@pytest.mark.parametrize("source,wire", [
    (Decimal("3.00"), 3), (Decimal("7.125"), 7.125), (Decimal("NaN"), None),
    (float("inf"), None), (Decimal("-Infinity"), None), (bytearray(b"x"), None),
    (STAMP, "2026-02-07"), (time(7, 9), "07:09:00"), (datetime(2026, 1, 1), "2026-01-01T00:00:00"),
])
def test_formats_nested_values(source, wire):
    assert profile._plain({1: (source,)}) == {"1": [wire]}


def test_time_range_omits_midnight_only():
    field = {"name": "survey", "type": "Date", "personal": False, "range": [STAMP, datetime(2026, 2, 9, 18, 20)]}
    assert snapshot(field, wkid=3857)["time_span"] == ["2026-02-07", "2026-02-09T18:20:00"]
    assert snapshot(field, wkid=3857)["layers"][0]["wkid"] == 3857


def test_final_meaning_and_known_notes_are_saved():
    field = {"name": "ht", "type": "Double", "personal": False,
             "suggested": {"basis": "name rule", "meaning": "Height", "unit": "m"}}
    layer = dict(name=PATH, fields=[field], notes=[profile.mdgen.GEOMETRY_FAILED, "ERROR at a private path"])
    answers = {"fields": {PATH + "/ht": {"meaning_en": "Height of the tree", "unit": ""}}}
    record, = profile.profile_doc("Parks", [layer], {}, "007", STAMP, answers)["layers"]
    assert record["fields"][0]["meaning"] == {"text": "Height of the tree", "unit": "m", "basis": "author"}
    assert record["fields"][0]["suggested"]["meaning"] == "Height"
    assert record["notes"] == [profile.mdgen.GEOMETRY_FAILED]
    plain, = profile.profile_doc("Parks", [layer], {}, "007", STAMP)["layers"]
    assert plain["fields"][0]["meaning"]["basis"] == "name rule"


def test_codes_and_domains_need_explicit_clearance():
    field = {"name": "grade", "type": "String", "codes": [{"code": "x", "label": "opaque", "count": 1}],
             "domain": {"name": "opaque", "kind": "coded"}, "codes_omitted": 300}
    hidden, = snapshot(dict(field, personal=True))["layers"][0]["fields"]
    assert "opaque" not in json.dumps(hidden) and "codes_omitted" not in hidden
    shown, = snapshot(dict(field, personal=False))["layers"][0]["fields"]
    assert shown["codes"] == field["codes"] and shown["domain"]["name"] == "opaque"


def _run(count, names, **changes):
    fields = [{"name": name, "type": "String"} for name in names]
    return dict({"name": "Sites", "geometry": "points", "count": count, "filtered": False, "fields": fields}, **changes)


def _changes(old, new, map_name="Map"):
    text = json.dumps({"format": 1, "map": "Map", "profiled": "2026-01-02", "layers": [old]})
    profile.add_changes([new], map_name, text)
    return new.get("changes")


def test_changes_since_the_last_run():
    assert _changes(_run(3, ["a", "b"]), _run(5, ["b", "c", "d"])) == {
        "since": "2026-01-02", "lines": ["5 points, 2 more than before", "New fields: c and d", "Removed field: a"]}
    assert _changes(_run(3, ["a"]), _run(3, ["a"])) is None
    assert _changes(_run(3, ["a"]), _run(3, ["a"], name="Other")) is None
    assert _changes(_run(3, ["a"]), _run(5, ["a"]), "Another map") is None
    # A new filter hides rows, which is no change of the data.
    assert _changes(_run(3, ["a"]), _run(2, ["a"], filtered=True)) is None
    assert _changes(_run(3, ["a"], filtered=True), _run(2, ["a"], filtered=True)) is None


def test_an_edited_file_cannot_put_private_text_in_the_metadata():
    assert _changes(_run(3, ["a", "person@example.invalid", "x" * 500]), _run(3, ["a"])) is None


@pytest.mark.parametrize("text", ["", "{", "[]", "null", '{"format": 1, "map": "Map"}', '{"format": 1, "map": "Map", "profiled": 3, "layers": []}',
                                  '{"format": 1, "map": "Map", "profiled": "2026-01-02", "layers": [{"name": []}]}'])
def test_an_unreadable_profile_says_nothing(text):
    layer = _run(3, ["a"])
    profile.add_changes([layer], "Map", text)
    assert "changes" not in layer


@pytest.mark.parametrize("name", ["\ud800x", "a\x00b", "line\nbreak"])
def test_a_damaged_name_in_an_old_profile_is_not_repeated(name):
    assert not profile._known(name) and profile._known("old_kind")
