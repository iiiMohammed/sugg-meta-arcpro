# SPDX-License-Identifier: Apache-2.0
"""The README says what the tool finds in the invented city. Check each claim without ArcGIS Pro."""
import html
import json
import re

import showcase
from metadata_author import mdgen, shapes

KINDS = {"LONG": "Integer", "SHORT": "SmallInteger", "TEXT": "String", "DOUBLE": "Double", "DATE": "Date"}


def described(homes=showcase.HOMES):
    layers = []
    for data in showcase.city(homes):
        schema = [(name, name, KINDS[kind], showcase.DOMAINS.get(domain, {})) for name, kind, domain in data.fields]
        layers.append({"name": data.name, "geometry": {"POINT": "points", "POLYGON": "polygons", "TABLE": "table"}[data.geometry],
                       "count": len(data.rows), "fields": mdgen.profile(schema, [row[:-1] for row in data.rows])})
    mdgen.suggest_fields(layers)
    return {layer["name"]: layer for layer in layers}


def lines(markup):
    text = re.sub(r"<[^>]*>", "", re.sub(r"<br/>|</t[dhr]>|</p>", "\n", markup))
    return [line for part in html.unescape(text).splitlines() if (line := part.strip())]


def table(layer):
    """Return what the description says about each field: the meaning, or nothing, and the lines beside it."""
    found = {}
    for row in re.findall(r"<tr>(.*?)</tr>", mdgen.field_table(showcase.ANSWERS, layer), re.S)[1:]:
        name, values = (lines(cell) for cell in re.findall(r"<td.*?</td>", row, re.S))
        found[name[-1]] = name[0] if len(name) > 1 else "", values
    return found


def test_the_tool_explains_every_field_of_the_invented_city():
    layers = described()
    fields = {(name, f["name"]): f for name, layer in layers.items() for f in layer["fields"]}
    assert len(layers) == 5 and len(fields) == 37
    basis = [mdgen.meaning_basis(showcase.ANSWERS, name, field) for (name, _), field in fields.items()]
    assert all(meaning for meaning, _ in basis)
    assert not mdgen.missing_meanings(showcase.ANSWERS, layers.values())
    assert set(mdgen.repeated_names(showcase.ANSWERS, layers.values())) == {
        "Buildings/energy_kwh", "Buildings/owner_email", "Districts/area_km2"}
    assert not {"shared defaults", "other map", "data source"}.intersection(origin for _, origin in basis)
    assert {key for key, field in fields.items() if field.get("key")} == {
        ("Buildings", "bldg_id"), ("Districts", "id"), ("Permits", "permit_no"), ("Bus stops", "stop_id"),
        ("Street trees", "id_arbre")}
    assert {key for key, field in fields.items() if field.get("personal")} == {
        ("Buildings", "owner_name"), ("Buildings", "owner_email"), ("Permits", "applicant_name"), ("Permits", "mobile_no")}
    text = mdgen.description(showcase.ANSWERS, list(layers.values()))
    assert "omitted" not in text and mdgen.COPYING_NOTICE in html.unescape(text)
    for shown in (text, json.dumps(list(layers.values()), default=str)):
        assert not any(value in shown for value in ("Owner 0", "example.invalid", "Applicant 0", "555-01"))


def test_the_readme_quotes_what_the_tool_writes():
    layers = described(showcase.HOMES + showcase.NEW_HOMES)
    types = {(name, field["name"]): field["type"] for name, layer in layers.items() for field in layer["fields"]}
    assert (types["Buildings", "district_id"], types["Districts", "id"]) == ("String", "Integer")
    found = table(layers["Buildings"])
    assert found["num_floors"][0] == "Number of floors"
    assert found["last_insp_date"][0] == "Date of the last inspection"
    assert found["bldg_height_m"] == ("Building height", ["Unit: m", "Values not shown", "-999 means no value (38 records)"])
    assert found["energy_kwh"][0] == "Energy" and found["energy_kwh"][1][0] == "Unit: kWh"
    assert found["bldg_id"] == ("Identifier of the building", ["Key: different for every record"])
    assert found["district_id"] == ("Identifier of the district", ["Refers to id in Districts"])
    assert found["owner_email"] == ("Owner email", ["Personal data: values not shown"])
    assert found["bldg_type"][1][1] == "2 = Commercial (118)"
    assert table(layers["Permits"])["bldg_id"][1] == ["Refers to bldg_id in Buildings"]
    assert table(layers["Street trees"])["quartier"][0] == "Neighbourhood"
    assert lines(mdgen.field_table(showcase.ANSWERS, layers["Street trees"]))[-1] == "The meanings were translated from French."
    assert table(layers["Bus stops"])["zone_id"][0] == "Fare zone of the stop"
    assert lines(mdgen.field_table(showcase.ANSWERS, layers["Bus stops"]))[-1] == "The meanings come from the GTFS reference."
    assert mdgen.count_change(layers["Buildings"], showcase.HOMES) == "652 points, 12 more than before"


def test_the_tool_finds_the_planted_mistakes():
    layers = described(showcase.HOMES + showcase.NEW_HOMES)
    homes, districts = showcase.city(showcase.HOMES + showcase.NEW_HOMES)[:2]
    regions, sizes = shapes.Regions(1e-5, geographic=True), shapes.Sizes()
    for number, *_, stored, _, ring in districts.rows:
        assert regions.add(number, [ring])
        sizes.add(stored, showcase.area(number))
    places = shapes.Places(regions)
    for _, district, *_, place in homes.rows:
        places.add(district, *place)
    layers["Buildings"]["places"] = [{"field": "district_id", "to": "Districts", "checked": places.checked,
                                      "outside": places.outside, "unmatched": places.unmatched, "middle": False}]
    layers["Districts"]["sizes"] = [dict(sizes.result(), field="area_km2")]
    assert lines(mdgen.check_box(showcase.ANSWERS, layers["Buildings"])) == [
        "Check these", "Classified as Public, but the data holds personal values in owner_name and owner_email",
        "3 of 652 points are outside their area in Districts, according to district_id",
        "bldg_height_m holds -999 instead of a value in 38 records"]
    assert lines(mdgen.check_box(showcase.ANSWERS, layers["Districts"]))[1:] == [
        "area_km2 differs by more than 5% from the area drawn on the map in 1 of 12 polygons: "
        "it says 2.32 km², and the map shows 3.218 km²"]


def test_only_answers_about_the_map_are_prepared():
    assert "fields" not in showcase.ANSWERS
    assert not mdgen.check_answers(showcase.ANSWERS)
