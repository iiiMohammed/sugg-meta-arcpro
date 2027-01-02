# SPDX-License-Identifier: Apache-2.0
"""ArcGIS Pro forms for authoring map, feature layer and table metadata. Only the optional second tool can contact a service."""

import hashlib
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
from urllib.parse import unquote, urlsplit
from uuid import uuid4

import arcpy

TOOL_VERSION = "0.3.0"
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
        from metadata_author import ai, arabic, checks, context, exposure, fieldrules, glossary, mdgen, meanings, missing, people, profile, readers, shapes, standards, words
        for helper in (arabic, glossary, words, meanings, context, missing, people, checks, shapes):
            importlib.reload(helper)
        return tuple(importlib.reload(helper) for helper in (fieldrules, exposure, mdgen, profile, readers, standards, ai))
    finally:
        sys.path.pop(0)
        if separate:
            for key in list(sys.modules):
                if key.split(".")[0] == package:
                    del sys.modules[key]
            sys.modules.update(previous)


fieldrules, exposure, mdgen, profile, readers, standards, ai = _helpers()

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
_STANDARD_LABELS = {
    "dataset_page": standards.PAGE,
    "published": standards.PUBLISHED + " (YYYY-MM-DD)",
    "version": "Version of the data",
}
# A list or a range of values exists only for these types.
_LISTED = mdgen.NUMERIC | {"String", "Date", "DateOnly", "TimeOnly", "TimestampOffset"}
_REQUIRED = {"title_en", "purpose_en", "owner", "update_frequency", "classification", "topic_category"}
_CHOICES = {
    "update_frequency": mdgen.FREQUENCIES,
    "classification": mdgen.CLASSIFICATIONS,
    "topic_category": mdgen.TOPICS,
    "licence_id": fieldrules.LICENCES,
    "ai_use": mdgen.AI_USE,
}


_BOXES = ("prohibit_copying", "standard_files")
_CONTRADICTION = "The standard licence lets anyone copy the data. Enter your own terms instead, or untick the box."


class _Problem(Exception):
    """Only messages defined by the tool may be passed to the user."""


def current():
    return arcpy.mp.ArcGISProject("CURRENT")


def _safe_identifier(value):
    if not value or mdgen.looks_personal(value) or mdgen.CREDENTIAL.search(value):
        raise _Problem("Remove sensitive text from map, layer and field names.")


def _targets(files, parameters):
    """Return the files that this run writes, in the order of their documents."""
    def ticked(key):
        # The second tool has neither box.
        return key in parameters and parameters[key].value

    return files[:2] + (files[2:4] if ticked("standard_files") else ()) + (files[4:] if ticked("rule_checks") else ())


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
    files = tuple(directory / (name + ending)
                  for ending in (".json", ".profile.json", ".dcat-ap.jsonld", ".croissant.jsonld", ".checks.csv"))
    if directory.is_dir():
        expected = {f.name.casefold(): f.name for f in (*_targets(files, parameters), _suggestions_file(files[0]))}
        if any(p.name != expected.get(p.name.casefold(), p.name) for p in directory.iterdir()):
            raise _Problem("An output name differs from an existing file only in capitalization.")
    return candidates[0], files


def _hides_private(text):
    """Check a published address or file name as written and behind its percent signs, layer by layer."""
    path, mark, query = text.partition("?")
    for form in {text, path + mark + query.replace("+", " ")}:
        for _ in range(6):
            # An escape stands for one character. Its own digits must not join the digits beside it.
            shown = re.sub("%[0-9A-Fa-f]{2}", "x", form)
            # "Basic services.csv" is a name. A login after this word mixes capitals, small letters and digits.
            shown = re.sub(r"\b([Bb]asic)\s+(?=[A-Z]?[a-z]{2,}(?![A-Za-z0-9+=]))", r"\1-", shown, flags=re.ASCII)
            # In +33+6+12 only the first plus belongs to the number. The others stand for spaces.
            if mdgen.looks_personal(shown) or mdgen.contains_private_number(
                    re.sub(r"(?<!\d)(?:\+|0)\d*(?:\+\d+)+", lambda found: found[0][0] + found[0][1:].replace("+", " "), shown)):
                return True
            plain = unquote(form)
            if plain == form:
                break
            form = plain
        else:
            return True
    return False


def _text(value, key=""):
    if not isinstance(value, str):
        raise _Problem("Expected text in the answers or field descriptions.")
    value = value.strip()
    if (_hides_private(value) if key in ("dataset_page", "download") else
            mdgen.CREDENTIAL.search(value) or mdgen.contains_private_number(value)
            or (key != "contact" and mdgen.looks_personal(value))):
        raise _Problem("Remove credentials, signed links and private values from the form or defaults.")
    if key == "keywords_en":
        value = value.replace("\u060c", ",")
    if key in ("dataset_page", "download") and not value.isascii():
        raise _Problem("Paste the dataset page and download addresses in their encoded form, with % signs or xn--.")
    if mdgen.non_english_script(value):
        raise _Problem("Use English for all answers and field descriptions.")
    if value and key in _CHOICES and value not in _CHOICES[key]:
        raise _Problem("Choose a listed value for " + _LABELS[key] + ".")
    if key == "published" and value:
        try:
            if date.fromisoformat(value).isoformat() != value:
                raise ValueError
        except ValueError:
            raise _Problem("Enter the publication date as YYYY-MM-DD.") from None
    if key in ("source_url", "dataset_page", "download") and value:
        try:
            link = urlsplit(value)
            # Earlier versions saved any source address, so only the new ones get the stricter check.
            if key != "source_url" and (re.search(r"[\x00-\x1f\x7f]", value) or not re.fullmatch(
                    r"[\w.-]+(?::\d+)?|\[[\da-fA-F:.]+\](?::\d+)?", link.netloc)):
                raise ValueError
        except ValueError:
            raise _Problem("Enter public HTTP or HTTPS addresses without credentials.") from None
        if link.scheme not in {"http", "https"} or not link.hostname or link.username is not None:
            raise _Problem("Enter public HTTP or HTTPS addresses without credentials.")
    return value


def _validate(doc):
    if not isinstance(doc, dict) or not isinstance(doc.get("fields", {}), dict):
        raise _Problem("Check the JSON structure of the defaults and saved answers.")
    result = {}
    for key in (*_LABELS, *_STANDARD_LABELS):
        if key not in doc or doc[key] is None:
            continue
        value = doc[key]
        if key == "version" and type(value) in (int, float):
            value = str(value)
        if key == "keywords_en":
            if isinstance(value, list):
                value = ", ".join(_text(part) for part in value)
            result[key] = [word.strip() for word in _text(value, key).replace("\u060c", ",").split(",") if word.strip()]
        else:
            result[key] = _text(value, key)
    for key in _BOXES:
        if doc.get(key) is not None:
            if not isinstance(doc[key], bool):
                raise _Problem("Check the JSON structure of the defaults and saved answers.")
            result[key] = doc[key]
    addresses = doc.get("downloads")
    if addresses is not None:
        if not isinstance(addresses, dict):
            raise _Problem("Check the JSON structure of the defaults and saved answers.")
        for layer in addresses:
            _safe_identifier(layer)
        addresses = {layer: _text(address, "download") for layer, address in addresses.items()}
        result["downloads"] = {layer: address for layer, address in addresses.items() if address}
    ticks = doc.get("shown_values")
    if ticks is not None:
        if not isinstance(ticks, dict) or not all(isinstance(ticket, str) and re.fullmatch("[0-9a-f]{16}", ticket) for ticket in ticks.values()):
            raise _Problem("Check the JSON structure of the defaults and saved answers.")
        for key in ticks:
            _safe_identifier(key)
        result["shown_values"] = dict(ticks)
    accepted = doc.get("ai_meanings")
    if accepted is not None:
        if not isinstance(accepted, dict):
            raise _Problem("Check the JSON structure of the defaults and saved answers.")
        for key in accepted:
            _safe_identifier(key)
        result["ai_meanings"] = {key: _text(text) for key, text in accepted.items()}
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


def _ticked_by_default(path, key):
    value = False
    for file in (ORG_DEFAULTS, path.parent / "defaults.json"):
        value = _read(file).get(key, value)
    return value


def _load(path):
    """Return form values and the separate glossary used for proposals."""
    defaults = {"ai_use": mdgen.AI_USE_DEFAULT}
    glossary = {}
    for file in (ORG_DEFAULTS, path.parent / "defaults.json", path):
        entry = _read(file)
        if file != path:
            glossary.update((k.casefold(), dict(v, basis="shared defaults")) for k, v in entry.pop("fields").items())
            # Only the author of this map can allow the values of its fields or accept a suggestion.
            entry.pop("shown_values", None)
            entry.pop("ai_meanings", None)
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
            doc = _read(other)
            # A suggestion was accepted for one map only.
            accepted = doc.get("ai_meanings", {})
            entries = {key: entry for key, entry in doc["fields"].items() if entry["meaning_en"] != accepted.get(key)}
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
        structure = readers.layer_schema(item)
        columns = structure.columns
        names = frozenset(col[0].casefold() for col in columns)
        administrative = fieldrules.is_cod_ab(names)
        table = mdgen.table_of([col[0] for col in columns], item.longName)
        definitions = readers.definitions(item)
        # Without rows, the profile says which names, aliases and code labels show a person.
        private = {field["name"]: field["personal"] for field in mdgen.profile([(name, alias, kind, labels) for name, alias, kind, labels in columns], ())}
        for name, alias, kind, labels in columns:
            _safe_identifier(name)
            definition, texts = definitions.get(name.casefold(), ("", ""))
            proposal = mdgen.suggestion(name, alias, kind, administrative, mdgen.shared_answer(glossary, name, structure.own),
                                        names, table, definition) or {}
            # A readable field name is shown in the result, but the author still has to explain it.
            explained = proposal.get("basis") != mdgen.meanings.READABLE
            result[item.longName, name] = {
                "meaning_en": (proposal.get("meaning") or "") if explained else "",
                "personal": private[name] or mdgen.suggests_person(name, alias, proposal, table, texts),
                "told": proposal.get("basis") in exposure.BORROWED, "alias": alias, "type": kind,
                "unit": proposal.get("unit") or "",
                "takes_unit": bool(proposal.get("unit")) or (not proposal.get("role") and not table.without_unit(name)
                              and fieldrules.takes_unit(name, alias, kind, bool(labels), names)),
                "label": f"{alias or name} ({kind})", "ticket": exposure.ticket({"name": name, "alias": alias, "type": kind}), "listed": kind in _LISTED,
            }
    return result


def _names_person(field, edit):
    """Say whether the meaning that the author typed makes this a personal field."""
    meaning = edit.get("meaning_en", "")
    return mdgen.personal_name(field, meaning) or mdgen.context.defines_person(meaning)


def _ticks(proposals, saved, written):
    """List the fields that can show values, with the ticks that still fit the field."""
    return [[layer, field, proposal["label"], saved.get(layer + "/" + field) == proposal["ticket"]]
            for (layer, field), proposal in proposals.items() if proposal["listed"] and not proposal["personal"]
            and not _names_person(field, written.get(layer + "/" + field) or {})]


def _shown(params, proposals, sensitive):
    """Return the ticks of the author, by layer and field. A field that is flagged as personal has none."""
    ticks = {}
    for layer, field, label, ticked in params["shown_values"].values or []:
        if (layer, field) not in proposals:
            raise _Problem("Refresh the field tables and keep the original layer and field names.")
        # The form stays open while the map changes, so the tick must be for the alias and type that the author saw.
        if ticked in (True, "true", "True") and label == proposals[layer, field]["label"] and layer + "/" + field not in sensitive:
            ticks[layer + "/" + field] = proposals[layer, field]["ticket"]
    return ticks


def _suggestions_file(answers):
    # Not a .json file, because the answers for other maps in the folder are found by that ending.
    return answers.with_suffix(".suggestions")


def _offered(proposals, path):
    """Return the saved AI suggestions that still fit their field. A personal field has none."""
    saved = ai.load(_suggestions_file(path))["suggestions"]
    return {key: saved[key]["meaning"] for (layer, field), proposal in proposals.items()
            if (key := layer + "/" + field) in saved and saved[key]["ticket"] == proposal["ticket"] and not proposal["personal"]}


def _offers(proposals, offered, written):
    """List the suggestions for the form, without those for a field that the author has explained."""
    return [[layer, field, offered[key], False] for (layer, field), proposal in proposals.items()
            if (key := layer + "/" + field) in offered and not proposal["told"] and not (written.get(key) or {}).get("meaning_en")
            and offered[key].casefold() != proposal["meaning_en"].casefold()]


def _accept(params, answers, offered, saved, found):
    """Take the suggestions that the author ticked, and record their origin. A meaning that the author typed stays.

    saved holds the answers of the last run. A text that was accepted then counts until the author rewrites it.
    found holds every text that a model suggested for each field, also one that no longer fits or that a later answer replaced.
    """
    accepted = saved.get("ai_meanings", {})
    rows = params["ai_suggestions"].values or []
    written = {key for key, entry in saved.get("fields", {}).items() if entry["meaning_en"]}
    taken = dict(accepted)
    for layer, field, text in params["fields"].values or []:
        # A shared default can say the same now. What the author accepted for this map stays in its answers.
        if text and accepted.get(layer + "/" + field) == text:
            answers["fields"].setdefault(layer + "/" + field, {"meaning_en": "", "unit": ""})["meaning_en"] = text
    for layer, field, text, ticked in rows:
        if ticked not in (True, "true", "True"):
            continue
        key = layer + "/" + field
        if offered.get(key) != text:
            raise _Problem("Refresh the field tables. An AI suggestion no longer fits its field.")
        entry = answers["fields"].setdefault(key, {"meaning_en": "", "unit": ""})
        if entry["meaning_en"] in ("", text) and key in written and not saved["fields"][key]["meaning_en"] == text == accepted.get(key):
            raise _Problem("Refresh the field tables. A field with a ticked suggestion has a newer meaning in the saved answers.")
        entry["meaning_en"] = entry["meaning_en"] or _text(text)
        taken[key] = text
    # An old form can hold an accepted text that the saved answers have lost. As a text of the author it could open values,
    # so the words of a suggestion count as the author's own only when the form shows it without a tick or the saved answers say so.
    taken = {key: text for key, text in taken.items() if answers["fields"].get(key, {}).get("meaning_en") == text}
    listed = {(layer + "/" + field, text) for layer, field, text, _ in rows}
    for key, texts in found.items():
        text = answers["fields"].get(key, {}).get("meaning_en")
        if key in taken or (key, text) in listed or text not in texts:
            continue
        if key not in written:
            taken[key] = text
        elif saved["fields"][key]["meaning_en"] != text:
            raise _Problem("Refresh the field tables. The words of an AI suggestion would replace a newer meaning in the saved answers. "
                           "To use them, clear that meaning, run, and tick the suggestion.")
    if taken:
        answers["ai_meanings"] = taken


def _ticked_text(params):
    """Warn beside the table as soon as a field is ticked. The values are not read before the run."""
    ticked = [f"{field} in {layer} ({label})" for layer, field, label, mark in params["shown_values"].values or []
              if mark in (True, "true", "True")]
    return (f"The metadata will show values of {', '.join(ticked)}. The tool cannot tell whether they name people. "
            "Read the values first, and remove the tick if they do.") if ticked else ""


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


def _answers(params, proposals, offered=None, saved=None, found=None):
    raw = {key: params[key].valueAsText or "" for key in (*_LABELS, *_STANDARD_LABELS)}
    raw["ai_use"] = raw["ai_use"] or mdgen.AI_USE_DEFAULT
    answers = {k: v for k, v in _validate(raw).items() if k == "fields" or v}
    for key in _BOXES:
        answers[key] = bool(params[key].value)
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
    _accept(params, answers, offered or {}, saved or {}, found or {})
    for (layer, field), proposal in proposals.items():
        key = layer + "/" + field
        edit = answers["fields"].get(key, {})
        if proposal["personal"] or _names_person(field, edit):
            sensitive.add(key)
    return answers, sensitive


def _downloads(params, items, outputs):
    """Return the address of each layer's download and, for a ticked box, the facts of the file on this computer."""
    known = {item.longName for item in items}
    ticked = bool(params["standard_files"].value)
    result = {}
    rows = params["downloads"].values or []
    if ticked and (len({row[0] for row in rows}) < len(rows) or any(row[0] not in known for row in rows)):
        raise _Problem("Refresh the download table and keep the original layer names, once each.")
    for layer, address, path in rows:
        entry = {}
        address = _text(str(address or ""), "download")
        if address:
            entry["url"] = address
        if path and str(path).strip() and ticked:
            try:
                if Path(str(path).strip()).resolve() in [file.resolve() for file in outputs]:
                    raise _Problem("Choose the exported data as a download file, not a file that this tool writes.")
                entry.update(standards.fingerprint(str(path).strip(), _checkpoint))
            except (OSError, ValueError):
                raise _Problem("Choose download files that exist and can be read.") from None
            if _hides_private(entry["file"]):
                raise _Problem("Rename the download file. Its name looks private.")
        if entry and layer in known:
            result[layer] = entry
    return result


def _is_own(file):
    test = readers.checks.is_own if file.suffix == ".csv" else standards.is_own
    try:
        return test(file.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        return False


def _check_owned(files):
    """Stop before replacing or removing a file that this tool did not write."""
    for file in files:
        if file.exists() and not _is_own(file):
            kinds = ".checks.csv file" if file.suffix == ".csv" else ".dcat-ap.jsonld or .croissant.jsonld file"
            raise _Problem(f"Close or move the {kinds}. It cannot be read, or this tool did not write it.")


def _standard_files(answers, doc, downloads):
    """Build both records, and the notes and warnings to show once the files are saved."""
    notes, warnings = [], []
    if not standards.theme(answers["topic_category"]):
        notes.append("No EU theme clearly fits the topic category, so the DCAT-AP file has none.")
    if not any("url" in entry for entry in downloads.values()):
        warnings.append("The DCAT-AP file has no download address, and so no place for the licence and terms of use.")
    if layers := standards.impossible_extents(doc):
        warnings.append(f"The DCAT-AP file leaves out an extent that crosses the date line or is not on the globe: {_names(layers)}.")
    if any(_ADDRESS.search(layer["name"]) for layer in doc["layers"]):
        warnings.append("A layer name looks like a path or an address. The new files can show it, so check them.")
    absent = standards.missing_for_croissant(answers, doc, downloads)
    if absent:
        wanted = {}
        for label, layer in absent:
            wanted.setdefault(label, []).extend([layer] if layer else [])
        parts = [label + (" for " + _names(layers) if layers else "") for label, layers in wanted.items()]
        warnings.append("There is no Croissant file. One from an earlier run does not stay. "
                        "Still needed under Standard files: " + "; ".join(parts) + ".")
        return (standards.dcat_ap(answers, doc, downloads), None), notes, warnings
    notes.append("The checksums belong to the files that you chose. Upload exactly those files.")
    if dropped := standards.dropped_links(doc, downloads):
        warnings.append(f"Links between tables that the Croissant file gives in words only: {dropped}. "
                        "They would stop its official reader.")
    records = standards.dcat_ap(answers, doc, downloads), standards.croissant(answers, doc, downloads)
    return records, notes, warnings


def _rule_report(layers):
    """Say what the check of the rules found, and what it did not check."""
    found = [(layer["name"], check) for layer in layers for check in layer["rule_checks"]]
    done = [check for _, check in found if not check.reason]
    broken = [check for check in done if check.records]
    skipped = [layer for layer, check in found if check.reason and check.reason != readers.checks.PERSONAL]
    unread = [layer["name"] for layer in layers if mdgen.DOMAINS_UNREAD in layer["notes"]]
    notes, warnings = [], []
    for suggested, text in ((False, "Values that break a domain, a subtype or the order of two dates"),
                            (True, "Records to check for links, keys, repeated features and positions")):
        count = sum(check.records for check in broken if (check.rule in readers.checks.SUGGESTED) == suggested)
        if count:
            warnings.append(f"{text}: {count:,}.")
    if any(check.ids for check in broken):
        notes.append("The .checks.csv file in the metadata folder lists the records.")
    if done and not broken:
        notes.append(f"No record breaks the {len(done)} rules that were checked.")
    if not found and not unread:
        notes.append("The tool found no rule to check in this map.")
    if any(check.records > len(check.ids) for check in broken):
        warnings.append(f"The list holds at most {readers.checks.MAX_LISTED:,} records for each rule, and none for joined layers, "
                        "query layers and layers whose record number is missing or personal. The counts are complete.")
    if skipped or unread:
        warnings.append(f"Some rules were not checked in {_names(list(dict.fromkeys(skipped + unread)))}. "
                        "The saved profile gives the reasons.")
    if private := sum(check.reason == readers.checks.PERSONAL for _, check in found):
        notes.append(f"Rules of personal fields that were not checked: {private}.")
    return notes, warnings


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
    """Keep original bytes until every file and the project are updated. A document of None removes its file."""
    _checkpoint()
    directory = files[0].parent
    directory.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".metadata_", dir=directory))
    replaced = []
    keep_stage = False
    try:
        pending = []
        for target, document in zip(files, documents):
            new = None
            if document is not None:
                new = stage / target.name
                # Excel reads names in other scripts only behind this mark.
                new.write_bytes(document.encode("utf-8-sig") if isinstance(document, str)
                                else profile.dumps(document).encode("utf-8"))
            elif not target.exists():
                continue
            old = None
            if target.exists():
                old = stage / (target.name + ".backup")
                shutil.copyfile(target, old)
            pending.append((new, target, old))
        for new, target, old in pending:
            _checkpoint()
            if new is None:
                target.unlink()
            else:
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
    if empty := mdgen.missing_meanings(answers, layers):
        warn(f"No meaning yet: {mdgen.some(empty)}. Review the field table.")
    if repeated := mdgen.repeated_names(answers, layers):
        messages.addMessage(f"The meaning only repeats the field name: {mdgen.some(repeated)}. Review the field table.")
    if any(field.get("personal") for layer in layers for field in layer["fields"]):
        warn("Personal fields detected. Sensitive values hidden from the profile and metadata.")
    if chosen := [f"{layer['name']}/{name}" for layer in layers for name in mdgen.chosen(answers, layer)]:
        warn(f"Values are shown because you ticked these fields: {', '.join(chosen)}. "
             "The tool cannot tell whether they name people. Read them before you share the metadata.")
    if closed := [f"{layer['name']}/{field['name']}" for layer in layers for field in layer["fields"]
                  if field.get("_lookalike") and f"{layer['name']}/{field['name']}" in answers.get("shown_values", {})]:
        warn(f"Values stay hidden although you ticked these fields: {', '.join(closed)}. Some look like the number of a person.")
    if withheld := sum(bool(field.get("values_withheld") and not field.get("_lookalike")) for layer in layers for field in layer["fields"]):
        messages.addMessage(f"Values not shown for {withheld} fields, because they can hold personal data. "
                            "To show them, tick the fields under Fields.")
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
        self.tools = [SuggestMetadata, SuggestMeanings]


# The error and the warning of each folder and map in the form. ArcGIS can use a new tool object for every call,
# so a value kept on the tool object would be lost before updateMessages.
_findings = {}

# What each form wrote last, by the state that it opened with, so that a form is not stopped by its own answers.
_written = {}


def _digest(content):
    return hashlib.sha256(content).hexdigest()


def _state(path):
    return _digest(path.read_bytes()) if path.exists() else "none"


def _check_state(opened, path):
    """Stop an old form from replacing newer answers. A script that did not open the form has no state."""
    if opened and _written.get(opened, opened.partition(" ")[2]) != _state(path):
        raise _Problem("The saved answers changed, or the toolbox was refreshed, after this form was opened. Copy what you typed and open the tool again.")


def _place():
    """Return the first two entries of both forms: the folder and the map."""
    folder = _parameter("output_folder", "Output folder", "DEFolder", True)
    names = []
    try:
        project = current()
        folder.value = project.homeFolder
        names = [item.name for item in project.listMaps()]
    except (RuntimeError, OSError, AttributeError):
        # Pro can inspect the toolbox before a project has opened.
        pass
    return [folder, _parameter("map", "Map", required=True, options=names)]


def _refresh_place(parameters):
    """Update the list of maps. Return False when no project is open."""
    try:
        project = current()
        parameters[1].filter.list = [item.name for item in project.listMaps()]
        if not parameters[0].value and not parameters[0].altered:
            parameters[0].value = project.homeFolder
    except (RuntimeError, OSError, AttributeError):
        return False
    return True


def _form_key(parameters):
    return parameters[0].valueAsText, parameters[1].valueAsText


class SuggestMetadata:
    def __init__(self):
        self.label = "Suggest Metadata"
        self.description = "Review field meanings and write metadata for a map, its layers and tables."

    def getParameterInfo(self):
        params = _place()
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
        ticked = _parameter("standard_files", "Also write DCAT-AP and Croissant files", "GPBoolean")
        ticked.value = False
        extra = [ticked, *(_parameter(key, label) for key, label in _STANDARD_LABELS.items())]
        table = _parameter("downloads", standards.DOWNLOADS, "GPValueTable")
        table.columns = [["GPString", "Layer", "ReadOnly"], ["GPString", standards.ADDRESS], ["DEFile", standards.FILE]]
        extra.append(table)
        for p in extra:
            p.category = "Standard files"
        rules = _parameter("rule_checks", "List records that break a rule", "GPBoolean")
        rules.category = "Options"
        rules.value = False
        shown = _parameter("shown_values", "Show the values of these fields", "GPValueTable")
        shown.category = "Fields"
        shown.columns = [["GPString", "Layer", "ReadOnly"], ["GPString", "Field", "ReadOnly"], ["GPString", "Alias and type", "ReadOnly"], ["GPBoolean", "Show values"]]
        offers = _parameter("ai_suggestions", "AI suggestions, not reviewed", "GPValueTable")
        offers.category = "Fields"
        offers.columns = [["GPString", "Layer", "ReadOnly"], ["GPString", "Field", "ReadOnly"], ["GPString", "Suggestion", "ReadOnly"], ["GPBoolean", "Use"]]
        # Derived entries are not shown. It holds the state of the saved answers that this form shows.
        opened = arcpy.Parameter(name="opened", displayName="State of the saved answers in the form", datatype="GPString",
                                 direction="Output", parameterType="Derived")
        return [*params, tables[1], copying, *extra, rules, shown, offers, opened]

    def updateParameters(self, parameters):
        if not _refresh_place(parameters):
            return
        if all(p.hasBeenValidated for p in parameters[:2]):
            return
        params = {p.name: p for p in parameters}
        problem = coverage = ""
        opened = None
        values = {}
        rows = [], []
        ticks = []
        offers = []
        addresses = []
        if all(p.valueAsText for p in parameters[:2]):
            try:
                m, files = _resolve(params)
                state = _state(files[0])
                defaults, glossary = _load(files[0])
                with readers.preserve_table_selections(m) as tables:
                    items = _sources(m, tables)
                    coverage = _coverage(m, items)
                    proposals = _proposals(items, glossary)
                rows = _rows(proposals, defaults["fields"])
                offers = _offers(proposals, _offered(proposals, files[0]), defaults["fields"])
                ticks = _ticks(proposals, defaults.get("shown_values", {}), defaults["fields"])
                values = defaults
                saved = defaults.get("downloads", {})
                addresses = [[item.longName, saved.get(item.longName, ""), ""] for item in items]
                opened = f"{uuid4().hex} {state}"
            except _Problem as error:
                problem = str(error)
            except Exception:  # noqa: BLE001 - provider diagnostics can include connection details
                problem = "Check access to the map, selections and metadata folder."
        _findings.clear()
        _findings[_form_key(parameters)] = problem, coverage
        for key in (*_LABELS, *_STANDARD_LABELS):
            value = values.get(key)
            if key == "keywords_en":
                value = ", ".join(value or [])
            if key == "ai_use":
                value = value or mdgen.AI_USE_DEFAULT
            params[key].value = value or None
        for key in _BOXES:
            params[key].value = values.get(key, False)
        params["downloads"].values = addresses
        params["fields"].values, params["units"].values = rows
        params["shown_values"].values = ticks
        params["ai_suggestions"].values = offers
        params["opened"].value = opened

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
        if ticked := _ticked_text(params):
            params["shown_values"].setWarningMessage(ticked)

    def execute(self, parameters, messages):
        params = {p.name: p for p in parameters}
        project_started = False
        try:
            with _session():
                _checkpoint()
                m, files = _resolve(params)
                if m.metadata.isReadOnly:
                    raise _Problem("The map metadata cannot be edited.")
                saved, glossary = _load(files[0])
                opened = params["opened"].valueAsText
                _check_state(opened, files[0])
                with readers.preserve_table_selections(m) as tables:
                    items = _sources(m, tables)
                    if coverage := _coverage(m, items):
                        messages.addWarningMessage(coverage)
                    if any(t.getSelectionSet() is not None for t in tables if hasattr(t, "getSelectionSet")):
                        messages.addWarningMessage("Confirm table selections before editing other records.")
                    proposals = _proposals(items, glossary)
                    found, taken = _offered(proposals, files[0]), saved.get("ai_meanings", {})
                    # A person can have explained the field in the shared defaults or another map since the form was opened.
                    offered = {layer + "/" + field: text for (layer, field), proposal in proposals.items()
                               if (text := found.get(layer + "/" + field)) and (not proposal["told"] or taken.get(layer + "/" + field) == text)}
                    answers, sensitive = _answers(params, proposals, offered, saved, ai.words(ai.load(_suggestions_file(files[0]))))
                    ticks = _shown(params, proposals, sensitive)
                    if ticks:
                        answers["shown_values"] = ticks
                    for key in _BOXES:
                        if not answers[key] and not _ticked_by_default(files[0], key):
                            # A saved false would silence a rule that the organization adds later.
                            del answers[key]
                    downloads = _downloads(params, items, files)
                    addresses = {layer: entry["url"] for layer, entry in downloads.items() if "url" in entry}
                    if addresses:
                        answers["downloads"] = addresses
                    _checkpoint()
                    layers = readers.profile_layers(
                        m, progress=_progress, cancelled=_cancelled, sources=items, sensitive=sensitive,
                        stats=bool(params["statistics"].value), geometry_check=bool(params["geometry_check"].value),
                    )
                    ruled = bool(params["rule_checks"].value)
                    mdgen.suggest_fields(layers, glossary, keep=ruled, shown={
                        item.longName: {field: proposal["ticket"] for (layer, field), proposal in proposals.items()
                                        if layer == item.longName and layer + "/" + field in ticks} for item in items}, answers=answers)
                    arcpy.SetProgressorLabel("Comparing fields with the map")
                    readers.compare_shapes(items, layers, answers, _cancelled)
                    if ruled:
                        arcpy.SetProgressorLabel("Checking the records against the rules")
                        readers.check_rules(items, layers, _cancelled)
                    profile.add_changes(layers, m.name, _last_run(files[1]))
                    doc = profile.profile_doc(m.name, layers, source_ids(m, items),
                                              TOOL_VERSION, date.today(), answers)
                    documents, notes, warnings = [answers, doc], [], []
                    if answers.get("standard_files"):
                        _check_owned(files[2:4])
                        records, notes, warnings = _standard_files(answers, doc, downloads)
                        documents += records
                    elif any(_is_own(file) for file in files[2:4]):
                        warnings.append("The DCAT-AP or Croissant file from an earlier run was not updated.")
                    if ruled:
                        _check_owned(files[4:])
                        documents.append(readers.checks.listing(layers))
                        found = _rule_report(layers)
                        notes += found[0]
                        warnings += found[1]
                    elif _is_own(files[4]):
                        warnings.append("The list of records that break a rule is from an earlier run and was not updated.")
                    _check_state(opened, files[0])
                    with _publish(_targets(files, params), documents):
                        _checkpoint()
                        project_started = True
                        skipped = write_metadata(m, answers, layers, items)
                    if opened:
                        _written[opened] = _digest(profile.dumps(answers).encode("utf-8"))
            for text in warnings:
                messages.addWarningMessage(text)
            for text in notes:
                messages.addMessage(text)
            _review(messages, answers, layers, skipped)
        except readers.Cancelled:
            messages.addWarningMessage("Cancelled. Previous outputs retained.")
        except Exception as error:  # noqa: BLE001 - expose only tool-authored messages in Pro
            if project_started or isinstance(error, _RecoveryNeeded):
                detail = "The run was interrupted. Please verify the saved files, project metadata and selections."
            else:
                reason = str(error) if isinstance(error, _Problem) else (
                    "Check the data sources, selections, defaults and folder permissions."
                )
                detail = "Metadata not changed. " + reason
            messages.addErrorMessage(detail)
            raise arcpy.ExecuteError(detail) from None


def _found_personal(path):
    """List the fields that the last run flagged as personal, also from their values."""
    if not path.exists():
        return set()
    try:
        return {(layer["name"], field["name"]) for layer in json.loads(_last_run(path))["layers"] for field in layer["fields"] if field.get("personal") is not False}
    except (ValueError, LookupError, TypeError, AttributeError, RecursionError):
        raise _Problem("The saved profile cannot be read, and it says which fields are personal. Run Suggest Metadata first.") from None


def _to_send(items, proposals, written, named, personal=frozenset()):
    """Return what would be sent for each layer, with the field behind each id. Count the fields that are left out."""
    tables, left = [], 0
    for number, item in enumerate(items, 1):
        fields = []
        for (layer, field), proposal in proposals.items():
            if layer != item.longName:
                continue
            edit = written.get(layer + "/" + field) or {}
            if proposal["personal"] or (layer, field) in personal or proposal["told"] or edit.get("meaning_en") or _names_person(field, edit):
                left += 1
            else:
                fields.append((field, proposal["alias"], proposal["type"]))
        found = ai.table(item.longName, fields, number, named)
        left += len(fields) - (len(found[1]) if found else 0)
        if found:
            tables.append((item.longName, *found))
    return tables, left


def _save_suggestions(target, listed, suggestions, earlier):
    """Replace the file of suggestions in one step."""
    target.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps({"format": ai.FORMAT, "listed": listed, "suggestions": suggestions, "earlier": earlier}, ensure_ascii=False, indent=2)
    handle, new = tempfile.mkstemp(prefix=".metadata_", dir=target.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            file.write(text)
        os.replace(new, target)
    except BaseException:
        Path(new).unlink(missing_ok=True)
        raise


class SuggestMeanings:
    def __init__(self):
        self.label = "Suggest Meanings with AI"
        self.description = ("Experimental and optional. Ask a language model for field meanings. The first run sends nothing and shows the list. "
                            "Names, aliases and types are sent only after you tick it, and values never.")

    def getParameterInfo(self):
        named = _parameter("layer_names", "Include the names of the layers", "GPBoolean")
        named.value = True
        send = _parameter("send", "Send this list", "GPBoolean")
        send.value = False
        return [*_place(), _parameter("address", "Address of the service", required=True), _parameter("model", "Model", required=True),
                _parameter("token", "Token, not saved", "GPStringHidden"), named, send]

    def updateParameters(self, parameters):
        _refresh_place(parameters)

    def updateMessages(self, parameters):
        params = {p.name: p for p in parameters}
        for key, check in (("address", ai.address), ("model", ai.model_name)):
            if text := params[key].valueAsText:
                try:
                    check(text)
                except ai.Refused as error:
                    params[key].setErrorMessage(str(error))

    def execute(self, parameters, messages):
        params = {p.name: p for p in parameters}
        try:
            with _session():
                _checkpoint()
                m, files = _resolve(params)
                url = ai.address(params["address"].valueAsText)
                token = ai.token_text(params["token"].valueAsText)
                model = ai.model_name(params["model"].valueAsText, token)
                target = _suggestions_file(files[0])
                if target.exists() and not ai.is_own(target):
                    raise _Problem("Close or move the .suggestions file. It cannot be read, or this tool did not write it.")
                defaults, glossary = _load(files[0])
                with readers.preserve_table_selections(m) as tables:
                    items = _sources(m, tables)
                    proposals = _proposals(items, glossary)
                listing, left = _to_send(items, proposals, defaults["fields"], bool(params["layer_names"].value),
                                         _found_personal(files[1]))
                if left:
                    messages.addMessage(f"Left out: {left} fields that are personal, have a meaning from a person, or hold something private in the name or alias.")
                if not listing:
                    raise _Problem("No field is left to ask about.")
                saved = ai.load(target)
                listed = ai.digest(url, model, [content for _, content, _ in listing])
                _checkpoint()
                if not params["send"].value or saved["listed"] != listed:
                    self._show(listing, bool(params["send"].value), messages)
                    _save_suggestions(target, listed, saved["suggestions"], saved["earlier"])
                    return
                found = dict(saved["suggestions"])
                count = 0
                for position, (layer, content, known) in enumerate(listing, 1):
                    _checkpoint()
                    arcpy.SetProgressorLabel(f"Asking about table {position} of {len(listing)}")
                    texts = ai.read_answer(ai.ask(url, model, token, content, _checkpoint), known, token)
                    for field in known.values():
                        found.pop(layer + "/" + field, None)
                        if field in texts:
                            found[layer + "/" + field] = {"meaning": texts[field], "ticket": proposals[layer, field]["ticket"]}
                            count += 1
                _checkpoint()
                # An open form can still hold words that this answer replaces.
                _save_suggestions(target, listed, found, {key: sorted(texts) for key, texts in ai.words(saved).items()})
            asked = sum(len(known) for _, _, known in listing)
            messages.addMessage(f"Saved {count} suggestions for {asked} fields. Open Suggest Metadata, read them under Fields and tick the ones to use.")
        except readers.Cancelled:
            messages.addWarningMessage("Cancelled. No suggestion was saved.")
        except Exception as error:  # noqa: BLE001 - expose only tool-authored messages in Pro
            detail = "No suggestion was saved. " + (str(error) if isinstance(error, (_Problem, ai.Refused)) else
                                                    "Check the data sources, selections, defaults and folder permissions.")
            messages.addErrorMessage(detail)
            raise arcpy.ExecuteError(detail) from None

    @staticmethod
    def _show(listing, ticked, messages):
        if ticked:
            messages.addWarningMessage("Nothing was sent, because the list, the address or the model is not the one that you saw before.")
        messages.addMessage("Nothing was sent. This is the whole text that would be sent, one request for each table:")
        messages.addMessage("Instructions: " + ai.INSTRUCTIONS)
        for _, content, _ in listing:
            messages.addMessage(content)
        messages.addMessage("Read the names. To send them, tick Send this list and run again.")
