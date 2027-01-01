# SPDX-License-Identifier: Apache-2.0
"""Accept a missing-value marker only when the surrounding values support it."""
import datetime as dt
import struct

import pytest

from metadata_author import mdgen, profile


def column(values, kind="Double", name="reading", domain=None, others=()):
    """Profile one column, with optional (name, kind, values) neighbours, and return the first field."""
    table = [(name, kind, values), *others]
    schema = [(n, n, k, domain if n == name else None) for n, k, _ in table]
    return mdgen.profile(schema, list(zip(*(v for _, _, v in table), strict=True)))[0]


def found(field):
    return {item["value"]: item["count"] for item in field.get("missing", ())}


DAY = dt.datetime
OLD = DAY(1900, 1, 1)


@pytest.mark.parametrize("values,kind,markers", [
    ([-999, 3, 80], "Integer", {-999: 1}),
    ([-999.9, -23.0, 2500.0], "Double", {-999.9: 1}),
    ([struct.unpack("f", struct.pack("f", -999.9))[0], 4.0], "Single", {-999.9: 1}),
    ([-3.4028234663852886e38, 4.0], "Single", {-3.4028234663852886e38: 1}),
    ([-99, -99, 4, 9], "Integer", {-99: 2}),
    ([999.9, 999.9, 14.0, 35.0], "Double", {999.9: 2}),
    ([99.99, 99.99, 0.0, 0.6], "Double", {99.99: 2}),
    ([-9999, -9999, None], "Integer", {-9999: 2}),
    (["N/A", "4"], "String", {"N/A": 1}),
    (["NA", "SA-01", "SA-07"], "String", {"NA": 1}),
    (["-99", "004", "008"], "String", {"-99": 1}),
    ([DAY(9999, 12, 31, 23, 59, 59, 999000), DAY(2020, 1, 1)], "Date", {dt.date(9999, 12, 31): 1}),
    ([dt.date(9999, 12, 31), dt.date(2020, 1, 1)], "DateOnly", {dt.date(9999, 12, 31): 1}),
    ([DAY(9999, 12, 31, tzinfo=dt.UTC), DAY(2020, 1, 1, tzinfo=dt.UTC)], "TimestampOffset", {dt.date(9999, 12, 31): 1}),
    ([OLD, OLD, DAY(1930, 1, 1)], "Date", {dt.date(1900, 1, 1): 2}),
])
def test_supported_markers_leave_the_values(values, kind, markers):
    field = column(values, kind)
    assert found(field) == markers
    assert field["filled"] == sum(v is not None for v in values)
    ordinary = [v for v in values if v is not None and v not in values[:sum(markers.values())]]
    if ordinary and kind != "String":
        assert field["range"] == [min(ordinary), max(ordinary)]
    assert field["distinct"] == len(set(ordinary))
    assert not {str(v) for v, _ in field.get("values", ())} & {str(m) for m in markers}


@pytest.mark.parametrize("values,kind,name", [
    ([-999, -4000, 20], "Integer", "depth"), ([-999, -600, 20], "Integer", "depth"),
    ([-99, -99, -4, 9], "Integer", "change"), ([-99, 4, 9], "Integer", "change"),
    ([-99.0, -99.0, 10.0], "Double", "longitude"),
    ([999.9, 999.9, 996.0, 1027.0], "Double", "pressure"), ([999.9, 14.0], "Double", "gust"),
    ([99.99, 99.99, 5.0], "Double", "price"), ([999, 999, 4], "Integer", "count"), ([9999, 9999, 4], "Integer", "code"),
    ([999.9, 999.9], "Double", "gust"),
    (["NA", "SA", "AE"], "String", "iso"), (["NA", "EMEA"], "String", "region"), (["NA", "NA"], "String", "note"),
    (["-99", "-12"], "String", "value"), (["None", "Helpful"], "String", "guards"),
    ([OLD, OLD, DAY(1905, 1, 1)], "Date", "built"), ([OLD, DAY(1930, 1, 1)], "Date", "built"),
    ([DAY(1970, 1, 1)] * 2, "Date", "observed"),
])
def test_doubtful_values_stay_ordinary(values, kind, name):
    field = column(values, kind, name)
    assert "missing" not in field
    assert field["distinct"] == len(set(values))
    if kind != "String":
        assert field["range"] == [min(values), max(values)]
    assert sum(n for _, n in field.get("values", [["", len(values)]])) == len(values)


def test_another_field_can_confirm_a_marker():
    gust = ("gust", "Double", [999.9, 999.9, 14.0])
    assert found(column([999.9] * 3, name="snow", others=[gust])) == {999.9: 3}
    assert found(column([-99, 4, 9], "Integer", others=[("size", "Integer", [-99, 1, 2])])) == {-99: 1}
    epoch = [DAY(1970, 1, 1)] * 2
    assert found(column(epoch, "Date", others=[("closed", "Date", epoch)])) == {dt.date(1970, 1, 1): 2}
    assert not found(column([-99, 4, 9], "Integer", others=[("change", "Integer", [-99, -5, 2])]))


def test_empty_positions_need_both_coordinates():
    lat, lon = [0.0, 0.0, 38.8], [0.0, 0.0, -77.1]
    assert found(column(lat, name="lat", others=[("lon", "Double", lon)])) == {0: 2}
    assert not found(column(lat, name="lat", others=[("lon", "Double", [0.0, 5.0, -77.1])]))
    assert not found(column(lat, name="lat"))
    assert not found(column([0.0, 0.4], name="lat", others=[("lon", "Double", [0.0, 30.0])]))


def test_a_declared_code_is_never_a_marker():
    field = column([-99, -99, 1], "Integer", domain={-99: "Not inspected", 1: "Good"})
    assert "missing" not in field and field["codes"][0] == {"code": -99, "label": "Not inspected", "count": 2}
    field = column([-99, -99, 1], "Integer", domain={1: "Good"})
    assert found(field) == {-99: 2} and [c["code"] for c in field["codes"]] == [1]


def test_refused_markers_do_not_change_the_distinct_limit():
    many = [float(-n) for n in range(1, 60)]
    assert column([-99.0, *many])["distinct"] is None
    assert column([-99.0, *many])["range"] == [-99.0, -1.0]
    assert column([-999.0, *many])["range"] == [-59.0, -1.0]


def test_outputs_state_the_marker_and_time_span_ignores_it():
    fields = mdgen.profile([("level", "level", "Double", None), ("seen", "seen", "Date", None),
                            ("phone", "phone", "Integer", None)],
                           [(-999.9, DAY(9999, 12, 31), -999), (4.5, DAY(2020, 5, 1), 7)])
    layer = {"name": "Wells", "geometry": "table", "count": 2, "fields": fields, "notes": []}
    record = profile.profile_doc("Wells", [layer], {}, "008", dt.date(2026, 1, 1))
    assert record["time_span"] == ["2020-05-01", "2020-05-01"]
    level, seen, phone = record["layers"][0]["fields"]
    assert level["missing"] == [{"value": -999.9, "count": 1}] and level["filled"] == 2
    assert seen["missing"] == [{"value": "9999-12-31", "count": 1}]
    assert phone["personal"] and "missing" not in phone
    assert "-999.9 means no value (1 record)" in mdgen.field_table({}, layer)


def test_a_shared_personal_meaning_removes_the_marker():
    fields = mdgen.profile([("ref", "ref", "Integer", None)], [(-999,), (7,)])
    field, = mdgen.suggest_fields([{"name": "Wells", "fields": fields}],
                                  {"ref": {"meaning_en": "Owner phone"}})[0]["fields"]
    assert field["personal"] and "missing" not in field


@pytest.mark.parametrize("text", ["no data", "No data", "NO DATA", "Not known", "Unknown", "\u063a\u064a\u0631 \u0645\u062d\u062f\u062f"])
def test_answers_that_nobody_has_are_no_values(text):
    field = mdgen.profile([("soil", "", "String", {})], iter([(text,), ("clay",), ("sand",)]))[0]
    assert field["missing"] == [{"value": text, "count": 1}] and field["distinct"] == 2
    # A domain that lists the word gives it a meaning.
    field = mdgen.profile([("soil", "", "String", {text: "Not examined"})], iter([(text,), ("clay",)]))[0]
    assert "missing" not in field


def test_a_service_can_be_not_available():
    assert "missing" not in mdgen.profile([("parking", "", "String", {})], iter([("Not available",), ("Free",)]))[0]


def test_the_year_3000_closes_a_valid_record():
    rows = [(dt.date(2020, 1, day),) for day in range(1, 9)] + [(dt.date(3000, 1, 1),)] * 2
    field = mdgen.profile([("enddate", "", "DateOnly", {})], iter(rows))[0]
    assert field["missing"] == [{"value": dt.date(3000, 1, 1), "count": 2}]
