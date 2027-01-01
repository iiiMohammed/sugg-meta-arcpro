# SPDX-License-Identifier: Apache-2.0
"""Read map-defined datasets without changing their rows or query filters."""

import itertools
import math
import os
import re
from collections import Counter
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from datetime import datetime, timedelta
from typing import NamedTuple
from uuid import uuid4
from xml.etree import ElementTree

from . import _selected_tables, checks, fieldrules, mdgen, shapes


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
    assigned: frozenset  # the fields that name a domain
    certain: dict  # the codes, or None for a range, of each domain that holds for every record
    listed: dict  # the codes that at least one record can use, for each field whose domain is always a list
    uncertain: tuple  # fields of a joined table, whose subtypes are not known
    own: frozenset = frozenset()  # fields that carry the name of their own table without a join
    tracking: frozenset = frozenset()  # the fields that ArcGIS fills with the last editor and the time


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


# ArcGIS Pro writes the limits of a date domain in the form of the region, such as 1/1/2020 or 12/31/2030 11:59:59 PM.
_REGIONAL = re.compile(
    r"(\d{1,2})([/.-])(\d{1,2})\2(\d{4})(?:\s+(\d{1,2}):(\d\d)(?::(\d\d))?(?:\s*([AP])\.?M\.?)?)?", re.IGNORECASE)


def _date_domains(domains):
    return (domain for domain in domains
            if getattr(domain, "domainType", "") == "Range" and getattr(domain, "type", None) == "Date")


def _day_first(domains):
    """Tell whether the limits of all date domains write the day first, or None when no limit shows it or they disagree."""
    found = set()
    for domain in _date_domains(domains):
        for value in getattr(domain, "range", None) or ():
            match = _REGIONAL.fullmatch(value.strip()) if isinstance(value, str) else None
            if match and max(int(match[1]), int(match[3])) > 12:
                found.add(int(match[1]) > 12)
    return found.pop() if len(found) == 1 else None


def _regional(text, day_first):
    """Read a date in the form of a region, or return nothing when it has two readings."""
    match = _REGIONAL.fullmatch(text.strip())
    if not match:
        return None
    first, second = int(match[1]), int(match[3])
    if first != second and day_first is None:
        return None
    day, month = (first, second) if day_first else (second, first)
    hour = int(match[5] or 0)
    if match[8]:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + 12 * (match[8] in "pP")
    return datetime(int(match[4]), month, day, hour, int(match[6] or 0), int(match[7] or 0))


def _other_calendar(year):
    """Tell whether a year can be one of the Hijri calendar, such as 1441, the Buddhist, such as 2563, or another one."""
    # The years 2999, 3000 and 9999 stand for no end.
    return year < 1600 or 2400 <= year < 2800 or 4000 <= year < 9999


def _limits(domain, day_first):
    """Return the limits of a date domain as dates, or all of them as they are when one is not clear."""
    found = [_moment(value, day_first) for value in domain.range]
    texts = [read for value, read in zip(domain.range, found) if isinstance(value, str)]
    if any(isinstance(read, str) or _other_calendar(read.year) for read in texts):
        return domain.range
    return found


def _moment(value, day_first=None):
    """Return a limit of a date domain as a cursor gives dates. ArcGIS can give text or the days since 1899-12-30."""
    try:
        if isinstance(value, str):
            return _regional(value, day_first) or datetime.fromisoformat(value)
        if isinstance(value, (int, float)):
            days = int(value)
            # The part of the day counts forward, also before 1899.
            return datetime(1899, 12, 30) + timedelta(days=days, milliseconds=round(abs(value - days) * 86_400_000))
    except (ValueError, OverflowError):
        # Such as 1/2/2020 when no other limit shows the order of day and month.
        pass
    return value


def _definition_of(domain, day_first=None):
    if domain is None:
        return None
    result = {"name": getattr(domain, "name", None) or "unnamed"}
    limits = getattr(domain, "range", None)
    if getattr(domain, "domainType", "") == "Range" and limits:
        if getattr(domain, "type", None) == "Date":
            limits = _limits(domain, day_first)
        return dict(result, kind="range", range=list(limits))
    return dict(result, kind="coded")


def _subtypes(description, domains, own=frozenset()):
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

    used = [domain for data in subtypes.values() for _, domain in data.get("FieldValues", {}).values()]
    if not domains and any(_date_domains(used)):
        # Another domain of the geodatabase can show the order.
        domains = _domains(description)
    day_first = _day_first([*domains.values(), *used])
    choices = {}
    full = {name.rpartition(".")[2].casefold(): name for name in own}

    def add(field, code, label):
        seen = choices.setdefault(field, {}).setdefault(code, [])
        if label and label not in seen:
            seen.append(label)

    field_name, items = "", []
    for identifier, data in subtypes.items():
        subtype = data.get("SubtypeField")
        if not subtype:
            continue
        subtype = full.get(subtype.casefold(), subtype)
        field_name = subtype
        add(subtype, identifier, data["Name"])
        entries = {}
        for field, (_, domain) in data.get("FieldValues", {}).items():
            field = full.get(field.casefold(), field)
            labels = {} if domain is None else _labels(domain, domains)
            entries[field] = {"field": field, "domain": _definition_of(domain, day_first), "codes": labels}
            for code, label in labels.items():
                add(field, code, label)
        items.append({"code": identifier, "name": data["Name"], "fields": entries})
    items.sort(key=lambda item: item["code"])
    labels = {field: {code: " / ".join(names) for code, names in codes.items()}
              for field, codes in choices.items()}
    return labels, {"field": field_name, "items": items} if items else None, False


def _split_by_subtype(subtypes, domains, certain):
    """Keep under each subtype only the fields whose domain is not the same everywhere.

    Also return every code that a subtype gives such a field, unless a subtype allows other values.
    """
    every = [item["fields"] for item in subtypes["items"]]
    varying, either = set(), {}
    for field in dict.fromkeys(name for entries in every for name in entries):
        found = [entries.get(field, {"field": field, "domain": None, "codes": {}}) for entries in every]
        if all(entry == found[0] for entry in found):
            if found[0]["domain"]:
                domains[field], certain[field] = found[0]["domain"], found[0]["codes"]
            else:
                domains.pop(field, None)
                certain.pop(field, None)
        else:
            varying.add(field)
            certain.pop(field, None)
            if all(entry["codes"] for entry in found):
                either[field] = {code: label for entry in found for code, label in entry["codes"].items()}
            domains[field] = {"varies_by_subtype": True}
    items = [dict(item, fields=[entry for field, entry in item["fields"].items()
                                if field in varying and entry["domain"]]) for item in subtypes["items"]]
    return dict(subtypes, items=items), either


def _own_names(description):
    """Return the fields that stand behind the name of their own table without a join, and whether there is a join.

    An enterprise geodatabase lists a field named AREA or LEN as database.owner.table.AREA. A join does so with every field.
    """
    names = [field.name for field in description.fields]
    table = os.path.basename((getattr(description, "catalogPath", None) or "").replace("\\", "/")).casefold()
    # Only a join puts a table before the object ID and the shape.
    if all("." in name for name in names) or any("." in f.name and f.type in ("OID", "Geometry") for f in description.fields):
        return frozenset(), True
    return frozenset(name for name in names if "." in name and name.rpartition(".")[0].casefold() == table), False


def _schema(description):
    system_types = {"OID", "Geometry", "Blob", "Raster", "GlobalID", "GUID", "XML"}
    calculated = {"shape_length", "shape_area", "shape", "objectid", "fid", "globalid", "st_length(shape)", "st_area(shape)"}
    own, joined = _own_names(description)
    shape = (getattr(description, "shapeFieldName", None) or "shape").rpartition(".")[2].casefold()
    measures = set()
    for property_name in ("areaFieldName", "lengthFieldName"):
        field_name = getattr(description, property_name, None)
        if field_name:
            before, _, bare = field_name.casefold().rpartition(".")
            # Oracle names the area of a shape SHAPE.AREA, and that is not the field AREA of the table.
            (measures if before.rpartition(".")[2] == shape and not joined and bare not in calculated else calculated).add(bare)

    def kept(name):
        bare = name.rpartition(".")[2].casefold()
        return bare not in calculated and (bare not in measures or name in own or "." not in name)
    fields = [f for f in description.fields if f.type not in system_types and kept(f.name)]
    assigned = {f.name: f.domain for f in fields if getattr(f, "domain", "")}
    known = _domains(description) if assigned else {}
    labels, subtypes, unread = _subtypes(description, known, own)
    day_first = _day_first(known.values())
    domains = {name: _definition_of(known[domain], day_first) for name, domain in assigned.items() if domain in known}
    unread = unread or len(domains) < len(assigned)
    certain = {name: _labels(known[assigned[name]], known) for name in domains}
    either = {}
    if subtypes:
        subtypes, either = _split_by_subtype(subtypes, domains, certain)
        certain[subtypes["field"]] = {item["code"]: item["name"] for item in subtypes["items"]}
    uncertain = ()
    if unread or subtypes and subtypes["field"] not in {f.name for f in fields}:
        # A subtype can replace the domain of a field.
        certain = either = {}
    elif any("." in name for name in certain):
        # ArcGIS gives the subtypes of the first table only.
        table = os.path.basename(getattr(description, "catalogPath", None) or "").casefold()
        uncertain = tuple(name for name in certain if "." in name and name.rpartition(".")[0].casefold() != table)
        certain = {name: codes for name, codes in certain.items() if name not in uncertain}
    certain = {name: None if domains.get(name, {}).get("kind") == "range" else codes for name, codes in certain.items()}
    listed = {**either, **{name: codes for name, codes in certain.items() if codes}}
    columns = [(f.name, f.aliasName, f.type, {**_labels(known.get(assigned.get(f.name)), known), **labels.get(f.name, {})})
               for f in fields]
    tracking = frozenset(filter(None, (getattr(description, name, None) for name in (
        "creatorFieldName", "createdAtFieldName", "editorFieldName", "editedAtFieldName"))))
    return _Schema(columns, domains, subtypes, unread, frozenset(assigned), certain, listed, uncertain, own, tracking)


def layer_schema(lyr):
    import arcpy

    return _schema(arcpy.Describe(lyr))


def layer_fields(lyr):
    return layer_schema(lyr).columns


def _defined(text):
    """Return the definition of each field in an ArcGIS metadata document, and all texts about it.

    The definition is empty where the texts describe no single field. They can still say that the field is about a person.
    """
    # Metadata needs no entities of its own, and they can make a small file expand without end.
    if not text or "<!ENTITY" in text:
        return {}
    found = {}
    for entry in ElementTree.fromstring(re.sub(r"^\s*<\?xml[^>]*\?>", "", text)).iterfind("eainfo/detailed/attr"):
        name, definition = (" ".join(" ".join(entry.find(key).itertext()).split()) if entry.find(key) is not None else ""
                            for key in ("attrlabl", "attrdef"))
        if name and definition:
            found.setdefault(name.casefold(), {})[definition] = None
    # Two tables in one document can each define a field of the same name, and a text on many fields describes none.
    uses = Counter(definition for texts in found.values() for definition in texts)
    return {name: (first if len(texts) == 1 and uses[first] < 3 else "", ". ".join(texts))
            for name, texts in found.items() for first in [next(iter(texts))]}


def definitions(lyr):
    """Return what the metadata of the source says about its fields. A source that cannot answer says nothing."""
    try:
        import arcpy

        path = getattr(arcpy.Describe(lyr), "catalogPath", "") or ""
        # The metadata of a service would need another request to its server.
        if not path or "://" in path:
            return {}
        with _quiet():
            found = _defined(arcpy.metadata.Metadata(path).xml)
        # A join puts the name of the table before the field. The path is that of the first table.
        table = re.split(r"[\\/]", path)[-1].casefold().removesuffix(".shp").removesuffix(".dbf")
        return found | {f"{table}.{name}": texts for name, texts in found.items()}
    except Exception:  # noqa: BLE001 - these texts are an extra and must never stop a run
        return {}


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
        # A record number that looks like the number of a person gives no median.
        if field.get("personal") or field.get("_lookalike") or not field["filled"]:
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
    schema = [(*field, f"{name}/{field[0]}" in sensitive, structure.listed.get(field[0])) for field in structure.columns]
    columns = [field[0] for field in schema]
    result["joined"] = joined or any("." in col and col not in structure.own for col in columns)
    if token:
        columns.append(token)
    with arcpy.da.SearchCursor(view, columns or ["OID@"]) as cursor:
        rows = _stream(cursor, result, token, progress, cancelled, bounds)
        result["fields"] = mdgen.profile(schema, rows)
    defined = definitions(source)
    for field in result["fields"]:
        if field["name"].casefold() in defined:
            field["_definition"] = defined[field["name"].casefold()]
    # The object ID is no field of the layer here, but the list of records names it.
    result["_personal_number"] = any(
        mdgen.personal_number(field.name, field.aliasName, defined.get(field.name.casefold(), ("", ""))[1], result)
        for field in description.fields if field.type == "OID")
    # Kept for check_rules and the warnings, then discarded.
    result.update(_schema=structure, _query=bool(query), _certain=structure.certain,
                  _system={field.type: field.name for field in description.fields if field.type in ("OID", "GlobalID")},
                  # They are not read, and each can identify the records.
                  _guids=[field.name for field in description.fields if field.type.upper() == "GUID"],
                  _heights=spatial and bool(getattr(description, "hasZ", False) or getattr(description, "hasM", False)),
                  _single_points=spatial and description.shapeType.lower() == "point")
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


def _screened(rows, people):
    """Pass the rows on and note the first object ID that looks like the number of a person, as one such value marks a field."""
    for row in rows:
        if not people and mdgen.personal_value(row[0]):
            people.append(True)
        yield row


def _read_records(item, layer, wanted, cancelled):
    """Give every record of a layer to the rules."""
    import arcpy

    subtypes = layer["_schema"].subtypes
    own = subtypes["field"] if subtypes else ""
    people = []
    with _read_view(item, layer["geometry"] != "table") as view:
        for check in wanted:
            if getattr(check, "possible", None):
                with arcpy.da.SearchCursor(view, check.possible) as cursor:
                    check.leave_out(checks.codes(_every(cursor, cancelled), len(check.possible)))
        wanted = [check for check in wanted if not check.reason]
        columns = list(dict.fromkeys(name for check in wanted for name in checks.reads(check)))
        if own not in columns and any(isinstance(check.fits, dict) for check in wanted):
            columns.append(own)
        markers = {name: _markers(layer, name) for name in columns}
        # The object ID of a joined row or of a query layer may lead to no record, a text file has none,
        # and that of a person is private.
        numbered = not (layer["joined"] or layer["_query"] or layer.get("_personal_number")) and getattr(arcpy.Describe(view), "hasOID", True)
        with arcpy.da.SearchCursor(view, ["OID@", *columns] if numbered else columns) as cursor:
            rows = _every(cursor, cancelled)
            rows = _screened(rows, people) if numbered else rows
            checks.run(wanted, columns, rows if numbered else ((None, *row) for row in rows), own, markers)
    if people:
        for check in wanted:
            check.ids = []


def check_rules(sources, layers, cancelled=lambda: False):
    """Read each layer once more and find the records that break a rule. Call it after the links are known."""
    items = {item.longName: item for item in sources}
    hidden = {layer["name"] for layer in layers if layer["filtered"] or layer["joined"] or layer["_query"]}
    for layer in layers:
        structure = layer["_schema"]
        layer["rule_checks"] = checks.plan(structure, layer, hidden)
        wanted = [check for check in layer["rule_checks"] if not check.reason]
        while wanted:
            try:
                _read_records(items[layer["name"]], layer, wanted, cancelled)
                break
            except (SelectionError, ArithmeticError, AttributeError, TypeError, ValueError, *source_errors()):
                if cancelled():
                    raise Cancelled() from None
                # A shape that cannot be read must not cost the rules about the fields.
                rest = [check for check in wanted if check.field != checks.SHAPE]
                for check in wanted:
                    check.stop("" if check in rest and len(rest) < len(wanted) else checks.FAILED)
                wanted = rest if len(rest) < len(wanted) else []
        if cancelled():
            raise Cancelled()
        if any(check.reason and check.reason != checks.PERSONAL for check in layer["rule_checks"]):
            layer["notes"].append(mdgen.RULES_NOT_CHECKED)
