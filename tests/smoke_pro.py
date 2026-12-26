# SPDX-License-Identifier: Apache-2.0
"""Exercise an installed toolbox with synthetic park inventory data in ArcGIS Pro."""
import argparse
import datetime as dt
import gc
import hashlib
import json
import shutil
import tempfile
import time
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
from types import SimpleNamespace

import arcpy
import arcpy.metadata
from pro_map import empty_map

MARKER = "synthetic-contact@example.invalid"
TITLE = "Public park inspection"
SELECTIONS = {"none": None, "one": {1}, "multiple": {1, 3}, "empty": set()}


def load_installation(root):
    directory = (root / "src").resolve()
    path = str(directory / "suggest_metadata.pyt")
    arcpy.ImportToolbox(path)
    assert arcpy.ListTools("*_suggestmetadata") == ["SuggestMetadata_suggestmetadata"]
    loader = SourceFileLoader("parks_tool", path)
    module = module_from_spec(spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    for dependency in (module.readers, module.profile, module.fieldrules, module.mdgen,
                       module.mdgen.missing, module.mdgen.meanings, module.readers.shapes):
        assert Path(dependency.__file__).resolve().parent == directory / "metadata_author"
    assert module.Toolbox().tools == [module.SuggestMetadata]
    return module


def prepare(root, count):
    database = arcpy.management.CreateFileGDB(str(root), "inventory.gdb")[0]
    shapes = arcpy.management.CreateFeatureclass(
        database, "Trees", "POINT", spatial_reference=arcpy.SpatialReference(4326))[0]
    records = arcpy.management.CreateTable(database, "Visits")[0]
    arcpy.management.AddField(shapes, "height_m", "LONG")
    arcpy.management.AddField(shapes, "kind", "SHORT")
    arcpy.management.AddField(shapes, "state", "SHORT")
    arcpy.management.AddField(shapes, "level_m", "FLOAT")
    arcpy.management.AddField(shapes, "surveyed", "DATE")
    for dataset in (shapes, records):
        arcpy.management.AddField(dataset, "site_id", "TEXT")
    for name, labels in (("PalmState", {1: "Trimmed", 2: "Untrimmed"}), ("ShadeState", {1: "Dense", 3: "Sparse"})):
        arcpy.management.CreateDomain(database, name, field_type="SHORT", domain_type="CODED")
        for code, label in labels.items():
            arcpy.management.AddCodedValueToDomain(database, name, code, label)
    arcpy.management.SetSubtypeField(shapes, "kind")
    for code, name, domain in ((1, "Palm", "PalmState"), (2, "Shade tree", "ShadeState")):
        arcpy.management.AddSubtype(shapes, code, name)
        arcpy.management.AssignDomainToField(shapes, "state", domain, code)
    arcpy.management.AddField(records, "phase", "TEXT")
    arcpy.management.AddField(records, "memo", "TEXT")
    arcpy.management.AddField(records, "insp_no", "TEXT")
    with arcpy.da.InsertCursor(shapes, ["height_m", "kind", "state", "level_m", "surveyed", "site_id", "SHAPE@XY"]) as insert:
        never, day = dt.datetime(9999, 12, 31), dt.datetime(2025, 5, 1)
        for height, kind, condition, level, surveyed, site in (
                (4, 1, 2, -999.9, never, "S1"), (6, 2, 3, 5.5, day, "S2"), (21, 1, 1, 7.5, day, "S3")):
            insert.insertRow([height, kind, condition, level, surveyed, site, (height, height + 1)])
    with arcpy.da.InsertCursor(records, ["phase", "memo", "site_id"]) as insert:
        for number in range(count - 1):
            insert.insertRow(["Field", "Shade", "S2" if number else "S1"])
        insert.insertRow(["Field", MARKER, "S2"])
        insert.insertRow(["Excluded", "Outside boundary", "S9"])
    for dataset in [shapes, records]:
        # A new, empty metadata object can synthesize a different creation
        # timestamp on every read. Save a stable fixture before the first snapshot.
        page = arcpy.metadata.Metadata(dataset)
        page.title = "Source record"
        page.save()
    return shapes, records


def evidence(shapes, records):
    result = {}
    for path, columns in [(shapes, ["OID@", "height_m", "kind", "state", "level_m", "surveyed", "site_id", "SHAPE@WKB"]), (records, ["OID@", "phase", "memo", "site_id"])]:
        h = hashlib.sha256()
        with arcpy.da.SearchCursor(path, columns) as cursor:
            for row in cursor:
                h.update(repr(row).encode())
        schema = [(col.name, col.aliasName, col.length, col.type) for col in arcpy.ListFields(path)]
        result[path] = (schema, h.digest(), arcpy.metadata.Metadata(path).xml)
    return result


def check_shapes(module, root):
    """Compare projected posts and stored areas with zones that have a hole, a height and another coordinate system."""
    database = arcpy.management.CreateFileGDB(str(root), "zones.gdb")[0]
    degrees, metres = arcpy.SpatialReference(4326), arcpy.SpatialReference(32632)
    zones = arcpy.management.CreateFeatureclass(database, "Zones", "POLYGON", has_z="ENABLED", spatial_reference=degrees)[0]
    posts = arcpy.management.CreateFeatureclass(database, "Posts", "POINT", spatial_reference=metres)[0]
    plots = arcpy.management.CreateFeatureclass(database, "Plots", "POLYGON", spatial_reference=metres)[0]
    for path in (zones, posts, plots):
        arcpy.management.AddField(path, "zone_id", "TEXT")
    arcpy.management.AddField(zones, "area_km2", "DOUBLE")

    def box(left, low, size):
        return arcpy.Array([arcpy.Point(left + size * x, low + size * y, 5) for x, y in ((0, 0), (0, 1), (1, 1), (1, 0), (0, 0))])

    with arcpy.da.InsertCursor(zones, ["zone_id", "area_km2", "SHAPE@"]) as insert:
        for number in range(3):
            shape = arcpy.Polygon(arcpy.Array([box(9 + number / 100, 40, 0.01), box(9.004 + number / 100, 40.004, 0.002)]), degrees, True)
            area = shape.getArea("GEODESIC", "SQUAREKILOMETERS")
            insert.insertRow([f"Z{number}", area * (2 if number == 2 else 1), shape])
    with arcpy.da.InsertCursor(posts, ["zone_id", "SHAPE@"]) as insert:
        # The third post is in the hole of its zone and the last one is in another zone.
        for zone, x in (("Z0", 9.001), ("Z1", 9.011), ("Z2", 9.025), ("Z2", 9.001)):
            y = 40.005 if x == 9.025 else 40.001
            insert.insertRow([zone, arcpy.PointGeometry(arcpy.Point(x, y), degrees).projectAs(metres)])
    with arcpy.da.InsertCursor(plots, ["zone_id", "SHAPE@"]) as insert:
        for number in range(3):
            insert.insertRow([f"Z{number}", arcpy.Polygon(box(9.001 + number / 100, 40.001, 0.001), degrees).projectAs(metres)])
    template = Path(arcpy.GetInstallInfo()["InstallDir"]) / "Resources/ArcToolBox/Services/routingservices/data/Blank.aprx"
    project = arcpy.mp.ArcGISProject(str(shutil.copyfile(template, root / "zones.aprx")))
    area_map = empty_map(project, root, "Zones map")
    items = [area_map.addDataFromPath(path) for path in (zones, posts, plots)]
    layers = module.readers.profile_layers(area_map, stats=False, sources=items)
    module.mdgen.suggest_fields(layers)
    module.readers.compare_shapes(items, layers, {})
    found = {layer["name"]: layer for layer in layers}
    assert not any(layer["notes"] for layer in layers), [layer["notes"] for layer in layers]
    size, = found["Zones"]["sizes"]
    assert (size["checked"], size["different"]) == (3, 1), size
    place, = found["Posts"]["places"]
    assert (place["checked"], place["outside"], place["middle"]) == (4, 2, False), place
    place, = found["Plots"]["places"]
    assert (place["checked"], place["outside"], place["middle"]) == (3, 0, True), place
    print("PASS places and areas compared across coordinate systems")


def check_left_out(module, root):
    """Name a picture on the map, alone and beside a layer."""
    template = Path(arcpy.GetInstallInfo()["InstallDir"]) / "Resources/ArcToolBox/Services/routingservices/data/Blank.aprx"
    project = arcpy.mp.ArcGISProject(str(shutil.copyfile(template, root / "pictures.aprx")))
    pictures = empty_map(project, root, "Pictures")
    raster = arcpy.management.CreateRasterDataset(
        str(root), "aerial.tif", 1, "8_BIT_UNSIGNED", arcpy.SpatialReference(4326), 1)[0]
    name = pictures.addDataFromPath(raster).longName
    assert module.readers.left_out(pictures) == ([name], [])
    text = module._coverage(pictures, module._sources(pictures, pictures.listTables()))
    assert text.startswith("This map has no feature layer or table") and name in text, text
    points = arcpy.management.CreateFeatureclass(str(root / "zones.gdb"), "Signs", "POINT",
                                                 spatial_reference=arcpy.SpatialReference(4326))[0]
    pictures.addDataFromPath(points)
    text = module._coverage(pictures, module._sources(pictures, pictures.listTables()))
    assert text.startswith("Left out") and name in text and "Signs" not in text, text
    print("PASS imagery named as left out")


def new_project(root, shapes, records, selected):
    install = Path(arcpy.GetInstallInfo()["InstallDir"])
    template = install / "Resources/ArcToolBox/Services/routingservices/data/Blank.aprx"
    project = arcpy.mp.ArcGISProject(str(shutil.copyfile(template, root / "inventory.aprx")))
    park = empty_map(project, root, "Park")
    setting = park.getDefinition("V3")
    setting.useServiceLayerIDs = True
    park.setDefinition(setting)
    trees = park.addDataFromPath(shapes)
    park.addTable(arcpy.mp.Table(records))
    visits, = park.listTables()
    for ref, key, number in [(visits, "serviceTableID", 14), (trees, "serviceLayerID", 8)]:
        definition = ref.getDefinition("V3")
        setattr(definition, key, number)
        ref.setDefinition(definition)
        assert ref.metadata.isReadOnly
    trees.definitionQuery = "height_m < 10"
    visits.definitionQuery = "phase = 'Field'"
    trees.setSelectionSet([2], "NEW")
    if selected:
        visits.setSelectionSet(sorted(selected), "NEW")
    elif selected is not None:
        arcpy.management.SelectLayerByAttribute(visits, "NEW_SELECTION", "1=0")
    return project, park, trees, visits


def form(module, directory):
    op = module.SuggestMetadata()
    parameters = op.getParameterInfo()
    lookup = {p.name: p for p in parameters}
    lookup["output_folder"].value = str(directory)
    lookup["map"].value = "Park"
    op.updateParameters(parameters)
    assert lookup["title_en"].valueAsText == TITLE
    assert lookup["statistics"].value and not lookup["geometry_check"].value
    assert [row[1] for row in lookup["fields"].values] == [
        "height_m", "kind", "state", "level_m", "surveyed", "site_id", "site_id", "phase", "memo", "insp_no"]
    meanings = {row[1]: row for row in lookup["fields"].values}
    assert "Inspection number" in meanings["insp_no"] and "Phase" not in meanings["phase"]
    assert lookup["units"].values == [["Trees", "height_m", "m"], ["Trees", "level_m", "m"]]
    lookup["geometry_check"].value = True
    return op, parameters, lookup


def verify_outputs(pair, n, events):
    answers, profile = pair
    record = json.loads(profile)
    assert record["answers"] == hashlib.sha256(answers).hexdigest()
    assert record["map"] == "Park" and record["format"] == 1
    assert json.loads(answers)["title_en"] == TITLE
    trees, visits = record["layers"]
    assert (trees["id"], trees["count"], trees["wkid"]) == (8, 2, 4326)
    assert trees["extent_wgs84"] == [4, 5, 6, 7]
    assert trees["geometry_check"] == "done" and trees["geometry_problems"] == 0
    assert trees["fields"][0]["stats"]["median"] == 5
    fields = {field["name"]: field for field in trees["fields"]}
    assert {(c["code"], c["label"], c["count"]) for c in fields["kind"]["codes"]} == {(1, "Palm", 1), (2, "Shade tree", 1)}
    assert {(c["code"], c["label"]) for c in fields["state"]["codes"]} == {
        (1, "Trimmed / Dense"), (2, "Untrimmed"), (3, "Sparse")}
    assert fields["state"]["domain"] == {"varies_by_subtype": True}
    assert trees["subtypes"]["field"] == "kind"
    assert [entry["domain"]["name"] for item in trees["subtypes"]["items"] for entry in item["fields"]] == [
        "PalmState", "ShadeState"]
    assert not trees["notes"] and fields["height_m"]["meaning"]["unit"] == "m"
    level, surveyed = fields["level_m"], fields["surveyed"]
    assert level["missing"] == [{"value": -999.9, "count": 1}] and level["range"] == [5.5, 5.5]
    assert level["filled"] == 2 and level["distinct"] == 1 and "stats" not in level
    assert surveyed["missing"] == [{"value": "9999-12-31", "count": 1}]
    assert record["time_span"] == ["2025-05-01", "2025-05-01"]
    assert [name for name, field in fields.items() if field.get("key")] == ["site_id"]
    link = {"from": "Visits", "from_field": "site_id", "to": "Trees", "to_field": "site_id"}
    assert record.get("relationships") == ([link] if n > 1 else None)
    assert visits["filtered"] and trees["filtered"]
    assert visits["id"] == 14 and visits["count"] == n
    number = next(item for item in visits["fields"] if item["name"] == "insp_no")
    assert number["meaning"]["text"] == "Inspection number" and number["meaning"]["basis"] == "name rule"
    memo = next(item for item in visits["fields"] if item["name"] == "memo")
    assert memo["personal"] and memo["filled"] == n
    assert {"values", "stats", "range", "distinct", "longest"}.isdisjoint(memo)
    assert MARKER.encode() not in answers + profile and MARKER not in str(events)


def run(config, root):
    module = load_installation(config.package)
    count = 250001 if config.large else 4
    expected = SELECTIONS[config.table_selection]
    data = prepare(root, count)
    original = evidence(*data)
    project, park, trees, visits = new_project(root, *data, expected)
    module.current = lambda: project
    saved = root / "metadata"
    saved.mkdir()
    defaults = {"title_en": TITLE, "purpose_en": "Track canopy cover.", "owner": "Parks team",
                    "classification": "Public", "topic_category": "environment", "update_frequency": "Quarterly",
                    "licence_id": "CC0-1.0", "keywords_en": ["canopy", "inspection"]}
    (saved / "defaults.json").write_text(json.dumps(defaults), encoding="utf-8")
    events = []
    messages = SimpleNamespace(**{key: events.append for key in ("addMessage", "addWarningMessage", "addErrorMessage")})

    def state():
        gc.collect()
        assert trees.getSelectionSet() == {2} and visits.getSelectionSet() == expected
        assert trees.definitionQuery == "height_m < 10" and visits.definitionQuery == "phase = 'Field'"
        with arcpy.da.SearchCursor(visits, ["OID@"]) as rows:
            if expected is None:
                assert sum(1 for _ in rows) == count
            else:
                assert {oid for oid, in rows} == expected
        return arcpy.GetLogHistory(), arcpy.GetLogMetadata(), arcpy.env.autoCancelling

    def pair():
        return tuple((saved / filename).read_bytes() for filename in ("Park.json", "Park.profile.json"))

    initial_settings = state()
    for attempt in range(2):
        tool, args, inputs = form(module, root)
        assert state() == initial_settings
        tool.execute(args, messages)
        del tool, args, inputs
        assert state() == initial_settings
        if not attempt:
            first = pair()
            verify_outputs(first, count, events)
            defaults["title_en"] = "Lower priority"
            (saved / "defaults.json").write_text(json.dumps(defaults), encoding="utf-8")
        else:
            assert pair() == first
    tool, args, inputs = form(module, root)
    inputs["owner"].value = None
    try:
        tool.execute(args, messages)
    except arcpy.ExecuteError:
        pass
    else:
        raise AssertionError("A missing owner was accepted")
    assert state() == initial_settings and pair() == first
    for item in ("Trees", "Visits"):
        seen = []
        try:
            module.readers.profile_layers(
                park, lambda name, _, log=seen: log.append(name),
                lambda expected_item=item, log=seen: expected_item in log, stats=False,
            )
        except module.readers.Cancelled:
            assert item in seen
        else:
            raise AssertionError("The profile did not stop")
        assert state() == initial_settings and pair() == first
    copy = root / "reopen.aprx"
    project.saveACopy(str(copy))
    check = arcpy.mp.ArcGISProject(str(copy))
    persisted, = check.listMaps("Park")
    assert persisted.metadata.title == TITLE
    other, = persisted.listTables()
    current = other.getSelectionSet()
    if expected:
        assert expected == current
    inventory = module.readers.profile_layers(persisted, stats=False)
    assert [record["count"] for record in inventory] == [2, count]
    assert other.getSelectionSet() == current
    for ref in [persisted, persisted.listLayers("Trees")[0], other]:
        assert ref.metadata.description and MARKER not in ref.metadata.description
        assert "canopy" in ref.metadata.tags.split(", ") and "<p>Public</p>" in ref.metadata.accessConstraints
    assert "1 = Trimmed, 2 = Untrimmed" in persisted.listLayers("Trees")[0].metadata.description
    assert MARKER not in str(events)
    assert evidence(*data) == original
    assert pair() == first
    for m, ref in ((park, visits), (persisted, other)):
        arcpy.management.SelectLayerByAttribute(ref, "CLEAR_SELECTION")
        with module.readers.preserve_table_selections(m):
            pass
        assert m.URI not in module.readers._selected_tables
        m.removeTable(ref)
    project.deleteItem(park)
    check.deleteItem(persisted)
    del module.current
    if config.output:
        config.output.mkdir()
        for name in ("Park.json", "Park.profile.json"):
            shutil.copyfile(saved / name, config.output / name)
    check_shapes(module, root)
    check_left_out(module, root)
    print("PASS installed modules, defaults, rerun, query bounds, invalid answers, both cancellations, saved project")
    print("PASS unchanged source rows, WKB, fields, XML, private values hidden, selections", config.table_selection, count)
    return data[1]


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable Python assertions for verification.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?", type=Path)
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--table-selection", choices=SELECTIONS, default="none")
    parser.add_argument("--large", action="store_true")
    options = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="park_inventory_", ignore_cleanup_errors=True) as directory:
        try:
            with arcpy.EnvManager(workspace=directory, scratchWorkspace=directory):
                table_path = run(options, Path(directory))
            gc.collect()
            arcpy.management.ClearWorkspaceCache()
            deadline = time.monotonic() + 10
            while not arcpy.TestSchemaLock(table_path):
                if time.monotonic() > deadline:
                    raise AssertionError("The disposable table still has a schema lock")
                time.sleep(0.2)
            print("PASS exclusive schema access after project cleanup")
        finally:
            arcpy.management.ClearWorkspaceCache()
