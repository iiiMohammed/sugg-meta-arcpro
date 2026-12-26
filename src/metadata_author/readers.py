# SPDX-License-Identifier: Apache-2.0
"""Read map-defined datasets without changing their rows or query filters."""

import itertools
import math
import os
import re
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from typing import NamedTuple
from uuid import uuid4

from . import _selected_tables, fieldrules, mdgen, shapes


class Cancelled(Exception):
    """The caller stopped the scan."""


class SelectionError(Exception):
    """ArcGIS could not confirm the state of a map selection."""


class LayerUnreadable(Exception):
    """A map item failed to open or its cursor failed while reading."""


def source_errors():
    import arcpy

    return (RuntimeError, OSError, getattr(arcpy, "ExecuteError", RuntimeError))


@contextmanager
def _quiet():
    """Suppress GP history, source metadata logging and automatic map additions."""
    import arcpy

    with ExitStack() as stack:
        for setting in ("LogMetadata", "LogHistory"):
            if hasattr(arcpy, setting):
                stack.enter_context(getattr(arcpy, setting)(False))
        if hasattr(arcpy, "EnvManager"):
            stack.enter_context(arcpy.EnvManager(addOutputsToMap=False))
        yield


def _selection(item):
    read = getattr(item, "getSelectionSet", None)
    if read is None:
        return None
    try:
        ids = read()
        return None if ids is None else frozenset(ids)
    except source_errors():
        raise SelectionError("Unable to read the current selection.") from None


def _restore(item, ids):
    import arcpy

    if _selection(item) == ids:
        return
    if ids:
        item.setSelectionSet(list(ids), "NEW")
    else:
        # Passing [] to setSelectionSet would remove the filter entirely.
        with _quiet():
            arcpy.management.SelectLayerByAttribute(item, "NEW_SELECTION", "1=0")
    if _selection(item) != ids:
        raise SelectionError("ArcGIS could not restore the selected rows.")


_active = ContextVar("map_table_snapshot", default=None)


@contextmanager
def preserve_table_selections(m):
    """Share one enumeration throughout a form refresh or authoring operation."""
    active = _active.get()
    if active is not None and active[0] is m:
        yield active[1]
        return

    key = getattr(m, "URI", None)
    tables = m.listTables() if hasattr(m, "listTables") else []
    selected = []
    for table in tables:
        ids = _selection(table)
        if ids is not None:
            selected.append((table, ids))

    token = _active.set((m, tables))
    try:
        yield tables
    finally:
        _active.reset(token)
        # In Pro 3.8 releasing even a *different* proxy for a table can clear
        # its selection. Retire the previous generation before checking IDs.
        if key:
            _selected_tables.pop(key, None)
        if key and selected:
            _selected_tables[key] = [table for table, _ in selected]
        failed = False
        for table, ids in selected:
            try:
                _restore(table, ids)
            except (SelectionError, *source_errors()):
                failed = True
        if failed:
            raise SelectionError("Please verify the map table selections.") from None


def map_sources(m, tables=None):
    """Operational features in map order, followed by standalone tables."""
    if tables is None:
        with preserve_table_selections(m) as held:
            return map_sources(m, held)
    layers = m.listLayers()
    backgrounds = tuple(item.longName + "\\" for item in layers if getattr(item, "isBasemapLayer", False))
    features = [item for item in layers if item.isFeatureLayer
                and not getattr(item, "isBasemapLayer", False) and not item.longName.startswith(backgrounds)]
    return features + list(tables)


def _ask(item, name):
    """Read one property of a layer. Not every kind of layer has it, and one bad layer must not hide the others."""
    try:
        return getattr(item, name, None)
    except Exception:  # noqa: BLE001 - provider diagnostics are never shown
        return None


def left_out(m):
    """Return the names of the imagery and of the other layers that the tool cannot describe.

    A group is only a folder, and so is a layer that holds feature layers, such as a mosaic dataset.
    The parts of any other layer are not named. A name that ArcGIS does not give is empty.
    """
    layers = [(_ask(item, "longName") or "", item) for item in m.listLayers()]
    imagery, others, position = [], [], 0
    while position < len(layers):
        name, item = layers[position]
        position += 1
        # The parts of a layer follow it in the list, so another layer with the same name keeps its own.
        end = position
        while name and end < len(layers) and layers[end][0].startswith(name + "\\"):
            end += 1
        parts = layers[position:end]
        if not _ask(item, "isBasemapLayer") and not _ask(item, "isFeatureLayer"):
            if _ask(item, "isGroupLayer") or any(_ask(part, "isFeatureLayer") for _, part in parts):
                continue
            if _ask(item, "isRasterLayer"):
                imagery.append(name)
            else:
                others.append(name)
        position = end
    return imagery, others


def _definition(item):
    try:
        return item.getDefinition("V3")
    except (AttributeError, *source_errors()):
        return None


@contextmanager
def _read_view(source, spatial):
    """A saved selection may restrict a cursor even with no live selection IDs."""
    import arcpy

    definition = _definition(source)
    saved = any(getattr(obj, "selectionSetURI", None)
                for obj in (definition, getattr(definition, "featureTable", None)))
    if _selection(source) is None and not saved:
        yield source
        return
    manager = arcpy.management
    create = manager.MakeFeatureLayer if spatial else manager.MakeTableView
    with _quiet():
        # Derive from the map object so its join and definition query survive.
        view = create(source, "smread" + uuid4().hex).getOutput(0)
        if view is None or view is source:
            raise SelectionError("An independent view could not be created.")
        try:
            manager.SelectLayerByAttribute(view, "CLEAR_SELECTION")
            yield view
        finally:
            manager.Delete(view)


class _Schema(NamedTuple):
    columns: list  # name, alias, type and the label of each code
    domains: dict  # field name to domain definition
    subtypes: dict | None
    unread: bool  # a definition exists but ArcGIS did not return it


def _domains(description):
    import arcpy

    path = getattr(description, "path", "")
    if not path:
        return {}
    # A feature dataset is a child of the workspace that owns its domains.
    match = re.search(r"\.(?:gdb|sde|geodatabase|mdb)(?=[\\/]|$)", path, re.IGNORECASE)
    workspace = path[:match.end()] if match else path
    try:
        return {domain.name: domain for domain in arcpy.da.ListDomains(workspace)}
    except (AttributeError, ValueError, *source_errors()):
        return {}


def _labels(domain, domains):
    """Return the coded values of a domain. A subtype can hold only a reference to it."""
    known = domains.get(getattr(domain, "name", ""))
    return dict(getattr(domain, "codedValues", None) or getattr(known, "codedValues", None) or {})


def _definition_of(domain):
    if domain is None:
        return None
    result = {"name": getattr(domain, "name", None) or "unnamed"}
    limits = getattr(domain, "range", None)
    if getattr(domain, "domainType", "") == "Range" and limits:
        return dict(result, kind="range", range=list(limits))
    return dict(result, kind="coded")


def _subtypes(description, domains):
    """Return the labels of each field across all subtypes, and the subtypes in code order."""
    import arcpy

    path = getattr(description, "catalogPath", None)
    if not path:
        return {}, None, False
    try:
        subtypes = arcpy.da.ListSubtypes(path)
    except AttributeError:
        return {}, None, False
    except (ValueError, *source_errors()):
        return {}, None, True

    choices = {}

    def add(field, code, label):
        seen = choices.setdefault(field, {}).setdefault(code, [])
        if label and label not in seen:
            seen.append(label)

    field_name, items = "", []
    for identifier, data in subtypes.items():
        subtype = data.get("SubtypeField")
        if not subtype:
            continue
        field_name = subtype
        add(subtype, identifier, data["Name"])
        entries = {}
        for field, (_, domain) in data.get("FieldValues", {}).items():
            labels = {} if domain is None else _labels(domain, domains)
            entries[field] = {"field": field, "domain": _definition_of(domain), "codes": labels}
            for code, label in labels.items():
                add(field, code, label)
        items.append({"code": identifier, "name": data["Name"], "fields": entries})
    items.sort(key=lambda item: item["code"])
    labels = {field: {code: " / ".join(names) for code, names in codes.items()}
              for field, codes in choices.items()}
    return labels, {"field": field_name, "items": items} if items else None, False


def _split_by_subtype(subtypes, domains):
    """Keep under each subtype only the fields whose domain is not the same everywhere."""
    every = [item["fields"] for item in subtypes["items"]]
    varying = set()
    for field in dict.fromkeys(name for entries in every for name in entries):
        found = [entries.get(field, {"field": field, "domain": None, "codes": {}}) for entries in every]
        if all(entry == found[0] for entry in found):
            if found[0]["domain"]:
                domains[field] = found[0]["domain"]
            else:
                domains.pop(field, None)
        else:
            varying.add(field)
            domains[field] = {"varies_by_subtype": True}
    items = [dict(item, fields=[entry for field, entry in item["fields"].items()
                                if field in varying and entry["domain"]]) for item in subtypes["items"]]
    return dict(subtypes, items=items)


def _schema(description):
    system_types = {"OID", "Geometry", "Blob", "Raster", "GlobalID", "GUID", "XML"}
    calculated = {"shape_length", "shape_area", "shape", "objectid", "fid", "globalid", "st_length(shape)", "st_area(shape)"}
    for property_name in ("areaFieldName", "lengthFieldName"):
        field_name = getattr(description, property_name, None)
        if field_name:
            calculated.add(field_name.rsplit(".", 1)[-1].casefold())
    fields = [f for f in description.fields if f.type not in system_types
              and f.name.rsplit(".", 1)[-1].casefold() not in calculated]
    assigned = {f.name: f.domain for f in fields if getattr(f, "domain", "")}
    known = _domains(description) if assigned else {}
    labels, subtypes, unread = _subtypes(description, known)
    domains = {name: _definition_of(known[domain]) for name, domain in assigned.items() if domain in known}
    unread = unread or len(domains) < len(assigned)
    if subtypes:
        subtypes = _split_by_subtype(subtypes, domains)
    columns = [(f.name, f.aliasName, f.type, {**_labels(known.get(assigned.get(f.name)), known), **labels.get(f.name, {})})
               for f in fields]
    return _Schema(columns, domains, subtypes, unread)


def layer_fields(lyr):
    import arcpy

    return _schema(arcpy.Describe(lyr)).columns


def _number(value):
    try:
        x = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return x if math.isfinite(x) else None


@contextmanager
def _scratch_table():
    """Only the random geodatabase table allocated here may be removed."""
    import arcpy

    with _quiet():
        workspace = arcpy.env.scratchGDB
        name = "sma" + uuid4().hex
        path = os.path.join(workspace, name)
        if arcpy.Exists(path):
            raise RuntimeError("Scratch table name unavailable.")
        try:
            yield workspace, name, path
        finally:
            if arcpy.Exists(path):
                arcpy.management.Delete(path)


_STATISTICS = {
    "median": "median",
    "outliers": "outliers", "outliercount": "outliers", "numoutliers": "outliers",
    "unique": "unique", "uniquecount": "unique", "numunique": "unique",
    "uniquevalues": "unique", "numuniquevalues": "unique", "numberofuniquevalues": "unique",
}


def _statistics(view, result, group):
    import arcpy

    public = {}
    for field in result["fields"]:
        if field.get("personal") or not field["filled"]:
            continue
        if group == "NUMERIC":
            # ArcGIS includes missing-value markers, so only the distinct count can be corrected.
            eligible = field["type"] in mdgen.NUMERIC and not (field.get("missing") and field.get("distinct") is not None)
        else:
            eligible = field["type"] == "String" and field.get("distinct") is None
        if eligible:
            public[field["name"]] = field
    if not public:
        return
    with _scratch_table() as (workspace, name, path):
        arcpy.management.FieldStatisticsToTable(view, list(public), workspace, [[group, name]])
        columns = {}
        for field in arcpy.ListFields(path):
            key = _STATISTICS.get(field.name.replace("_", "").casefold())
            if key:
                columns[field.name] = key
        with arcpy.da.SearchCursor(path, ["FieldName", *columns]) as rows:
            for record in rows:
                field = public.get(record[0])
                if field is None:
                    continue
                stats = {}
                for key, raw in zip(columns.values(), record[1:]):
                    value = _number(raw)
                    if value is None:
                        continue
                    markers = len(field.get("missing", ()))
                    if markers and key != "unique":
                        continue
                    if key == "median" and group == "NUMERIC":
                        stats[key] = value
                    elif ((key == "unique" and field.get("distinct") is None) or
                          (key == "outliers" and value > 0)):
                        stats[key] = int(value) - markers
                if stats:
                    field["stats"] = stats
        if any("stats" not in field for field in public.values()):
            result["notes"].append(mdgen.STATISTICS_UNAVAILABLE)


def _check_geometry(view, result):
    import arcpy

    with _scratch_table() as (_, _, path):
        arcpy.management.CheckGeometry(view, path)
        result["geometry_problems"] = int(arcpy.management.GetCount(path)[0])
        result["geometry_check"] = "done"


def _crs_and_extent(description, scanned):
    import arcpy

    ref = getattr(description, "spatialReference", None)
    if not ref:
        return "", None
    code = getattr(ref, "factoryCode", 0)
    label = ref.name + (f" (WKID {code})" if code else "")
    if ref.name == "Unknown":
        return label, None
    try:
        if scanned is not None:
            if not scanned:
                return label, None
            if code == 4326:
                return label, [round(v, 6) for v in scanned]
            bounds = arcpy.Extent(*scanned, spatial_reference=ref)
        else:
            bounds = getattr(description, "extent", None)
            if bounds is None or bounds.XMin is None:
                return label, None
        if code != 4326:
            output = arcpy.SpatialReference(4326)
            try:
                transforms = arcpy.ListTransformations(ref, output, bounds)
            except (ValueError, *source_errors()):
                transforms = ()
            bounds = bounds.projectAs(output, transforms[0]) if transforms else bounds.projectAs(output)
        values = [_number(v) for v in (bounds.XMin, bounds.YMin, bounds.XMax, bounds.YMax)]
    except (AttributeError, ValueError, *source_errors()):
        return label, None
    return label, [round(v, 6) for v in values] if None not in values else None


def _geometry(description, spatial):
    if not spatial:
        return "table", None
    shape = description.shapeType.lower()
    names = {"point": "points", "multipoint": "points", "polygon": "polygons",
             "polyline": "lines", "multipatch": "multipatch"}
    dimensions = ", ".join(axis for axis in "ZM" if getattr(description, "has" + axis, False))
    label = names.get(shape, shape) + (f" ({dimensions})" if dimensions else "")
    return label, "SHAPE@XY" if shape == "point" else "SHAPE@"


def _report(progress, cancelled, result):
    if progress:
        progress(result["name"], result["count"])
    if cancelled():
        raise Cancelled()


def _grow(bounds, left, bottom, right, top):
    if not bounds:
        bounds.extend((left, bottom, right, top))
    else:
        bounds[0] = min(bounds[0], left)
        bounds[1] = min(bounds[1], bottom)
        bounds[2] = max(bounds[2], right)
        bounds[3] = max(bounds[3], top)


def _stream(cursor, result, token, progress, cancelled, bounds):
    """Use one pass for record counts, shape checks and field profiling."""
    _report(progress, cancelled, result)
    count = 0
    finite = math.isfinite
    for count, row in enumerate(cursor, 1):
        if token:
            shape = row[-1]
            if token == "SHAPE@XY":
                if (shape is None or shape[0] is None or shape[1] is None
                        or not finite(shape[0]) or not finite(shape[1])):
                    result["empty_shapes"] += 1
                elif bounds is not None:
                    _grow(bounds, *shape, *shape)
            elif shape is None or not getattr(shape, "pointCount", 1):
                result["empty_shapes"] += 1
            else:
                if getattr(shape, "isMultipart", False):
                    result["multipart"] += 1
                if bounds is not None:
                    box = shape.extent
                    _grow(bounds, box.XMin, box.YMin, box.XMax, box.YMax)
        # The field profiler consumes only the schema columns. The geometry
        # token (or fallback OID for empty tables) never enters a field.
        yield row
        if count % 10_000 == 0:
            result["count"] = count
            _report(progress, cancelled, result)
    result["count"] = count
    if cancelled():
        raise Cancelled()


def _scan(source, view, spatial, progress, cancelled, stats, geometry_check, sensitive):
    import arcpy

    description = arcpy.Describe(view)
    geometry, token = _geometry(description, spatial)
    definition = _definition(source)
    table = getattr(definition, "featureTable", definition)
    connection = getattr(table, "dataConnection", None)
    connection_type = type(connection).__name__.casefold()
    query = (getattr(description, "isQueryLayer", False) or getattr(connection, "sqlQuery", None)
             or "sqlquery" in connection_type)
    joined = ("relquerytable" in connection_type
              or getattr(connection, "destinationTable", None) is not None
              or getattr(connection, "sourceTable", None) is not None)
    filtered = bool(getattr(source, "definitionQuery", ""))
    # A catalog extent can include rows hidden by the map definition.
    bounds = [] if spatial and (filtered or query) else None
    if spatial and bounds is None:
        # An unfiltered layer has a catalog extent. The XY token avoids
        # materializing every vertex when no shape bounds are needed.
        token = "SHAPE@XY"
    name = source.longName
    result = {
        "name": name, "geometry": geometry, "count": 0, "empty_shapes": 0,
        "multipart": 0 if token == "SHAPE@" or bounds is not None else None,
        "filtered": filtered, "joined": joined, "geometry_problems": None,
        "geometry_check": "not requested" if spatial else None, "notes": [],
    }
    structure = _schema(description)
    schema = [(*field, f"{name}/{field[0]}" in sensitive) for field in structure.columns]
    columns = [field[0] for field in schema]
    result["joined"] = joined or any("." in col for col in columns)
    if token:
        columns.append(token)
    with arcpy.da.SearchCursor(view, columns or ["OID@"]) as cursor:
        rows = _stream(cursor, result, token, progress, cancelled, bounds)
        result["fields"] = mdgen.profile(schema, rows)
    if structure.unread:
        result["notes"].append(mdgen.DOMAINS_UNREAD)
    mdgen.attach_domains(result, structure.domains, structure.subtypes)

    result["crs"], result["extent_wgs84"] = _crs_and_extent(description, bounds) if spatial else ("", None)
    if stats:
        for group in ("NUMERIC", "TEXT"):
            if cancelled():
                raise Cancelled()
            try:
                _statistics(view, result, group)
            except (AttributeError, ValueError, *source_errors()):
                result["notes"].append(mdgen.NUMERIC_SKIPPED if group == "NUMERIC" else mdgen.TEXT_SKIPPED)
    if cancelled():
        raise Cancelled()
    if geometry_check and spatial and result["count"]:
        if query:
            result["geometry_check"] = "query layer"
        else:
            try:
                _check_geometry(view, result)
            except (AttributeError, ValueError, *source_errors()):
                result["geometry_check"] = "failed"
                result["notes"].append(mdgen.GEOMETRY_FAILED)
    return result


def profile_layers(m, progress=None, cancelled=lambda: False, stats=True,
                   geometry_check=False, sensitive=(), sources=None):
    """Scan the supplied map items, or acquire the map tables once for this call."""
    if sources is None:
        with preserve_table_selections(m) as tables:
            return profile_layers(m, progress, cancelled, stats, geometry_check, sensitive,
                                  map_sources(m, tables))

    output = []
    for item in sources:
        if cancelled():
            raise Cancelled()
        spatial = getattr(item, "isFeatureLayer", False)
        try:
            with _read_view(item, spatial) as view:
                output.append(_scan(item, view, spatial, progress, cancelled, stats, geometry_check, sensitive))
        except source_errors() as error:
            if cancelled():
                raise Cancelled() from None
            code = re.search(r"\bERROR (\d{6})\b", str(error))
            detail = f" (error {code[1]})" if code else ""
            name = item.longName
            if mdgen.looks_personal(name) or any(c in name for c in "/:\r\n"):
                name = "unnamed"
            raise LayerUnreadable(f"Layer '{name}' cannot be read{detail}.") from None
    if cancelled():
        raise Cancelled()
    return output


def _every(cursor, cancelled):
    for count, row in enumerate(cursor):
        if count % 10_000 == 0 and cancelled():
            raise Cancelled()
        yield row


class _Uncomparable(Exception):
    """The shapes of a layer cannot be compared with its fields."""


def _regions(source, key, cancelled):
    """Return the polygons of a layer by their key, with their coordinate system."""
    import arcpy

    with _read_view(source, True) as view:
        ref = arcpy.Describe(view).spatialReference
        if not ref or ref.name == "Unknown":
            raise _Uncomparable()
        # One metre, because a point on a border belongs to either side.
        near = 1 / (getattr(ref, "metersPerUnit", 0) or 1) if ref.type == "Projected" else 1 / 111_320
        found = shapes.Regions(near, ref.type != "Projected")
        with arcpy.da.SearchCursor(view, [key, "SHAPE@"]) as cursor:
            for value, shape in _every(cursor, cancelled):
                # A curve has no corners to compare.
                if (shape is not None and shape.pointCount and not getattr(shape, "hasCurves", False)
                        and not found.add(value, shapes.rings(shape.WKB))):
                    raise _Uncomparable()
    return found, ref


def _datum(ref):
    return (getattr(ref, "GCS", None) or ref).name


def _markers(layer, name):
    return {item["value"] for field in layer["fields"] if field["name"] == name for item in field.get("missing") or ()}


def _compare_place(source, layer, link, regions, ref, cancelled):
    import arcpy

    with _read_view(source, True) as view:
        description = arcpy.Describe(view)
        point = description.shapeType == "Point"
        if not point and description.shapeType != "Polygon":
            # A road can cross many districts.
            return None
        if _datum(description.spatialReference) != _datum(ref):
            # Without the right transformation every point can be off by hundreds of metres.
            raise _Uncomparable()
        places, markers = shapes.Places(regions), _markers(layer, link["from_field"])
        columns = [link["from_field"], "SHAPE@XY" if point else "SHAPE@"]
        with arcpy.da.SearchCursor(view, columns, spatial_reference=ref) as cursor:
            for value, shape in _every(itertools.islice(cursor, shapes.MAX_COMPARED if point else shapes.MAX_MEASURED), cancelled):
                if not point and shape is not None and shape.pointCount:
                    middle = shape.labelPoint
                    shape = middle.X, middle.Y
                elif not point:
                    shape = None
                if (shape is not None and None not in shape and all(map(math.isfinite, shape))
                        and mdgen.missing.canonical(value) not in markers):
                    places.add(value, *shape)
    return {"field": link["from_field"], "to": link["to"], "checked": places.checked, "outside": places.outside,
            "unmatched": places.unmatched, "middle": not point}


def _compare_sizes(source, layer, fields, cancelled):
    import arcpy

    area = layer["geometry"].startswith("polygons")
    found = {name: shapes.Sizes() for name in fields}
    markers = {name: _markers(layer, name) for name in fields}
    single = {field["name"] for field in layer["fields"] if field["type"] == "Single"}
    with _read_view(source, True) as view:
        ref = arcpy.Describe(view).spatialReference
        if not ref or ref.name == "Unknown":
            raise _Uncomparable()
        with arcpy.da.SearchCursor(view, [*fields, "SHAPE@"]) as cursor:
            for *values, shape in _every(itertools.islice(cursor, shapes.MAX_MEASURED), cancelled):
                if shape is None or not shape.pointCount:
                    continue
                drawn = (shape.getArea("GEODESIC", "SQUAREMETERS") if area else shape.getLength("GEODESIC", "METERS"))
                for (name, size), value in zip(fields.items(), values):
                    value = _number(value)
                    if value is not None and mdgen.missing.canonical(value) not in markers[name]:
                        # A single-precision 123.45 is read as 123.449997.
                        found[name].add(float(format(value, ".6g")) if name in single else value, drawn / size)
    results = [dict(item.result(), field=name) for name, item in found.items()]
    # When most rows differ, the field more likely describes something else, such as the river of a segment.
    return [item for item in results if item["checked"] and item["different"] * 2 <= item["checked"]]


def compare_shapes(sources, layers, answers, cancelled=lambda: False):
    """Compare each link to a polygon layer, and each stored area or length, with the shapes on the map.

    Call it after the links are known. The results belong to the description, not to the profile.
    """
    items = {item.longName: item for item in sources}
    records = {layer["name"]: layer for layer in layers}

    def left_out(layer):
        if mdgen.SHAPES_NOT_COMPARED not in layer["notes"]:
            layer["notes"].append(mdgen.SHAPES_NOT_COMPARED)

    def attempt(layer, step, *args):
        if cancelled():
            raise Cancelled()
        try:
            return step(*args)
        except (_Uncomparable, SelectionError, ArithmeticError, AttributeError, TypeError, ValueError, *source_errors()):
            if cancelled():
                raise Cancelled() from None
            left_out(layer)
            return None

    wanted = {}
    for layer in layers:
        layer["places"], layer["sizes"] = [], []
        # A joined area can belong to the other table, such as the district of a parcel.
        candidates = [] if layer["joined"] else [
            field for field in layer["fields"] if field["type"] in mdgen.NUMERIC and field["filled"] and not field.get("personal")]
        fields = {field["name"]: size for field in candidates if (size := fieldrules.size_of_shape(
            (field["name"], field.get("alias"), mdgen.meaning_basis(answers, layer["name"], field)[0]),
            mdgen.field_unit(answers, layer["name"], field), layer["geometry"], layer["name"]))}
        if fields:
            layer["sizes"] = attempt(layer, _compare_sizes, items[layer["name"]], layer, fields, cancelled) or []
        if layer["geometry"].startswith(("points", "polygons")):
            for link in layer.get("links") or []:
                if records[link["to"]]["geometry"].startswith("polygons"):
                    wanted.setdefault((link["to"], link["to_field"]), []).append((layer, link))
    # Hold the polygons of one layer at a time.
    for (name, key), uses in wanted.items():
        # Loading every parcel to place a few buildings would take longer than the scan itself.
        loaded = records[name]["count"] <= shapes.MAX_MEASURED and attempt(uses[0][0], _regions, items[name], key, cancelled)
        if not loaded:
            for layer, _ in uses:
                left_out(layer)
            continue
        for layer, link in uses:
            place = attempt(layer, _compare_place, items[layer["name"]], layer, link, *loaded, cancelled)
            # A bus stop that names a school need not stand inside it. Then most features are outside.
            if place and place["checked"] and place["outside"] * 2 <= place["checked"]:
                layer["places"].append(place)
