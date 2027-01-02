# SPDX-License-Identifier: Apache-2.0
"""Decide which fields may show their values.

A name of a person can stand under any field name, so a field shows its values only when every word of its name, its
alias and its meaning is in the short list below. Everything else shows how many values it has and not what they are.
"""
import hashlib
import json
import re

from . import arabic, context, fieldrules, meanings, words

_CALENDAR = frozenset(("Date", "DateOnly", "TimestampOffset"))
_NUMBERS = frozenset(("SmallInteger", "Integer", "BigInteger", "Single", "Double"))
# What a text, a number or a date must hold.
# Load and pressure are not here: the Arabic words also mean pregnancy and blood pressure.
_KINDS = frozenset("""
    accuracy algorithm category class classification condition datum direction kind landform landuse level material method
    quality reliability rock setting severity shape species status subcategory subclass subtype surface texture type unit
    use vegetation zone zoning""".split())
_PLACES = frozenset("""
    administrative city country county district emirate governorate municipality neighborhood neighbourhood province region state suburb town
    village""".split())
_MEASURES = frozenset("""
    altitude area capacity circumference coordinate density depth diameter discharge distance easting elevation energy flow
    footprint gradient height latitude length longitude magnitude northing perimeter population radius rainfall setback
    slope speed spread thickness voltage volume width""".split())
_CLOCK = frozenset("year month day hour minute second quarter".split())
_EVENTS = frozenset("""
    addition apply approval audit capture census closing completed completion constructed construction create created
    creation demolition design earthquake edit edited effect entry eruption expires expiry flood inspected inspection installation
    installed loading maintenance measured measurement modification modified observation observed opening period publication
    published record recorded release report revised revision sample sampled sampling statistics survey surveyed update updated
    verified version""".split())
# What a record can be about. None of these is a person or tells something about one.
_THINGS = frozenset("""
    attribute basin bay beach bin block boundary bridge building bus cable canal chamber channel college cover crop culvert
    dam data dataset ditch drain drainage establishment facility feature fence field floor forest frontage geometry grass
    ground habitat harbor hazard heritage house hydrant image infrastructure intersection island lake lamp land lane lawn
    layer light line location manhole map mine monument mountain ocean outlet parcel park parking path pavement permit pipe
    pipeline plot point pole polygon pond port pump quarry railway reservoir river road rock roof route sea segment sensor
    sewer shade shelf shore sidewalk site soil spring station stop storey stream street structure tank toilet tower
    track traffic transformer tree trench tunnel unit utility valve volcano walkway wall water watershed wave weather well
    wetland wind""".split())
_SMALL = frozenset("""
    a about above actual an annual arabic arc arcgis as at attached average base below boundary build built calculated
    ceases centimeters classified cm code count current date datetime degrees dominant effective electricity end english
    epicenter estimated feet first flood for from front ft geographic geological gis government gregorian ground ha hectares
    height highest hijri horizontal identifier in inches initial international is kilometers km kph kv kw kwh last latest
    level lifespan local long lower lowest m mag main major maximum mean median meters metres miles minimum minor mm mph
    municipal name national net new no number of old on operational or original osm pave per percent physical
    positional primary private public rear row secondary sewage shape side special square start stored sub takes tectonic
    the this time to total unified unique until upper utc valid vertical volcanic was whether with within x y yes z""".split())
_KNOWN = _KINDS | _PLACES | _MEASURES | _CLOCK | _EVENTS | _THINGS | _SMALL
# A label with one of these can hold two things: house / street / district. Name village does too.
_TWO_THINGS = re.compile(r"[/\\,;:|&+(]|\s[-\u2013\u2014]\s|\b(?:or|and)\b|^name(?! of\b)", re.I)
# The word lists leave out these short words, and each says something about a person.
_ENGLISH = words.FIRST | words.OFTEN | words.THREE | words.OTHER | words.RARE | frozenset("age bmi boy dad fee hiv kid kin man men mom pay son".split())
_YES_NO = ({"yes", "no"}, {"true", "false"}, {"y", "n"}, {"t", "f"}, {"\u0646\u0639\u0645", "\u0644\u0627"})
_SYSTEM = "Row number assigned by ArcGIS"
FEATURES, PLACES = _THINGS, _PLACES
_BY_ARCGIS = ", calculated by ArcGIS"
# ArcGIS keeps the names of the editors beside every kind of data, and an organization publishes data.
_KEEPERS = re.compile(r"(?:last)?(?:creator|editor)(?:name)?|(?:last)?(?:created|edited|modified|updated)(?:by|user|byuser)(?:name)?|createdus|lastedite|editorus|creatorus|(?:data|feature)owner(?:en|ar)?|ownerof(?:the)?(?:data|feature)")
# These words say that a hidden address or telephone belongs to an organization.
_OFFICE = frozenset("agency business company office organization website".split())
_REACHED = frozenset("address email fax number phone telephone".split())
_LINKING = frozenset("name of the owning for data feature".split())


# These say that a row is about a person or about something that a person did.
_ONLY_PEOPLE = frozenset("by gender marital nationality religion salary sex".split())
# These meanings were written for a field with the same name in another map.
BORROWED = ("other map", "shared defaults")
# None of these can open the values of a field. A model decides nothing about values, also when the author accepts its words.
AI_BASIS = "AI suggestion, accepted by the author"
_BORROWED = (*BORROWED, AI_BASIS)
# Someone wrote these meanings. The others come from the name and the alias.
_TOLD = (*_BORROWED, "author", "source metadata")


def _words(text):
    found = re.findall(r"[^\W\d_\u00b2\u00b3]+", re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text or "").casefold())
    return [next((one for one in (re.sub("ies$", "y", word), word[:-1]) if word.endswith("s") and one in _KNOWN), word) for word in found]


def only_harmless_words(text, others=frozenset()):
    return set(_words(text)) <= _KNOWN - {"name"} | others


def _readable(label):
    """Return the words of an alias in English, or None when it cannot be read."""
    if arabic.is_arabic(label):
        read = arabic.Label(label).meaning()
        return _words(read) if read else None
    expanded = meanings._expand(meanings._tokens(label))
    return _words(" ".join(expanded[0]) if expanded else label)


def _spelled_out(label):
    """Say whether every word stands in the label itself. A short form can mean two things: prov is a province or a provider."""
    compact = "".join(meanings._tokens(label))
    return arabic.is_arabic(label) or all(word in compact or word == "name" and "nm" in compact for word in _readable(label) or ())


def _harmless(meaning, kind):
    """Say whether a meaning has only known words and is about something that a field of this type can show."""
    found = set(_words(meaning.removesuffix(_BY_ARCGIS)))
    if not found or not _KNOWN.issuperset(found):
        return False
    if kind in _CALENDAR:
        # An identifier that expires is a card or a passport.
        return "identifier" not in found and bool(found & _EVENTS or not found & (_KINDS | _MEASURES | _PLACES | _THINGS))
    if found & {"name", "identifier"} or found & {"number", "no"} and not re.match(r"(?:\w+ )?number of (?!the )(?:\w+ )?\w+s\b", meaning.casefold()):
        # The name of a district is a place. The name or the number of anything else can lead to a person.
        # Number of permits is a count, and number of permit is the number on it.
        return bool(found & _PLACES) and found <= _PLACES | _SMALL and not _TWO_THINGS.search(meaning)
    if kind in _NUMBERS:
        return bool(found & (_KINDS | _MEASURES | _PLACES | _CLOCK)) or "number" in found
    # The first part says what a text is. A location in a village, a status update, directions and conditions are free text.
    head = re.split(r" (?:at|for|from|in|inside|of|on|to|where|with|within) ", meaning.casefold())[0]
    *first, last = re.findall(r"[^\W\d_]+", head) or [""]
    if _TWO_THINGS.search(meaning) or last in _PLACES and (_THINGS | _PLACES | _KINDS).intersection(_words(" ".join(first))):
        return False
    return last in _KINDS | _PLACES and not _EVENTS.intersection(_words(head))


def _bare(name):
    """Return the name of a field without the table that a join puts before it."""
    return name.rpartition(".")[2]


def _known(field, meaning):
    name, alias = _bare(field["name"]), field.get("alias") or ""
    plain = not alias or alias.casefold() == field["name"].casefold()
    if meaning in (_SYSTEM, fieldrules.EARLIER_NUMBER) and field["type"] in _NUMBERS | {"OID"} and (plain or alias.isascii()):
        return all(isinstance(value, int) and value < 100_000_000 for value in field.get("range") or ())
    if field.get("_unread") or not _harmless(meaning, field["type"]):
        return False
    if field["type"] == "String" and not _spelled_out(name if plain else alias):
        return False
    labels = [set(_readable(name) or _words(name))]
    # A name is often cut or joined, so an unknown word passes there. An ordinary English one says something else.
    if any(word not in _KNOWN and (not word.isascii() or word in _ENGLISH) for word in labels[0]):
        return False
    if "name" in _words(meaning):
        # The meaning has explained whose name it is.
        labels[0].discard("name")
    if not plain:
        if arabic.is_arabic(alias) and arabic.Label(alias).meaning_for(frozenset(labels[0].union(_words(name)))) is None:
            # The alias has two readings and the name settles none of them: data of the geologist, or geological data.
            return False
        labels.append(set(_readable(alias) or ()))
        if not labels[1] or not labels[1] <= _KNOWN:
            return False
    # A label that says only "name" or "number" can stand over anything, and the name of anything but a place can be a person.
    return not any("name" in found and not found & _PLACES or found <= _SMALL and found & {"number", "code", "identifier"} for found in labels)


def _is_yes_no(field, meaning):
    seen = [value for value, _ in field.get("values") or ()] or (field.get("range") or () if (field.get("distinct") or 9) <= 2 else ())
    said = {str(value).strip().casefold().removesuffix(".0") for value in seen}
    return len(said) == 2 and any(said <= pair for pair in _YES_NO) or (
        bool(said) and (meaning.startswith(("Whether ", "Is ", "Has ")) or meaning.endswith("(yes or no)")) and said <= {"0", "1"}.union(*_YES_NO))


def _is_office(found):
    return bool(_KEEPERS.fullmatch("".join(found)) or _OFFICE.intersection(found) and _OFFICE | _REACHED | _LINKING >= set(found))


def _shows_person(field, meaning, basis):
    found, alias = _words(_bare(field["name"])), field.get("alias") or ""
    labels = [found, *([_readable(alias) or ()] if alias.casefold() != field["name"].casefold() and alias else ()),
              *([_words(meaning)] if basis in _TOLD else ())]
    if all(map(_is_office, labels)):
        return False
    # What was done by someone is about that person, also when no rule has flagged the field.
    # In a meaning, "by" counts only at the end, as in "Found by": "width by planning" is about no person.
    # A reading that was refused as a meaning can still say that the field is about a person.
    readings = (meaning, *field.get("_refused", ()))
    said = {*found, *_words(field.get("alias"))}
    for reading in readings:
        said |= {*_words(reading)} - {"by"} | {*_words(reading)[-1:]}
    return bool(field.get("personal") or said & _ONLY_PEOPLE) or any(map(context.defines_person, readings))


def _is_for_people(table):
    """Say whether a table is named for people: Employees 31.12.2025, employees.csv, hr.Employees_Copy or the same word in Arabic."""
    table = re.sub("^(?:copy|list) of ", "", table, flags=re.I)
    name = re.sub(r"\.(?:csv|txt|xlsx?|dbf|shp)$", "", table, flags=re.I).rpartition(".")[2]
    if arabic.is_arabic(table):
        # The last word counts, as in List of the employees. The plural has two endings, and the word lists hold one.
        last = (re.findall(r"[^\W\d_]+", table) or [""])[-1]
        name = arabic.Label(re.sub("\u0648\u0646$", "\u064a\u0646", last)).meaning() or ""
    return context.lists_people(table) or context.lists_people(name) or context.lists_people(name.partition("_")[0])


def ticket(field):
    """Return what a tick of the author stands for. Another type or alias needs a new tick."""
    text = json.dumps([field["type"], field.get("alias") or field["name"]], ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:16]


def withhold(layer, meaning_of, allowed=None, rule_of=None):
    """Take the values out of every field that is not known to be harmless.

    meaning_of returns the final meaning of a field and where it comes from.
    allowed maps field names to the ticket of a tick that the author gave.
    rule_of returns what the rules alone say. A model cannot hide that a table is about people.
    """
    allowed = allowed or {}

    def about_someone(field):
        text, basis = meaning_of(field)
        return _shows_person(field, text, basis) or basis == AI_BASIS and rule_of is not None and _shows_person(field, *rule_of(field))
    # A join puts the name of its table before each field, as in Employees.STATUS.
    tables = {layer["name"].rpartition("\\")[2], *(field["name"].rpartition(".")[0] for field in layer["fields"])}
    # A number that looks like the number of a person closes the fields beside it too.
    about_people = layer.get("_personal_number") or any(field.get("_lookalike") for field in layer["fields"]) or any(map(_is_for_people, tables)) or any(map(about_someone, layer["fields"]))
    for field in layer["fields"]:
        field.pop("_refused", None)
    for field in layer["fields"]:
        if field.get("_lookalike"):
            # The scan kept none of its values, so neither a list of harmless words nor a tick can show one.
            field["values_withheld"] = True
            for key in ("range", "values", "stats", "longest"):
                field.pop(key, None)
            continue
        if field.get("personal") is not False or allowed.get(field["name"]) == ticket(field):
            continue
        (meaning, basis), codes = meaning_of(field), field.get("codes")
        if basis in _BORROWED:
            meaning = ""
        if codes:
            # The source publishes its own codes, but a value outside them can be anything.
            field["codes"] = [code for code in codes if code["label"] is not None]
            labels = {str(code["label"]) for code in field["codes"]}
            if field.get("values"):
                field["values"] = [pair for pair in field["values"] if str(pair[0]) in labels]
        elif not field.get("codes_omitted") and (not about_people and _known(field, meaning) or _is_yes_no(field, meaning)):
            continue
        else:
            if any(field.get(key) for key in ("range", "values", "stats")) or field["type"] == "String" and field.get("filled"):
                field["values_withheld"] = True
            field.pop("values", None)
        field.pop("range", None)
        field.pop("longest", None)
        unique = (field.pop("stats", None) or {}).get("unique")
        if unique is not None:
            field["stats"] = {"unique": unique}
