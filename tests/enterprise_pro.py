# SPDX-License-Identifier: Apache-2.0
"""Compare the toolbox on an enterprise geodatabase with the same invented data in a file geodatabase.

Run it with propy.bat and a connection file (.sde) of a throwaway account in a development database. It creates
Planning, Districts, Buildings and Visits there, refuses to start when one exists, and removes them at the end.
"""
import argparse
import csv
import datetime as dt
import gc
import hashlib
import io
import json
import re
import shutil
import tempfile
import time
import traceback
from pathlib import Path
from types import SimpleNamespace

import arcpy
import arcpy.metadata
from pro_map import empty_map
from smoke_pro import load_installation

NAMES = ("Buildings", "Districts", "Visits")
DOMAINS = ("SmtStatusHome", "SmtStatusShop", "SmtZone", "SmtFloors", "SmtVisited")
PEOPLE = ("Quillon Vexley", "\u0632\u0631\u064a\u0627\u0628 \u0627\u0644\u0645\u062e\u062a\u0631\u0639")
MARKER = "synthetic-contact@example.invalid"
METRES = 32638
# Field, type and Arabic alias, as an owner of an enterprise geodatabase often writes them. The English is beside it.
FIELDS = {
    "Districts": [
        ("DIST_ID", "TEXT", "\u0631\u0642\u0645 \u0627\u0644\u062d\u064a"),  # number of the neighborhood
        ("DIST_NAME", "TEXT", "\u0627\u0633\u0645 \u0627\u0644\u062d\u064a"),  # name of the neighborhood
        ("ZONE_CODE", "SHORT", "\u0631\u0645\u0632 \u0627\u0644\u0645\u0646\u0637\u0642\u0629"),  # code of the zone
        ("AREA_KM2", "DOUBLE", "\u0627\u0644\u0645\u0633\u0627\u062d\u0629 \u0628\u0627\u0644\u0643\u064a\u0644\u0648\u0645\u062a\u0631 \u0627\u0644\u0645\u0631\u0628\u0639"),  # area in square kilometers
        # Oracle names the area of the shape SHAPE.AREA, so a field of the owner with this name is a special case.
        ("AREA", "DOUBLE", "\u0627\u0644\u0645\u0633\u0627\u062d\u0629"),  # area
        ("POP_COUNT", "BIGINTEGER", "\u0639\u062f\u062f \u0627\u0644\u0633\u0643\u0627\u0646"),  # number of residents
    ],
    "Buildings": [
        ("BLDG_ID", "TEXT", "\u0631\u0642\u0645 \u0627\u0644\u0645\u0628\u0646\u0649"),  # number of the building
        ("DIST_ID", "TEXT", "\u0631\u0642\u0645 \u0627\u0644\u062d\u064a"),
        ("BLDG_TYPE", "LONG", "\u0646\u0648\u0639 \u0627\u0644\u0645\u0628\u0646\u0649"),  # type of the building
        ("BLDG_STATUS", "SHORT", "\u062d\u0627\u0644\u0629 \u0627\u0644\u0645\u0628\u0646\u0649"),  # status of the building
        ("HEIGHT_M", "DOUBLE", "\u0627\u0631\u062a\u0641\u0627\u0639 \u0627\u0644\u0645\u0628\u0646\u0649 \u0628\u0627\u0644\u0645\u062a\u0631"),  # height of the building in meters
        ("FLOORS", "SHORT", "\u0639\u062f\u062f \u0627\u0644\u0637\u0648\u0627\u0628\u0642"),  # number of floors
        ("BUILD_DATE", "DATE", "\u062a\u0627\u0631\u064a\u062e \u0627\u0644\u0628\u0646\u0627\u0621"),  # date of construction
        ("OWNER_NAME", "TEXT", "\u0627\u0633\u0645 \u0627\u0644\u0645\u0627\u0644\u0643"),  # name of the owner
    ],
    "Visits": [
        ("VISIT_NO", "LONG", "\u0631\u0642\u0645 \u0627\u0644\u0632\u064a\u0627\u0631\u0629"),  # number of the visit
        ("BLDG_ID", "TEXT", "\u0631\u0642\u0645 \u0627\u0644\u0645\u0628\u0646\u0649"),
        ("VISIT_DATE", "DATE", "\u062a\u0627\u0631\u064a\u062e \u0627\u0644\u0632\u064a\u0627\u0631\u0629"),  # date of the visit
        ("NEXT_VISIT", "DATEONLY", "\u062a\u0627\u0631\u064a\u062e \u0627\u0644\u0632\u064a\u0627\u0631\u0629 \u0627\u0644\u0642\u0627\u062f\u0645\u0629"),  # date of the next visit
        ("INSPECTOR", "TEXT", "\u0627\u0633\u0645 \u0627\u0644\u0645\u0641\u062a\u0634"),  # name of the inspector
        ("NOTES", "TEXT", "\u0645\u0644\u0627\u062d\u0638\u0627\u062a"),  # notes
        ("STATUS", "TEXT", None),
    ],
}
# Not every database has these types. A field that the enterprise geodatabase refuses is left out on both sides.
# Rows that break a rule: a code of no domain, a value outside its range and a code that its subtype does not have.
BROKEN = {("Districts", 5): {"ZONE_CODE": 9}, ("Buildings", 11): {"FLOORS": 0}, ("Buildings", 14): {"BLDG_STATUS": 9}}
RECENT = {"BIGINTEGER", "DATEONLY"}
TRACKED = {"created_date", "last_edited_date"}
ENDINGS = (".json", ".profile.json", ".checks.csv")
ANSWERS = {"title_en": "Building visits", "purpose_en": "Follow the condition of buildings.", "owner": "Planning team",
           "classification": "Restricted", "topic_category": "planningCadastre", "update_frequency": "Quarterly",
           "licence": "Internal use only."}


def values(name, number):
    """Return one invented row, without its shape."""
    building = number // 2 if name == "Visits" else number
    person = PEOPLE[number % 2]
    day = dt.datetime(2020 + number % 5, 1 + number % 12, 1 + number % 28)
    row = {
        "Districts": {"DIST_ID": f"D-{number:02}", "DIST_NAME": f"\u062d\u064a \u0627\u0644\u0646\u062e\u064a\u0644 {number}",
                      "ZONE_CODE": 1 + number % 2, "AREA_KM2": 1.0, "AREA": 1_000_000.0, "POP_COUNT": 4000 + 37 * number},
        "Buildings": {"BLDG_ID": f"B-{number:05}", "DIST_ID": f"D-{number % 6:02}", "BLDG_TYPE": 1 + number % 2,
                      "BLDG_STATUS": 1 + number % 2, "HEIGHT_M": -999.0 if number % 20 == 0 else 3.5 * (1 + number % 9),
                      "FLOORS": 1 + number % 9, "BUILD_DATE": dt.datetime(9999, 12, 31) if number % 25 == 0 else day,
                      "OWNER_NAME": person},
        "Visits": {"VISIT_NO": 1000 + number, "BLDG_ID": f"B-{building:05}", "VISIT_DATE": day, "NEXT_VISIT": day.date(),
                   "INSPECTOR": person, "NOTES": MARKER if number == 3 else "Checked", "STATUS": ("Open", "Closed")[number % 2]},
    }[name]
    return row | BROKEN.get((name, number), {})


def shape(name, number, place):
    """Put each building inside the district that it names. Districts are squares of one kilometer."""
    left = 600_000 + 1000 * (number % 6)
    if name == "Buildings":
        return left + 100 + number % 800, 2_700_500 + number // 6 % 300
    corners = ((0, 0), (0, 1000), (1000, 1000), (1000, 0), (0, 0))
    return arcpy.Polygon(arcpy.Array([arcpy.Point(left + x, 2_700_000 + y) for x, y in corners]), place)


def real_names(path, fields):
    """Return each field with the name that ArcGIS gives it. AREA can come back as database.owner.Districts.AREA."""
    # In Oracle SHAPE.AREA is the area of the shape, and not the field AREA.
    known = {f.name.rpartition(".")[2].casefold(): f.name for f in arcpy.ListFields(path) if not f.name.casefold().startswith("shape.")}
    return {field: known[field.casefold()] for field in fields}


def add_rows(path, name, numbers, fields, place):
    tokens = {"Buildings": ["SHAPE@XY"], "Districts": ["SHAPE@"]}.get(name, [])
    with arcpy.da.InsertCursor(path, [*real_names(path, fields).values(), *tokens]) as insert:
        for number in numbers:
            row = values(name, number)
            insert.insertRow([row[field] for field in fields] + [shape(name, number, place) for _ in tokens])


def build(workspace, rows, refused, created, enterprise, versioned=False, lost=None):
    """Create the same invented data in either kind of geodatabase and return the path of each dataset."""
    manage, place = arcpy.management, arcpy.SpatialReference(METRES)
    for name, field, kind in zip(DOMAINS, ("SHORT",) * 4 + ("DATE",), ("CODED",) * 3 + ("RANGE",) * 2):
        manage.CreateDomain(workspace, name, name, field, kind)
        created.append(("domain", name))
    for name, labels in zip(DOMAINS, (("Occupied", "Vacant"), ("Trading", "Closed down"), ("Residential", "Commercial"))):
        for code, label in enumerate(labels, 1):
            manage.AddCodedValueToDomain(workspace, name, code, label)
    manage.SetValueForRangeDomain(workspace, "SmtFloors", 1, 50)
    # Every sixtieth visit is in January 2020, before the first allowed day.
    manage.SetValueForRangeDomain(workspace, "SmtVisited", "2020-02-01", "2024-12-31")
    limits, = (domain.range for domain in arcpy.da.ListDomains(workspace) if domain.name == "SmtVisited")
    print("NOTE limits of a date domain in the", "enterprise" if enterprise else "file", "geodatabase:", repr(limits))
    group = manage.CreateFeatureDataset(workspace, "Planning", place)[0]
    created.append(("dataset", group))
    paths = {}
    # The districts are deleted with their feature dataset.
    paths["Districts"] = manage.CreateFeatureclass(group, "Districts", "POLYGON", spatial_reference=place)[0]
    paths["Buildings"] = manage.CreateFeatureclass(workspace, "Buildings", "POINT", spatial_reference=place)[0]
    created.append(("dataset", paths["Buildings"]))
    paths["Visits"] = manage.CreateTable(workspace, "Visits")[0]
    created.append(("dataset", paths["Visits"]))
    fields, lost = {}, [] if lost is None else lost
    for name, columns in FIELDS.items():
        fields[name] = []
        for field, kind, alias in columns:
            if field in refused:
                continue
            try:
                manage.AddField(paths[name], field, kind, field_alias=alias)
            except arcpy.ExecuteError:
                if not enterprise or kind not in RECENT:
                    raise
                refused.append(field)
                print("NOTE this database refuses", kind)
                continue
            fields[name].append(field)
        aliases = {f.name: f.aliasName for f in arcpy.ListFields(paths[name])}
        given_names = real_names(paths[name], fields[name])
        for field, _, alias in columns:
            if alias and field in given_names and aliases[given_names[field]] != alias:
                print(f"NOTE the {'enterprise' if enterprise else 'file'} geodatabase does not give the alias of {name}.{field}")
                lost.append(f"{name}.{field}".casefold())
        for field, given in given_names.items():
            if "." in given:
                print(f"NOTE the {'enterprise' if enterprise else 'file'} geodatabase puts {given.count('.')} names before the field {field}")
    manage.AssignDomainToField(paths["Districts"], "ZONE_CODE", "SmtZone")
    manage.AssignDomainToField(paths["Buildings"], "FLOORS", "SmtFloors")
    manage.AssignDomainToField(paths["Visits"], "VISIT_DATE", "SmtVisited")
    manage.SetSubtypeField(paths["Buildings"], "BLDG_TYPE")
    for code, (label, domain) in enumerate((("House", "SmtStatusHome"), ("Shop", "SmtStatusShop")), 1):
        manage.AddSubtype(paths["Buildings"], code, label)
        manage.AssignDomainToField(paths["Buildings"], "BLDG_STATUS", domain, code)
    manage.AddGlobalIDs([paths["Buildings"]])
    counts = {"Districts": 6, "Buildings": rows, "Visits": rows * 2}
    late = max(1, rows // 10)
    for name in ("Districts", "Buildings", "Visits"):
        add_rows(paths[name], name, range(counts[name] - (late if name == "Buildings" else 0)), fields[name], place)
    manage.EnableEditorTracking(paths["Buildings"], "CREATED_USER", "CREATED_DATE", "LAST_EDITED_USER", "LAST_EDITED_DATE", "ADD_FIELDS", "UTC")
    # The last rows exist only in the tables of the edits, as in a database that people edit every day.
    if versioned:
        manage.RegisterAsVersioned(paths["Buildings"], "NO_EDITS_TO_BASE")
        with arcpy.da.Editor(workspace, multiuser_mode=True):
            add_rows(paths["Buildings"], "Buildings", range(rows - late, rows), fields["Buildings"], place)
    else:
        add_rows(paths["Buildings"], "Buildings", range(rows - late, rows), fields["Buildings"], place)
    for path in paths.values():
        page = arcpy.metadata.Metadata(path)
        page.title = "Source record"
        page.save()
    return paths


def evidence(workspace, paths, user):
    """Return what a run must leave as it was: rows, fields, metadata and the list of datasets of this account."""
    result = {}
    for name, path in paths.items():
        digest = hashlib.sha256()
        columns = [f.name for f in arcpy.ListFields(path) if f.type not in ("Geometry", "Raster", "Blob")]
        with arcpy.da.SearchCursor(path, columns, sql_clause=(None, "ORDER BY " + arcpy.Describe(path).OIDFieldName)) as cursor:
            for row in cursor:
                digest.update(repr(row).encode())
        schema = [(f.name, f.aliasName, f.type, f.length, f.domain) for f in arcpy.ListFields(path)]
        result[name] = digest.hexdigest(), schema, arcpy.metadata.Metadata(path).xml
    with arcpy.EnvManager(workspace=workspace):
        # Other people work in the same development database, so their tables can change during the run.
        result["datasets"] = sorted(name for name in (arcpy.ListTables() or []) + (arcpy.ListFeatureClasses() or [])
                                    if user.casefold() in name.casefold().split("."))
    return result


def run_tool(module, project, name, folder):
    """Fill the form from the defaults, run the tool twice and return the files, the messages and the time."""
    (folder / "metadata").mkdir(parents=True)
    (folder / "metadata" / "defaults.json").write_text(json.dumps(ANSWERS), encoding="utf-8")
    events, pairs, times = [], [], []
    messages = SimpleNamespace(**{key: events.append for key in ("addMessage", "addWarningMessage", "addErrorMessage")})
    module.current = lambda: project
    for _ in range(2):
        start = time.perf_counter()
        tool = module.SuggestMetadata()
        parameters = tool.getParameterInfo()
        lookup = {p.name: p for p in parameters}
        lookup["output_folder"].value, lookup["map"].value = str(folder), name
        tool.updateParameters(parameters)
        if not lookup["fields"].values:
            raise AssertionError(f"The form lists no fields for {name}")
        lookup["geometry_check"].value = lookup["rule_checks"].value = True
        tool.execute(parameters, messages)
        times.append(time.perf_counter() - start)
        pairs.append(tuple((folder / "metadata" / (name + ending)).read_text(encoding="utf-8-sig") for ending in ENDINGS))
        del tool, parameters, lookup
    return pairs, events, min(times)


def written_text(m):
    pages = [item.metadata for item in (m, *m.listLayers(), *m.listTables())]
    return "\n".join(str(part) for page in pages for part in (page.title, page.summary, page.description, page.tags, page.credits, page.accessConstraints))


def without_owner(text):
    """Take the database and the owner off a table name."""
    return re.sub(r"(?:[\w$]+\.){1,2}(?=(?:" + "|".join((*NAMES, "Planning")) + r")\b)", "", text, flags=re.IGNORECASE)


def comparable(profile):
    """Return layers by name and fields by name, all in one letter case, because databases change the case of names."""
    doc = json.loads(without_owner(profile).casefold())
    layers = {}
    for layer in doc["layers"]:
        # The database, the owner and the table stand before a field named AREA.
        fields = {field.pop("name").rpartition(".")[2]: field for field in layer.pop("fields")}
        # Both sides are built one after the other, so the times of editor tracking are never the same.
        for name in TRACKED & fields.keys():
            fields[name].pop("range", None)
        layer.pop("id", None)
        layers[layer.pop("name")] = layer, fields
    return layers, sorted(json.dumps(link, sort_keys=True) for link in doc.get("relationships", ()))


def differences(control, other):
    """List each place where the enterprise geodatabase gives another answer than the file geodatabase."""
    found = []

    def compare(place, one, two):
        for key in sorted({*one, *two}):
            if one.get(key) != two.get(key):
                found.append(f"{place} {key}: file {one.get(key)!r}, enterprise {two.get(key)!r}")

    (layers, links), (others, other_links) = comparable(control), comparable(other)
    for name in sorted({*layers, *others}):
        if name not in layers or name not in others:
            found.append(f"{name}: only in {'file' if name in layers else 'enterprise'}")
            continue
        (layer, fields), (second, seconds) = layers[name], others[name]
        compare(name, layer, second)
        for field in sorted({*fields, *seconds}):
            if field not in fields or field not in seconds:
                found.append(f"{name}.{field}: only in {'file' if field in fields else 'enterprise'}")
            else:
                compare(f"{name}.{field}", fields[field], seconds[field])
    found += [f"link only in {side}: {link}" for side, one, two in (("file", links, other_links), ("enterprise", other_links, links))
              for link in one if link not in two]
    return found


def known_limits(lines, fields):
    """Divide the differences into faults and known limits.

    ArcGIS does not always give the alias of a field that it lists by its full name, and the meaning comes from the alias.
    The meaning of STATUS uses the name of the table, and the tool does not take the owner off it.
    """
    known = [line for line in lines if re.match(r"(\S+) (?:alias|meaning|suggested):", line) and line.split(" ")[0] in fields]
    return [line for line in lines if line not in known], known


def without_field_owner(text):
    """Take out the full name of AREA, which ArcGIS gives and the README names as a limit."""
    return re.sub(r"(?:[\w$]+\.){1,2}Districts\.AREA\b", "AREA", text, flags=re.IGNORECASE)


def listed(text):
    """Return the object IDs in a list of broken rules, by layer, field and rule."""
    found = {}
    for layer, number, field, rule in list(csv.reader(io.StringIO(without_owner(text))))[1:]:
        found.setdefault((layer.casefold(), field.casefold(), rule), set()).add(int(number))
    return found


def broken_records(text, paths):
    """Turn each object ID of the list into the number that the owner gave the record, which is the same in every database."""
    keys = {"districts": "DIST_ID", "buildings": "BLDG_ID", "visits": "VISIT_NO"}
    result = {}
    for (layer, field, rule), numbers in listed(text).items():
        path = next(path for name, path in paths.items() if name.casefold() == layer)
        with arcpy.da.SearchCursor(path, ["OID@", keys[layer]]) as cursor:
            known = dict(cursor)
        result[f"{layer}.{field}: {rule}"] = sorted(str(known.get(number, "no such record")) for number in numbers)
    return result


def refused_checks(root, paths):
    """Name the layers whose shapes ArcGIS itself refuses to check, such as every versioned one."""
    found = set()
    for name in ("Buildings", "Districts"):
        output = str(root / "control.gdb" / f"check_{name}")
        try:
            arcpy.management.CheckGeometry(paths[name], output)
        except arcpy.ExecuteError as error:
            found.add(name.casefold())
            print("NOTE Check Geometry of ArcGIS refuses", name, *re.findall(r"ERROR \d{6}", str(error)))
    return found


def without_shape_check(profile, names):
    """Leave out the result of the shape check of these layers."""
    doc = json.loads(profile)
    for layer in doc["layers"]:
        if without_owner(layer["name"]).casefold() in names:
            layer.pop("geometry_check")
            layer.pop("geometry_problems")
            layer["notes"] = [note for note in layer["notes"] if note != "Geometry check failed."]
    return json.dumps(doc)


def leaks(texts, secrets):
    """Name the private values that a result shows, without printing any of them."""
    whole = "\n".join(texts).casefold()
    return [label for label, value in secrets.items() if value and re.search(rf"(?<!\w){re.escape(value.casefold())}(?!\w)", whole)]


def secrets_of(connection):
    if connection.endswith(".gdb"):
        return {"user": ""}
    properties = arcpy.Describe(connection).connectionProperties
    found = {key: str(getattr(properties, key, "") or "") for key in ("server", "instance", "database", "user")}
    host = re.split(r"[:,/\\=]", found["instance"])
    return found | {f"instance part {place}": part for place, part in enumerate(host) if len(part) > 5}


def make_map(project, root, name, paths, short):
    m = empty_map(project, root, name)
    for dataset in ("Buildings", "Districts"):
        layer = m.addDataFromPath(paths[dataset])
        if short:
            layer.name = dataset
    m.addTable(arcpy.mp.Table(paths["Visits"]))
    table, = m.listTables()
    if short:
        table.name = "Visits"
    buildings = next(item for item in m.listLayers() if item.longName.casefold().endswith("buildings"))
    buildings.definitionQuery = "FLOORS < 8"
    with arcpy.da.SearchCursor(paths["Visits"], ["OID@"]) as cursor:
        chosen = sorted(oid for oid, in cursor)[1:4]
    table.setSelectionSet(chosen, "NEW")
    return m, table, set(chosen), buildings


def attempt(problems, label, step, *args):
    """Go on after a failure, so one run shows every fault."""
    try:
        return step(*args)
    except Exception as error:  # noqa: BLE001 - the text can hold connection details
        codes = re.findall(r"\b(?:ERROR )?\d{6}\b", str(error))
        text = str(error) if isinstance(error, AssertionError) else " ".join(codes)
        # Only the places in the code. The text of the error can name the server.
        places = [f"{Path(frame.filename).name}:{frame.lineno}" for frame in traceback.extract_tb(error.__traceback__)]
        problems.append(f"{label}: stopped with {type(error).__name__} {text} at {' '.join(places)}")
        return None


def run(options, root, connection, created):
    module = load_installation(options.package)
    problems, refused, lost = [], [], []
    enterprise = build(connection, options.rows, refused, created, True, versioned=not options.rehearse, lost=lost)
    file = arcpy.management.CreateFileGDB(str(root), "control.gdb")[0]
    control = build(file, options.rows, refused, [], False)
    template = Path(arcpy.GetInstallInfo()["InstallDir"]) / "Resources/ArcToolBox/Services/routingservices/data/Blank.aprx"
    project = arcpy.mp.ArcGISProject(str(shutil.copyfile(template, root / "enterprise.aprx")))
    secrets = secrets_of(connection)
    private = {f"person {number}": name for number, name in enumerate(PEOPLE, 1)} | {"email": MARKER}
    before = evidence(connection, enterprise, secrets["user"])
    locked(enterprise, "before the tool")
    results, lists = {}, {}
    unchecked = refused_checks(root, enterprise)
    # Control and Named show the short names that people type. Added keeps the name that ArcGIS gives, with the owner.
    for name, paths, short in (("Control", control, True), ("Named", enterprise, True), ("Added", enterprise, False)):
        made = attempt(problems, name + " map", make_map, project, root, name, paths, short)
        if made is None:
            continue
        m, table, chosen, buildings = made
        done = attempt(problems, name, run_tool, module, project, name, root / name.lower())
        if done is None:
            continue
        pairs, events, seconds = done
        if pairs[0] != pairs[1]:
            problems.append(f"{name}: the second run wrote other files")
        if table.getSelectionSet() != chosen or buildings.definitionQuery != "FLOORS < 8":
            problems.append(f"{name}: the selection or the filter changed")
        text = written_text(m)
        shown = leaks([*pairs[0], *map(str, events), text], private)
        if shown:
            problems.append(f"{name}: shows {shown}")
        if name != "Control":
            shown = leaks(map(without_field_owner, [*pairs[0], *map(str, events), text]), secrets)
            # The owner and the database stand in the name of the layer, which the user can see and change.
            (problems if name == "Named" else results.setdefault("notes", [])).extend([f"{name}: shows connection details {shown}"] if shown else [])
        results[name] = pairs[0][1]
        lists[name] = attempt(problems, name + " list", broken_records, pairs[0][2], paths)
        print(f"DONE {name}: {seconds:.1f} seconds, {len(events)} messages")
        if options.output:
            options.output.mkdir(exist_ok=True)
            for ending, content in zip(ENDINGS, pairs[0]):
                (options.output / (name + ending)).write_text(content, encoding="utf-8")
            (options.output / (name + ".metadata.txt")).write_text(text, encoding="utf-8")
        arcpy.management.SelectLayerByAttribute(table, "CLEAR_SELECTION")
        with module.readers.preserve_table_selections(m):
            pass
        project.deleteItem(m)
        del table, buildings, m, made
        locked(paths, "after " + name)
    for name in ("Named", "Added"):
        if name in results and "Control" in results:
            found = differences(*(without_shape_check(results[one], unchecked) for one in ("Control", name)))
            found, known = known_limits(found, [*lost, *(["visits.status"] if name == "Added" else [])])
            results.setdefault("notes", []).extend(f"{name}: known limit: {line}" for line in known)
            problems += [f"{name}: {line}" for line in found]
            if lists["Control"] != lists[name]:
                problems.append(f"{name}: records that break a rule: file {lists['Control']}, enterprise {lists[name]}")
    if len(lists.get("Control") or ()) < len(BROKEN) + 1:
        problems.append(f"Control: the list of broken rules is too short: {lists.get('Control')}")
    after = evidence(connection, enterprise, secrets["user"])
    problems += [f"Source changed: {key}" for key in before if before[key] != after[key]]
    for line in results.get("notes", ()):
        print("NOTE", line)
    del module.current, project
    return problems


def locked(paths, moment):
    """Say which datasets something in this process still holds."""
    gc.collect()
    arcpy.management.ClearWorkspaceCache()
    held = [name for name, path in paths.items() if not arcpy.TestSchemaLock(path)]
    if held:
        print("NOTE locked", moment + ":", ", ".join(held))


def present(connection):
    """Name what this test makes and the geodatabase holds now."""
    found = [name for name in ("Planning", *NAMES) if arcpy.Exists(str(Path(connection) / name))]
    return found + [domain.name for domain in arcpy.da.ListDomains(connection) if domain.name in DOMAINS]


def remove(connection, created):
    """Remove only what this run created, and name what stays, with the number of the error."""
    deadline = time.monotonic() + 30
    left = list(reversed(created))
    while True:
        gc.collect()
        errors, waiting = [], []
        attempt([], "Cache", arcpy.management.ClearWorkspaceCache)
        for kind, name in left:
            try:
                if kind == "domain":
                    arcpy.management.DeleteDomain(connection, name)
                else:
                    arcpy.management.Delete(name)
            except (RuntimeError, OSError, arcpy.ExecuteError) as error:
                waiting.append((kind, name))
                errors.append(" ".join([without_owner(Path(name).name), type(error).__name__, *re.findall(r"ERROR \d{6}", str(error))]))
        left = waiting
        if not left or time.monotonic() > deadline:
            return errors
        time.sleep(2)


def ready(options, connection):
    """Refuse anything but a new file geodatabase or an enterprise geodatabase without data of this test."""
    if options.rehearse:
        if options.connection.suffix != ".gdb" or options.connection.exists():
            raise SystemExit("Give the path of a file geodatabase (.gdb) that does not exist yet.")
        arcpy.management.CreateFileGDB(str(Path(connection).parent), Path(connection).name)
    elif options.connection.suffix.lower() != ".sde" or arcpy.Describe(connection).workspaceType != "RemoteDatabase":
        raise SystemExit("Give a connection file (.sde) of an enterprise geodatabase.")
    taken = present(connection)
    if taken:
        raise SystemExit(f"This account already holds {', '.join(taken)}. Nothing was changed.")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("connection", type=Path, help="connection file of a throwaway account in a development database. "
                        "With --rehearse, the path of a new file geodatabase that takes its place")
    parser.add_argument("--rehearse", action="store_true", help="try the test itself without a database")
    parser.add_argument("output", nargs="?", type=Path, help="folder for the files that the tool wrote")
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--rows", type=int, default=300)
    options = parser.parse_args()
    connection = str(options.connection.resolve())
    problems = []
    if not attempt(problems, "Start", ready, options, connection):
        raise SystemExit("\n".join(problems))
    created = []
    with tempfile.TemporaryDirectory(prefix="enterprise_", ignore_cleanup_errors=True) as directory:
        try:
            with arcpy.EnvManager(workspace=directory, scratchWorkspace=directory):
                found = attempt(problems, "Run", run, options, Path(directory), connection, created)
                problems += found or []
        finally:
            left = remove(connection, created)
            # A step can fail after it made something, and then the list of this run does not name it.
            unknown = []
            left = left or attempt(unknown, "Last look at the database", present, connection) or unknown
            print("LEFT IN THE DATABASE", left) if left else print("DONE removed all test data")
            arcpy.management.ClearWorkspaceCache()
    for line in problems:
        print("DIFFERENT", line)
    if problems or left:
        raise SystemExit(1)
    print("PASS rehearsal" if options.rehearse else "PASS the enterprise geodatabase and the file geodatabase give the same metadata")


if __name__ == "__main__":
    main()
