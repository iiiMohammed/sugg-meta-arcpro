# SPDX-License-Identifier: Apache-2.0
"""Examples that distinguish name inference, field ownership and data terms."""
from datetime import date

import pytest

from metadata_author import fieldrules, mdgen

SAMPLE = {"title_en": "District counts", "purpose_en": "Report the number of districts.",
          "classification": "Public", "topic_category": "boundaries", "update_frequency": "Weekly",
          "owner": "Survey team", "licence_id": "CC0-1.0"}


@pytest.mark.parametrize("column,expected", [
    ("ADM4_PCODE", True), ("adm3_pcode_id", False), ("pcode", False), ("adm0_pcode", True),
    ("adm_pcode", False), ("adm22_pcode", False), ("adm1XPCODE", False),
])
def test_context_requires_complete_code(column, expected):
    assert fieldrules.is_cod_ab(iter(["Town", column])) is expected


@pytest.mark.parametrize("column,part,role", [
    ("adm0_name", "level 0", "place"), ("ADM2ALT1ES", "Spanish", ""),
    ("adm3_name1", "lang1", ""), ("lang2", "_name2", ""), ("ADM1_FR", "French", "place"),
    ("version", "release", "edition"), ("adm4_srcid", "level 4", "identifier"),
])
def test_boundary_rules_are_scoped(column, part, role):
    annotation = fieldrules.suggest(column, "", "String", True)
    assert part in annotation["meaning"] and annotation["role"] == role
    assert annotation["basis"] == "COD-AB glossary"
    assert fieldrules.suggest("adm2_zz", "", "String", True) is None
    assert fieldrules.suggest("version", "", "String", False) is None


@pytest.mark.parametrize("key,units", [
    ("size_ha", "ha"), ("AREA_KM2", "km²"), ("rate_pct", "%"), ("rise_m", "m"), ("speed_kmh", "km/h"),
])
def test_measures_do_not_invent_definitions(key, units):
    hint = fieldrules.suggest(key, "", "Double")
    assert not hint["meaning"] and hint["unit"] == units


@pytest.mark.parametrize("name,alias,unit", [
    ("AREASQKM", "", "km²"), ("lengthkm", "LengthKm", "km"), ("lengthmiles", "Length Miles", "mi"),
    ("designgpm", "Design GPM", "gpm"), ("WIND_KTS", "", "kn"), ("avg_lat_down_ms", "", "ms"),
    ("CROP_ACR97", "", "acres"), ("Depth", "Depth (m)", "m"), ("share", "Share [%]", "%"),
    ("loss", "Estimated $ Loss", "$"), ("area_in_meters", "", "m²"), ("uncertaintyinmeters", "", "m"),
    ("POP00_SQMI", "", "people/mi²"), ("temp_c", "", "°C"),
])
def test_units_stated_by_the_name_or_alias(name, alias, unit):
    assert fieldrules.suggest(name, alias, "Double")["unit"] == unit
    assert fieldrules.suggest(name, alias, "String") is None


@pytest.mark.parametrize("name,alias", [
    ("MED_AGE_M", ""), ("age", "Median age (M)"), ("gas_meters", "Gas meters"), ("smiles", ""), ("perimeters", ""),
    ("price_m2", ""), ("cost_per_km", ""), ("trees_per_acre", ""), ("density_km2", ""), ("volume_kg_m3", ""),
    ("emissions_m2", "Emissions (kgCO₂/m²/year)"), ("wind_ms", ""), ("elevation", ""), ("TEMP", ""), ("flat", ""),
])
def test_unclear_units_stay_empty(name, alias):
    assert fieldrules.unit_of(name, alias, "Double") == ""


@pytest.mark.parametrize("name,alias,kind,coded,asked", [
    ("name", "", "String", False, False), ("opened", "", "Date", False, False), ("site_id", "", "Integer", False, False),
    ("levelpathid", "LevelPathID", "Double", False, False), ("fcode", "", "Integer", False, False),
    ("built_year", "", "Integer", False, False), ("is_open", "", "SmallInteger", False, False),
    ("condition", "", "SmallInteger", True, False), ("inletdiam", "Inlet Diameter", "Double", True, True),
    ("depth", "", "Double", False, True), ("total_length", "", "Double", False, True), ("DEWP", "", "Double", False, True),
    ("relative_humid", "", "Double", False, True), ("height_m", "", "Double", False, True),
])
def test_only_measured_fields_take_a_unit(name, alias, kind, coded, asked):
    assert fieldrules.takes_unit(name, alias, kind, coded) is asked


def test_coordinates_are_degrees_only_with_a_partner_or_a_full_name():
    names = {"stop_lat", "stop_lon", "lat", "prim_lat_dec", "prim_long_dec"}
    for column in ("stop_lat", "stop_lon", "prim_lat_dec", "decimallatitude", "LONGITUDE"):
        assert fieldrules.suggest(column, "", "Double", names=names)["unit"] == "degrees"
    assert fieldrules.suggest("lat", "", "Double", names=names) is None
    assert fieldrules.suggest("stop_lat", "", "Integer", names=names) is None


@pytest.mark.parametrize("name,value,unit", [
    ("latitude", 24.7, "degrees"), ("latitude", 2700000.0, None), ("longitude", 400.0, None),
    ("tree_pct", 40.0, "%"), ("tree_pct", 0.4, None),
])
def test_values_can_rule_out_a_unit(name, value, unit):
    fields = mdgen.profile([(name, name, "Double", None)], [(value,)])
    field, = mdgen.suggest_fields([{"name": "Sites", "fields": fields}])[0]["fields"]
    assert (field.get("suggested", {}).get("unit") or None) == unit
    field, = mdgen.suggest_fields([{"name": "Sites", "fields": fields}], {name: {"meaning_en": "", "unit": "x"}})[0]["fields"]
    assert field["suggested"]["unit"] == "x"


@pytest.mark.parametrize("name,role", [
    ("publication_date", "publication"), ("date_created", "creation"), ("edited_date", "revision"),
    ("valid_on", "validityBegins"), ("valid_until", "validityExpires"),
])
def test_timestamps_have_specific_roles(name, role):
    assert fieldrules.suggest(name, "", "String") is None
    assert fieldrules.suggest(name, "", "DateOnly")["role"] == role
    assert not fieldrules.suggest(name + "_other", "", "Date")


def test_author_overrides_shared_meaning_while_retaining_the_role():
    a = mdgen.suggestion("adm2_pcode", "Office code", "String", True, {"meaning": "District key"})
    assert (a["meaning"], a["role"], a["basis"]) == ("District key", "identifier", "other map")
    b = mdgen.suggestion("adm2_pcode", "Office code", "String", True)
    assert b["basis"] == "data source"
    answers = dict(SAMPLE, fields={"Zones/adm2_pcode": {"meaning_en": "Zone code"}})
    field = {"name": "adm2_pcode", "suggested": a}
    assert mdgen.meaning_basis(answers, "Zones", field) == ("Zone code", "author")


def test_validity_and_place_tags_exclude_unrelated_dates_and_ids():
    columns = [(name, name, kind, None) for name, kind in
               (("adm2_pcode", "String"), ("adm2_name", "String"), ("valid_on", "DateOnly"))]
    fields = mdgen.profile(columns, [("Z2", "Harbour", date(2025, 3, 2))])
    layers = mdgen.suggest_fields([{"name": "Zones", "fields": fields, "geometry": "polygons", "count": 1}])
    assert not mdgen.time_span(layers)
    assert mdgen.date_roles(layers)["validityBegins"] == "2025-03-02"
    assert "Harbour" in mdgen.tags(SAMPLE, layers) and "Z2" not in mdgen.tags(SAMPLE, layers)


@pytest.mark.parametrize("data_licence", list(fieldrules.LICENCES))
def test_dataset_licences_have_their_own_links(data_licence):
    choice = dict(SAMPLE, licence_id=data_licence)
    assert mdgen.check_answers(choice) == []
    assert mdgen.licence_url(choice).startswith("https://")
    assert "Apache-2.0" not in fieldrules.LICENCES


@pytest.mark.parametrize("meaning, size", [
    ("Area of the parcel in acres as calculated in GIS", True), ("Size of the parcel in acres", True), ("GIS calculated acreage of the parcel", True),
    ("Deeded acreage of the parcel", False), ("Floor area of the building", False)])
def test_a_longer_text_still_describes_the_whole_shape(meaning, size):
    assert bool(fieldrules.size_of_shape(("acres", "", meaning), "acres", "polygons", "Parcels")) == size
