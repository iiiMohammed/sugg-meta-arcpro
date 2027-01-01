# SPDX-License-Identifier: Apache-2.0
"""A link needs a shared name and shared values. The compared values never reach an output."""
import json
from datetime import date

import time

import pytest

from metadata_author import mdgen, profile


def layer(name, **columns):
    schema = [(field, field, "String", {}) for field in columns]
    return {"name": name, "geometry": "table", "count": len(next(iter(columns.values()))), "crs": "",
            "extent_wgs84": None, "fields": mdgen.profile(schema, zip(*columns.values()))}


def links(*layers):
    mdgen.suggest_fields(list(layers))
    return [(link["from"], link["from_field"], link["to"], link["to_field"])
            for item in layers for link in item.get("links") or []]


SITES = ["S1", "S2", "S3", "S4", "S5"]


def test_a_shared_identifier_links_the_tables():
    assert links(layer("Visits", site_id=["S1", "S1", "S2"]), layer("Sites", SITE_ID=SITES)) == [
        ("Visits", "site_id", "Sites", "SITE_ID")]


@pytest.mark.parametrize("name,used,known", [
    ("site_id", ["S1", "S1", "X1", "X2"], SITES),  # too few values match
    ("site_id", ["S1", "S1"], SITES),  # a single value proves nothing
    ("site_id", ["S1", "S1", "S2"], [*SITES, "S5"]),  # unique in neither table
    ("id", ["S1", "S1", "S2"], SITES), ("code", ["S1", "S1", "S2"], SITES),  # general names
    ("colour", ["S1", "S1", "S2"], SITES), ("national_id", ["S1", "S1", "S2"], SITES),
])
def test_a_weak_or_unsuitable_match_is_not_a_link(name, used, known):
    assert links(layer("Visits", **{name: used}), layer("Sites", **{name: known})) == []


def test_four_of_five_values_are_enough():
    assert links(layer("Visits", site_id=["S1", "S2", "S3", "S4", "X", "X"]), layer("Sites", site_id=SITES))


def test_two_keys_are_linked_once_toward_the_fuller_table():
    details = layer("Details", site_id=SITES)
    sites = layer("Sites", site_id=SITES, note=["a"] * 5)
    assert links(details, sites) == [("Details", "site_id", "Sites", "site_id")]


def test_outputs_state_the_link_without_the_compared_values():
    layers = [layer("Visits", site_id=["S1", "S1", "S2"]), layer("Sites", site_id=SITES)]
    mdgen.suggest_fields(layers)
    assert not any(key.startswith("_") for item in layers for field in item["fields"] for key in field)
    document = json.loads(profile.dumps(profile.profile_doc("Map", layers, {}, "1", date(2026, 1, 1), {})))
    assert document["relationships"] == [{"from": "Visits", "from_field": "site_id", "to": "Sites", "to_field": "site_id"}]
    assert "<br/>\nsite_id</td> " in mdgen.field_table({}, layers[0])
    assert "Refers to site_id in Sites" in mdgen.field_table({}, layers[0])
    assert "Refers to" not in mdgen.field_table({}, layers[1])
    mdgen.suggest_fields(layers)
    assert "relationships" not in profile.profile_doc("Map", layers[1:], {}, "1", date(2026, 1, 1), {})


def typed(name, **columns):
    schema = [(field, field, kind, {}) for field, (kind, _) in columns.items()]
    return {"name": name, "fields": mdgen.profile(schema, zip(*(values for _, values in columns.values())))}


REGIONS = list(range(1, 14))
USED = [1, 1, *range(2, 14)]


def test_regions_cities_and_districts():
    cities, districts = range(1, 61), range(1, 401)
    layers = [
        typed("Regions", region_id=("Integer", REGIONS)),
        typed("Cities", city_id=("Integer", cities), region_id=("Integer", [i % 13 + 1 for i in cities])),
        typed("Districts", district_id=("Integer", districts), city_id=("Integer", [i % 60 + 1 for i in districts]),
              region_id=("Integer", [i % 13 + 1 for i in districts])),
    ]
    assert sorted(links(*layers)) == [
        ("Cities", "region_id", "Regions", "region_id"), ("Districts", "city_id", "Cities", "city_id"),
        ("Districts", "region_id", "Regions", "region_id")]


@pytest.mark.parametrize("layer_name,key,used", [
    ("Regions", "id", "region_id"), ("Regions", "REG_ID", "region_id"), ("Region boundaries", "id", "REGIONID"),
    ("Admin_Regions_2024", "id", "region_id"), ("Cities", "code", "city_code"),
])
def test_the_layer_name_explains_a_different_field_name(layer_name, key, used):
    parts = [typed("Places", **{used: ("Integer", USED)}), typed(layer_name, **{key: ("Integer", REGIONS)})]
    assert links(*parts) == [("Places", used, layer_name, key)]


@pytest.mark.parametrize("layer_name,key,used,values", [
    ("Region offices", "id", "region_id", USED),  # one record is an office
    ("Regions", "code", "region_id", USED), ("Parks", "id", "region_id", USED),
    ("Regions", "id", "region_id", [1, 1, 2, 3, 4, 5, 6, 7, 8, 99]),  # nine of ten values are not enough here
    ("Regions", "id", "re_id", USED), ("Regions", "id", "parent_region_id", USED),
])
def test_a_different_field_name_needs_strong_proof(layer_name, key, used, values):
    parts = [typed("Places", **{used: ("Integer", values)}), typed(layer_name, **{key: ("Integer", REGIONS)})]
    assert links(*parts) == []


def test_two_possible_layers_leave_the_link_out():
    parts = [typed(name, id=("Integer", REGIONS)) for name in ("North\\Regions", "South\\Regions")]
    assert links(typed("Places", region_id=("Integer", USED)), *parts) == []


def test_numbers_match_text_only_when_no_code_is_lost():
    regions = typed("Regions", region_id=("Integer", REGIONS))
    assert links(typed("Places", region_id=("String", [f"{i:02d}" for i in USED])), regions)
    regions = typed("Regions", region_id=("Integer", REGIONS))
    assert not links(typed("Places", region_id=("String", ["7", "007", "007", "8"])), regions)


def test_whole_numbers_stored_as_double_can_be_keys_and_links():
    regions = typed("Regions", region_id=("Double", [float(i) for i in REGIONS]))
    assert links(typed("Places", region_id=("Integer", USED)), regions)
    assert regions["fields"][0]["key"]


def test_the_direction_that_matches_wins_over_the_number_of_fields():
    sites = layer("Sites", site_id=[f"S{i}" for i in range(100)])
    details = layer("Details", site_id=[f"S{i}" for i in range(40)], note=["a"] * 40, colour=["b"] * 40)
    assert links(sites, details) == [("Details", "site_id", "Sites", "site_id")]


def test_a_complete_word_is_not_a_short_form_of_another():
    assert links(typed("Trees", park_id=("Integer", USED)), typed("Parking", id=("Integer", range(1, 51)))) == []
    assert links(typed("Trips", car_id=("Integer", USED)), typed("Cargo", id=("Integer", range(1, 51)))) == []


def test_a_placeholder_does_not_hide_the_link():
    cities = layer("Cities", region_code=[*(f"R{i % 13}" for i in range(60)), "N/A"])
    assert links(cities, layer("Regions", region_code=[f"R{i}" for i in range(13)])) == [
        ("Cities", "region_code", "Regions", "region_code")]


def test_two_unique_fields_in_one_table_are_not_two_tables():
    regions = typed("Regions", id=("Integer", REGIONS), region_no=("Integer", [i + 100 for i in REGIONS]))
    assert links(typed("Cities", region_id=("Integer", USED)), regions) == [("Cities", "region_id", "Regions", "id")]


def test_a_table_with_one_row_for_each_region_is_not_the_table_of_regions():
    tables = [typed("Regions", region_id=("Integer", REGIONS)), typed("Cities", region_id=("Integer", USED)),
              typed("Hospitals", hospital_id=("Integer", [i + 50 for i in REGIONS]), region_id=("Integer", REGIONS))]
    assert sorted(links(*tables)) == [("Cities", "region_id", "Regions", "region_id"),
                                      ("Hospitals", "region_id", "Regions", "region_id")]
    assert not any(key.startswith("_") for item in tables for field in item["fields"] for key in field)


def test_the_layer_name_decides_which_table_is_the_main_one():
    regions = {"id": ("Integer", REGIONS), "region_id": ("Integer", [i + 100 for i in REGIONS])}
    used = ("Integer", [i + 100 for i in USED])
    once = ("Integer", [i + 100 for i in REGIONS])
    tables = [typed("Regions", **regions), typed("Population", region_id=once), typed("Cities", region_id=used)]
    assert sorted(links(*tables)) == [("Cities", "region_id", "Regions", "region_id"),
                                      ("Population", "region_id", "Regions", "region_id")]
    hospitals = typed("Hospitals", hospital_id=("Integer", REGIONS), region_id=once)
    assert links(typed("Regions", **regions), hospitals, typed("Cities", region_id=used)) == [
        ("Hospitals", "region_id", "Regions", "region_id"), ("Cities", "region_id", "Regions", "region_id")]


def test_the_key_of_a_table_is_not_a_link_to_a_similar_table():
    assert links(typed("Parks", park_id=("Integer", REGIONS)), typed("National parks", id=("Integer", range(1, 99)))) == []
    assert links(typed("Regions", region_id=("Integer", REGIONS)),
                 typed("Region boundaries", reg_id=("Integer", REGIONS))) == []


@pytest.mark.parametrize("used,layer_name,linked", [
    ("branch_id", "Branches", True), ("process_id", "Processes", True), ("site_id", "Sites", True),
    ("bus_id", "Buses", True), ("region_id", "Regions2024", True), ("line_id", "Bus lines", True),
    ("hospital_id", "Hospitals by region", True), ("region_id", "Hospitals by region", False),
    ("bus_id", "Bus lines", False), ("city_id", "City_Regions2024", False),
])
def test_the_layer_name_says_what_one_record_is(used, layer_name, linked):
    found = links(typed("Staff", **{used: ("Integer", USED)}), typed(layer_name, id=("Integer", REGIONS)))
    assert found == ([("Staff", used, layer_name, "id")] if linked else [])


def test_very_long_digits_do_not_stop_the_run():
    cells = typed("Cells", cell_code=("Integer", REGIONS))
    assert links(typed("Readings", cell_code=("String", ["9" * 5000, "1", "1"])), cells) == []


def test_each_field_refers_to_one_field_of_the_main_table():
    both = {"id": ("Integer", REGIONS), "region_id": ("Integer", REGIONS)}
    cities = {"region_id": ("Integer", USED)}
    assert links(typed("Regions", **both), typed("Cities", **cities)) == [("Cities", "region_id", "Regions", "region_id")]
    tables = [typed("Regions", id=("Integer", REGIONS)), typed("Population", region_id=("Integer", REGIONS)),
              typed("Cities", **cities)]
    assert sorted(links(*tables)) == [("Cities", "region_id", "Regions", "id"), ("Population", "region_id", "Regions", "id")]


def test_a_table_with_the_right_name_but_other_values_does_not_hide_the_link():
    tables = [typed("Old Regions", region_id=("Integer", [i + 100 for i in REGIONS])),
              typed("Administrative units", region_id=("Integer", REGIONS)), typed("Cities", region_id=("Integer", USED))]
    assert links(*tables) == [("Cities", "region_id", "Administrative units", "region_id")]


@pytest.mark.parametrize("used,layer_name,key", [
    ("region_guid", "Regions", "guid"), ("RegionGUID", "Regions", "guid"), ("county_fips", "Counties", "fips"),
    ("id_region", "Regions", "id"), ("region_ref", "Regions", "ref"),
    ("stopcode", "Stops", "code"), ("adm1_pcode", "Adm1", "pcode"), ("species_id", "Species", "id"),
    ("city_id", "Cities", "id"), ("region_id", "Data from survey\\Regions", "id"),
])
def test_other_forms_of_the_names(used, layer_name, key):
    values = [f"K{i}" for i in USED]
    found = links(layer("Visits", **{used: values}), layer(layer_name, **{key: [f"K{i}" for i in REGIONS]}))
    assert found == [("Visits", used, layer_name, key)]


def test_a_joined_code_is_read_whole():
    assert mdgen._key_parts("stopcode") == ("stop", "code")
    assert mdgen._key_parts("adm1_pcode") == ("adm1", "code")
    assert links(typed("Visits", stopcode=("Integer", USED)), typed("Stores", code=("Integer", range(1, 51)))) == []


def test_a_fractional_placeholder_does_not_hide_the_link():
    regions = typed("Regions", region_id=("Integer", range(100, 140)))
    values = [*(float(i) for i in range(100, 140)), *(float(i) for i in range(100, 140)), -999.9, -999.9]
    assert links(typed("Cities", region_id=("Double", values)), regions) == [("Cities", "region_id", "Regions", "region_id")]
    assert links(typed("Cities", region_id=("Double", [1.0, 2.0, 2.0, 0.5])), typed("Regions", region_id=("Integer", REGIONS))) == []


def test_values_are_checked_before_a_table_is_chosen():
    visits = {"site_id": ("Integer", USED)}
    archive = typed("Archive", site_id=("Integer", [i + 100 for i in REGIONS]))
    assets = typed("Assets", asset_id=("Integer", [i + 500 for i in REGIONS]), site_id=("Integer", REGIONS))
    # The layer name does not decide here, and asset_id is the key of Assets.
    assert links(archive, assets, typed("Visits", **visits)) == [("Visits", "site_id", "Assets", "site_id")]


def test_two_tables_of_regions_do_not_hide_a_field_of_the_same_name():
    tables = [typed(name, id=("Integer", REGIONS)) for name in ("North\\Regions", "South\\Regions")]
    units = typed("Administrative units", region_id=("Integer", REGIONS))
    assert links(typed("Cities", region_id=("Integer", USED)), *tables, units) == [
        ("Cities", "region_id", "Administrative units", "region_id")]


def test_part_of_a_table_is_linked_to_the_whole():
    active, stops = typed("Active stops", stop_id=("Integer", range(1, 41))), typed("Stops", stop_id=("Integer", range(1, 101)))
    assert links(active, stops) == [("Active stops", "stop_id", "Stops", "stop_id")]


@pytest.mark.parametrize("used,layer_name,linked", [
    ("bus_stop_id", "Bus stops", True), ("land_use_id", "Land uses", True), ("stop_id", "Bus stops", True),
    ("poi_id", "Survey points", False), ("emp_id", "Employers", False), ("bldg_id", "Buildings", True),
])
def test_several_words_and_short_forms(used, layer_name, linked):
    found = links(typed("Visits", **{used: ("Integer", USED)}), typed(layer_name, id=("Integer", range(1, 14))))
    assert found == ([("Visits", used, layer_name, "id")] if linked else [])


@pytest.mark.parametrize("key,layer_name,used", [
    ("build_id", "Buildings", "building_id"), ("camp_id", "Campsites", "campsite_id"), ("elect_id", "Elections", "election_id"),
    ("depart_id", "Departments", "department_id"), ("treat_id", "Treatments", "treatment_id"),
])
def test_the_start_of_the_layer_name_is_its_key_even_when_it_is_a_word(key, layer_name, used):
    found = links(typed("Visits", **{used: ("Integer", USED)}), typed(layer_name, **{key: ("Integer", range(1, 14))}))
    assert found == [("Visits", used, layer_name, key)]


def test_two_tables_of_the_same_records_are_linked_once():
    tables = [typed("Regions", region_id=("Integer", REGIONS), area=("Integer", REGIONS)),
              typed("Region boundaries", region_id=("Integer", REGIONS))]
    assert links(*tables) == [("Region boundaries", "region_id", "Regions", "region_id")]


def test_a_side_table_is_not_chosen_when_the_main_one_is_unclear():
    prop = typed("Property", id=("Integer", REGIONS), parcel_no=("Integer", [i + 900 for i in REGIONS]))
    assessment = typed("Assessment", parcel_no=("Integer", [i + 900 for i in REGIONS]))
    permits = typed("Permits", parcel_no=("Integer", [i + 900 for i in USED]))
    assert links(prop, assessment, permits) == [("Assessment", "parcel_no", "Property", "parcel_no")]


def test_the_table_with_more_records_is_the_main_one():
    tables = [typed("Units", region_id=("Integer", range(1, 40))), typed("Population", region_id=("Integer", REGIONS)),
              typed("Towns", region_id=("Integer", USED))]
    assert sorted(links(*tables)) == [("Population", "region_id", "Units", "region_id"), ("Towns", "region_id", "Units", "region_id")]


def test_the_exact_layer_name_beats_a_similar_one():
    tables = [typed("Old regions", region_id=("Integer", REGIONS)), typed("Regions", region_id=("Integer", REGIONS)),
              typed("Cities", region_id=("Integer", USED))]
    assert ("Cities", "region_id", "Regions", "region_id") in links(*tables)
    assert len(tables[2]["links"]) == 1


def test_a_visible_number_is_not_the_row_identifier():
    routes = {"id": ("Integer", REGIONS), "number": ("Integer", REGIONS[::-1])}
    assert links(typed("Routes", **routes), typed("Visits", route_number=("Integer", USED))) == [
        ("Visits", "route_number", "Routes", "number")]
    assert links(typed("Rooms", id=("Integer", REGIONS)), typed("Assets", room_number=("Integer", USED))) == []


def test_the_last_word_of_a_layer_name_is_weak_proof():
    fire = {"id": ("Integer", range(1, 60))}
    readings = {"station_id": ("Integer", USED)}
    assert links(typed("Fire stations", **fire), typed("Readings", **readings)) == []
    sites = typed("Weather sites", station_id=("Integer", REGIONS))
    assert links(typed("Fire stations", **fire), sites, typed("Weather readings", **readings)) == [
        ("Weather readings", "station_id", "Weather sites", "station_id")]


def test_a_complete_word_at_the_start_of_a_layer_name_is_not_the_record():
    offices = typed("Governorate offices", governorate_id=("Integer", REGIONS))
    found = links(typed("Governorates", id=("Integer", REGIONS)), offices, typed("Cities", governorate_id=("Integer", USED)))
    assert ("Cities", "governorate_id", "Governorates", "id") in found
    assert not any(link[2] == "Governorate offices" for link in found)


@pytest.mark.parametrize("values", [range(1, 101), [1, *range(1, 100)]])
def test_the_main_table_does_not_refer_to_its_side_table(values):
    parcels = typed("Parcels", parcel_id=("Integer", values), area=("Integer", values))
    assert links(parcels, typed("Assessments", parcel_id=("Integer", range(1, 131)))) == []


def test_the_last_word_is_weak_proof_for_the_same_field_name_too():
    tables = [typed("Fire stations", station_id=("Integer", range(1, 60))), typed("Weather sites", station_id=("Integer", REGIONS))]
    readings = typed("Weather readings", station_id=("Integer", USED))
    assert ("Weather readings", "station_id", "Weather sites", "station_id") in links(*tables, readings)
    assert len(readings["links"]) == 1


@pytest.mark.parametrize("used,layer_name", [
    ("park_id", "Park and ride lots"), ("plat_id", "Plates"), ("plan_id", "Planes"),
])
def test_a_layer_name_is_not_cut_to_another_word(used, layer_name):
    assert links(typed("Trees", **{used: ("Integer", USED)}), typed(layer_name, id=("Integer", range(1, 51)))) == []


def test_the_better_match_beats_the_larger_table():
    towns = typed("Towns", region_id=("Integer", [1, *range(1, 11)]))
    units = typed("Units", region_id=("Integer", REGIONS))
    assets = typed("Assets", region_id=("Integer", [*range(1, 9), *range(20, 41)]))
    assert links(towns, units, assets) == [("Towns", "region_id", "Units", "region_id")]


def test_a_large_main_table_can_be_used_in_part():
    stops = typed("Bus stops", stop_id=("Integer", range(1, 1001)))
    visits = {"stop_id": ("Integer", USED)}
    assert links(stops, typed("Visits", **visits)) == [("Visits", "stop_id", "Bus stops", "stop_id")]
    fire = typed("Fire stations", station_id=("Integer", range(1, 60)))
    weather = typed("Weather stations", id=("Integer", REGIONS))
    assert links(fire, weather, typed("Readings", station_id=("Integer", USED))) == [
        ("Readings", "station_id", "Weather stations", "id")]


def test_a_link_points_to_the_complete_table():
    active = typed("Active stops", stop_id=("Integer", range(1, 86)))
    nodes = typed("Transit nodes", stop_id=("Integer", range(1, 101)))
    assert links(active, nodes) == [("Active stops", "stop_id", "Transit nodes", "stop_id")]


@pytest.mark.parametrize("name", ["GIS.Regions", "db.GIS.Regions", "Base\\GIS.Regions", "Regions 2024", "1 Regions", "GIS.Regions 2024",
                                  "Regions_20241231", "Regions_2024_0501", "Regions_2024_05", "Regions 2024-05-01", "regions.csv", "regions.csv 2024", "Regions 2024-12-31", "Regions 31-12-2024",  "Regions_2024_10", "Regions_v1.2", "Regions_v2024", "Regions 12-31-2024", "Regions_20241231_1530", "Regions_backup_20241231", "Copy of Regions", "Regions - Copy (2)", "Regions_old (2024)", "GIS.Regions.shp"])
def test_the_owner_and_the_edition_are_not_part_of_the_subject(name):
    regions = typed(name, region_id=("Integer", REGIONS))
    hospitals = typed("Hospitals", region_id=("Integer", REGIONS))
    cities = typed("Cities", region_id=("Integer", USED))
    assert ("Cities", "region_id", name, "region_id") in links(regions, hospitals, cities)


def test_numbered_layers_are_different_subjects():
    levels = [typed("Level 1", id=("Integer", REGIONS)), typed("Level 2", id=("Integer", range(1, 101)))]
    assert links(*levels, typed("Places", level_id=("Integer", [1, 2, 1, 2]))) == []


def test_a_very_large_table_keeps_its_key_but_not_the_values_of_its_id(monkeypatch):
    monkeypatch.setattr(mdgen, "_MAX_GENERAL", 5)
    field = typed("Regions", id=("Integer", REGIONS))["fields"][0]
    assert field["key"] and "_identifiers" not in field


def test_a_layer_named_after_its_code_refers_to_the_list_of_codes():
    land = typed("Land use", land_use_code=("Integer", USED * 5))
    assert links(land, typed("Lookup", land_use_code=("Integer", REGIONS))) == [
        ("Land use", "land_use_code", "Lookup", "land_use_code")]


def test_a_layer_that_is_in_the_map_twice_is_one_table():
    copies = [typed(f"{group}\\Stops", stop_id=("Integer", REGIONS)) for group in ("Overview", "Detail")]
    visits = typed("Visits", stop_id=("Integer", USED))
    assert not any(link[0] == "Visits" for link in links(*copies, visits))  # nothing shows that they are one layer
    copies = [dict(typed(f"{group}\\Stops", stop_id=("Integer", REGIONS)), extent_wgs84=[40, 20, 41, 21])
              for group in ("Overview", "Detail")]
    visits = typed("Visits", stop_id=("Integer", USED))
    assert links(*copies, visits) == [("Visits", "stop_id", "Overview\\Stops", "stop_id")]


def test_two_equal_tables_do_not_give_way_to_a_weaker_name():
    tables = [typed(name, id=("Integer", REGIONS)) for name in ("North\\Regions", "South\\Regions", "Old regions")]
    assert links(*tables, typed("Cities", region_id=("Integer", USED))) == []


def test_a_short_form_of_another_word_can_name_the_table():
    governorates = typed("Governorates", gov_id=("Integer", REGIONS))
    assert links(governorates, typed("Cities", governorate_id=("Integer", USED))) == [
        ("Cities", "governorate_id", "Governorates", "gov_id")]


@pytest.mark.parametrize("name", ["id_region", "region_no"])
def test_other_clear_names_stored_as_decimals_are_linked(name):
    regions = typed("Regions.kml", **{name: ("Integer", REGIONS)})
    cities = typed("Cities", **{name: ("Double", [float(i) for i in USED])})
    assert links(regions, cities) == [("Cities", name, "Regions.kml", name)]


def test_two_layers_with_the_same_name_are_not_always_copies():
    sites = [typed(f"{group}\\Sites", site_id=("Integer", REGIONS), depth=("Integer", [i * step for i in REGIONS]))
             for group, step in (("North", 2), ("South", 3))]
    found = links(*sites, typed("Visits", site_id=("Integer", USED)))
    assert not any(link[0] == "Visits" for link in found)


@pytest.mark.parametrize("name", ["2024 Level {}", "Level 2024 {}", "Level 2024 1{}", "Level_0{}_20240501", "Level_0{}_2024_05", "Level_0{}_2024"])
def test_numbered_layers_with_a_year_are_different_subjects(name):
    levels = [typed(name.format(1), id=("Integer", REGIONS)), typed(name.format(2), id=("Integer", range(1, 101)))]
    assert links(*levels, typed("Places", level_id=("Integer", [1, 2, 1, 2]))) == []


def test_two_equal_weak_names_do_not_give_way_to_a_weaker_one():
    tables = [typed("Fire stations", id=("Integer", REGIONS)), typed("Bus stations", id=("Integer", REGIONS)),
              typed("Weather stations", station_id=("Integer", range(1, 60)))]
    assert links(*tables, typed("Readings", station_id=("Integer", USED))) == []


def test_placeholders_do_not_turn_the_main_table_around():
    codes = [f"R{i}" for i in REGIONS]
    regions = typed("Regions", region_code=("String", [*codes, *["N/A"] * 10]))
    hospitals = typed("Hospitals", region_code=("String", codes))
    assert not any(link[0] == "Regions" for link in links(regions, hospitals))


@pytest.mark.parametrize("name,key", [("Old stops", "id"), ("Stops 2020", "id"), ("Amenities", "stop_id")])
def test_a_table_too_large_to_compare_is_not_replaced(monkeypatch, name, key):
    monkeypatch.setattr(mdgen, "_MAX_GENERAL", 20)
    stops, old = typed("Stops", id=("Integer", range(1, 31))), typed(name, **{key: ("Integer", range(1, 16))})
    assert links(stops, old, typed("Visits", stop_id=("Integer", USED))) == []


def test_a_layer_named_boundaries_is_the_main_table():
    boundaries = typed("Boundaries", boundary_id=("Integer", REGIONS))
    hospitals = typed("Hospitals", boundary_id=("Integer", REGIONS), beds=("Integer", REGIONS))
    assert links(boundaries, hospitals) == [("Hospitals", "boundary_id", "Boundaries", "boundary_id")]


def test_a_numbered_layer_is_the_main_table_of_its_own_key():
    admin = typed("Admin 1", admin1_id=("Integer", REGIONS))
    hospitals = typed("Hospitals", admin1_id=("Integer", REGIONS), beds=("Integer", REGIONS))
    assert links(admin, hospitals) == [("Hospitals", "admin1_id", "Admin 1", "admin1_id")]


def test_tables_with_other_labels_are_not_copies():
    lists = [dict(typed(f"{group}\\Status", status_id=("Integer", [1, 2, 3]), label=("String", labels)), extent_wgs84=[1, 1, 2, 2])
             for group, labels in (("North", ["Open", "Shut", "Lost"]), ("South", ["Good", "Poor", "Dead"]))]
    found = links(*lists, typed("Wells", status_id=("Integer", [1, 2, 3, 3])))
    assert not any(link[0] == "Wells" for link in found)


@pytest.mark.parametrize("name", ["Walk-in clinics", "Walk_in_clinics", "Walk in clinics"])
def test_a_joined_word_does_not_end_the_subject(name):
    clinics = typed(name, id=("Integer", REGIONS))
    assert links(clinics, typed("Visits", clinic_id=("Integer", USED))) == [("Visits", "clinic_id", name, "id")]


@pytest.mark.parametrize("name", ["Hospitals-by-region", "Hospitals-by region"])
def test_hyphens_can_stand_for_spaces(name):
    hospitals = typed(name, id=("Integer", REGIONS))
    visits = typed("Visits", region_id=("Integer", USED), hospital_id=("Integer", USED))
    assert links(hospitals, visits) == [("Visits", "hospital_id", name, "id")]


def test_a_large_layer_with_a_repeated_code_does_not_hide_the_list_of_codes(monkeypatch):
    monkeypatch.setattr(mdgen, "_MAX_GENERAL", 20)
    monkeypatch.setattr(mdgen, "_MAX_KEYS", 30)
    tables = [typed("Land use", code=("Integer", USED * 3)), typed("Lookup", land_use_code=("Integer", REGIONS))]
    assert links(*tables, typed("Zones", land_use_code=("Integer", USED))) == [
        ("Zones", "land_use_code", "Lookup", "land_use_code")]


@pytest.mark.parametrize("name,key,other", [
    ("Stops", "stop_id", "Old stops"), ("Stops", "stop_id", "Stops 2020"), ("Stops", "id", "Old stops"), ("Bus stops", "id", "Old stops")])
def test_the_limit_of_different_values_counts_as_too_large(monkeypatch, name, key, other):
    monkeypatch.setattr(mdgen, "_MAX_KEYS", 20)
    stops, old = typed(name, **{key: ("Integer", range(1, 31))}), typed(other, id=("Integer", range(1, 16)))
    visits = typed("Visits", stop_id=("Integer", USED))
    assert links(stops, old, visits) == []
    assert not any(field_key.startswith("_") for table in (stops, old, visits) for field in table["fields"] for field_key in field)


def test_numbered_boundaries_are_different_subjects():
    layers = [typed("Boundary 1", id=("Integer", REGIONS)), typed("Boundary 2", id=("Integer", range(1, 101)))]
    assert links(*layers, typed("Places", boundary_id=("Integer", [1, 2, 1, 2]))) == []


@pytest.mark.parametrize("other,name,last", [("Regions.bak", "Regions", 15), ("Regions 2020", "Regions", 21),
                                             ("Regions 2020", "Regions 2024", 15), ("Regions_v1", "Regions_v2", 15),
                                             ("Regions 2024-01", "Regions 2024-06", 15), ("Regions_old", "Regions", 15),
                                             ("Regions 31-01-2024", "Region 30-06-2024", 15), ("Regions - Copy", "Regions", 14),
                                             ("Regions 2024-06", "Regions 2024-11", 15), ("Regions 20-12-2012", "Regions 25-12-2012", 14),
                                             ("Regions.old.shp", "Regions.shp", 14), ("Regions_v1.2", "Regions_v1.10", 15),
                                             ("Regions 06-30-2024", "Regions 12-31-2024", 15), ("Regions_v2023", "Regions", 14),
                                             ("Regions_v20240101", "Regions", 15), ("Region 2020", "Regions 2024", 15),
                                             ("Regions_1", "Regions", 14), ("Regions_Copy1", "Regions", 14), ("Regions_bak_2", "Regions", 15),
                                             ("Regions (old)", "Regions", 14), ("Regions 2022-23", "Regions 2023-24", 15),
                                             ("Regions May 2023", "Regions June 2024", 15), ("Regions 1.5.2023", "Regions 1.6.2024", 15),
                                             ("Base\\Regions_old", "Regions", 14), ("Regions 05-2023", "Regions 01-2024", 15), ("Regions (1)", "Regions", 14), ("Regions_2024_1", "Regions", 14), ("Regions_1", "GIS.Regions", 14)])
def test_the_current_table_comes_before_an_old_edition(other, name, last):
    tables = [typed(other, region_id=("Integer", range(1, last))), typed(name, region_id=("Integer", REGIONS))]
    found = links(*tables, typed("Cities", region_id=("Integer", USED)))
    assert found == [("Cities", "region_id", name, "region_id")]


def test_the_id_of_a_large_layer_does_not_stop_its_other_fields(monkeypatch):
    monkeypatch.setattr(mdgen, "_MAX_GENERAL", 20)
    land = typed("Land use", id=("Integer", range(28)), land_use_id=("Integer", USED * 2))
    assert links(land, typed("Lookup", land_use_id=("Integer", REGIONS))) == [
        ("Land use", "land_use_id", "Lookup", "land_use_id")]


def test_copies_of_a_layer_refer_to_the_list_of_codes_and_not_to_each_other():
    copies = [dict(typed(f"{group}\\Land use", id=("Integer", range(1, 101)), land_use_id=("Integer", [i % 13 + 1 for i in range(100)])),
                   extent_wgs84=[1, 1, 2, 2]) for group in ("Overview", "Detail")]
    found = links(*copies, typed("Lookup", land_use_id=("Integer", REGIONS)))
    assert found == [(item["name"], "land_use_id", "Lookup", "land_use_id") for item in copies]


def test_a_small_layer_refers_to_its_list_of_codes():
    land = typed("Land use", land_use_code=("Integer", [1, 2, 3, 4, 5, 6, 7, 8, 1, 2]))
    assert links(land, typed("Lookup", land_use_code=("Integer", REGIONS))) == [
        ("Land use", "land_use_code", "Lookup", "land_use_code")]


def test_a_large_field_that_is_mostly_empty_does_not_stop_a_link(monkeypatch):
    monkeypatch.setattr(mdgen, "_MAX_KEYS", 20)
    stops = typed("Stops", stop_id=("Integer", [*range(1, 31), *[None] * 40]))
    nodes, visits = typed("Transit nodes", stop_id=("Integer", REGIONS)), typed("Visits", stop_id=("Integer", USED))
    assert ("Visits", "stop_id", "Transit nodes", "stop_id") in links(stops, nodes, visits)


@pytest.mark.parametrize("one,other", [
    ("Data from survey", "Data from census"), ("Stops.Riyadh", "Visits.Riyadh"), ("Sites\\Points", "Visits\\Points"),
    ("Stops\\2024", "Visits\\2024"), ("Sites\\Points 2024", "Visits\\Points 2024"),
    ("Sites\\Points 2023", "Visits\\Points 2024"), ("Stops.Riyadh_2024", "Visits.Riyadh_2024")])
def test_a_shared_part_of_the_name_does_not_make_one_table(one, other):
    assert links(typed(one, site_id=("Integer", REGIONS)), typed(other, site_id=("Integer", USED))) == [
        (other, "site_id", one, "site_id")]


def test_three_tables_of_the_same_records_have_one_main_table():
    column = ("Integer", [i + 900 for i in REGIONS])
    tables = [typed("Property", parcel_no=column, a=column, b=column), typed("Assessment", parcel_no=column, a=column),
              typed("Valuation", parcel_no=column)]
    assert links(*tables) == [(name, "parcel_no", "Property", "parcel_no") for name in ("Assessment", "Valuation")]


@pytest.mark.parametrize("one,other", [("Bus stops 2020", "Bus stops 2024"), ("Population 2020", "Population 2024"), ("Pipes", "Pipes.bak"), ("Pipes", "Pipes.new"),
                                       ("Archive\\Assessments 2023", "Assessments 2024"),
                                       ("Base\\Archive\\Assessments 2023", "Base\\Assessments 2024")])
def test_editions_never_refer_to_each_other(one, other):
    assert links(*(typed(name, stop_id=("Integer", REGIONS)) for name in (one, other))) == []


def test_a_main_table_shown_twice_is_still_one_main_table():
    column = ("Integer", [i + 900 for i in REGIONS])
    tables = [dict(typed(f"{group}\\Property", parcel_no=column, a=column, b=column), extent_wgs84=[1, 1, 2, 2])
              for group in ("Overview", "Detail")]
    tables += typed("Assessment", parcel_no=column, a=column), typed("Valuation", parcel_no=column)
    assert ("Valuation", "parcel_no", "Overview\\Property", "parcel_no") in links(*tables)


def test_a_date_with_two_readings_does_not_decide():
    tables = [typed(name, region_id=("Integer", REGIONS)) for name in ("Regions 05-06-2024", "Regions 13-05-2024")]
    assert links(*tables, typed("Cities", region_id=("Integer", USED))) == []


def test_a_unique_field_does_not_choose_between_two_equal_names():
    north = typed("North\\Regions", id=("Integer", REGIONS), area=("Integer", REGIONS))
    south = typed("South\\Regions", id=("Integer", REGIONS))
    assert links(north, south, typed("Population", region_id=("Integer", REGIONS))) == []


def test_the_id_of_a_large_layer_does_not_stop_other_layers(monkeypatch):
    monkeypatch.setattr(mdgen, "_MAX_GENERAL", 20)
    land = typed("Land use", id=("Integer", range(28)), land_use_id=("Integer", USED * 2))
    zones = typed("Zones", land_use_id=("Integer", USED))
    assert ("Zones", "land_use_id", "Lookup", "land_use_id") in links(land, typed("Lookup", land_use_id=("Integer", REGIONS)), zones)


@pytest.mark.parametrize("extra", [[13], [None], [-999], [None, None], [-999] * 3])
def test_a_main_table_with_one_bad_row_is_not_replaced(extra):
    for key, other in ("region_id", "Hospitals"), ("region_id", "Regions.bak"), ("reg_id", "Hospitals"), ("id", "Hospitals"):
        regions = typed("Regions", **{key: ("Integer", [*REGIONS, *extra])})
        found = links(regions, typed(other, region_id=("Integer", REGIONS)), typed("Cities", region_id=("Integer", USED)))
        assert not any(link[0] == "Cities" for link in found)


def test_a_year_in_the_name_says_nothing_about_another_table():
    tables = [typed("Administrative units 2024", region_id=("Integer", range(1, 40))),
              typed("Population", region_id=("Integer", REGIONS))]
    assert ("Cities", "region_id", "Administrative units 2024", "region_id") in links(
        *tables, typed("Cities", region_id=("Integer", USED)))


def test_a_mostly_empty_code_still_refers_to_the_list_of_codes():
    land = typed("Land use", land_use_code=("Integer", [*range(1, 9), *[None] * 40]))
    assert links(land, typed("Lookup", land_use_code=("Integer", REGIONS))) == [
        ("Land use", "land_use_code", "Lookup", "land_use_code")]


def test_two_equal_main_tables_leave_the_link_out():
    north = typed("North\\Regions", region_id=("Integer", REGIONS), area=("Integer", REGIONS))
    south = typed("South\\Regions", region_id=("Integer", REGIONS))
    assert links(north, south, typed("Population", region_id=("Integer", REGIONS))) == []


def test_a_short_form_with_another_meaning_does_not_name_the_table():
    categories = typed("Categories", cat_id=("Integer", REGIONS))
    catchments = typed("Catchments", catchment_id=("Integer", [i + 50 for i in REGIONS]), cat_id=("Integer", REGIONS))
    assert links(categories, catchments) == [("Catchments", "cat_id", "Categories", "cat_id")]


def test_a_number_stored_as_a_decimal_can_be_the_target():
    regions = typed("Regions", region_no=("Double", [float(i) for i in REGIONS]))
    assert links(regions, typed("Cities", region_no=("Integer", USED))) == [("Cities", "region_no", "Regions", "region_no")]


def test_a_second_damaged_field_does_not_hide_the_key_of_its_table():
    buildings = typed("Buildings", building_id=("Integer", REGIONS), bldg_id=("Integer", [*range(1, 13), None]))
    assert ("Permits", "building_id", "Buildings", "building_id") in links(buildings, typed("Permits", building_id=("Integer", USED)))


def test_a_layer_refers_to_a_list_of_codes_with_the_same_name():
    land = typed("Planning\\Land use", land_use_code=("Integer", USED * 3))
    codes = typed("Lookups\\Land use", land_use_code=("Integer", REGIONS), label=("String", [f"Use {i}" for i in REGIONS]))
    assert links(land, codes) == [("Planning\\Land use", "land_use_code", "Lookups\\Land use", "land_use_code")]


def test_the_table_in_the_same_group_comes_first():
    tables = [typed("North\\Regions", region_id=("Integer", REGIONS)), typed("South\\Regions", region_id=("Integer", range(1, 21)))]
    assert links(*tables, typed("North\\Cities", region_id=("Integer", USED))) == [
        ("North\\Cities", "region_id", "North\\Regions", "region_id")]


def test_the_field_with_the_better_match_is_the_target():
    regions = typed("Regions", id=("Integer", range(1, 21)), reg_id=("Integer", range(2, 22)))
    cities = typed("Cities", region_id=("Integer", [2, *range(2, 22)]))
    assert ("Cities", "region_id", "Regions", "reg_id") in links(regions, cities)


def test_a_count_stored_as_a_decimal_is_not_a_target():
    buildings = typed("Buildings", units_no=("Double", [1.0, 2.0, 3.0]))
    assert links(buildings, typed("Blocks", units_no=("Double", [1.0, 2.0, 2.0, 3.0]))) == []


def test_a_damaged_field_does_not_hide_a_sound_id_in_the_same_table():
    regions = typed("Regions", id=("Integer", [*REGIONS, 14]), reg_id=("Integer", [*REGIONS, None]))
    assert ("Cities", "region_id", "Regions", "id") in links(regions, typed("Cities", region_id=("Integer", USED)))


def test_a_large_table_is_not_replaced_by_its_old_edition(monkeypatch):
    monkeypatch.setattr(mdgen, "_MAX_KEYS", 20)
    tables = [typed("Stops", stop_id=("Integer", range(1, 31))), typed("Stops 2020", stop_id=("Integer", range(1, 16)))]
    assert not any(link[0] == "Visits" for link in links(*tables, typed("Visits", stop_id=("Integer", USED))))


@pytest.mark.parametrize("key", ["id", "reg_id"])
def test_the_current_table_comes_before_a_backup_with_the_same_field(key):
    tables = [typed("Regions.bak", region_id=("Integer", REGIONS)), typed("Regions", **{key: ("Integer", REGIONS)})]
    assert ("Cities", "region_id", "Regions", key) in links(*tables, typed("Cities", region_id=("Integer", USED)))


def test_one_repeat_in_a_small_main_table_is_one_bad_row():
    regions = typed("Regions", region_id=("Integer", [*range(1, 10), 9]))
    hospitals = typed("Hospitals", region_id=("Integer", range(1, 10)))
    assert [link[0] for link in links(regions, hospitals)] == []


@pytest.mark.parametrize("sound,damaged,source", [
    ("North\\Regions", "South\\Regions", "North\\Cities"), ("Regions", "Region boundaries", "Cities")])
def test_a_damaged_table_of_another_kind_does_not_hide_the_link(sound, damaged, source):
    tables = [typed(sound, region_id=("Integer", REGIONS)), typed(damaged, region_id=("Integer", [*REGIONS, None]))]
    assert (source, "region_id", sound, "region_id") in links(*tables, typed(source, region_id=("Integer", USED)))


def test_a_retired_code_does_not_lead_to_the_old_edition():
    tables = [typed("Regions 2020", region_id=("Integer", range(1, 15))), typed("Regions 2024", region_id=("Integer", REGIONS))]
    assert links(*tables, typed("Cities", region_id=("Integer", [*USED, 14]))) == [
        ("Cities", "region_id", "Regions 2024", "region_id")]


@pytest.mark.parametrize("empty", [[None] * 13, [-999] * 13, [5, *[None] * 12]])
def test_an_empty_field_does_not_hide_the_key(empty):
    buildings = typed("Buildings", id=("Integer", REGIONS), building_id=("Integer", empty))
    inspections, permits = (typed(name, building_id=("Integer", v)) for name, v in (("Inspections", REGIONS), ("Permits", USED)))
    assert ("Permits", "building_id", "Buildings", "id") in links(buildings, inspections, permits)


def test_a_large_id_with_one_empty_row_is_still_too_large(monkeypatch):
    monkeypatch.setattr(mdgen, "_MAX_GENERAL", 20)
    stops, old = typed("Stops", id=("Integer", [*range(1, 31), None])), typed("Old stops", id=("Integer", range(1, 16)))
    assert links(stops, old, typed("Visits", stop_id=("Integer", USED))) == []


def test_a_later_year_in_another_group_is_another_table():
    sites = typed("Sites\\Points 2023", site_id=("Integer", range(1, 101)))
    visits = typed("Visits\\Points 2024", site_id=("Integer", range(1, 86)))
    inspections = typed("Inspections", site_id=("Integer", [1, *range(1, 101)]))
    assert ("Inspections", "site_id", "Sites\\Points 2023", "site_id") in links(sites, visits, inspections)


def test_a_large_layer_of_another_kind_does_not_make_a_table_outdated(monkeypatch):
    monkeypatch.setattr(mdgen, "_MAX_GENERAL", 20)
    tables = [typed("Regions 2024", region_id=("Integer", REGIONS)), typed("Region boundaries", id=("Integer", range(30)))]
    assert links(*tables, typed("Cities", region_id=("Integer", USED))) == [("Cities", "region_id", "Regions 2024", "region_id")]


def test_the_newest_edition_counts_in_any_group():
    tables = [typed("Regions 2020", region_id=("Integer", REGIONS)), typed("Base\\Regions 2024", region_id=("Integer", REGIONS))]
    assert links(*tables, typed("Cities", region_id=("Integer", USED))) == [
        ("Cities", "region_id", "Base\\Regions 2024", "region_id")]


def test_a_damaged_id_does_not_stop_a_field_that_its_layer_also_has():
    land = typed("Land use", id=("Integer", [*range(1, 28), None]), land_use_id=("Integer", USED * 2))
    lookup, zones = typed("Lookup", land_use_id=("Integer", REGIONS)), typed("Zones", land_use_id=("Integer", USED))
    assert ("Zones", "land_use_id", "Lookup", "land_use_id") in links(land, lookup, zones)


def test_the_group_of_the_layer_comes_before_a_later_year():
    tables = [typed("North\\Regions 2023", region_id=("Integer", REGIONS)),
              typed("South\\Regions 2024", region_id=("Integer", range(1, 21)))]
    assert ("North\\Cities", "region_id", "North\\Regions 2023", "region_id") in links(
        *tables, typed("North\\Cities", region_id=("Integer", USED)))


def test_points_of_two_owners_are_two_tables():
    tables = [typed("GIS.Points 2023", site_id=("Integer", range(1, 101))), typed("HR.Points 2024", site_id=("Integer", range(1, 87)))]
    assert ("Inspections", "site_id", "GIS.Points 2023", "site_id") in links(
        *tables, typed("Inspections", site_id=("Integer", [1, *range(1, 101)])))


def test_a_large_old_edition_does_not_hide_the_current_one(monkeypatch):
    monkeypatch.setattr(mdgen, "_MAX_GENERAL", 20)
    tables = [typed("Stops 2020", id=("Integer", range(1, 31))), typed("Stops 2024", id=("Integer", REGIONS))]
    assert links(*tables, typed("Visits", stop_id=("Integer", USED))) == [("Visits", "stop_id", "Stops 2024", "id")]


def test_a_large_key_with_one_empty_row_is_not_replaced(monkeypatch):
    monkeypatch.setattr(mdgen, "_MAX_KEYS", 20)
    stops, old = typed("Stops", id=("Integer", [*range(1, 31), None])), typed("Old stops", id=("Integer", range(1, 16)))
    assert links(stops, old, typed("Visits", stop_id=("Integer", USED))) == []


def test_a_damaged_fips_is_not_replaced():
    counties = typed("Counties", fips=("Integer", [*REGIONS, None]))
    tables = [counties, typed("Hospitals", county_fips=("Integer", REGIONS)), typed("Cities", county_fips=("Integer", USED))]
    assert not any(link[0] == "Cities" for link in links(*tables))


def test_a_later_year_in_another_named_group_does_not_win():
    tables = [typed("North\\Regions 2023", region_id=("Integer", REGIONS)), typed("South\\Regions 2024", region_id=("Integer", range(1, 12)))]
    assert ("Cities", "region_id", "North\\Regions 2023", "region_id") in links(*tables, typed("Cities", region_id=("Integer", USED)))


@pytest.mark.parametrize("name", ["Regions1", "Regions_1"])
def test_a_second_output_is_still_the_main_table(name):
    regions = typed(name, region_id=("Integer", REGIONS))
    hospitals = typed("Hospitals", region_id=("Integer", REGIONS), beds=("Integer", REGIONS))
    assert links(regions, hospitals, typed("Cities", region_id=("Integer", USED))) == [
        (other, "region_id", name, "region_id") for other in ("Hospitals", "Cities")]
    levels = [typed("Level_1", id=("Integer", REGIONS)), typed("Level_2", id=("Integer", range(1, 101)))]
    assert links(*levels, typed("Places", level_id=("Integer", [1, 2, 1, 2]))) == []


@pytest.mark.parametrize("name,extra", [("Population 2010", []), ("Population_2010_05", []), ("Population 2010", [None])])
def test_a_layer_refers_to_the_edition_of_its_own_year(name, extra):
    tables = [typed("Tracts 2010", tract_id=("Integer", range(1, 40))), typed("Tracts 2020", tract_id=("Integer", [*range(5, 45), *extra]))]
    assert links(*tables, typed(name, tract_id=("Integer", [1, *range(1, 40)]))) == [
        (name, "tract_id", "Tracts 2010", "tract_id")]


@pytest.mark.parametrize("rows", [[1, *range(1, 31)], [*range(1, 31), 30]])
def test_an_early_repeat_does_not_hide_a_large_table(monkeypatch, rows):
    monkeypatch.setattr(mdgen, "_MAX_KEYS", 20)
    tables = [typed("Stops", stop_id=("Integer", rows)), typed("Old stops", stop_id=("Integer", range(1, 16)))]
    assert not any(link[0] == "Visits" for link in links(*tables, typed("Visits", stop_id=("Integer", USED))))


@pytest.mark.parametrize("one,many,field", [
    ("City", "Cities", "city_id"), ("Branch", "Branches", "branch_id"), ("Lease", "Leases", "lease_id"), ("Bus", "Buses", "bus_id"), ("Prairie", "Prairies", "prairie_id")])
def test_the_singular_and_the_plural_are_editions_of_one_table(one, many, field):
    tables = [typed(f"{one} 2020", **{field: ("Integer", range(1, 16))}), typed(f"{many} 2024", **{field: ("Integer", REGIONS)})]
    assert links(*tables, typed("Visits", **{field: ("Integer", USED)})) == [("Visits", field, f"{many} 2024", field)]


def test_the_order_of_the_rows_does_not_hide_a_damaged_table():
    for rows in ([1, 1, 2, 2, *range(3, 2001)], [*range(1, 2001), 1, 2], [*range(1, 151)] * 2 + [*range(151, 2001)]):
        tables = [typed("Regions", id=("Integer", rows)), typed("Old regions", id=("Integer", range(1, 191)))]
        assert links(*tables, typed("Visits", region_id=("Integer", [1, *range(1, 191)]))) == []


def test_an_old_edition_does_not_replace_a_second_output():
    tables = [typed("Regions_1", region_id=("Integer", REGIONS)), typed("Regions 2020", region_id=("Integer", REGIONS))]
    assert not any(link[0].startswith("Regions") for link in links(*tables))


def test_a_second_output_can_be_in_the_map_twice():
    tables = [dict(typed(f"{group}\\Regions_1", region_id=("Integer", REGIONS)), extent_wgs84=[1, 1, 2, 2])
              for group in ("Overview", "Detail")]
    hospitals = typed("Hospitals", region_id=("Integer", REGIONS), beds=("Integer", REGIONS))
    assert links(*tables, hospitals) == [("Hospitals", "region_id", "Overview\\Regions_1", "region_id")]


def test_the_current_table_comes_before_a_backup_of_the_same_year():
    tables = [typed("Regions", region_id=("Integer", REGIONS)), typed("Regions_backup_20241231", region_id=("Integer", REGIONS))]
    assert links(*tables, typed("Cities 2024", region_id=("Integer", USED))) == [
        ("Cities 2024", "region_id", "Regions", "region_id")]


def test_counts_and_counties_are_two_tables():
    counts, counties = typed("Counts 2024", county_id=("Integer", USED)), typed("Counties", county_id=("Integer", REGIONS))
    assert links(counts, counties) == [("Counts 2024", "county_id", "Counties", "county_id")]


@pytest.mark.parametrize("other", ["Regions 2020", "Regions.bak"])
def test_a_second_output_is_newer_than_an_old_edition(other):
    tables = [typed("Regions_1", region_id=("Integer", REGIONS)), typed(other, region_id=("Integer", REGIONS))]
    assert ("Cities", "region_id", other, "region_id") not in links(*tables, typed("Cities", region_id=("Integer", USED)))


@pytest.mark.parametrize("name,field", [("Regions", "region_id"), ("GIS.Points", "site_id")])
def test_numbered_copies_do_not_refer_to_the_original(name, field):
    tables = [typed(name + ending, **{field: ("Integer", REGIONS)}) for ending in ("", "_1", "_2")]
    assert links(*tables, typed("Cities", **{field: ("Integer", USED)})) == [("Cities", field, name, field)]


@pytest.mark.parametrize("right,other,source", [
    ("Tracts 2010", "Tracts 2020", "Population 2010"), ("North\\Tracts", "South\\Tracts", "North\\Population")])
def test_the_date_and_the_group_count_when_the_key_is_called_id(right, other, source):
    tables = [typed(right, id=("Integer", REGIONS)), typed(other, tract_id=("Integer", REGIONS))]
    assert (source, "tract_id", right, "id") in links(*tables, typed(source, tract_id=("Integer", USED)))


def test_admin_levels_are_not_copies_of_a_layer_without_a_number():
    admin = typed("Admin", admin_id=("Integer", [i + 500 for i in REGIONS]))
    one, two = typed("Admin1", admin1_id=("Integer", REGIONS)), typed("Admin2", admin1_id=("Integer", USED))
    assert links(admin, one, two) == [("Admin2", "admin1_id", "Admin1", "admin1_id")]


@pytest.mark.parametrize("source,damaged,sound", [
    ("Cities", "Base\\Regions 2024", "Regions 2020"), ("Cities 2024", "Regions", "Regions_backup_20241231"),
    ("Cities 2010", "Regions 2010", "Regions 2020"), ("North\\Cities", "North\\Regions 2023", "South\\Regions 2024")])
def test_the_right_edition_with_a_bad_row_is_not_replaced(source, damaged, sound):
    tables = [typed(damaged, region_id=("Integer", [*REGIONS, None])), typed(sound, region_id=("Integer", REGIONS))]
    assert not any(link[0] == source for link in links(*tables, typed(source, region_id=("Integer", USED))))


@pytest.mark.parametrize("rows", [[*range(1, 101), 1, 2, 3, 4, 5], [1, 2, 3, 4, 5, *range(1, 101)]])
def test_many_repeats_in_a_large_table_do_not_hide_it(monkeypatch, rows):
    monkeypatch.setattr(mdgen, "_MAX_REPEATED", 3)
    stops = typed("Stops", id=("Integer", rows))
    assert links(stops, typed("Old stops", id=("Integer", REGIONS)), typed("Visits", stop_id=("Integer", USED))) == []


def test_a_large_table_in_another_group_does_not_hide_the_link(monkeypatch):
    monkeypatch.setattr(mdgen, "_MAX_GENERAL", 20)
    tables = [typed("North\\Parcels 2023", parcel_id=("Integer", REGIONS)), typed("South\\Parcels 2024", id=("Integer", range(30)))]
    assert links(*tables, typed("North\\Permits", parcel_id=("Integer", USED))) == [
        ("North\\Permits", "parcel_id", "North\\Parcels 2023", "parcel_id")]


@pytest.mark.parametrize("others", [[], ["Districts"]])
def test_one_numbered_layer_with_an_id_is_not_the_table_of_all_districts(others):
    sites = typed("District_5", id=("Integer", range(1, 21)))
    districts = [typed(name, code=("String", [f"D{i}" for i in REGIONS])) for name in others]
    assert links(sites, *districts, typed("Schools", district_id=("Integer", USED))) == []


@pytest.mark.parametrize("turn", [1, -1])
def test_the_order_of_the_layers_makes_no_difference(turn):
    tables = [typed("Regions_1", region_id=("Integer", REGIONS)), typed("Base\\Regions_1", region_id=("Integer", range(1, 21)))]
    assert links(*tables[::turn], typed("Cities", region_id=("Integer", USED))) == [
        ("Cities", "region_id", "Base\\Regions_1", "region_id")]


@pytest.mark.parametrize("source,right,wrong", [
    ("Base\\Cities", "Regions", "Base\\Regions_old"), ("Base\\Cities 2024", "Regions 2024", "Base\\Regions 2010"),
    ("North\\Cities", "North\\Admin\\Regions", "South\\Admin\\Regions"),
    ("North\\Towns\\Cities", "North\\Regions", "South\\Regions"),
    ("North\\Cities 2024", "North\\Regions 2023", "South\\Regions 2024")])
def test_the_backup_the_date_and_the_group_decide_in_this_order(source, right, wrong):
    tables = [typed(right, region_id=("Integer", REGIONS)), typed(wrong, region_id=("Integer", range(1, 20)))]
    assert (source, "region_id", right, "region_id") in links(*tables, typed(source, region_id=("Integer", USED)))


def test_two_numbered_outputs_are_newer_than_a_backup():
    tables = [typed(name, region_id=("Integer", REGIONS)) for name in ("Regions_1", "Regions_2", "Regions.bak")]
    assert links(*tables, typed("Cities", region_id=("Integer", USED))) == []


def test_a_short_field_name_is_not_the_key_beside_the_full_name():
    communities = typed("Communities", com_id=("Integer", REGIONS))
    companies = typed("Companies", company_id=("Integer", range(20, 33)), com_id=("Integer", REGIONS))
    visits = typed("Visits", com_id=("Integer", USED))
    assert links(communities, companies, visits) == [
        (name, "com_id", "Communities", "com_id") for name in ("Companies", "Visits")]


def test_editions_that_come_before_each_other_in_a_circle_are_not_linked():
    names = "North\\Assets.bak", "South\\Assets 2024", "Assets 2020"
    assets = [typed(name, site_id=("Integer", REGIONS), other=("String", "a" * 13)) for name in names]
    assert not [link for link in links(*assets, typed("North\\Visits", site_id=("Integer", REGIONS)))
                if link[0] == "North\\Visits"]


def test_the_table_named_after_the_field_comes_before_a_table_with_one_row_for_each():
    assessments = typed("Assessments", parcel_id=("Integer", REGIONS))
    permits = typed("Permits", parcel_id=("Integer", USED))
    assert links(typed("City Parcels", parcel_id=("Integer", REGIONS)), assessments, permits) == [
        (name, "parcel_id", "City Parcels", "parcel_id") for name in ("Assessments", "Permits")]


def test_a_side_table_does_not_replace_a_main_table_with_an_id():
    regions = typed("Saudi Regions", id=("Integer", REGIONS))
    hospitals = typed("Hospitals", hospital_id=("Integer", range(50, 63)), region_id=("Integer", REGIONS))
    cities = typed("Cities", region_id=("Integer", USED))
    assert links(regions, hospitals, cities) == [
        (name, "region_id", "Saudi Regions", "id") for name in ("Hospitals", "Cities")]
    # Nothing shows whether region_id is the key of this table.
    provinces = typed("Provinces", region_id=("Integer", REGIONS))
    assert "Cities" not in [link[0] for link in links(regions, provinces, cities)]


@pytest.mark.parametrize("ending", ["Clip", "Project", "Project1", "ExportFeatures", "FeatureToPolygon", "final", "new"])
@pytest.mark.parametrize("key", ["id", "region_id"])
def test_the_output_of_a_tool_is_still_the_table(ending, key):
    regions = typed("Regions_" + ending, **{key: ("Integer", REGIONS)})
    hospitals = typed("Hospitals", hospital_id=("Integer", range(50, 63)), region_id=("Integer", REGIONS))
    cities = typed("Cities", region_id=("Integer", USED))
    assert links(regions, hospitals, cities) == [
        (name, "region_id", "Regions_" + ending, key) for name in ("Hospitals", "Cities")]


def test_the_original_comes_before_the_output_of_a_tool():
    tables = [typed(name, region_id=("Integer", REGIONS)) for name in ("Regions_Clip", "Regions")]
    assert links(*tables, typed("Cities", region_id=("Integer", USED))) == [("Cities", "region_id", "Regions", "region_id")]
    projects = typed("Road_Project", project_id=("Integer", REGIONS))
    assert links(projects, typed("Costs", project_id=("Integer", USED))) == [
        ("Costs", "project_id", "Road_Project", "project_id")]


def test_one_layer_with_two_names_is_one_table():
    parcels = [typed(name, parcel_id=("Integer", REGIONS)) for name in ("Parcels by zoning", "Parcels by value")]
    for layer in parcels:
        layer["extent_wgs84"] = [1, 1, 2, 2]
    assert links(*parcels, typed("Permits", parcel_id=("Integer", USED))) == [
        ("Permits", "parcel_id", "Parcels by zoning", "parcel_id")]


@pytest.mark.parametrize("name,field", [("Road_Project", "road_id"), ("Inspections", "insp_id")])
def test_a_table_with_another_subject_is_not_linked(name, field):
    assert links(typed(name, id=("Integer", REGIONS)), typed("Visits", **{field: ("Integer", USED)})) == []


def test_areas_of_concern_are_not_all_areas():
    tables = [typed("Areas of concern", id=("Integer", REGIONS)), typed("Service areas", area_id=("Integer", REGIONS))]
    assert ("Inspections", "area_id", "Service areas", "area_id") in links(
        *tables, typed("Inspections", area_id=("Integer", USED)))


@pytest.mark.parametrize("field", ["ORIG_FID", "TARGET_FID", "JOIN_FID", "IN_FID", "NEAR_FID", "Input_FID", "ORIG_OID", "FID_Grid", "gridcode"])
def test_the_row_numbers_of_a_tool_are_not_linked(field):
    tables = [typed("Schools_Buffer", **{field: ("Integer", REGIONS)}), typed("Hospitals_Buffer", **{field: ("Integer", range(1, 20))})]
    assert links(*tables, typed("Visits", **{field: ("Integer", USED)})) == []


def test_a_layer_named_by_its_year_is_an_edition_of_its_group():
    tables = [typed("Regions\\2023", region_id=("Integer", range(1, 20))), typed("Regions\\2024", region_id=("Integer", REGIONS))]
    assert links(*tables, typed("Cities", region_id=("Integer", USED))) == [
        ("Cities", "region_id", "Regions\\2024", "region_id")]


@pytest.mark.parametrize("kind", ["Integer", "Double"])
def test_a_count_of_units_is_not_a_unit(kind):
    for name, field, count in (("Buildings", "units_no", 0), ("Meters", "unit_no", 1)):
        units = typed("Units", unit_no=("Integer", REGIONS))
        assert len(links(units, typed(name, **{field: (kind, USED)}))) == count


@pytest.mark.parametrize("name", ["Region lookup", "Region names", "Region_LUT", "Region codes", "Regions_view"])
@pytest.mark.parametrize("key", ["id", "region_id"])
def test_a_list_of_regions_is_the_table_of_regions(name, key):
    regions = typed(name, **{key: ("Integer", REGIONS)})
    hospitals = typed("Hospitals", hospital_id=("Integer", range(50, 63)), region_id=("Integer", REGIONS))
    assert links(regions, hospitals, typed("Cities", region_id=("Integer", USED))) == [
        (source, "region_id", name, key) for source in ("Hospitals", "Cities")]


def test_the_last_word_alone_is_not_enough_beside_another_table():
    stops = {"line_id": ("Integer", USED)}
    power = typed("Power lines", id=("Integer", range(1, 21)))
    assert links(typed("Bus lines", id=("Integer", REGIONS)), power, typed("Bus stops", **stops)) == []
    lines = typed("Lines", line_code=("String", "abcdefghijklm"))
    assert links(lines, typed("Bus lines", id=("Integer", REGIONS)), typed("Bus stops", **stops)) == []


def test_one_name_in_many_groups_stays_fast():
    layers = [typed(f"S{number}\\Sites", site_id=("Integer", REGIONS), region_id=("Integer", REGIONS)) for number in range(150)]
    start = time.perf_counter()
    assert links(*layers) == []
    assert time.perf_counter() - start < 5


@pytest.mark.parametrize("field,others", [
    ("pointid", ["grid_code"]), ("arcid", ["GRID_CODE"]), ("ZONE_CODE", ["COUNT", "AREA"])])
def test_the_running_numbers_of_raster_tools_are_not_linked(field, others):
    fields = {name: ("Double", [0.5] * 13) for name in others}
    small = typed("Temperature points", **{field: ("Integer", REGIONS)}, **fields)
    large = typed("Elevation points", **{field: ("Integer", range(1, 20)), **{name: ("Double", [0.5] * 19) for name in others}})
    assert links(small, large) == []
    # Without the fields of the tool, the number can identify a record.
    zones = typed("Zones", zone_code=("Integer", REGIONS))
    assert len(links(zones, typed("Parcels", zone_code=("Integer", USED)))) == 1
