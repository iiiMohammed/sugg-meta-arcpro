# SPDX-License-Identifier: Apache-2.0
"""A key identifies every record. Uniqueness alone is not enough, and neither is a name."""
import pytest

from metadata_author import mdgen, profile


def keys(layer, columns):
    """columns maps a name to (type, values)."""
    schema = [(name, name, kind, {}) for name, (kind, _) in columns.items()]
    fields = mdgen.profile(schema, zip(*(values for _, values in columns.values())))
    mdgen.suggest_fields([{"name": layer, "fields": fields}])
    return [field["name"] for field in fields if field.get("key")]


@pytest.mark.parametrize("name,kind,values", [
    ("asset_id", "String", ["A1", "A2", "A3"]), ("site_code", "Integer", [4, 9, 12]),
    ("permit_number", "String", ["P-1", "P-2", "P-3"]), ("ref", "String", ["a", "b", "c"]),
])
def test_a_named_unique_field_is_the_key(name, kind, values):
    assert keys("Assets", {name: (kind, values), "note": ("String", ["x", "y", "z"])}) == [name]


@pytest.mark.parametrize("name,kind,values", [
    ("asset_id", "String", ["A1", "A2", "A2"]), ("asset_id", "String", ["A1", "A2", None]),
    ("asset_id", "String", ["A1", "A2", " "]), ("asset_id", "Double", [1.5, 2.5, 3.5]),
    ("OBJECTID", "Integer", [1, 2, 3]), ("globalid", "GUID", ["a", "b", "c"]), ("height", "Integer", [1, 2, 3]),
    ("zip_code", "String", ["a", "b", "c"]), ("parent_id", "String", ["a", "b", "c"]),
    ("house_number", "Integer", [1, 2, 3]), ("national_id", "String", ["a", "b", "c"]), ("asset_id", "String", ["A1"]),
])
def test_a_repeated_missing_or_unsuitable_field_is_not_a_key(name, kind, values):
    assert keys("Assets", {name: (kind, values)}) == []


def test_one_key_is_kept_and_the_layer_name_decides():
    columns = {"region_id": ("Integer", [7, 8, 9]), "park_id": ("Integer", [1, 2, 3])}
    assert keys("Parks", columns) == ["park_id"]
    assert keys("Regions", columns) == ["region_id"]


def test_a_missing_value_marker_rules_out_a_key():
    values = [*range(1, 60), -999]
    assert keys("Sites", {"site_id": ("Integer", values)}) == []


def test_memory_is_released_at_the_limit(monkeypatch):
    monkeypatch.setattr(mdgen, "_MAX_KEYS", 5)
    assert keys("Sites", {"site_id": ("Integer", list(range(5)))}) == ["site_id"]
    assert keys("Sites", {"site_id": ("Integer", list(range(6)))}) == []


def test_the_key_reaches_the_description_and_the_profile():
    fields = mdgen.profile([("site_id", "site_id", "Integer", {}), ("kind", "kind", "String", {})], [(1, "a"), (2, "a")])
    layer = {"name": "Sites", "geometry": "Point", "count": 2, "crs": "", "extent_wgs84": None, "fields": fields}
    mdgen.suggest_fields([layer])
    assert mdgen._value_lines(fields[0]) == ["Key: different for every record"]
    record = profile._layer_record(layer, {}, {})["fields"]
    assert record[0]["key"] is True and "key" not in record[1]


@pytest.mark.parametrize("name,marked", [
    ("region_id", True), ("REGIONID", True), ("id", True), ("fluid", False), ("solid", False), ("curve_number", False), ("scs_curve_number", False), ("cod_total", False), ("units_num", False), ("units_no", False), ("code_total", False), ("id_score", False), ("grid_code", False), ("gridcode", False),
])
def test_a_decimal_field_needs_a_clear_name(name, marked):
    assert keys("Samples", {name: ("Double", [5.0, 10.0, 15.0])}) == ([name] if marked else [])


def test_a_reading_does_not_replace_the_real_key():
    columns = {"lab_no": ("Integer", [1, 2, 3]), "fluid": ("Double", [0.0, 5.0, 10.0])}
    assert keys("Samples", columns) == ["lab_no"]


@pytest.mark.parametrize("name", ["sites.csv", "Sites.v2", "sites.xlsm", "Sites.backup", "Sites.shp.bak", "Sites.Riyadh", "GIS.Sites"])
def test_the_file_ending_does_not_hide_the_table_name(name):
    assert keys(name, {"owner_id": ("Integer", [7, 8, 9]), "site_id": ("Integer", [1, 2, 3])}) == ["site_id"]


def test_the_group_can_name_the_key():
    assert keys("Sites\\Points", {"zone_id": ("Integer", [7, 8, 9]), "site_id": ("Integer", [1, 2, 3])}) == ["site_id"]


def test_a_layer_without_an_identifier_says_so():
    def facts(*fields, rows=(("a", 1), ("a", 2), ("b", 2)), **layer):
        layer = {"name": "Sites", "geometry": "points", "count": 3, "fields": mdgen.profile(
            [(name, "", kind, {}) for name, kind in fields], iter(rows)), "notes": [], **layer}
        mdgen.suggest_fields([layer])
        return mdgen.layer_facts({}, layer)
    assert mdgen.NO_KEY in facts(("zone", "String"), ("floors", "Integer"))
    text = facts(("zone", "String"), ("floors", "Integer"), _system={"OID": "FID", "GlobalID": "GlobalID"})
    assert "row number FID identifies a record only in this source" in text and "global ID GlobalID only when" in text
    assert mdgen.NO_KEY not in facts(("site_id", "String"), ("floors", "Integer"), rows=[("a", 1), ("b", 1)])
    # The hidden number of a person is named instead, and the fields of a joined table repeat.
    assert mdgen.NO_KEY not in facts(("national_id", "String"), ("floors", "Integer"), rows=[("a", 1), ("b", 1)])
    assert mdgen.NO_KEY not in facts(("zone", "String"), ("floors", "Integer"), joined=True)
    assert mdgen.NO_KEY not in facts(("zone", "String"), rows=[("a",)])
    # A GUID field is not read, and a small table can only suggest a key.
    assert mdgen.NO_KEY not in facts(("zone", "String"), ("floors", "Integer"), _guids=["asset_guid"])
    assert mdgen.NO_KEY not in facts(("trigram", "String"), ("floors", "Integer"), rows=[(f"BRO{n:03}", 1) for n in range(50)])
    assert mdgen.NO_KEY not in facts(("nummer", "Integer"), ("floors", "Integer"), rows=[(n, 1) for n in range(50)])
