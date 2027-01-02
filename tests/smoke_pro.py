# SPDX-License-Identifier: Apache-2.0
"""Exercise an installed toolbox with synthetic park inventory data in ArcGIS Pro."""
import argparse
import csv
import datetime as dt
import gc
import hashlib
import http.server
import json
import shutil
import tempfile
import threading
import time
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
from types import SimpleNamespace

import arcpy
import arcpy.metadata
from pro_map import empty_map

# "Parcel number" and "Name of the neighborhood" in Arabic.
ARABIC_NAME, ARABIC_ALIAS = "\u0631\u0642\u0645_\u0627\u0644\u0642\u0637\u0639\u0629", "\u0627\u0633\u0645 \u0627\u0644\u062d\u064a"
MARKER = "synthetic-contact@example.invalid"
PERSON = "Quillon Vexley"
DEFINITIONS = {"phase": "Stage of the work during the visit", "k7": "Name of the person who made the visit"}
TITLE = "Public park inspection"
SELECTIONS = {"none": None, "one": {1}, "multiple": {1, 3}, "empty": set()}


def load_installation(root):
    directory = (root / "src").resolve()
    path = str(directory / "suggest_metadata.pyt")
    arcpy.ImportToolbox(path)
    assert sorted(arcpy.ListTools("*_suggestmetadata")) == ["SuggestMeanings_suggestmetadata", "SuggestMetadata_suggestmetadata"]
    loader = SourceFileLoader("parks_tool", path)
    module = module_from_spec(spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    for dependency in (module.readers, module.profile, module.fieldrules, module.exposure, module.mdgen,
                       module.mdgen.missing, module.mdgen.meanings, module.mdgen.meanings.arabic, module.mdgen.context,
                       module.readers.shapes, module.readers.checks, module.standards):
        assert Path(dependency.__file__).resolve().parent == directory / "metadata_author"
    assert module.Toolbox().tools == [module.SuggestMetadata, module.SuggestMeanings]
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
    arcpy.management.AddField(records, ARABIC_NAME, "TEXT")
    arcpy.management.AddField(records, "fld_9", "TEXT", field_alias=ARABIC_ALIAS)
    arcpy.management.AddField(records, "status", "TEXT")
    arcpy.management.AddField(records, "k7", "TEXT")
    with arcpy.da.InsertCursor(shapes, ["height_m", "kind", "state", "level_m", "surveyed", "site_id", "SHAPE@XY"]) as insert:
        never, day = dt.datetime(9999, 12, 31), dt.datetime(2025, 5, 1)
        for height, kind, condition, level, surveyed, site in (
                (4, 1, 2, -999.9, never, "S1"), (6, 2, 3, 5.5, day, "S2"), (21, 1, 1, 7.5, day, "S3")):
            insert.insertRow([height, kind, condition, level, surveyed, site, (height, height + 1)])
    with arcpy.da.InsertCursor(records, ["phase", "memo", "site_id", "k7"]) as insert:
        for number in range(count - 1):
            insert.insertRow(["Field", "Shade", "S2" if number else "S1", PERSON])
        insert.insertRow(["Field", MARKER, "S2", PERSON])
        insert.insertRow(["Excluded", "Outside boundary", "S9", PERSON])
    for dataset in [shapes, records]:
        # A new, empty metadata object can synthesize a different creation
        # timestamp on every read. Save a stable fixture before the first snapshot.
        page = arcpy.metadata.Metadata(dataset)
        if dataset == records:
            attributes = "".join(f"<attr><attrlabl>{name}</attrlabl><attrdef>{text}</attrdef></attr>" for name, text in DEFINITIONS.items())
            page.xml = f"<metadata><eainfo><detailed>{attributes}</detailed></eainfo></metadata>"
        page.title = "Source record"
        page.save()
    return shapes, records


def evidence(shapes, records):
    result = {}
    for path, columns in [(shapes, ["OID@", "height_m", "kind", "state", "level_m", "surveyed", "site_id", "SHAPE@WKB"]), (records, ["OID@", "phase", "memo", "site_id", "k7"])]:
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


def check_rules(module, root):
    """Find records that break real domains, subtypes and links, in a layer with a selection and a definition query."""
    database = arcpy.management.CreateFileGDB(str(root), "rules.gdb")[0]
    hydrants = arcpy.management.CreateFeatureclass(database, "Hydrants", "POINT", has_z="ENABLED", spatial_reference=arcpy.SpatialReference(4326))[0]
    zones = arcpy.management.CreateTable(database, "Zones")[0]
    for name, kind in (("material", "TEXT"), ("pressure", "FLOAT"), ("kind", "SHORT"), ("state", "SHORT"), ("tested", "DATE"),
                       ("start_date", "DATE"), ("end_date", "DATE")):
        arcpy.management.AddField(hydrants, name, kind)
    for path in (hydrants, zones):
        arcpy.management.AddField(path, "zone_id", "TEXT")
    for name, kind, labels in (("Material", "TEXT", {"S": "Steel", "P": "PVC"}), ("PillarState", "SHORT", {1: "Dry", 2: "Wet"}),
                               ("BuriedState", "SHORT", {3: "Deep"})):
        arcpy.management.CreateDomain(database, name, field_type=kind, domain_type="CODED")
        for code, label in labels.items():
            arcpy.management.AddCodedValueToDomain(database, name, code, label)
    arcpy.management.CreateDomain(database, "Pressure", field_type="FLOAT", domain_type="RANGE")
    arcpy.management.SetValueForRangeDomain(database, "Pressure", 0.1, 50)
    arcpy.management.CreateDomain(database, "Tested", field_type="DATE", domain_type="RANGE")
    arcpy.management.SetValueForRangeDomain(database, "Tested", "2020-02-01", "2030-12-31")
    arcpy.management.SetSubtypeField(hydrants, "kind")
    for code, name, domain in ((1, "Pillar", "PillarState"), (2, "Buried", "BuriedState")):
        arcpy.management.AddSubtype(hydrants, code, name)
        arcpy.management.AssignDomainToField(hydrants, "state", domain, code)
    for name in ("Material", "Pressure", "Tested"):
        arcpy.management.AssignDomainToField(hydrants, name.casefold(), name, ["1: Pillar", "2: Buried"])
        arcpy.management.AssignDomainToField(hydrants, name.casefold(), name)
    day = dt.datetime(2025, 5, 1)
    rows = [["S", 0.1, 1, 1, day, f"Z{n % 5}", day, day] for n in range(40)]
    for number, place, value in ((3, 0, "X"), (4, 1, 987.5), (5, 2, 9), (6, 2, 2), (7, 5, "Z77"), (8, 4, dt.datetime(2020, 1, 15)),
                                 (39, 0, "X"), (9, 7, dt.datetime(2025, 4, 1))):
        rows[number][place] = value
    # Records 11 and 16 are the same feature, record 21 has no real position, and record 31 lies above record 26.
    points = [(46 + number / 100, 24, 5) for number in range(40)]
    points[15], points[20], points[30] = points[10], (0, 0, 5), (*points[25][:2], 9)
    with arcpy.da.InsertCursor(hydrants, ["material", "pressure", "kind", "state", "tested", "zone_id", "start_date", "end_date", "SHAPE@XYZ"]) as insert:
        for number, row in enumerate(rows):
            insert.insertRow([*row, points[number]])
    with arcpy.da.InsertCursor(zones, ["zone_id"]) as insert:
        for number in range(5):
            insert.insertRow([f"Z{number}"])
    template = Path(arcpy.GetInstallInfo()["InstallDir"]) / "Resources/ArcToolBox/Services/routingservices/data/Blank.aprx"
    project = arcpy.mp.ArcGISProject(str(shutil.copyfile(template, root / "rules.aprx")))
    network = empty_map(project, root, "Network")
    layer = network.addDataFromPath(hydrants)
    network.addTable(arcpy.mp.Table(zones))
    layer.definitionQuery = "OBJECTID < 40"
    layer.setSelectionSet([2], "NEW")
    folder = root / "rules"
    (folder / "metadata").mkdir(parents=True)
    (folder / "metadata" / "defaults.json").write_text(json.dumps({
        "title_en": TITLE, "purpose_en": "Track hydrants.", "owner": "Water team", "classification": "Public",
        "topic_category": "structure", "update_frequency": "Quarterly", "licence_id": "CC0-1.0"}), encoding="utf-8")
    events = []
    messages = SimpleNamespace(**{key: events.append for key in ("addMessage", "addWarningMessage", "addErrorMessage")})
    module.current = lambda: project
    tool = module.SuggestMetadata()
    parameters = tool.getParameterInfo()
    lookup = {p.name: p for p in parameters}
    lookup["output_folder"].value, lookup["map"].value = str(folder), "Network"
    tool.updateParameters(parameters)
    lookup["rule_checks"].value = True
    tool.execute(parameters, messages)
    text = (folder / "metadata" / "Network.checks.csv").read_text(encoding="utf-8-sig")
    lines = list(csv.reader(text.splitlines()))[1:]
    assert {(field, int(number)) for _, number, field, _ in lines} == {
        ("material", 4), ("pressure", 5), ("kind", 6), ("state", 7), ("zone_id", 8), ("tested", 9),
        ("end_date", 10), ("Shape", 11), ("Shape", 16), ("Shape", 21)}, text
    record = json.loads((folder / "metadata" / "Network.profile.json").read_bytes())["layers"][0]
    assert not record["notes"] and all(
        check["records"] == 1 + (check["rule"] == "same feature") for check in record["rule_checks"]), record["rule_checks"]
    assert "The row number OBJECTID identifies a record only in this source" in layer.metadata.description
    assert layer.getSelectionSet() == {2} and "987" not in text + str(events) and "Z77" not in text + str(events)
    del module.current, tool, parameters, lookup
    print("PASS records that break domains, subtypes, links, date order and shapes")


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
        "height_m", "kind", "state", "level_m", "surveyed", "site_id", "site_id", "phase", "memo", "insp_no",
        ARABIC_NAME, "fld_9", "status", "k7"]
    meanings = {row[1]: row for row in lookup["fields"].values}
    assert "Status of the visit" in meanings["status"]
    assert "Inspection number" in meanings["insp_no"] and DEFINITIONS["phase"] in meanings["phase"]
    assert lookup["units"].values == [["Trees", "height_m", "m"], ["Trees", "level_m", "m"]]
    ticks = lookup["shown_values"].values
    labels = {"level_m": "level_m (Single)", "fld_9": f"{ARABIC_ALIAS} (String)", "memo": "memo (String)"}
    assert all(row[2] == labels.get(row[1], row[2]) for row in ticks), ticks
    assert [row[:2] for row in ticks] == [[layer, name] for layer, name in (
        *(("Trees", name) for name in ("height_m", "kind", "state", "level_m", "surveyed", "site_id")),
        *(("Visits", name) for name in ("site_id", "phase", "memo", "insp_no", ARABIC_NAME, "fld_9", "status")))], ticks
    # The memo holds a private number, so its tick must change nothing. A later form must keep both ticks.
    ticked, answers = {"level_m", "memo"}, directory / "metadata" / "Park.json"
    kept = {row[1] for row in ticks if str(row[3]).casefold() == "true"}
    assert kept == (ticked if answers.exists() else set()), ticks
    lookup["shown_values"].values = [[layer, name, label, name in ticked] for layer, name, label, _ in ticks]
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
    status = next(item for item in visits["fields"] if item["name"] == "status")
    assert status["meaning"]["text"] == "Status of the visit" and status["meaning"]["basis"] == "table title"
    phase, visitor = (next(item for item in visits["fields"] if item["name"] == name) for name in DEFINITIONS)
    assert phase["values_withheld"] and not {"values", "longest"} & phase.keys()
    assert set(json.loads(answers)["shown_values"]) == {"Trees/level_m", "Visits/memo"} and "values_withheld" not in level
    assert phase["meaning"]["text"] == DEFINITIONS["phase"] and phase["meaning"]["basis"] == "source metadata"
    assert not phase["personal"] and visitor["personal"] and "values" not in visitor
    assert PERSON.encode() not in answers + profile and PERSON not in str(events)
    arabic = {item["name"]: item["meaning"] for item in visits["fields"] if item["name"] in (ARABIC_NAME, "fld_9")}
    assert arabic[ARABIC_NAME]["text"] == "Parcel number" and arabic["fld_9"]["text"] == "Name of the neighborhood"
    assert {entry["basis"] for entry in arabic.values()} == {"translated from Arabic"}
    memo = next(item for item in visits["fields"] if item["name"] == "memo")
    assert memo["personal"] and memo["filled"] == n
    assert {"values", "stats", "range", "distinct", "longest"}.isdisjoint(memo)
    assert MARKER.encode() not in answers + profile and MARKER not in str(events)


def check_standard_files(module, root, messages):
    """Fill the Standard files entries with real ArcGIS parameters and read both records."""
    download = root / "trees.csv"
    download.write_text("height_m,kind\n4,1\n6,2\n", encoding="utf-8")
    tool, args, inputs = form(module, root)
    assert [row[0] for row in inputs["downloads"].values] == ["Trees", "Visits"]
    inputs["standard_files"].value = True
    inputs["dataset_page"].value = "https://example.org/parks"
    inputs["published"].value = "2026-02-07"
    address = "https://example.org/trees.csv"
    inputs["downloads"].values = [["Trees", address, str(download)], ["Visits", "", ""]]
    tool.execute(args, messages)
    folder = root / "metadata"
    catalogue = json.loads((folder / "Park.dcat-ap.jsonld").read_bytes())["@graph"][2]
    assert catalogue["dcat:distribution"][0]["dcat:accessURL"]["@id"] == address
    file, = json.loads((folder / "Park.croissant.jsonld").read_bytes())["distribution"]
    assert file["sha256"] == hashlib.sha256(download.read_bytes()).hexdigest()
    del tool, args, inputs
    tool, args, inputs = form(module, root)
    assert inputs["standard_files"].value and inputs["downloads"].values[0][1] == address
    tool.execute(args, messages)
    assert not (folder / "Park.croissant.jsonld").exists(), "The file on this computer was not chosen again"
    print("PASS DCAT-AP and Croissant files")


def check_ai(module, root):
    """Ask an invented service on this computer, with real ArcGIS parameters, and accept one suggestion."""
    requests = []

    class Service(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            content = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append((self.headers["Authorization"], content))
            fields = json.loads(content["messages"][1]["content"])["fields"]
            text = json.dumps({field["id"]: "State of the gate" if field["name"] == "phase" else "" for field in fields})
            body = json.dumps({"choices": [{"message": {"content": text}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    events = []
    messages = SimpleNamespace(**{key: events.append for key in ("addMessage", "addWarningMessage", "addErrorMessage")})
    with http.server.HTTPServer(("127.0.0.1", 0), Service) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        tool = module.SuggestMeanings()
        args = tool.getParameterInfo()
        inputs = {p.name: p for p in args}
        token = "invented-" + "token-71c5"
        for key, value in {"output_folder": str(root), "map": "Park", "address": f"http://127.0.0.1:{server.server_port}/v1",
                           "model": "invented", "token": token}.items():
            inputs[key].value = value
        tool.updateParameters(args)
        tool.updateMessages(args)
        tool.execute(args, messages)
        assert not requests
        inputs["send"].value = True
        tool.execute(args, messages)
        server.shutdown()
    assert len(requests) == 2 and all(key == "Bearer " + token for key, _ in requests)
    sent = json.dumps([content for _, content in requests])
    # The earlier run found a private number in the values of the memo, so not even its name is sent.
    assert MARKER not in sent and PERSON not in sent and "phase" in sent and "memo" not in sent and "Palm" not in sent
    saved = (root / "metadata" / "Park.suggestions").read_text(encoding="utf-8")
    assert token not in saved + str(events) and json.loads(saved)["suggestions"]["Visits/phase"]["meaning"] == "State of the gate"
    tool, args, inputs = form(module, root)
    assert [row[1:3] for row in inputs["ai_suggestions"].values] == [["phase", "State of the gate"]]
    inputs["ai_suggestions"].values = [[*row[:3], True] for row in inputs["ai_suggestions"].values]
    tool.execute(args, messages)
    record = json.loads((root / "metadata" / "Park.profile.json").read_bytes())
    phase = next(field for field in record["layers"][1]["fields"] if field["name"] == "phase")
    assert phase["meaning"]["text"] == "State of the gate" and phase["meaning"]["basis"].startswith("AI suggestion") and phase["values_withheld"]
    print("PASS optional AI suggestions with an invented service")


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
    if config.output:
        config.output.mkdir()
        for name in ("Park.json", "Park.profile.json"):
            shutil.copyfile(saved / name, config.output / name)
    check_standard_files(module, root, messages)
    check_ai(module, root)
    assert evidence(*data) == original and MARKER not in str(events)
    for m, ref in ((park, visits), (persisted, other)):
        arcpy.management.SelectLayerByAttribute(ref, "CLEAR_SELECTION")
        with module.readers.preserve_table_selections(m):
            pass
        assert m.URI not in module.readers._selected_tables
        m.removeTable(ref)
    project.deleteItem(park)
    check.deleteItem(persisted)
    del module.current
    check_shapes(module, root)
    check_left_out(module, root)
    check_rules(module, root)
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
