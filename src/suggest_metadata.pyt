# SPDX-License-Identifier: Apache-2.0
"""ArcGIS Pro form for authoring map, feature layer and table metadata offline."""

import importlib
import json
import os
import re
import shutil
import sys
import tempfile
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

import arcpy

TOOL_VERSION = "0.1.0"
_ROOT = Path(__file__).resolve().parent
ORG_DEFAULTS = _ROOT.parent / "config" / "metadata-defaults.json"


def _helpers():
    """Load this installation even when another toolbox is open in Pro."""
    package = "metadata_author"
    previous = {k: v for k, v in sys.modules.copy().items() if k.split(".")[0] == package}
    origin = getattr(previous.get(package), "__file__", None)
    separate = previous and (not origin or Path(origin).resolve().parent != _ROOT / package)
    if separate:
        for key in previous:
            del sys.modules[key]
    sys.path.insert(0, str(_ROOT))
    try:
        from metadata_author import fieldrules, glossary, mdgen, meanings, missing, profile, readers, shapes
        for helper in (glossary, meanings, missing, shapes):
            importlib.reload(helper)
        return tuple(importlib.reload(helper) for helper in (fieldrules, mdgen, profile, readers))
    finally:
        sys.path.pop(0)
        if separate:
            for key in list(sys.modules):
                if key.split(".")[0] == package:
                    del sys.modules[key]
            sys.modules.update(previous)


fieldrules, mdgen, profile, readers = _helpers()

_LABELS = {
    "title_en": "Title",
    "purpose_en": "What the data is and what it is for",
    "owner": "Owner",
    "update_frequency": "Update frequency",
    "classification": "Classification",
    "topic_category": "Topic category",
    "licence_id": "Standard licence",
    "licence": "Licence and terms of use",
    "area_en": "Area covered",
    "source": "Data source",
    "source_url": "Source URL",
    "edition": "Edition",
    "lineage": "Processing history",
    "contact": "Public team contact",
    "limitations": "Limitations",
    "ai_use": "AI use",
    "keywords_en": "Keywords (comma separated)",
}
_REQUIRED = {"title_en", "purpose_en", "owner", "update_frequency", "classification", "topic_category"}
_CHOICES = {
    "update_frequency": mdgen.FREQUENCIES,
    "classification": mdgen.CLASSIFICATIONS,
    "topic_category": mdgen.TOPICS,
    "licence_id": fieldrules.LICENCES,
    "ai_use": mdgen.AI_USE,
}


_CONTRADICTION = "The standard licence lets anyone copy the data. Enter your own terms instead, or untick the box."


class _Problem(Exception):
    """Only messages defined by the tool may be passed to the user."""


def current():
    return arcpy.mp.ArcGISProject("CURRENT")


def _safe_identifier(value):
    if not value or mdgen.looks_personal(value) or mdgen.CREDENTIAL.search(value):
        raise _Problem("Remove sensitive text from map, layer and field names.")


def _resolve(parameters):
    name = parameters["map"].valueAsText
    folder = parameters["output_folder"].valueAsText
    if not folder or not name:
        raise _Problem("Select a map and an output folder.")
    if not Path(folder).is_dir():
        raise _Problem("Choose an existing folder.")
    key = name.casefold()
    if (key == "defaults" or key.endswith(".profile") or name.endswith((".", " "))
            or re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
            or re.fullmatch(r"(?:con(?:in\$|out\$)?|prn|aux|nul|(?:com|lpt)[1-9\u00b9\u00b2\u00b3])", key.partition(".")[0].rstrip())):
        raise _Problem("Rename the map using a valid file name. Defaults and the .profile suffix are reserved.")
    _safe_identifier(name)
    project = current()
    if getattr(project, "isReadOnly", False):
        raise _Problem("Open a writable project copy before editing metadata.")
    candidates = [item for item in project.listMaps() if item.name.casefold() == key]
    if len(candidates) != 1 or candidates[0].name != name:
        raise _Problem("Select a map with a unique name, including differences in capitalization.")
    directory = Path(folder) / "metadata"
    files = (directory / (name + ".json"), directory / (name + ".profile.json"))
    if directory.is_dir():
        expected = {f.name.casefold(): f.name for f in files}
        if any(p.name != expected.get(p.name.casefold(), p.name) for p in directory.iterdir()):
            raise _Problem("An output name differs from an existing file only in capitalization.")
    return candidates[0], files


def _text(value, key=""):
    if not isinstance(value, str):
        raise _Problem("Expected text in the answers or field descriptions.")
    value = value.strip()
    if (mdgen.CREDENTIAL.search(value) or mdgen.contains_private_number(value)
            or (key != "contact" and mdgen.looks_personal(value))):
        raise _Problem("Remove credentials, signed links and private values from the form or defaults.")
    if key == "keywords_en":
        value = value.replace("\u060c", ",")
    if mdgen.non_english_script(value):
        raise _Problem("Use English for all answers and field descriptions.")
    if value and key in _CHOICES and value not in _CHOICES[key]:
        raise _Problem("Choose a listed value for " + _LABELS[key] + ".")
    if key == "source_url" and value:
        link = urlsplit(value)
        if link.scheme not in {"http", "https"} or not link.hostname or link.username is not None:
            raise _Problem("Enter a public HTTP or HTTPS source URL without credentials.")
    return value


def _validate(doc):
    if not isinstance(doc, dict) or not isinstance(doc.get("fields", {}), dict):
        raise _Problem("Check the JSON structure of the defaults and saved answers.")
    result = {}
    for key in _LABELS:
        if key not in doc or doc[key] is None:
            continue
        value = doc[key]
        if key == "keywords_en":
            if isinstance(value, list):
                value = ", ".join(_text(part) for part in value)
            result[key] = [word.strip() for word in _text(value, key).replace("\u060c", ",").split(",") if word.strip()]
        else:
            result[key] = _text(value, key)
    if doc.get("prohibit_copying") is not None:
        if not isinstance(doc["prohibit_copying"], bool):
            raise _Problem("Check the JSON structure of the defaults and saved answers.")
        result["prohibit_copying"] = doc["prohibit_copying"]
    if result.get("licence") and result.get("licence_id"):
        raise _Problem("Choose one standard licence or supply custom terms.")
    result["fields"] = {}
    for key, entry in doc.get("fields", {}).items():
        if not isinstance(entry, dict):
            raise _Problem("Check the field entries in the defaults and saved answers.")
        _safe_identifier(key)
        result["fields"][key] = {k: _text(entry.get(k, "")) for k in ("meaning_en", "unit")}
    return result


def _read(path):
    if not path.exists():
        return {"fields": {}}
    try:
        return _validate(json.loads(path.read_text(encoding="utf-8-sig")))
    except (ValueError, OSError, RecursionError):
        raise _Problem("Check that the defaults and saved answers contain readable JSON.") from None


def _last_run(path):
    """Return the profile of the last run as text, or nothing when there is none to compare."""
    try:
        return path.read_text(encoding="utf-8-sig")
    except (OSError, ValueError):
        return ""


def _prohibited_by_default(path):
    value = False
    for file in (ORG_DEFAULTS, path.parent / "defaults.json"):
        value = _read(file).get("prohibit_copying", value)
    return value


def _load(path):
    """Return form values and the separate glossary used for proposals."""
    defaults = {"ai_use": mdgen.AI_USE_DEFAULT}
    glossary = {}
    for file in (ORG_DEFAULTS, path.parent / "defaults.json", path):
        entry = _read(file)
        if file != path:
            glossary.update((k.casefold(), dict(v, basis="shared defaults")) for k, v in entry.pop("fields").items())
        # An unticked box must win over a ticked one in the shared defaults.
        entry = {k: v for k, v in entry.items() if k == "fields" or v or v is False}
        if entry.get("licence_id") or entry.get("licence"):
            defaults.pop("licence_id", None)
            defaults.pop("licence", None)
        defaults.update(entry)

    # A conflict among peer answers must not be settled by directory order.
    peers = {}
    for other in path.parent.glob("*.json"):
        filename = other.name.casefold()
        if other == path or filename.endswith(".profile.json") or filename == "defaults.json":
            continue
        try:
            entries = _read(other)["fields"]
        except _Problem:
            continue
        for full_name, entry in entries.items():
            bare = full_name.rpartition("/")[2].casefold()
            if entry["meaning_en"]:
                peers.setdefault(bare, set()).add((entry["meaning_en"], entry["unit"]))
    for bare, choices in peers.items():
        if len(choices) == 1:
            meaning, unit = choices.pop()
            glossary.setdefault(bare, {"meaning_en": meaning, "unit": unit})
    return defaults, glossary


def _sources(m, tables):
    items = list(readers.map_sources(m, tables))
    names = set()
    for item in items:
        _safe_identifier(item.longName)
        key = item.longName.casefold()
        if key in names:
            raise _Problem("Give every layer and table a unique full name.")
        names.add(key)
    return items


# A path, a web address, a network share, an IP address or a common form of host name. One backslash only separates groups.
# A picture file such as aerial.2025.tif is none of these.
_ADDRESS = re.compile(r"[/:]|\\\\|\d{1,3}(?:\.\d{1,3}){3}|\w\.(?:local|lan|internal|intranet|corp|home|com|net|org|gov|edu|[a-z]{2})(?![a-z])"
                      r"|\w\.[\w-]+\.(?!(?:tiff?|jpe?g|jp2|png|img|ecw|sid|dem|asc|vrt)\b)[a-z]{2,}", re.IGNORECASE)


def _names(names):
    """Name a few layers in a message. A name that looks private is only counted."""
    shown = [name for name in names if 0 < len(name) <= 128 and name.isprintable() and not _ADDRESS.search(name)
             and not mdgen.looks_personal(name) and not mdgen.CREDENTIAL.search(name)][:5]
    rest = len(names) - len(shown)
    return ", ".join(shown + ([f"{rest} more" if shown else str(rest)] if rest else []))


def _coverage(m, items):
    """Say which layers of the map the metadata will not describe."""
    try:
        imagery, others = readers.left_out(m)
    except Exception:  # noqa: BLE001 - this message is an extra and must never stop a run
        imagery, others = [], []
    parts = [f"{label}: {_names(names)}." for label, names in (("Imagery", imagery), ("Other layers", others)) if names]
    if parts:
        parts.insert(0, "Left out, because the tool describes only feature layers and tables.")
    if not items:
        parts.insert(0, "This map has no feature layer or table to describe.")
    return " ".join(parts)


def _proposals(items, glossary):
    result = {}
    for item in items:
        columns = list(readers.layer_fields(item))
        names = frozenset(col[0].casefold() for col in columns)
        administrative = fieldrules.is_cod_ab(names)
        table = mdgen.meanings.Table([col[0] for col in columns])
        for name, alias, kind, labels in columns:
            _safe_identifier(name)
            proposal = mdgen.suggestion(name, alias, kind, administrative, glossary.get(name.casefold()),
                                        names, table) or {}
            # A readable field name is shown in the result, but the author still has to explain it.
            explained = proposal.get("basis") != mdgen.meanings.READABLE
            result[item.longName, name] = {
                "meaning_en": (proposal.get("meaning") or "") if explained else "",
                "personal": mdgen.suggests_person(name, proposal, table),
                "unit": proposal.get("unit") or "",
                "takes_unit": bool(proposal.get("unit")) or (not proposal.get("role") and not table.without_unit(name)
                              and fieldrules.takes_unit(name, alias, kind, bool(labels), names)),
            }
    return result


def _rows(proposals, saved):
    """Return the meaning of every field, and the unit of each field that holds a measurement."""
    meanings, units = [], []
    for (layer, field), proposal in proposals.items():
        edit = saved.get(layer + "/" + field, {})
        meanings.append([layer, field, edit.get("meaning_en") or proposal["meaning_en"]])
        # ArcGIS cannot switch off one cell of a table, so other fields have no row at all.
        if proposal["takes_unit"] or edit.get("unit"):
            units.append([layer, field, edit.get("unit") or proposal["unit"]])
    return meanings, units


def _answers(params, proposals):
    raw = {key: params[key].valueAsText or "" for key in _LABELS}
    raw["ai_use"] = raw["ai_use"] or mdgen.AI_USE_DEFAULT
    answers = {k: v for k, v in _validate(raw).items() if k == "fields" or v}
    answers["prohibit_copying"] = bool(params["prohibit_copying"].value)
    if mdgen.check_answers(answers):
        raise _Problem("Complete all required entries, including a licence or terms of use.")
    if any(c in mdgen.TITLE_CHARACTERS for c in answers["title_en"]):
        raise _Problem("Remove symbols such as < $ + = ^ ~ | from the title. A portal item cannot use them.")
    sensitive = set()
    for table, k in (("fields", "meaning_en"), ("units", "unit")):
        for layer, field, value in params[table].values or []:
            key = layer, field
            if key not in proposals:
                raise _Problem("Refresh the field tables and keep the original layer and field names.")
            value = _text(value or "")
            if value and value != proposals[key][k]:
                answers["fields"].setdefault(layer + "/" + field, {"meaning_en": "", "unit": ""})[k] = value
    for (layer, field), proposal in proposals.items():
        key = layer + "/" + field
        edit = answers["fields"].get(key, {})
        if proposal["personal"] or mdgen.personal_name(field, edit.get("meaning_en", "")):
            sensitive.add(key)
    return answers, sensitive


def source_ids(m, sources=None):
    if sources is None:
        with readers.preserve_table_selections(m) as tables:
            return source_ids(m, _sources(m, tables))
    ids = {}
    for item in sources:
        try:
            cim = item.getDefinition("V3")
            key = "serviceLayerID" if getattr(item, "isFeatureLayer", False) else "serviceTableID"
            number = getattr(cim, key, None)
            ids[item.longName] = number if isinstance(number, int) and number >= 0 else None
        except (AttributeError, ValueError, *readers.source_errors()):
            ids[item.longName] = None
    return ids


def _apply(item, text, answers):
    metadata = item.metadata
    if metadata.isReadOnly:
        return False
    metadata.title = text["title"]
    metadata.summary = text["summary"]
    metadata.description = text["description"]
    metadata.tags = ", ".join(text["tags"])
    metadata.credits = mdgen.credits(answers)
    metadata.accessConstraints = mdgen.use_limitations(answers)
    item.metadata = metadata
    return True


def _apply_local(item, text, answers):
    """Change only project metadata. Undo an unsuccessful mode switch."""
    definition = item.getDefinition("V3")
    inherited = getattr(definition, "useSourceMetadata", False)
    written = False
    try:
        if inherited:
            definition.useSourceMetadata = False
            item.setDefinition(definition)
            if getattr(item.getDefinition("V3"), "useSourceMetadata", True):
                return False
        written = _apply(item, text, answers)
        return written
    finally:
        if inherited and not written:
            definition.useSourceMetadata = True
            item.setDefinition(definition)


def write_metadata(m, answers, layers, sources=None):
    if sources is None:
        with readers.preserve_table_selections(m) as tables:
            return write_metadata(m, answers, layers, _sources(m, tables))
    tags = mdgen.tags(answers, layers)
    text = {
        "title": answers["title_en"],
        "summary": mdgen.summary(answers, layers),
        "description": mdgen.description(answers, layers),
        "tags": tags,
    }
    if not _apply(m, text, answers):
        raise _Problem("The map metadata cannot be edited.")
    by_name = {record["name"]: record for record in layers}
    skipped = []
    for item in sources:
        layer = by_name[item.longName]
        details = mdgen.layer_text(answers, layer)
        try:
            if _apply_local(item, details, answers):
                continue
        except (AttributeError, ValueError, *readers.source_errors()):
            pass
        skipped.append(item.longName)
    return skipped


def _cancelled():
    return arcpy.env.isCancelled


def _checkpoint():
    if _cancelled():
        raise readers.Cancelled()


class _RecoveryNeeded(Exception):
    pass


@contextmanager
def _publish(files, documents):
    """Keep original bytes until both writes and the project update succeed."""
    _checkpoint()
    directory = files[0].parent
    directory.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".metadata_", dir=directory))
    replaced = []
    keep_stage = False
    try:
        pending = []
        for target, document in zip(files, documents):
            new = stage / target.name
            new.write_bytes(profile.dumps(document).encode("utf-8"))
            old = None
            if target.exists():
                old = stage / (target.name + ".backup")
                shutil.copyfile(target, old)
            pending.append((new, target, old))
        for new, target, old in pending:
            _checkpoint()
            os.replace(new, target)
            replaced.append((target, old))
            _checkpoint()
        yield
    except BaseException:
        for target, old in reversed(replaced):
            try:
                if old is None:
                    target.unlink()
                else:
                    os.replace(old, target)
            except OSError:
                keep_stage = True
        if keep_stage:
            raise _RecoveryNeeded() from None
        raise
    finally:
        if not keep_stage:
            shutil.rmtree(stage, ignore_errors=True)


@contextmanager
def _session():
    automatic = arcpy.env.autoCancelling
    arcpy.env.autoCancelling = False
    try:
        with arcpy.LogHistory(False), arcpy.LogMetadata(False):
            arcpy.SetProgressor("default", "Checking the map and form")
            yield
    finally:
        arcpy.env.autoCancelling = automatic
        arcpy.ResetProgressor()


def _progress(name, position):
    arcpy.SetProgressorLabel(f"Profiling the current item ({position:,} rows)")


def _review(messages, answers, layers, skipped):
    warn = messages.addWarningMessage
    if skipped:
        warn(f"{len(skipped)} items cannot be edited. Review project metadata permissions.")
    if any(c in mdgen.TITLE_CHARACTERS for layer in layers for c in layer["name"]):
        warn("A layer or table name has symbols that a portal item title cannot use, such as < $ + = ^ ~ |.")
    if mdgen.contradicts_licence(answers):
        warn(_CONTRADICTION)
    if mdgen.missing_meanings(answers, layers):
        warn("Some fields have no meaning yet. Review the field table.")
    if any(field.get("personal") for layer in layers for field in layer["fields"]):
        warn("Personal fields detected. Sensitive values hidden from the profile and metadata.")
    if any(layer.get("notes") for layer in layers):
        warn("Some checks, statistics or definitions were left out. Review the notes in the saved profile.")
    messages.addMessage("Saved the answers and profile in the metadata folder. Review and save the project.")


def _parameter(key, label, datatype="GPString", required=False, options=None):
    p = arcpy.Parameter(name=key, displayName=label, datatype=datatype, direction="Input",
                        parameterType="Required" if required else "Optional")
    if options is not None:
        p.filter.type = "ValueList"
        p.filter.list = list(options)
    return p


class Toolbox:
    def __init__(self):
        self.label = "Suggest Metadata for ArcGIS Pro"
        self.alias = "suggestmetadata"
        self.tools = [SuggestMetadata]


# The error and the warning of each folder and map in the form. ArcGIS can use a new tool object for every call,
# so a value kept on the tool object would be lost before updateMessages.
_findings = {}


def _form_key(parameters):
    return parameters[0].valueAsText, parameters[1].valueAsText


class SuggestMetadata:
    def __init__(self):
        self.label = "Suggest Metadata"
        self.description = "Review field meanings and write metadata for a map, its layers and tables."

    def getParameterInfo(self):
        folder = _parameter("output_folder", "Output folder", "DEFolder", True)
        names = []
        try:
            project = current()
            folder.value = project.homeFolder
            names = [item.name for item in project.listMaps()]
        except (RuntimeError, OSError, AttributeError):
            # Pro can inspect the toolbox before a project has opened.
            pass
        params = [folder, _parameter("map", "Map", required=True, options=names)]
        for key, label in _LABELS.items():
            p = _parameter(key, label, required=key in _REQUIRED, options=_CHOICES.get(key))
            if key == "ai_use":
                p.value = mdgen.AI_USE_DEFAULT
            if key not in _REQUIRED and key not in ("licence_id", "licence"):
                p.category = "More about the data"
            params.append(p)

        tables = []
        for key, label, column in (("fields", "Field meanings", "Meaning"),
                                   ("units", "Units of measured fields", "Unit")):
            table = _parameter(key, label, "GPValueTable")
            table.category = "Fields"
            table.columns = [["GPString", "Layer", "ReadOnly"], ["GPString", "Field", "ReadOnly"], ["GPString", column]]
            tables.append(table)
        params.append(tables[0])
        for key, label, default in (("statistics", "Include additional field statistics", True),
                                    ("geometry_check", "Check geometry", False)):
            p = _parameter(key, label, "GPBoolean")
            p.category = "Options"
            p.value = default
            params.append(p)
        # Last, so that scripts passing the earlier parameters by position still work.
        copying = _parameter("prohibit_copying", "Prohibit scraping and copying", "GPBoolean")
        copying.value = False
        return [*params, tables[1], copying]

    def updateParameters(self, parameters):
        try:
            project = current()
            parameters[1].filter.list = [item.name for item in project.listMaps()]
            if not parameters[0].value and not parameters[0].altered:
                parameters[0].value = project.homeFolder
        except (RuntimeError, OSError, AttributeError):
            return
        if all(p.hasBeenValidated for p in parameters[:2]):
            return
        params = {p.name: p for p in parameters}
        problem = coverage = ""
        values = {}
        rows = [], []
        if all(p.valueAsText for p in parameters[:2]):
            try:
                m, files = _resolve(params)
                defaults, glossary = _load(files[0])
                with readers.preserve_table_selections(m) as tables:
                    items = _sources(m, tables)
                    coverage = _coverage(m, items)
                    proposals = _proposals(items, glossary)
                rows = _rows(proposals, defaults["fields"])
                values = defaults
            except _Problem as error:
                problem = str(error)
            except Exception:  # noqa: BLE001 - provider diagnostics can include connection details
                problem = "Check access to the map, selections and metadata folder."
        _findings.clear()
        _findings[_form_key(parameters)] = problem, coverage
        for key in _LABELS:
            value = values.get(key)
            if key == "keywords_en":
                value = ", ".join(value or [])
            if key == "ai_use":
                value = value or mdgen.AI_USE_DEFAULT
            params[key].value = value or None
        params["prohibit_copying"].value = values.get("prohibit_copying", False)
        params["fields"].values, params["units"].values = rows

    def updateMessages(self, parameters):
        problem, coverage = _findings.get(_form_key(parameters), ("", ""))
        if problem:
            parameters[1].setErrorMessage(problem)
        elif coverage:
            parameters[1].setWarningMessage(coverage)
        params = {p.name: p for p in parameters}
        chosen = {"prohibit_copying": bool(params["prohibit_copying"].value), "licence_id": params["licence_id"].valueAsText}
        if mdgen.contradicts_licence(chosen):
            params["prohibit_copying"].setWarningMessage(_CONTRADICTION)

    def execute(self, parameters, messages):
        params = {p.name: p for p in parameters}
        project_started = False
        try:
            with _session():
                _checkpoint()
                m, files = _resolve(params)
                if m.metadata.isReadOnly:
                    raise _Problem("The map metadata cannot be edited.")
                _, glossary = _load(files[0])
                with readers.preserve_table_selections(m) as tables:
                    items = _sources(m, tables)
                    if coverage := _coverage(m, items):
                        messages.addWarningMessage(coverage)
                    if any(t.getSelectionSet() is not None for t in tables if hasattr(t, "getSelectionSet")):
                        messages.addWarningMessage("Confirm table selections before editing other records.")
                    answers, sensitive = _answers(params, _proposals(items, glossary))
                    if not answers["prohibit_copying"] and not _prohibited_by_default(files[0]):
                        # A saved false would silence a rule that the organization adds later.
                        del answers["prohibit_copying"]
                    _checkpoint()
                    layers = readers.profile_layers(
                        m, progress=_progress, cancelled=_cancelled, sources=items, sensitive=sensitive,
                        stats=bool(params["statistics"].value), geometry_check=bool(params["geometry_check"].value),
                    )
                    mdgen.suggest_fields(layers, glossary)
                    arcpy.SetProgressorLabel("Comparing fields with the map")
                    readers.compare_shapes(items, layers, answers, _cancelled)
                    profile.add_changes(layers, m.name, _last_run(files[1]))
                    doc = profile.profile_doc(m.name, layers, source_ids(m, items),
                                              TOOL_VERSION, date.today(), answers)
                    with _publish(files, (answers, doc)):
                        _checkpoint()
                        project_started = True
                        skipped = write_metadata(m, answers, layers, items)
            _review(messages, answers, layers, skipped)
        except readers.Cancelled:
            messages.addWarningMessage("Cancelled. Previous outputs retained.")
        except Exception as error:  # noqa: BLE001 - expose only tool-authored messages in Pro
            if project_started or isinstance(error, _RecoveryNeeded):
                detail = "The run was interrupted. Please verify both JSON files, project metadata and selections."
            else:
                reason = str(error) if isinstance(error, _Problem) else (
                    "Check the data sources, selections, defaults and folder permissions."
                )
                detail = "Metadata not changed. " + reason
            messages.addErrorMessage(detail)
            raise arcpy.ExecuteError(detail) from None
