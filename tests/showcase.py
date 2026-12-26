# SPDX-License-Identifier: Apache-2.0
"""An invented city for the README pictures. Every name, number and place is made up.

No field has an alias and no meaning is supplied, so everything the tool writes about a field is its own work.
Three buildings name the wrong district and one district states a wrong area, so that the tool has mistakes to find.
In a licensed ArcGIS Pro prompt, `propy.bat tests/showcase.py NEW_FOLDER` builds the project. Then run the tool by hand.
Close the project and use `--grow` with the same folder to add twelve buildings before a second run.
"""
import argparse
import datetime as dt
import json
import math
import random
import shutil
from pathlib import Path
from typing import NamedTuple

COLUMNS = (10.0, 10.017, 10.041, 10.06, 10.08)  # Degrees east. Open sea, so no real place is described.
ROWS = (40.0, 40.022, 40.039, 40.06)
MISPLACED = (101, 202, 303)  # Numbers of the buildings that name the next district instead of their own.
WRONG_AREA = {8: 2.32}  # The area of Riverside with two digits exchanged.
HOMES, NEW_HOMES = 640, 12
BUILDING_KINDS = {1: "Residential", 2: "Commercial", 3: "Public service"}
ROOFS = {1: "Flat", 2: "Pitched", 3: "Green"}
STATUS = {10: "Received", 20: "Under review", 30: "Approved", 40: "Refused"}
NAMES = ("Harbour", "Old Town", "Mill Hill", "Orchard", "Lakeside", "Station Quarter", "North Gate", "Riverside",
         "Garden Ward", "Market", "Windmill", "Sandbank")


class Dataset(NamedTuple):
    name: str
    geometry: str  # POLYGON, POINT or TABLE
    fields: tuple  # (name, ArcGIS field type, domain name or "")
    rows: list     # The values in field order, then the geometry: a point, a ring or None.


DOMAINS = {"BuildingKind": BUILDING_KINDS, "Roof": ROOFS, "PermitStatus": STATUS}


def _day(rng, first, last):
    return dt.datetime(first, 1, 1) + dt.timedelta(days=rng.randrange((dt.datetime(last, 12, 1) - dt.datetime(first, 1, 1)).days))


def bounds(district):
    row, column = divmod(district - 1, len(COLUMNS) - 1)
    return COLUMNS[column], ROWS[row], COLUMNS[column + 1], ROWS[row + 1]


def area(district):
    """Return the size of a district in square kilometres, to well within one percent."""
    west, south, east, north = bounds(district)
    return (east - west) * 111.32 * math.cos(math.radians((south + north) / 2)) * (north - south) * 111.04


def _inside(rng, west, south, east, north):
    return west + (east - west) * rng.uniform(0.05, 0.95), south + (north - south) * rng.uniform(0.05, 0.95)


def _anywhere(rng):
    return _inside(rng, COLUMNS[0], ROWS[0], COLUMNS[-1], ROWS[-1])


def districts(rng):
    rows = []
    for number, name in enumerate(NAMES, 1):
        west, south, east, north = bounds(number)
        ring = [(west, south), (west, north), (east, north), (east, south), (west, south)]
        rows.append((number, name, "Coast" if number <= 6 else "Inland", rng.randrange(4_000, 38_000),
                     WRONG_AREA.get(number, round(area(number), 2)), _day(rng, 2026, 2026), ring))
    return Dataset("Districts", "POLYGON", (
        ("id", "LONG", ""), ("district_name", "TEXT", ""), ("region_name", "TEXT", ""), ("pop_total", "LONG", ""),
        ("area_km2", "DOUBLE", ""), ("last_update", "DATE", "")), rows)


def buildings(rng, count=HOMES):
    rows = []
    for number in range(1, count + 1):
        district = rng.randrange(1, len(NAMES) + 1)
        named = district % len(NAMES) + 1 if number in MISPLACED else district
        kind = rng.choices((1, 2, 3), (7, 2, 1))[0]
        floors = rng.choices((1, 2, 3, 4, 5, 8, 12), (9, 14, 8, 5, 3, 2, 1))[0]
        height = -999.0 if number % 17 == 0 else round(floors * 3.2 + rng.uniform(0, 1.5), 1)
        place = _inside(rng, *bounds(district))
        rows.append((f"B-{number:04d}", str(named), kind, floors, height,
                     rng.choices((1, 2, 3), (6, 3, 1))[0], rng.randrange(4_000, 96_000), _day(rng, 2022, 2026),
                     f"Owner {number:04d}", f"owner{number:04d}@example.invalid", place))
    return Dataset("Buildings", "POINT", (
        ("bldg_id", "TEXT", ""), ("district_id", "TEXT", ""), ("bldg_type", "SHORT", "BuildingKind"),
        ("num_floors", "SHORT", ""), ("bldg_height_m", "DOUBLE", ""),
        ("roof_type", "SHORT", "Roof"), ("energy_kwh", "LONG", ""), ("last_insp_date", "DATE", ""),
        ("owner_name", "TEXT", ""), ("owner_email", "TEXT", "")), rows)


def permits(rng, count=410, homes=HOMES):
    kinds = ("Extension", "New building", "Demolition", "Change of use")
    rows = [(f"P-{2024 + number % 3}-{number:04d}", f"B-{rng.randrange(1, homes + 1):04d}", rng.choice(kinds),
             _day(rng, 2024, 2026), rng.randrange(5, 900) * 1000, rng.choice(tuple(STATUS)),
             f"Applicant {number:04d}", f"555-01{number % 100:02d}", None) for number in range(1, count + 1)]
    return Dataset("Permits", "TABLE", (
        ("permit_no", "TEXT", ""), ("bldg_id", "TEXT", ""), ("permit_type", "TEXT", ""), ("issued_date", "DATE", ""),
        ("est_cost", "LONG", ""), ("status_code", "SHORT", "PermitStatus"), ("applicant_name", "TEXT", ""),
        ("mobile_no", "TEXT", "")), rows)


def stops(rng, count=48):
    rows = []
    for number in range(1, count + 1):
        x, y = _anywhere(rng)
        rows.append((f"S{number:03d}", str(1000 + number), f"{NAMES[number % 12]} {number // 12 + 1}", round(y, 5),
                     round(x, 5), f"Z{1 + number % 3}", number % 3, (x, y)))
    return Dataset("Bus stops", "POINT", (
        ("stop_id", "TEXT", ""), ("stop_code", "TEXT", ""), ("stop_name", "TEXT", ""), ("stop_lat", "DOUBLE", ""),
        ("stop_lon", "DOUBLE", ""), ("zone_id", "TEXT", ""), ("wheelchair_boarding", "SHORT", "")), rows)


def trees(rng, count=320):
    species, conditions = ("Tilleul", "Platane", "Chêne", "Érable"), ("Bon", "Moyen", "Mauvais")
    rows = []
    for number in range(1, count + 1):
        rows.append((number, rng.choice(species), rng.choices(conditions, (6, 3, 1))[0], round(rng.uniform(3, 24), 1),
                     rng.randrange(20, 260), NAMES[rng.randrange(12)], _anywhere(rng)))
    return Dataset("Street trees", "POINT", (
        ("id_arbre", "LONG", ""), ("espece", "TEXT", ""), ("etat", "TEXT", ""), ("hauteur", "DOUBLE", ""),
        ("circonference_cm", "SHORT", ""), ("quartier", "TEXT", "")), rows)


def city(homes=HOMES):
    first = buildings(random.Random(7), homes)
    return [first, *(make(random.Random(seed)) for seed, make in enumerate((districts, permits, stops, trees), 8))]


# Answers about the whole map. The tool cannot know these. No field meaning or unit is prepared.
ANSWERS = {
    "title_en": "City services", "purpose_en": "Plan building inspections, permits, bus stops and tree care.",
    "owner": "City mapping team", "classification": "Public", "topic_category": "structure",
    "update_frequency": "Monthly", "licence": "Use only with written permission from the City mapping team.",
    "prohibit_copying": True, "keywords_en": ["city services", "planning"],
}


def _insert(path, data, rows):
    import arcpy

    columns = [name for name, _, _ in data.fields]
    shape = {"TABLE": [], "POINT": ["SHAPE@XY"], "POLYGON": ["SHAPE@"]}[data.geometry]
    with arcpy.da.InsertCursor(str(path), columns + shape) as insert:
        for *values, place in rows:
            if data.geometry == "POLYGON":
                place = arcpy.Polygon(arcpy.Array([arcpy.Point(*corner) for corner in place]), arcpy.SpatialReference(4326))
            insert.insertRow(values + [place] * len(shape))


def grow(folder):
    """Add the new buildings, so that a second run has a change to report. Needs ArcGIS Pro."""
    import arcpy

    data = city(HOMES + NEW_HOMES)[0]
    path = folder / "city.gdb" / data.name
    if int(arcpy.management.GetCount(str(path))[0]) != HOMES:
        raise SystemExit("The new buildings were added before.")
    _insert(path, data, data.rows[HOMES:])


def build(folder):
    """Write a geodatabase, a project with the map City and the answers about the map. Needs ArcGIS Pro."""
    import arcpy
    from pro_map import empty_map

    folder.mkdir()
    database = arcpy.management.CreateFileGDB(str(folder), "city.gdb")[0]
    for name, labels in DOMAINS.items():
        arcpy.management.CreateDomain(database, name, field_type="SHORT", domain_type="CODED")
        for code, label in labels.items():
            arcpy.management.AddCodedValueToDomain(database, name, code, label)
    wgs84 = arcpy.SpatialReference(4326)
    template = Path(arcpy.GetInstallInfo()["InstallDir"]) / "Resources/ArcToolBox/Services/routingservices/data/Blank.aprx"
    project = arcpy.mp.ArcGISProject(str(shutil.copyfile(template, folder / "city.aprx")))
    city_map = empty_map(project, folder, "City")
    for data in city():
        target = data.name.replace(" ", "_")
        if data.geometry == "TABLE":
            path = arcpy.management.CreateTable(database, target)[0]
        else:
            path = arcpy.management.CreateFeatureclass(database, target, data.geometry, spatial_reference=wgs84)[0]
        for name, kind, domain in data.fields:
            arcpy.management.AddField(path, name, kind, field_domain=domain)
        _insert(path, data, data.rows)
        if data.geometry == "TABLE":
            city_map.addTable(arcpy.mp.Table(path))
        else:
            city_map.addDataFromPath(path).name = data.name
    (folder / "metadata").mkdir()
    (folder / "metadata" / "defaults.json").write_text(json.dumps(ANSWERS, indent=2), encoding="utf-8")
    project.save()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="A new folder with a short neutral path. It appears in pictures.")
    parser.add_argument("--grow", action="store_true", help="Add twelve buildings to a folder that was built before.")
    options = parser.parse_args()
    (grow if options.grow else build)(options.folder)
