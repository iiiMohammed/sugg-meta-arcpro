# SPDX-License-Identifier: Apache-2.0
"""Records that break a rule are named by object ID, and their values stay out of every output."""
import csv
import io
import json
import math
import struct
import sys
from contextlib import nullcontext
from datetime import UTC, date, datetime, time, timedelta, timezone
from types import SimpleNamespace as Obj

import pytest

from metadata_author import checks, mdgen, profile, readers

SECRET = "\u0633\u0631"


def structure(columns, domains=None, subtypes=None, unread=False, certain=None):
    return readers._Schema([(name, name, kind, codes) for name, (kind, codes) in columns.items()], domains or {}, subtypes,
                           unread, frozenset(domains or ()), certain or {}, certain or {}, ())


def city(monkeypatch, hydrants=None, **changes):
    """Hydrants with a code, a range, a subtype and a link, and the zones that they name."""
    coded, ranged = {"name": "Material", "kind": "coded"}, {"name": "Pressure", "kind": "range", "range": [0, 50]}
    subtypes = {"field": "kind", "items": [
        {"code": 1, "name": "Pillar", "fields": [{"field": "state", "domain": coded, "codes": {1: "Dry", 2: "Wet"}}]},
        {"code": 2, "name": "Buried", "fields": [{"field": "state", "domain": coded, "codes": {3: "Deep"}}]},
        {"code": 3, "name": "Other", "fields": []}]}
    names = ["hydrant_id", "material", "pressure", "kind", "state", "zone_id"]
    rows = hydrants or [(f"H{n}", "S", 20.0, 1, 1, f"Z{n % 5}") for n in range(40)]
    tables = {
        "Hydrants": (names, rows, structure({
            "hydrant_id": ("String", {}), "material": ("String", {"S": "Steel", "P": "PVC"}), "pressure": ("Double", {}),
            "kind": ("SmallInteger", {1: "Pillar", 2: "Buried", 3: "Other"}),
            "state": ("SmallInteger", {1: "Dry", 2: "Wet", 3: "Deep"}), "zone_id": ("String", {})},
            {"material": coded, "pressure": ranged, "state": {"varies_by_subtype": True}}, subtypes,
            certain={"material": {"S": "Steel", "P": "PVC"}, "pressure": None, "kind": {1: "", 2: "", 3: ""}})),
        "Zones": (["zone_id"], [(f"Z{n}",) for n in range(5)], structure({"zone_id": ("String", {})}))}
    items, layers = [], []
    for name, (columns, data, schema) in tables.items():
        items.append(Obj(longName=name, names=columns, rows=data))
        fields = mdgen.profile([(*column, False, schema.listed.get(column[0])) for column in schema.columns], iter(data))
        layer = {"name": name, "geometry": "table", "count": len(data), "notes": [], "filtered": False, "joined": False,
                 "_query": False, "_schema": schema, "_certain": schema.certain, "fields": fields}
        layers.append(mdgen.attach_domains(layer, schema.domains, schema.subtypes))
    layers[0].update(changes)

    def cursor(item, columns):
        found = [(number, *row) for number, row in enumerate(item.rows, 1)]
        return nullcontext(iter([tuple(row[0 if c == "OID@" else item.names.index(c) + 1] for c in columns) for row in found]))

    monkeypatch.setitem(sys.modules, "arcpy", Obj(Describe=lambda item: Obj(), da=Obj(SearchCursor=cursor)))
    mdgen.suggest_fields(layers, keep=True)
    return items, layers


BROKEN = [(f"H{n}", "S", 20.0, 1, 1, f"Z{n % 5}") for n in range(40)]
BROKEN[3] = ("H3", SECRET, 20.0, 1, 1, "Z1")
BROKEN[4] = ("H4", "P", 987.5, 1, 1, "Z1")
BROKEN[5] = ("H5", "P", 20.0, 9, 1, "Z1")
BROKEN[6] = ("H6", "P", 20.0, 2, 1, "Z1")
BROKEN[7] = ("H7", "P", 20.0, 1, 1, "Z77")
BROKEN[8] = ("H9", "P", 20.0, 1, 1, "Z1")
# Nothing is wrong with empty values, a placeholder or a subtype without a rule for the field.
BROKEN[10] = ("H10", None, None, 3, 77, " ")
BROKEN[11] = ("H11", "", -999.0, None, 1, None)
EXPECTED = {("material", "code"): [4], ("pressure", "range"): [5], ("kind", "subtype"): [6], ("state", "subtype"): [7],
            ("zone_id", "link"): [8], ("hydrant_id", "repeated key"): [9, 10]}


def found(layer):
    return {(check.field, check.rule): check.ids for check in layer["rule_checks"]}


def test_every_rule_names_exactly_its_records(monkeypatch):
    items, layers = city(monkeypatch, BROKEN)
    readers.check_rules(items, layers)
    assert found(layers[0]) == EXPECTED and layers[1]["rule_checks"] == []
    assert not layers[0]["notes"]
    records = {(entry["field"], entry["rule"]): entry for entry in profile._layer_record(layers[0], {}, {})["rule_checks"]}
    assert records["hydrant_id", "repeated key"] == {"field": "hydrant_id", "rule": "repeated key", "records": 2, "listed": 2}


def test_clean_data_breaks_nothing(monkeypatch):
    items, layers = city(monkeypatch)
    readers.check_rules(items, layers)
    assert found(layers[0]) == {key: [] for key in EXPECTED if key[1] != "repeated key"}
    assert mdgen.check_box({}, layers[0]) == ""


def test_the_list_and_the_warnings_hold_no_values(monkeypatch):
    items, layers = city(monkeypatch, BROKEN)
    readers.check_rules(items, layers)
    text = checks.listing(layers)
    rows = list(csv.DictReader(io.StringIO(text)))
    assert [(row["field"], int(row["object_id"])) for row in rows] == [(f, n) for (f, _), ids in EXPECTED.items() for n in ids]
    box = mdgen.check_box({}, layers[0])
    for value in (SECRET, "987", "Z77", "H9"):
        assert value not in text and value not in box
    assert "material: 1 record with a code" in box and "zone_id: check 1 record" in box and "Zones" in box
    assert checks.is_own(text) and not checks.is_own("layer,object_id\n")


def test_personal_fields_are_left_out(monkeypatch):
    items, layers = city(monkeypatch, BROKEN)
    for field in layers[0]["fields"]:
        field["personal"] = field["name"] in ("material", "kind")
    readers.check_rules(items, layers)
    reasons = {check.field: check.reason for check in layers[0]["rule_checks"]}
    assert reasons["material"] == reasons["kind"] == reasons["state"] == checks.PERSONAL and not reasons["pressure"]
    assert "material" not in checks.listing(layers) and not layers[0]["notes"]


@pytest.mark.parametrize("key", ["filtered", "joined", "_query"])
def test_a_link_to_a_table_with_hidden_records_is_not_checked(monkeypatch, key):
    items, layers = city(monkeypatch, BROKEN)
    layers[1][key] = True
    readers.check_rules(items, layers)
    link, = (check for check in layers[0]["rule_checks"] if check.rule == checks.LINK)
    assert link.record() == {"field": "zone_id", "rule": "link", "records": None, "reason": checks.HIDDEN}
    assert layers[0]["notes"] == [mdgen.RULES_NOT_CHECKED] and mdgen.RULES_NOT_CHECKED in mdgen.NOTES


def test_a_query_layer_gets_counts_without_a_list(monkeypatch):
    items, layers = city(monkeypatch, BROKEN, _query=True)
    readers.check_rules(items, layers)
    assert {(c.field, c.rule): c.records for c in layers[0]["rule_checks"]} == {key: len(ids) for key, ids in EXPECTED.items()}
    assert not any(check.ids for check in layers[0]["rule_checks"])


@pytest.mark.parametrize("fault", [RuntimeError, OSError, ValueError])
def test_a_failed_read_is_no_clean_result(monkeypatch, fault):
    items, layers = city(monkeypatch, BROKEN)

    def broken(*args):
        raise fault("private diagnostic")

    sys.modules["arcpy"].da.SearchCursor = broken
    readers.check_rules(items, layers)
    assert {check.record()["records"] for check in layers[0]["rule_checks"]} == {None}
    assert mdgen.RULES_NOT_CHECKED in layers[0]["notes"] and "private" not in repr(layers[0]["notes"])


def test_the_check_can_be_cancelled(monkeypatch):
    items, layers = city(monkeypatch, BROKEN)
    with pytest.raises(readers.Cancelled):
        readers.check_rules(items, layers, lambda: True)


@pytest.mark.parametrize("unread,name,reason", [(True, "material", checks.UNREAD), (False, "T.material", checks.JOINED)])
def test_domains_are_not_trusted_without_their_subtypes(unread, name, reason):
    subtypes = None if unread else {"field": "kind", "items": [{"code": 1, "name": "A", "fields": []}]}
    schema = structure({name: ("String", {"S": "Steel"})}, {name: {"name": "M", "kind": "coded"}}, subtypes, unread)
    check, = checks.plan(schema, {"fields": [{"name": name, "personal": False}]})
    assert (check.field, check.reason) == (name, reason)


def test_a_coded_domain_without_readable_codes_is_not_checked():
    schema = structure({"a": ("String", {})}, {"a": {"name": "M", "kind": "coded"}}, certain={"a": {}})
    check, = checks.plan(schema, {"fields": [{"name": "a", "personal": False}]})
    assert check.reason == checks.UNREAD


SINGLE = struct.unpack("f", struct.pack("f", 0.1))[0]


@pytest.mark.parametrize("test,kind,good,bad", [
    (checks.in_range([0.1, 5], "Single"), "Single", SINGLE, 0.09), (checks.in_range([0.2, SINGLE], "Double"), "Double", None, 0.3),
    (checks.in_codes({0.1: "a"}, "Single"), "Single", SINGLE, 0.2), (checks.in_codes({1: "a"}, "Double"), "Double", 1.0, 1.5),
    (checks.in_range([date(2020, 1, 1), date(2020, 2, 1)], "DateOnly"), "DateOnly", date(2020, 1, 5), date(2021, 1, 1)),
    (checks.in_codes({"a": "A"}, "String"), "String", "a", "A")])
def test_values_are_compared_as_stored(test, kind, good, bad):
    assert (good is None or test(good)) and not test(bad)


@pytest.mark.parametrize("test,value", [
    (checks.in_codes({"1": "a"}, "Integer"), 1), (checks.in_range([0, 5], "Date"), datetime(2020, 1, 1)),
    (checks.in_range([datetime(2020, 1, 1), datetime(2021, 1, 1)], "TimestampOffset"), datetime(2020, 5, 1, tzinfo=UTC))])
def test_different_kinds_stop_the_rule(test, value):
    check = checks.Check("f", checks.CODE, test)
    checks.run([check], ["f"], [(1, value), (2, value)])
    assert check.record()["reason"] == checks.DIFFERENT


def test_a_long_list_is_cut_and_still_counted(monkeypatch):
    monkeypatch.setattr(checks, "MAX_LISTED", 3)
    check = checks.Check("f", checks.CODE, checks.in_codes({1: "a"}, "Integer"))
    checks.run([check], ["f"], ((n, 2) for n in range(10)))
    assert (check.records, check.ids) == (10, [0, 1, 2])


def test_a_spreadsheet_runs_no_name():
    check = checks.Check("=cmd()", checks.CODE)
    check.add(5)
    row, = csv.DictReader(io.StringIO(checks.listing([{"name": "@SUM", "rule_checks": [check]}])))
    assert row["layer"] == "'@SUM" and row["field"] == "'=cmd()"


@pytest.mark.parametrize("name", ["a;=1+41;b", "a\t=1+41", "a\n=1+41", 'a";=1+41;"', 'a;"=1+41"', "a; @SUM(1)", " =1"])
@pytest.mark.parametrize("separator", [",", ";", "\t"])
def test_no_part_of_a_name_starts_a_formula(name, separator):
    code, link = checks.Check(name, checks.CODE), checks.Check("v", checks.LINK, to=name)
    code.add(5)
    link.add(6)
    text = checks.listing([{"name": name, "rule_checks": [code, link]}])
    rows = [row for reader in (csv.reader(io.StringIO(text), delimiter=separator), csv.reader(text.splitlines(), delimiter=separator))
            for row in reader]
    assert not any(cell.lstrip().startswith(("=", "+", "-", "@")) for row in rows for cell in row)


CODES = {n: str(n) for n in range(1, 41)}


@pytest.mark.parametrize("different", [3, 40])
def test_every_run_warns_about_unlisted_codes(different):
    values = [n % different + 1 for n in range(400)] + [99, 99, -999, -999]
    fields = mdgen.profile([("kind", "kind", "Integer", CODES, False, CODES)], [(v,) for v in values])
    layer = {"name": "Signs", "fields": fields}
    assert "kind: 2 records with a code that the domain does not list" in mdgen.check_box({}, layer)
    assert "_unlisted" not in json.dumps(profile._layer_record(dict(layer, crs=""), {}, {}))


@pytest.mark.parametrize("values,warned", [([0, 50, -999, -999], False), ([0, 51], True), ([None], False)])
def test_every_run_warns_about_a_range(values, warned):
    layer = {"name": "Signs", "notes": [], "_certain": {"load": None}, "fields": mdgen.profile([("load", "load", "Double", {}, False)], [(v,) for v in values])}
    mdgen.attach_domains(layer, {"load": {"name": "Load", "kind": "range", "range": [0, 50]}})
    assert ("load: some values are outside" in mdgen.check_box({}, layer)) is warned


def test_numbers_and_plain_text_match_as_in_the_links(monkeypatch):
    sites = mdgen.profile([("region_id", "region_id", "Integer", {}, False)], [(n % 5 if n else 99,) for n in range(100)])
    regions = mdgen.profile([("region_id", "region_id", "String", {}, False)], [(str(n),) for n in range(5)])
    layers = [{"name": "Sites", "fields": sites}, {"name": "Regions", "fields": regions}]
    mdgen.suggest_fields(layers, keep=True)
    target = layers[0]["_targets"]["region_id"]
    assert target.holds(3) and target.holds("3") and not target.holds(99)
    mdgen.suggest_fields(layers)
    assert "_targets" not in layers[0]


def real_schema(monkeypatch, fields, domains, subtypes=None, table="Pipes", kinds=None):
    """Read a schema through a stand-in for ArcGIS. fields maps a name to its type and domain."""
    defined = [Obj(name=name, domainType="Range" if isinstance(codes, list) else "CodedValue",
                   codedValues=None if isinstance(codes, list) else codes, range=codes if isinstance(codes, list) else None,
                   type=(kinds or {}).get(name, "Text"))
               for name, codes in domains.items()]
    by_name = {domain.name: domain for domain in defined}
    monkeypatch.setitem(sys.modules, "arcpy", Obj(da=Obj(
        ListDomains=lambda _: defined, ListSubtypes=lambda path: {
            code: {"Name": f"Type {code}", "SubtypeField": "kind", "FieldValues": {
                field: (None, by_name.get(domain)) for field, domain in own.items()}}
            for code, own in subtypes.items()} if subtypes else {0: {"Name": "", "SubtypeField": "", "FieldValues": {}}})))
    return readers._schema(Obj(path="a.gdb", catalogPath="a.gdb/" + table, fields=[
        Obj(name=name, aliasName=name, type=kind, domain=domain) for name, (kind, domain) in fields.items()]))


def both_ways(schema, rows):
    """Return the lines of a normal run, and the records found by the full check."""
    fields = mdgen.profile([(*c, False, schema.listed.get(c[0])) for c in schema.columns], iter(rows))
    layer = {"name": "Pipes", "notes": [], "fields": fields, "_certain": schema.certain}
    mdgen.attach_domains(layer, schema.domains, schema.subtypes)
    lines = mdgen._rule_lines(layer)
    active = [check for check in checks.plan(schema, layer) if not check.reason]
    names = [c[0] for c in schema.columns]
    checks.run(active, names, [(number, *row) for number, row in enumerate(rows, 1)], "kind")
    return lines, {check.field: check.ids for check in active}


KIND = {"kind": ("SmallInteger", "")}


def test_the_domain_of_the_subtypes_replaces_the_own_one(monkeypatch):
    schema = real_schema(monkeypatch, {**KIND, "mat": ("String", "Old")}, {"Old": {"S": "a", "P": "b"}, "New": {"A": "c"}},
                         {1: {"mat": "New"}, 2: {"mat": "New"}})
    lines, ids = both_ways(schema, [(1, "A"), (1, "S"), (2, "P"), (2, "Z")])
    assert ids["mat"] == [2, 3, 4] and lines == ["mat: 3 records with a code that the domain does not list"]


@pytest.mark.parametrize("other", ["Span", None])
@pytest.mark.parametrize("own", ["", "Wet"])
def test_a_subtype_without_codes_raises_no_warning(monkeypatch, other, own):
    schema = real_schema(monkeypatch, {**KIND, "state": ("SmallInteger", own)}, {"Wet": {1: "a", 2: "b"}, "Span": [10, 90]},
                         {1: {"state": "Wet"}, 2: {"state": other}})
    assert both_ways(schema, [(1, 1), (1, 2), (2, 77), (2, 77)]) == ([], {"kind": [], "state": []})


@pytest.mark.parametrize("own", ["", "Third", "Span"])
def test_every_run_warns_about_a_code_that_no_subtype_lists(monkeypatch, own):
    schema = real_schema(monkeypatch, {**KIND, "state": ("SmallInteger", own)},
                         {"Wet": {1: "a", 2: "b"}, "Dry": {3: "c"}, "Third": {78: "d"}, "Span": [10, 90]},
                         {1: {"state": "Wet"}, 2: {"state": "Dry"}})
    rows = [(1, 1), (2, 3), (1, 77), (2, 78)]
    lines, ids = both_ways(schema, rows)
    assert ids["state"] == [3, 4] and lines == ["state: 2 records with a code that the domain does not list"]
    # A record without a known subtype can hold any value.
    for kind in (None, 9):
        assert not any("state" in line for line in both_ways(schema, rows[:2] + [(kind, 77)])[0])


def test_a_general_name_is_no_key_that_repeats():
    parks = mdgen.profile([("park_id", "park_id", "String", {}, False), ("code", "code", "String", {}, False)],
                          [(f"P{n}", f"C{n % 95}") for n in range(100)])
    layers = [{"name": "Parks", "fields": parks}]
    mdgen.suggest_fields(layers, keep=True)
    assert "_repeated" not in layers[0]


def test_an_own_domain_that_no_subtype_keeps_is_no_rule(monkeypatch):
    schema = real_schema(monkeypatch, {**KIND, "state": ("SmallInteger", "Wet")}, {"Wet": {1: "a"}},
                         {1: {"state": None}, 2: {"state": None}})
    assert both_ways(schema, [(1, 7), (2, 8)]) == ([], {"kind": []})


def test_the_domains_of_a_joined_table_are_not_trusted(monkeypatch):
    schema = real_schema(monkeypatch, {"Pipes.mat": ("String", "Mat"), "Pumps.mat": ("String", "Mat")}, {"Mat": {"S": "a"}})
    lines, ids = both_ways(schema, [("X", "X")])
    assert ids == {"Pipes.mat": [1]} and lines == ["Pipes.mat: 1 record with a code that the domain does not list"]
    layer = {"fields": [{"name": name, "personal": False} for name in ("Pipes.mat", "Pumps.mat")]}
    assert {check.field: check.reason for check in checks.plan(schema, layer)} == {"Pipes.mat": "", "Pumps.mat": checks.JOINED}


@pytest.mark.parametrize("kind,domain,values", [
    ("Integer", {"1": "a"}, [1, 1]), ("DateOnly", {datetime(2020, 1, 1): "a"}, [date(2020, 1, 1)] * 2),
    ("Integer", {"1": "a"}, list(range(60))), ("Single", [0, 3.45e38], [5.0]), ("Single", {3.45e38: "a"}, [3.45e38]),
    ("Double", [None, 5], [9.0]), ("Double", [0, None], [-9.0])])
def test_a_rule_that_cannot_be_compared_says_nothing(monkeypatch, kind, domain, values):
    schema = real_schema(monkeypatch, {"v": (kind, "D")}, {"D": domain})
    lines, ids = both_ways(schema, [(value,) for value in values])
    assert lines == [] and ids.get("v", []) == []


@pytest.mark.parametrize("repeats", [1, 2])
def test_a_listed_code_that_looks_like_a_placeholder(monkeypatch, repeats):
    stored = struct.unpack("f", struct.pack("f", -99.9))[0]
    schema = real_schema(monkeypatch, {"v": ("Single", "D")}, {"D": {-99.9: "None", **{float(n): str(n) for n in range(40)}}})
    assert both_ways(schema, [(float(n),) for n in range(40)] + [(stored,)] * repeats) == ([], {"v": []})


def test_a_table_without_object_ids_gets_counts(monkeypatch):
    items, layers = city(monkeypatch, BROKEN)
    sys.modules["arcpy"].Describe = lambda item: Obj(hasOID=False)
    readers.check_rules(items, layers)
    assert all(check.records and not check.ids for check in layers[0]["rule_checks"])


def shapes(monkeypatch, kinds, rows, **changes):
    """Check a layer of points. Each row ends with its position, or None for no shape."""
    layer = {"name": "Signs", "geometry": "points", "count": len(rows), "notes": [], "filtered": False, "joined": False, "_query": False,
             "_single_points": True, "_schema": structure({name: (kind, {}) for name, kind in kinds.items()}),
             "fields": mdgen.profile([(name, name, kind, {}, False) for name, kind in kinds.items()], (row[:-1] for row in rows)), **changes}
    places = {**{name: at for at, name in enumerate(kinds, 1)}, checks.BYTES: -1, checks.POINT: -2, checks.TEXT: -3}

    def cursor(item, columns):
        found = [(number, *row[:-1], "POINT EMPTY" if row[-1] is None else "POINT Z ({} {} {})".format(*row[-1], number), row[-1] or (None, None), row[-1] and struct.pack("<2d", *row[-1])) for number, row in enumerate(rows, 1)]
        return nullcontext(iter([tuple(row[0 if c == "OID@" else places[c]] for c in columns) for row in found]))

    monkeypatch.setitem(sys.modules, "arcpy", Obj(Describe=lambda item: Obj(), da=Obj(SearchCursor=cursor)))
    monkeypatch.setattr(readers, "_read_view", lambda item, spatial: nullcontext(item))
    mdgen.suggest_fields([layer], keep=True)
    readers.check_rules([Obj(longName="Signs")], [layer])
    return layer


DAY = datetime(2024, 1, 1)
SIGNS = {"sign_id": "String", "text": "String", "start_date": "Date", "end_date": "Date"}


def signs(count=30):
    return [(f"S{n}", "Stop", DAY, DAY.replace(month=2), (46 + n / 100, 24.0)) for n in range(count)]


def test_a_repeated_feature_a_wrong_order_and_an_empty_position(monkeypatch):
    rows = signs()
    clean = shapes(monkeypatch, SIGNS, rows)
    assert found(clean) == {("end_date", "date order"): [], ("Shape", "same feature"): [], ("Shape", "position 0, 0"): []}
    assert mdgen._rule_lines(clean) == []
    rows[4] = ("S99", *rows[9][1:])
    rows[6] = (*rows[6][:3], datetime(2023, 5, 5), rows[6][4])
    rows[7] = (*rows[7][:4], (0.0, 0.0))
    rows[8] = (*rows[8][:4], None)
    layer = shapes(monkeypatch, SIGNS, rows)
    assert found(layer) == {("end_date", "date order"): [7], ("Shape", "same feature"): [5, 10], ("Shape", "position 0, 0"): [8]}
    assert mdgen._rule_lines(layer) == [
        "end_date: 1 record with a date before start_date", "check 2 records with the same shape and values as another record, apart from their numbers",
        "check 1 record at the position 0, 0, far from the others"]
    assert "2023" not in checks.listing([layer]) and all(not check.first for check in layer["rule_checks"] if check.rule == checks.SAME)


def test_the_same_place_with_other_values_is_no_repeat(monkeypatch):
    rows = signs(3)
    rows[1] = (*rows[1][:1], "Yield", *rows[0][2:])
    assert found(shapes(monkeypatch, SIGNS, rows))["Shape", "same feature"] == []


def test_a_second_number_does_not_hide_a_repeat(monkeypatch):
    kinds = {"asset_id": "Integer", "serial_no": "String", "fid": "Integer", "note": "String"}
    rows = [(n, f"S-{n}", n, "Stop", (n % 5 + 1.0, 2.0)) for n in range(6)]
    assert found(shapes(monkeypatch, kinds, rows))["Shape", "same feature"] == [1, 6]


@pytest.mark.parametrize("name,values", [
    ("depth_cm", range(10, 80, 10)), ("pm10", (41, 55, 38, 62)), ("flat", range(100, 106)), ("seen", ("2024-05-01", "2024-05-02")),
    ("\u0648\u062d\u062f\u0629", ("A-1", "A-2")), ("note", ("House 1", "House 2"))])
def test_different_values_at_one_place_are_no_repeat(monkeypatch, name, values):
    kind = "String" if isinstance(values[0], str) else "Integer"
    assert found(shapes(monkeypatch, {name: kind}, [(value, (1.0, 2.0)) for value in values]))["Shape", "same feature"] == []


def test_a_code_without_a_name_is_seen_only_in_a_larger_table(monkeypatch):
    def rows(count):
        return [(f"ITI{n:04}", f"2024-05-01T{n}", (n % (count - 1) + 1.0, 2.0)) for n in range(count)]
    kinds = {"walk": "String", "seen": "String"}
    for count, expected in ((150, [1, 150]), (20, [])):
        assert found(shapes(monkeypatch, {"walk": "String"}, [(r[0], r[2]) for r in rows(count)]))["Shape", "same feature"] == expected
        assert found(shapes(monkeypatch, kinds, rows(count)))["Shape", "same feature"] == []
    # Flats have the same names in other buildings.
    flats = [(f"A-{n % 50}", (n // 50 + 1.0, 2.0)) for n in range(200)]
    assert found(shapes(monkeypatch, {"flat": "String"}, flats))["Shape", "same feature"] == []


def test_two_features_at_one_place_with_another_height_are_no_repeat(monkeypatch):
    rows = [("Stop", (1.0, 2.0)), ("Stop", (1.0, 2.0)), ("Stop", None), ("Stop", None)]
    assert found(shapes(monkeypatch, {"text": "String"}, rows))["Shape", "same feature"] == [1, 2]
    assert found(shapes(monkeypatch, {"text": "String"}, rows, _heights=True))["Shape", "same feature"] == []


def test_an_empty_shape_is_no_place():
    check = checks.Same([])
    for shape in (None, "POINT Z EMPTY", "POINT ZM (nan nan nan nan)", struct.pack("<BII", 1, 3, 0), struct.pack("<BI2d", 1, 1, math.nan, math.nan)):
        for number in range(3):
            check.see_row([shape], number)
    assert check.records == 0


def test_an_unreadable_shape_leaves_the_other_rules(monkeypatch):
    layer = shapes(monkeypatch, SIGNS, [(*row[:3], datetime(2020, 1, 1), row[4]) for row in signs(3)])
    cursor = sys.modules["arcpy"].da.SearchCursor

    def broken(item, columns):
        if checks.BYTES in columns:
            raise RuntimeError("bad shape")
        return cursor(item, columns)
    sys.modules["arcpy"].da.SearchCursor = broken
    readers.check_rules([Obj(longName="Signs")], [layer])
    assert {check.rule: (check.records, check.reason) for check in layer["rule_checks"]} == {
        checks.ORDER: (3, ""), checks.SAME: (0, checks.FAILED), checks.ORIGIN: (0, checks.FAILED)}


def test_overseas_places_do_not_hide_an_empty_position(monkeypatch):
    rows = [(str(n), place) for n, place in enumerate([(2 + n / 100, 48.0) for n in range(120)] + [(55.0, -21.0), (-61.0, 16.0), (0.0, 0.0)])]
    assert found(shapes(monkeypatch, {"text": "String"}, rows))["Shape", "position 0, 0"] == [123]
    grid = [(str(n), (float(n % 11 - 5), float(n // 11 - 5))) for n in range(121)]
    assert found(shapes(monkeypatch, {"text": "String"}, grid))["Shape", "position 0, 0"] == []


def test_the_last_editor_does_not_hide_a_repeat(monkeypatch):
    kinds = {"text": "String", "edited": "Date"}
    schema = structure({name: (kind, {}) for name, kind in kinds.items()})._replace(tracking=frozenset({"edited"}))
    rows = [("Stop", DAY, (1.0, 2.0)), ("Stop", DAY.replace(year=2025), (1.0, 2.0))]
    assert found(shapes(monkeypatch, kinds, rows, _schema=schema))["Shape", "same feature"] == [1, 2]


@pytest.mark.parametrize("end,wrong", [(datetime(2024, 1, 5), False), (datetime(2024, 1, 5, 9), True), (datetime(2024, 1, 4), True)])
def test_an_end_date_without_a_time_covers_its_day(end, wrong):
    check = checks.Order("start_date", "end_date")
    check.see_row([datetime(2024, 1, 5, 10), end], 1)
    assert check.records == wrong


@pytest.mark.parametrize("others", [[(-5.0, -5.0), (5.0, 5.0)], [(1.0, 1.0), (9.0, 9.0)], [(5.0, 5.0)], []])
def test_a_layer_around_the_origin_has_real_points_there(monkeypatch, others):
    rows = [(str(n), place) for n, place in enumerate([(0.0, 0.0), *others])]
    assert found(shapes(monkeypatch, {"text": "String"}, rows))["Shape", "position 0, 0"] == []


@pytest.mark.parametrize("start,end,records,reason", [
    (datetime(1899, 12, 30, 18), datetime(1899, 12, 30, 2), 0, ""), (DAY, datetime(1900, 1, 1), 0, ""), (date(2024, 1, 1), date(1970, 1, 1), 0, ""),
    (datetime(2024, 5, 1, 23, tzinfo=UTC), datetime(2024, 5, 2, tzinfo=timezone(timedelta(hours=3))), 0, ""),
    (datetime(2024, 5, 3, 23, tzinfo=UTC), datetime(2024, 5, 2, tzinfo=timezone(timedelta(hours=3))), 1, ""),
    (date(2024, 1, 2), date(2024, 1, 1), 1, ""), (DAY, datetime(1969, 12, 31, 16), 0, ""), (DAY, datetime(1, 1, 1), 0, ""),
    (datetime(9999, 12, 31, 12), datetime(9999, 12, 31), 0, ""), (DAY, DAY.replace(tzinfo=UTC), 0, checks.DIFFERENT)])
def test_an_end_without_a_real_date_or_in_another_time_zone_is_compared_with_care(start, end, records, reason):
    check = checks.Order("start_date", "end_date")
    check.see_row([start, end], 1)
    assert (check.records, check.reason) == (records, reason)


@pytest.mark.parametrize("other", ["baum_nr", "num_arbre", "flurnummer", "flurstuecks_nr"])
def test_a_second_likely_number_does_not_hide_a_repeat(monkeypatch, other):
    rows = [(n, 5000 + n, "Stop", (n % 149 + 1.0, 2.0)) for n in range(150)]
    layer = shapes(monkeypatch, {"parcel_id": "Integer", other: "Integer", "text": "String"}, rows)
    assert found(layer)["Shape", "same feature"] == [1, 150]


def test_text_named_like_a_joined_row_number_is_compared(monkeypatch):
    rows = [("Fire", (1.0, 2.0)), ("Water", (1.0, 2.0))]
    assert found(shapes(monkeypatch, {"fid_category": "String"}, rows))["Shape", "same feature"] == []
    assert found(shapes(monkeypatch, {"FID_Zones": "Integer"}, [(n, place) for n, (_, place) in enumerate(rows)]))["Shape", "same feature"] == [1, 2]


def test_personal_dates_are_not_compared():
    names = ("start_date", "end_date")
    schema = structure({name: ("Date", {}) for name in names})
    for private, reason in ((names[0], checks.PERSONAL), (names[1], checks.PERSONAL), ("", "")):
        check, = checks.plan(schema, {"fields": [{"name": name, "personal": name == private} for name in names]})
        assert (check.rule, check.reason) == (checks.ORDER, reason)


def test_a_geodatabase_gives_a_tiny_number_for_the_empty_position(monkeypatch):
    tiny = 5.684341886080802e-14
    rows = [(str(n), (46 + n / 100, 24.0)) for n in range(30)] + [("x", (tiny, tiny))]
    assert found(shapes(monkeypatch, {"text": "String"}, rows))["Shape", "position 0, 0"] == [31]


def test_too_many_codes_are_a_reason(monkeypatch):
    monkeypatch.setattr(checks, "MAX_COMPARED", 200)
    check = checks.Same("abc", "abc")
    check.leave_out(checks.codes([[f"{c}{n:04}" for c in "ABC"] for n in range(150)], 3))
    assert check.reason == checks.TOO_MANY


def test_too_many_records_are_not_compared(monkeypatch):
    monkeypatch.setattr(checks, "MAX_COMPARED", 10)
    layer = shapes(monkeypatch, SIGNS, signs())
    assert [check.reason for check in layer["rule_checks"] if check.rule == checks.SAME] == [checks.TOO_MANY]


def test_tables_and_joined_tables_get_no_shape_rule(monkeypatch):
    layer = shapes(monkeypatch, SIGNS, signs(), geometry="table", _single_points=False)
    assert set(found(layer)) == {("end_date", "date order")}


@pytest.mark.parametrize("names,pairs", [
    (["valid_from", "valid_to"], [("valid_from", "valid_to")]), (["StartDate", "EndDate"], [("StartDate", "EndDate")]),
    (["restart_date", "end_date"], []), (["date_opened", "date_closed"], []), (["LastStart", "LastEnd"], []),
    (["blast_start", "blast_end"], [("blast_start", "blast_end")]), (["prevention_from", "prevention_to"], [("prevention_from", "prevention_to")]),
    (["Restarts.start_date", "Restarts.end_date"], [("Restarts.start_date", "Restarts.end_date")]), (["start_date"], []), (["inspected", "edited"], [])])
def test_only_names_pair_two_dates(names, pairs):
    assert checks.date_pairs(dict.fromkeys(names, "Date")) == pairs
    assert checks.date_pairs({name: kind for name, kind in zip(names, ("Date", "DateOnly"))}) == []


def test_a_world_layer_shows_the_point_without_a_position(monkeypatch):
    world = [(-170 + 3.1 * n, (10.5 + n % 40) * (-1) ** n) for n in range(110)]
    rows = [(str(n), place) for n, place in enumerate([*world, (0.0, 0.0)])]
    assert found(shapes(monkeypatch, {"text": "String"}, rows))["Shape", "position 0, 0"] == [111]
    # Stations on the equator can include one at 0, 0.
    rows.append(("buoy", (-10.0, 0.0)))
    assert found(shapes(monkeypatch, {"text": "String"}, rows))["Shape", "position 0, 0"] == []


@pytest.mark.parametrize("limits", [
    [43831.0, 47484.0], ["2020-01-01", "2030-01-01"], ["2020-01-01 00:00:00", "2030-01-01T00:00:00"],
    [datetime(2020, 1, 1), datetime(2030, 1, 1)], ["1/1/2020", "1/1/2030"], ["1/1/2020 12:00:00 AM", "01.01.2030 0:00"]])
def test_a_date_outside_its_allowed_range_is_found_however_arcgis_stores_the_limits(monkeypatch, limits):
    schema = real_schema(monkeypatch, {"tested": ("Date", "Tested")}, {"Tested": limits}, kinds={"Tested": "Date"})
    assert schema.domains["tested"]["range"] == [datetime(2020, 1, 1), datetime(2030, 1, 1)]
    lines, found = both_ways(schema, [(datetime(2025, 5, 1),), (datetime(1999, 1, 1),), (datetime(2030, 1, 1),)])
    assert found == {"tested": [2]} and lines == ["tested: some values are outside the allowed range"]


@pytest.mark.parametrize(("stored", "read"), [
    (43831.5, datetime(2020, 1, 1, 12)), (-1.25, datetime(1899, 12, 29, 6)), (0, datetime(1899, 12, 30)),
    ("1/2/2020", "1/2/2020"), (1e12, 1e12), (float("nan"), None), (None, None)])
def test_limits_that_are_no_clear_date_stay_as_they_are(stored, read):
    found = readers._moment(stored)
    assert found == read or found is stored


@pytest.mark.parametrize("texts,limits", [
    (["2/1/2020", "12/31/2030"], [datetime(2020, 2, 1), datetime(2030, 12, 31)]),
    (["1/2/2020", "31/12/2030"], [datetime(2020, 2, 1), datetime(2030, 12, 31)]),
    (["01-02-2020 8:05:09 PM", "31-12-2030 12:00 am"], [datetime(2020, 2, 1, 20, 5, 9), datetime(2030, 12, 31)]),
    # Nothing shows the order, the order differs, the calendar is another one, or it is no date.
    (["1/2/2020", "3/4/2030"], None), (["13/1/2020", "1/13/2030"], None), (["1/1/1441", "1/1/1451"], None),
    (["1441-01-01", "1451-12-29"], None), (["1/1/2563", "31/12/2573"], None), (["1/1/2563", "31/12/9999"], None), (["4353-01-01", "4363-12-31"], None), (["1/1/5780", "12/31/5790"], None),
    (["1/1/2020", "1/2/2030"], None), (["1/1/1900", "12/31/9999"], [datetime(1900, 1, 1), datetime(9999, 12, 31)]),
    (["31/31/2020", "31/31/2030"], None), (["1/1/20", "1/1/30"], None), (["1/1/2020 25:00", "1/1/2030 13:00 PM"], None)])
def test_a_limit_in_the_form_of_a_region_is_read_only_when_it_is_clear(monkeypatch, texts, limits):
    schema = real_schema(monkeypatch, {"tested": ("Date", "Tested")}, {"Tested": texts}, kinds={"Tested": "Date"})
    assert schema.domains["tested"]["range"] == (limits or texts)


def test_another_date_domain_shows_the_order_of_day_and_month(monkeypatch):
    domains, kinds = {"A": ["1/2/2020", "3/4/2030"], "B": ["1/1/2000", "31/12/2050"]}, {"A": "Date", "B": "Date"}
    schema = real_schema(monkeypatch, {"tested": ("Date", "A")}, domains, kinds=kinds)
    assert schema.domains["tested"]["range"] == [datetime(2020, 2, 1), datetime(2030, 4, 3)]
    # Here only a subtype names the domain, and no field uses the one that shows the order.
    subtypes = {1: {"tested": "A"}, 2: {}}
    schema = real_schema(monkeypatch, {"tested": ("Date", ""), **KIND}, domains, subtypes, kinds=kinds)
    found, = [entry["domain"]["range"] for item in schema.subtypes["items"] for entry in item["fields"] if entry["field"] == "tested"]
    assert found == [datetime(2020, 2, 1), datetime(2030, 4, 3)]


def test_a_number_domain_keeps_its_limits(monkeypatch):
    schema = real_schema(monkeypatch, {"load": ("Double", "Load")}, {"Load": [0.5, 50.0]}, kinds={"Load": "Double"})
    assert schema.domains["load"]["range"] == [0.5, 50.0]


@pytest.mark.parametrize("change,good", [({"_personal_number": True}, 0), ({}, 1050111200), ({}, 501234500)])
def test_an_object_id_that_belongs_to_a_person_is_not_listed(monkeypatch, change, good):
    items, layers = city(monkeypatch, BROKEN, **change)
    if not change:
        inner = sys.modules["arcpy"].da.SearchCursor
        sys.modules["arcpy"].da.SearchCursor = lambda item, columns: nullcontext(
            # The first ID is recognized, and those of the broken records are not.
            iter([((good if row[0] == 1 else 971501234500) + row[0], *row[1:]) for row in inner(item, columns).__enter__()]) if columns[0] == "OID@" else ())
    readers.check_rules(items, layers)
    assert all(check.records and not check.ids for check in layers[0]["rule_checks"])


@pytest.mark.parametrize("name,texts,personal", [
    ("OBJECTID", "", False), ("FID", "Internal feature number.", False), ("ESRI_OID", "", False), ("national_id", "", True),
    ("mobile", "", True), ("number", "National identity number of the employee", True)])
def test_the_object_id_is_screened_like_a_field(name, texts, personal):
    assert mdgen.personal_number(name, name, texts, {"name": "Employees", "fields": [{"name": "mat"}]}) is personal


@pytest.mark.parametrize("ends", [[50.0, 0.0], [float("nan"), 50.0], [0.0, float("nan")]])
def test_a_range_that_no_value_fits_is_not_checked(ends):
    assert checks.domain_test({"kind": "range", "range": ends}, None, "Double") is None


def test_a_limit_keeps_its_milliseconds():
    noon = datetime(2020, 6, 1, 12, 0, 0, 500000)
    assert readers._moment((noon - datetime(1899, 12, 30)).total_seconds() / 86400) == noon


def test_a_full_width_formula_sign_is_escaped():
    assert checks._cell("\uff1d1+1") == "'\uff1d1+1"


def test_a_range_without_an_end_can_be_written():
    assert [mdgen._fmt(value) for value in (float("inf"), float("nan"), 5.0)] == ["inf", "nan", "5"]
