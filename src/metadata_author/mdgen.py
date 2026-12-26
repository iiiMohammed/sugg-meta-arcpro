# SPDX-License-Identifier: Apache-2.0
"""Build field inventories and English item descriptions from a stream of records."""

import functools
import math
import re
import unicodedata
from datetime import UTC, date, datetime, time
from decimal import Decimal
from html import escape

from . import fieldrules, glossary, meanings, missing, shapes

FREQUENCIES = (
    "Continual", "Daily", "Weekly", "Monthly", "Quarterly", "Annually", "As needed", "Not planned",
)
CLASSIFICATIONS = ("Public", "Restricted", "Confidential", "Secret")
TOPICS = (
    "farming", "biota", "boundaries", "climatologyMeteorologyAtmosphere",
    "economy", "elevation", "environment", "geoscientificInformation", "health",
    "imageryBaseMapsEarthCover", "intelligenceMilitary", "inlandWaters", "location",
    "oceans", "planningCadastre", "society", "structure", "transportation",
    "utilitiesCommunication", "extraTerrestrial", "disaster",
)
# Words people type into a portal search. A category without an entry is already a plain word.
_TOPIC_TAGS = {
    "climatologyMeteorologyAtmosphere": ("climatology", "meteorology", "atmosphere"),
    "geoscientificInformation": ("geoscience",), "imageryBaseMapsEarthCover": ("imagery", "base maps", "land cover"),
    "intelligenceMilitary": ("intelligence", "military"), "inlandWaters": ("inland waters",),
    "planningCadastre": ("planning", "cadastre"), "utilitiesCommunication": ("utilities", "communication"),
    "extraTerrestrial": ("extraterrestrial",),
}
# Esri does not accept these symbols in an item title. A portal also cuts plain text at "<".
TITLE_CHARACTERS = "<$+=^~\u00a2\u00a3\u00a4\u00a5|"
AI_USE = ("Allowed", "Not allowed", "Ask the owner")
AI_USE_DEFAULT = "Not allowed"
# A notice cannot stop anyone, so it claims no monitoring and no protection.
COPYING_NOTICE = ("Warning: scraping, bulk downloading, copying or redistributing this data is prohibited without written "
                  "permission from the owner. Unauthorized use may lead to loss of access.")
REQUIRED = (
    "title_en", "purpose_en", "owner", "update_frequency", "classification", "topic_category", "licence",
)
NUMERIC = frozenset(("SmallInteger", "Integer", "BigInteger", "Single", "Double"))
_CALENDAR = frozenset(("Date", "DateOnly", "TimestampOffset"))
MAX_TAGS = 20
MAX_DESCRIPTION = 60_000
_MAX_DISTINCT = 25
_MAX_LABEL = 100
MAX_CODES = 250
_SHOWN_CODES = 25
# Up to this many values get a line each.
_LISTED_LINES = 6

# The profile accepts these messages only, so provider text can never reach it.
STATISTICS_UNAVAILABLE = "Statistics were unavailable for some fields."
NUMERIC_SKIPPED = "Numeric field statistics skipped."
TEXT_SKIPPED = "Text field statistics skipped."
GEOMETRY_FAILED = "Geometry check failed."
DOMAINS_UNREAD = "Some domain or subtype definitions could not be read."
CODES_OMITTED = f"Code lists with more than {MAX_CODES} entries were left out."
SHAPES_NOT_COMPARED = "Some fields could not be compared with the shapes on the map."
NOTES = (STATISTICS_UNAVAILABLE, NUMERIC_SKIPPED, TEXT_SKIPPED, GEOMETRY_FAILED, DOMAINS_UNREAD, CODES_OMITTED,
         SHAPES_NOT_COMPARED)


def forbids_copying(answers):
    return answers.get("prohibit_copying") is True


def contradicts_licence(answers):
    """Every standard licence in the list lets anyone copy the data."""
    return forbids_copying(answers) and answers.get("licence_id") in fieldrules.LICENCES


def check_answers(answers):
    """List missing entries in form order. The two licence controls share a requirement."""
    missing = [key for key in REQUIRED if not (answers.get(key) or "").strip()]
    if "licence" in missing and answers.get("licence_id") in fieldrules.LICENCES:
        missing.remove("licence")
    return missing


def non_english_script(value):
    """Reject non-Latin letters in prose while allowing accents and units such as m²."""
    return any(c.isalpha() and "LATIN" not in unicodedata.name(c, "")
               for c in value or "" if not c.isascii())


# Inspect embedded values too. Do not limit the search to the first example
# or to the part of a long string that fits in a dictionary cell.
CREDENTIAL = re.compile(
    r"""\b(?:bearer|basic)\s+\S+"""
    r"""|(?<![a-z0-9])(?:(?:access|refresh|id|auth|security|session)[_-]?)?token["']?\s*[:=]"""
    r"""|(?<![a-z0-9])(?:api[_-]?key|client[_-]?secret|secret|password|passwd|pwd|"""
    r"""signature|sig|key|authorization|credential|x-amz-credential)["']?\s*[:=]"""
    r"""|\b[a-z][a-z0-9+.-]{0,31}://[^/?#\s]+@""",
    re.IGNORECASE,
)
_EMAIL = re.compile(r"[\w.!#$%&'*+/=?^{}~-]@[\w-]+(?:\.[\w-]+)+")
_GAP = r"[\s(),.\-\u060c\u066b\u066c\u061c\u200b-\u200f\u2010-\u2015\u202a-\u202e\u2066-\u2069\u2212]*"
_NUMBER = re.compile(
    rf"(?<!\d)(?:[12](?:{_GAP}\d){{9}}"
    rf"|(?:0|(?:0{_GAP}0{_GAP})?9{_GAP}6{_GAP}6){_GAP}[15](?:{_GAP}\d){{8}}"
    rf"|5(?:{_GAP}\d){{8}})(?!\d)"
    rf"|S{_GAP}A(?:{_GAP}\d){{22}}(?!\d)", re.IGNORECASE,
)
_DIGIT_TRANSLATION = str.maketrans(
    "\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669"
    "\u06f0\u06f1\u06f2\u06f3\u06f4\u06f5\u06f6\u06f7\u06f8\u06f9",
    "01234567890123456789",
)

# Coordinates, timestamps and GUIDs in text can hold the same count of digits as an identity number.
# Do not excuse one that continues as a loose group of digits.
_MEASURE_OR_DATE = re.compile(
    r"(?<![\d.])(?:(?:0|[1-9]\d?|1[0-7]\d|180)\.\d{4,}|(?<!\+)[1-9]\d{4,6}\.\d+)(?!\.?\d)(?![\s-]+\d+(?![\d.]))"
    r"|(?<![A-Za-z0-9])[A-Fa-f0-9]{8}(?:-[A-Fa-f0-9]{4}){3}-[A-Fa-f0-9]{12}(?![A-Za-z0-9])"
    r"|(?<!\d)(?:(?:19|20)\d\d([-.])(?:0[1-9]|1[0-2])\1(?:0[1-9]|[12]\d|3[01])"
    r"|(?:0[1-9]|[12]\d|3[01])([-.])(?:0[1-9]|1[0-2])\2(?:19|20)\d\d"
    r"|(?:19|20)\d\d(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])(?=[T\s]\d\d:))"
    r"(?:[T\s]+\d\d:\d\d(?::\d\d(?:\.\d+)?)?|(?!\.?\d|[\s-]+\d{1,2}(?!\d)))"
)
# International telephone numbers. A signed decimal such as a latitude is not one.
_PHONE_GAP = r"[\s().\-\u200b-\u200f\u2010-\u2015\u202a-\u202e\u2066-\u2069]*"
_FOREIGN_PHONE = re.compile(
    rf"(?<![\w+])(?:\+(?!\d{{1,3}}\.\d{{4,}}(?![.\d]|[\s-]+\d+(?![\d.]))){_PHONE_GAP}[1-9](?:{_PHONE_GAP}\d){{7,14}}"
    rf"|00{_PHONE_GAP}(?:96[0-8]|97[0-4])(?:{_PHONE_GAP}\d){{7,10}})(?!\d)"
)
# Total length by country. Saudi numbers are matched above without a checksum.
_IBAN_LENGTHS = {
    "AE": 23, "AT": 20, "BE": 16, "BG": 22, "BH": 22, "CH": 21, "CY": 28, "CZ": 24, "DE": 22, "DK": 18,
    "EG": 29, "ES": 24, "FI": 18, "FR": 27, "GB": 22, "GR": 27, "HR": 21, "HU": 28, "IE": 22, "IQ": 23,
    "IT": 27, "JO": 30, "KW": 30, "LB": 28, "LU": 20, "NL": 18, "NO": 15, "OM": 23, "PK": 24, "PL": 28,
    "PS": 29, "PT": 25, "QA": 29, "RO": 24, "SE": 24, "TN": 24, "TR": 26,
}
_IBAN_START = re.compile(r"\b[A-Za-z]{2}[\s-]?\d{2}(?=[\s-]?[A-Za-z0-9])")


def _contains_iban(value):
    """Require the country's length and a valid checksum so ordinary asset codes stay visible."""
    for match in _IBAN_START.finditer(value):
        account = re.sub(r"[\s-]", "", value[match.start():]).upper()
        account = account[:_IBAN_LENGTHS.get(account[:2], 0)]
        if len(account) != _IBAN_LENGTHS.get(account[:2]) or not re.fullmatch(r"[A-Z0-9]+", account):
            continue
        if int("".join(str(int(c, 36)) for c in account[4:] + account[:4])) % 97 == 1:
            return True
    return False


# Lowest numeric form after losing a domestic trunk prefix.
_MIN_PRIVATE_NUMBER = 100_000_000


def _has_number(text):
    return bool(_NUMBER.search(text) or ("+" in text or "00" in text) and _FOREIGN_PHONE.search(text))


def contains_private_number(value):
    """Detect identity, telephone and bank account numbers inside text."""
    if isinstance(value, (int, float, Decimal)):
        if isinstance(value, Decimal) and not value.is_finite():
            return False
        # A numeric column may have lost the domestic trunk prefix.
        return (_MIN_PRIVATE_NUMBER <= value < 200_000_000 or
                500_000_000 <= value < 600_000_000 or
                1_000_000_000 <= value < 3_000_000_000 or
                966_100_000_000 <= value < 966_200_000_000 or
                966_500_000_000 <= value < 966_600_000_000) and value % 1 == 0
    if not isinstance(value, str) or len(value) < 9:
        return False
    if not value.isascii():
        value = unicodedata.normalize("NFKC", value).translate(_DIGIT_TRANSLATION)
    if _has_number(value) and _has_number(_MEASURE_OR_DATE.sub("|", value)):
        return True
    return len(value) >= 15 and _contains_iban(value)


def looks_personal(value):
    if isinstance(value, str):
        if "@" in value and _EMAIL.search(value):
            return True
        if CREDENTIAL.search(value):
            return True
    return contains_private_number(value)


# Look at both tokenized and concatenated spellings. In particular, a bare
# "name" is often geographic, and dates in editor tracking are not usernames.
_PRIVATE_WORDS = frozenset({
    "address", "birthdate", "dob", "email", "phone", "telephone", "mobile", "cellphone", "fax", "contact",
    "employee", "patient", "username", "login", "creator", "editor", "password", "passwd", "passcode",
    "token", "credential", "iban", "passport", "iqama", "ssn", "owner", "individual", "applicant",
    "secret", "nid", "tel", "user", "addr", "birth", "surname", "fname", "lname", "nickname", "mob",
    "whatsapp", "msisdn",
})
_PRIVATE_LABELS = re.compile(
    r"(?:owner|person|full|family|first|last|given|employee|patient|applicant|customer|user|"
    r"subscriber|beneficiary|resident|citizen|staff|driver|contact)(?:name|id|number|no|code)"
    r"|national(?:identity|id)|identity(?:card|no|number)|dateofbirth|birthdate"
    r"|(?:mailing|home|street|postal|residential)address|email|mobile|phone|cell(?:no|number|num)"
    r"|(?:bank)?account(?:num|no|id)|(?:created|edited|modified|updated)(?:by|user)"
    r"|(?:rights|copyright)holder|apikey|clientsecret|(?:access|refresh|auth)token|password|passport|iqama|iban"
)
_ARABIC_LABELS = (
    "\u0633\u062c\u0644\u0645\u062f\u0646\u064a", "\u0627\u0644\u0633\u062c\u0644\u0627\u0644\u0645\u062f\u0646\u064a",
    "\u062c\u0648\u0627\u0632", "\u0628\u0631\u064a\u062f", "\u0645\u064a\u0644\u0627\u062f",
    "\u0627\u0633\u0645\u0627\u0644\u0645\u0648\u0627\u0637\u0646", "\u0627\u0644\u0627\u0633\u0645\u0627\u0644\u0643\u0627\u0645\u0644",
    "\u0627\u0633\u0645\u0627\u0644\u0634\u062e\u0635", "\u0627\u0633\u0645\u0627\u0644\u0645\u062a\u0642\u062f\u0645",
    "\u0627\u0644\u0645\u0627\u0644\u0643", "\u0647\u0648\u064a\u0629",
    "\u0627\u0642\u0627\u0645\u0629", "\u0627\u0644\u062d\u0633\u0627\u0628",
    "\u0639\u0646\u0648\u0627\u0646", "\u0627\u0644\u0645\u0648\u0638\u0641",
    "\u0627\u0644\u0645\u0631\u064a\u0636", "\u062c\u0648\u0627\u0644",
    "\u0647\u0627\u062a\u0641", "\u062a\u0644\u0641\u0648\u0646",
    "\u0627\u0644\u0645\u064a\u0644\u0627\u062f", "\u0627\u064a\u0628\u0627\u0646",
    "\u0628\u0631\u064a\u062f\u0627\u0644\u0643\u062a\u0631\u0648\u0646\u064a",
    "\u0627\u0644\u0645\u0633\u062a\u062e\u062f\u0645", "\u0627\u0644\u0645\u0633\u062a\u0641\u064a\u062f",
)


# A role on its own usually holds a name. Beside a quantity or a category it does not.
_ROLES = (
    "agent", "applicant", "author", "beneficiary", "caller", "citizen", "client", "contractor", "customer",
    "doctor", "driver", "engineer", "father", "grantee", "grantor", "guardian", "holder", "inspector", "investor", "landlord",
    "lessee", "manager", "mother", "person", "representative", "resident", "signatory", "spouse",
    "supervisor", "surveyor", "taxpayer", "teacher", "tenant",
)
_ROLE = re.compile("(?:" + "|".join(_ROLES) + ")")
_NAMED_ROLE = re.compile(
    "(?:" + "|".join(_ROLES) + "|cust|emp|first|middle|last|family|given|maiden|full)"
    "(?:full)?(?:names?|nm)"
    "|(?:" + "|".join(_ROLES) + "|cust|emp|civil|national)(?:id|identifier|no|num|number)"
)
# Parcel tables shorten the owner's name: OWN_NAME, OWNERNME1, MAIL_NAME. It is a name anywhere in a label.
_OWNER_NAME = re.compile(
    r"(?:own(?:e?rs?)?\d?(?:full|first|frst|last|f|l|m)?|mail(?:ing)?|careof|(?:grantee|grantor|taxpayer)s?)(?:names?|nme|nam|nm)\d?"
)
# OWNADD1, MAILING_AD and own_last count only at the end of a label, because own_last_year describes no owner.
_OWNER_PART = re.compile(
    r"own(?:e?rs?)?(?:first|frst|last|street|(?:mail(?:ing)?)?add?(?:r|ress)?)\d?"
    r"|mail(?:ing)?(?:add?(?:r|ress)?|street|line)\d?"
    r"|careof(?:add?(?:r|ress)?|line)\d?"
    r"|(?:grantee|grantor|taxpayer)(?:\d|add?(?:r|ress)?\d?)?"
)
# These count only as the whole label: a home can own 1 car, a crew takes care of trees and taxpayers can be counted.
_OWNER_LABEL = re.compile(r"own(?:e?rs?)?[1-4]|mail(?:ing)?[1-4]|(?:in)?careof\d?|(?:owner|grantee|grantor|taxpayer)s")
# A town that has its own name is a sentence about the town.
_OWN_IN_SENTENCE = frozenset({"its", "their", "the", "to"})
_ACTION_BY = re.compile(
    r"(?:added|approved|assigned|authori[sz]ed|captured|checked|collected|completed|digiti[sz]ed|drawn|"
    r"entered|inspected|issued|prepared|recorded|registered|reported|requested|reviewed|signed|submitted|"
    r"surveyed|uploaded|validated|verified)(?:by|to)(?:name|user|id)?"
)
_PERSON_NUMBER = re.compile(
    r"id(?:no|num|number)|tax(?:id|no|number)|plate(?:no|num|number)|(?:licen[cs]e|vehicle|car)plate"
    r"|driver(?:s)?licen[cs]e(?:no|num|number)?"
)
_GROUPED = frozenset({
    "average", "avg", "category", "class", "count", "mean", "median", "per", "percent", "pct", "qty", "rate",
    "ratio", "status", "sum", "total", "type",
})
_LANGUAGE_SUFFIX = frozenset({"ar", "en", "arabic", "english"})
_ARABIC_ROLES = (
    "\u0627\u0633\u0645\u0627\u0644\u0627\u0648\u0644",  # first name
    "\u0627\u0633\u0645\u0627\u0644\u0639\u0627\u064a\u0644\u0629",  # family name
    "\u0627\u0633\u0645\u0627\u0644\u0627\u0628",  # father's name
    "\u0627\u0633\u0645\u0645\u0627\u0644\u0643",  # owner name
    "\u0627\u0644\u0645\u0633\u062a\u0627\u062c\u0631",  # tenant
    "\u0627\u0644\u0645\u0641\u062a\u0634",  # inspector
    "\u0627\u0644\u0645\u0647\u0646\u062f\u0633",  # engineer
    "\u0627\u0644\u0645\u0634\u0631\u0641",  # supervisor
    "\u0627\u0633\u0645\u0627\u0644\u0633\u0627\u0643\u0646",  # resident name
    "\u0627\u0644\u0639\u0645\u064a\u0644",  # client
    "\u0627\u0644\u0645\u0633\u062a\u062b\u0645\u0631",  # investor
    "\u0627\u0644\u0645\u0631\u0627\u062c\u0639",  # visitor or reviewer
    "\u0635\u0627\u062d\u0628",  # holder
    "\u0627\u0644\u0644\u0642\u0628",  # surname
    "\u0631\u0642\u0645\u0627\u0644\u0644\u0648\u062d\u0629",  # plate number
    "\u0627\u0644\u0645\u0646\u062f\u0648\u0628",  # representative
    "\u0627\u0644\u0645\u0642\u0627\u0648\u0644",  # contractor
    "\u0648\u0627\u062a\u0633\u0627\u0628",  # WhatsApp
)
_ARABIC_GROUPED = (
    "\u0639\u062f\u062f", "\u0646\u0648\u0639", "\u062d\u0627\u0644\u0629", "\u0641\u064a\u0629",
    "\u0646\u0633\u0628\u0629", "\u0627\u062c\u0645\u0627\u0644\u064a",
)  # count, type, status, category, share, total


# A category or count of owners or addresses is public. Its values are still screened.
_SUMMARY = re.compile(r"types?|counts?|class|category|status|total")
_SUMMARY_LABEL = re.compile(
    r"(?:owner|own|address|addr|user|phone|contact|customer)(?:types?|count|class|category|status|total)"
    r"|ownerocc(?:upied)?|owner(?:or[a-z]+)?agency")
_PLACE_WORDS = frozenset({"road", "street", "highway", "route", "place", "city", "park", "river", "district"})
# Large whole numbers under these labels are quantities or row numbers, not telephone numbers.
_QUANTITY_WORDS = frozenset({
    "acres", "area", "budget", "cost", "elevation", "fid", "length", "objectid", "osm", "perimeter", "pop",
    "population", "price", "revenue", "sqft", "sqkm", "sqm", "volume",
})


def _summarises(words, compact):
    return bool(len(words) > 1 and _SUMMARY.fullmatch(words[-1]) or _SUMMARY_LABEL.fullmatch(compact))


def _label_words(label):
    label = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", label or "")
    words = re.findall(r"[^\W_]+", unicodedata.normalize("NFKD", label.casefold()))
    return words, "".join(words).replace("\u0640", "")


def _describes_person(words, compact):
    """Match roles by whole word: a reagent is not an agent and a grid number is not an ID number."""
    if not compact.isascii():
        text = compact.replace("\u0647", "\u0629")
        return (not any(part in text for part in _ARABIC_GROUPED)
                and any(part in compact or part in text for part in _ARABIC_ROLES))
    if _GROUPED.intersection(words):
        return False
    while len(words) > 1 and words[-1] in _LANGUAGE_SUFFIX:
        words = words[:-1]
    sentence = "own" in words and _OWN_IN_SENTENCE.intersection(words)
    if not sentence and (_OWNER_LABEL.fullmatch("".join(words)) or any(
            _OWNER_PART.fullmatch("".join(words[-size:])) for size in range(1, 5))):
        return True
    while len(words) > 1 and (words[-1].isdigit() or words[-1] in _LANGUAGE_SUFFIX):
        words = words[:-1]
    if not words:
        return False
    # Join neighbouring words so inspector_name, inspectorName and INSPECTORNAME agree.
    phrases = [*words, *map("".join, zip(words, words[1:])), *map("".join, zip(words, words[1:], words[2:]))]
    return bool(_ROLE.fullmatch(words[-1])
                or _ACTION_BY.fullmatch("".join(words[-2:])) or _ACTION_BY.fullmatch("".join(words[-3:]))
                or any(_NAMED_ROLE.fullmatch(p) or _PERSON_NUMBER.fullmatch(p) or not sentence and _OWNER_NAME.fullmatch(p)
                       for p in phrases))


def personal_name(name, alias=""):
    labels = [_label_words(label) for label in (name, alias)]
    names_a_place = any("name" in words and _PLACE_WORDS.intersection(words) for words, _ in labels)
    for words, compact in labels:
        if not compact or _summarises(words, compact) or (compact == "fullname" and names_a_place):
            continue
        if _PRIVATE_WORDS.intersection(words) or _PRIVATE_LABELS.search(compact):
            return True
        if not compact.isascii() and any(part in compact.replace("\u0647", "\u0629") or part in compact
                                         for part in _ARABIC_LABELS):
            return True
        if _describes_person(words, compact):
            return True
    return False


_IDENTITY_LABEL = re.compile(
    r"nid|iqama|passport|ssn|dob|dateofbirth|birthdate|nationalid|nationalno|nationalnumber|civilid|idno|idnumber"
    r"|(?:user)?login|username"
    r"|.*(?:\u0627\u0644\u0647\u0648\u064a[\u0629\u0647]|\u0627\u0644\u0627\u0642\u0627\u0645[\u0629\u0647]"
    r"|\u0627\u0644\u0645\u064a\u0644\u0627\u062f|\u0627\u0644\u0633\u062c\u0644\u0627\u0644\u0645\u062f\u0646\u064a).*"
)
_BARE_NAME = re.compile(r"(?:ar|en)?(?:name|nm)(?:ar|en|arabic|english)?|(?:\u0627\u0644)?\u0627\u0633\u0645")


def _label_matches(pattern, *labels):
    return any(pattern.fullmatch(_label_words(label)[1]) for label in labels)


# A person introduced by a role or title in free text. Unlabelled names cannot be told from place names.
_PERSON_IN_TEXT = re.compile(
    r"(?<![^\W_])(?i:contact|owner|" + "|".join(_ROLES) + r")(?i:\s+(?:name|person))?\s*[:=]\s*[^\W\d_]{2}"
    r"|(?<![^\W_])(?:Mr|Mrs|Ms)\b\.?\s*[^\W\d_a-z]"
)


def _sensitive_value(value):
    """Screen a source value. Form answers use looks_personal, where naming a team as owner is valid."""
    if looks_personal(value):
        return True
    # Skip the search for text that has neither a label separator nor a title.
    return (isinstance(value, str) and (":" in value or "=" in value or "Mr" in value or "Ms" in value)
            and bool(_PERSON_IN_TEXT.search(value)))


def _utc(value):
    if not isinstance(value, datetime):
        return datetime.combine(value, time.min)
    if value.tzinfo is None:
        return value
    return value.astimezone(UTC).replace(tzinfo=None)


def _sort_key(pair):
    value, count = pair
    return -count, isinstance(value, str), value


# A field is a key only when its name says that it identifies something.
_KEY_NAME = re.compile(
    r"(?:id|code|key|number|identifier|codigo|insee|siren|siret|quadkey)$|^(?:id|cod|code|codigo)_"
    r"|(?:^|_)(?:no|num|nbr|guid|uuid|fips|apn|bin|bbl|ref)$")
# ArcGIS tools add names such as ORIG_FID, TARGET_FID and FID_Regions.
_ROW_NUMBER = re.compile(
    r"(?:(?:in|input|join|near|orig|source|src|target)_?)?(?:objectid|fid|oid)(?:_\d+)?|globalid(?:_\d+)?|fid_.+")
# Raster tools count their points, lines and zones beside these fields.
_RASTER_NUMBERS = (
    (("pointid", "arcid"), {"grid_code"}), (("pointid", "arcid"), {"gridcode"}), (("zone_code",), {"count", "area"}))
# These describe, order or point elsewhere, so being unique in a small table says little.
_NOT_KEY = re.compile(
    r"source|srcid|wikidata|zip|postal|postcode|phone|fax|colou?r|year|quantity|rank|order|version|country|parent|next"
    r"|previous|status|type|house|floor|street|paid|void|grid$|valid$")
_DECIMAL_KEY = re.compile(r"(.*?)([\W_]*)(?:id|identifier|code|key|pcode|fips)")
_DECIMAL_FORMS = re.compile(r"(?:id|code|codigo)_.+|(?!.*curve).+[\W_](?:no|nbr|ref)")
_DECIMAL_COUNT = re.compile(r"[\W_](?:no|nbr|ref)$|^(?:id|code|codigo)_", re.IGNORECASE)
_GENERAL_NAMES = frozenset({"id", "code", "key", "number", "no", "num", "ref", "identifier", "guid", "uuid"})
# Give up beyond this many different values, so memory stays bounded.
_MAX_KEYS = 1_000_000
# With more repeated rows than this, a field such as id or code is compared no further.
_MAX_REPEATED = 1000
# The share of different values that must exist in the other table. Different names need stronger proof.
_LINKED = 0.8
_LINKED_BY_NAME = 0.95
# When only the last word of the layer name fits, the field must also use half of that table.
_USED = 0.5
_KEY_PARTS = (
    re.compile(r"(?P<subject>.*?)(?:^|[\W_])(?P<kind>no|num|nbr|guid|uuid|ref|cod)"),
    re.compile(r"(?P<subject>.*?)[\W_]*(?P<kind>identifier|number|guid|uuid|id|key|fips|(?:(?<![^\W_])p)?code|codigo)"),
    re.compile(r"(?P<kind>id|code?|codigo)_(?P<subject>.+)"),
)
_KEY_KINDS = {"no": "number", "num": "number", "nbr": "number", "uuid": "guid", "identifier": "id", "key": "id",
              "cod": "code", "codigo": "code", "pcode": "code"}
_SHAPE_WORDS = frozenset("boundaries boundary layer poly polygon polygons table".split())
_LIST_WORDS = frozenset("codes list lookup lut names ref reference view".split())
_PREPOSITIONS = frozenset("along at by for from in near of on per to with within".split())
_JOINED = re.compile(
    r"(?<![^\W_])(built|check|drive|drop|plug|sign|stand|walk)[-_ ](by|in)(?![^\W_])", re.IGNORECASE)
# About 16 MB for each field. A larger table keeps its key, but nothing is linked to its id.
_MAX_GENERAL = 250_000
_QUALIFIER = re.compile(r"^(?:[A-Za-z_]\w*\.){1,2}(?=[A-Za-z_]\w*(?: |$))")
_FILE_ENDING = re.compile(
    r"\.(?:csv|dbf|dwg|dxf|gdb|geojson|gml|gpkg|gpx|json|km[lz]|mdb|parquet|sde|shp|tab|tsv|txt|xls[bmx]?)"
    r"(?= |_\d|$)", re.IGNORECASE)
_STAGE = re.compile(r"[._](?:draft|final|new)$", re.IGNORECASE)
# ArcGIS Pro names the output of a tool Regions_Clip or Regions_Project1. A dissolve or a merge holds other records.
_OUTPUT = re.compile(
    r"_(Buffer|Clip|Copy(?:Features|Rows)|Erase|Export(?:Features|Table)|FeatureClassToFeatureClass"
    r"|FeatureTo(?:Point|Polygon|Line)|Project|Select|Simplify(?:Line|Polygon)?|Smooth(?:Line|Polygon)?|Sort"
    r"|SpatialJoin|TableToTable|TableSelect)_?\d{0,2}$")
_BACKUP = re.compile(r"^copy of |[.\s_(-]+(?:bak|backup|copy|old)(?:\d{1,2}| ?\(\d+\))?\)?$", re.IGNORECASE)
# 2024, 202405, 2024_05, 20240501, 2024-05-01, 01-05-2024, 1.5.2024, 05-31-2024 and 05-2024.
# Only the year of Level 2024 12 and Level_05_2024, where the other number can be the level.
_YEAR, _MONTH, _DAY = r"(?:18|19|20)\d\d", r"(?:0[1-9]|1[0-2])", r"(?:0[1-9]|[12]\d|3[01])"
_DATE = re.compile(
    rf"(?<!\d)(?:(?P<day>{_DAY}|[1-9])[\W_](?P<month>{_MONTH}|[1-9])[\W_](?P<year>{_YEAR})"
    rf"|(?P<month2>{_MONTH}|[1-9])[\W_](?P<day2>{_DAY})[\W_](?P<year2>{_YEAR})"
    rf"|(?P<month3>{_MONTH})[-./](?P<year3>{_YEAR})(?![\W_]?{_DAY})"
    rf"|(?P<year4>{_YEAR})(?:[\W_]?(?P<month4>{_MONTH})[\W_]?(?P<day4>{_DAY})(?:[ _T-]\d{{4}}(?:\d\d)?)?"
    rf"|(?P<month5>{_MONTH})|[_-](?P<month6>{_MONTH})|[\W_](?P<month7>0[1-9]))?)(?!\d)")
_SCHOOL_YEAR = re.compile(rf"(?<!\d)({_YEAR})[-_/ ](\d\d)(?![-_/.]?\d)")
_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_MONTH_NAME = re.compile(
    r"(?<![^\W_])(jan|feb|mar|apr|may|jun|jul|aug|sept?|oct|nov|dec)"
    rf"(?:uary|ruary|ch|il|e|y|ust|tember|ober|ember)?[\W_]*({_YEAR})(?!\d)", re.IGNORECASE)
_NUMBERED = re.compile(r"(?:(?<=[^\W\d_])_?\d{1,2}| ?\(\d{1,2}\))$")
_VERSION = re.compile(r"(?<![^\W_])v(\d{1,8}(?:\.\d{1,4})*)(?![^\W_])", re.IGNORECASE)
# A longer run of digits is text. Python also refuses to convert thousands of them.
_MAX_DIGITS = 18


def _spare(different):
    """A table about its own records can hold a few of them twice."""
    return max(1, different // 10)


def _about_once(rows, filled, different):
    """Say whether a field holds almost every value once, and is filled in at least half of the rows."""
    return rows <= 2 * filled and filled - different <= _spare(different)


def _can_be_key(name, kind, table):
    """Text and numbers can identify a record. The scan rejects a field as soon as it holds a fraction."""
    if kind not in ("String", "SmallInteger", "Integer", "BigInteger", "Single", "Double", "GUID"):
        return False
    name = name.casefold()
    if table.documented_key(name):
        return True
    if name in ("grid_code", "gridcode") and kind != "String":
        # ArcGIS writes the values of a raster to this field.
        return False
    if any(name in numbers and others <= table.names for numbers, others in _RASTER_NUMBERS):
        return False
    if kind in ("Single", "Double"):
        # Fluid and curve_number hold readings, so the ending alone is not enough here.
        stem = _DECIMAL_KEY.fullmatch(name)
        clear = stem and (not stem[1] or stem[2] or stem[1] in glossary.PLAIN)
        if not clear and not _DECIMAL_FORMS.fullmatch(name):
            return False
    return bool(
        _KEY_NAME.search(name) and not _ROW_NUMBER.fullmatch(name) and not _NOT_KEY.search(name))


class _Column:
    """Keep at most a small histogram, two extrema and a few counters per column."""

    def __init__(self, name, alias, kind, domain, sensitive=False):
        self.domain = domain or {}
        bad_alias = looks_personal(alias)
        self.private = bool(sensitive or bad_alias or personal_name(name, alias) or
                            any(_sensitive_value(v) for v in self.domain.values()))
        self.header = {"name": name, "alias": name if bad_alias else (alias or name), "type": kind}
        self.filled = 0
        self.longest = 0
        self.histogram = {}
        self.low = self.high = None
        self.numeric = kind in NUMERIC
        self.quantity = self.numeric and any(
            word.rstrip("0123456789") in _QUANTITY_WORDS
            for label in (name, alias) for word in _label_words(label)[0])
        # A code that no row uses is still written out, so screen it here.
        self.private = self.private or (not self.quantity and any(map(_sensitive_value, self.domain)))
        self.temporal = kind in _CALENDAR or kind == "TimeOnly"
        self.coordinate = fieldrules.coordinate(name) if self.numeric else ""
        # A declared code has a label that explains it, so it is never a marker.
        self.candidates = (missing.CANDIDATES | {0} if self.coordinate else missing.CANDIDATES) - self.domain.keys()
        self.marked = {}
        self.missing = {}
        self.minus = self.capitals = False
        # General names such as id mean something else in every table.
        self.links = name.casefold() not in _GENERAL_NAMES
        # The different values of a possible key or link, and whether one repeated.
        self.seen = None
        self.repeated = 0
        self.large = False

    def accept(self, value):
        if value is None:
            return
        kind = type(value)
        if kind is str:
            if not value or value.isspace():
                return
        elif kind is float:
            if not math.isfinite(value):
                return
        elif kind is not int:
            if isinstance(value, str) and (not value or value.isspace()):
                return
            if ((isinstance(value, float) and not math.isfinite(value))
                    or (isinstance(value, Decimal) and not value.is_finite())):
                return

        self.filled += 1
        if self.private:
            return
        if self.seen is not None:
            if value in self.seen:
                if value not in self.candidates:
                    self.repeated += 1
                    if self.repeated > _MAX_REPEATED and not self.links:
                        # A short list of codes is no table that is too large to compare.
                        self.large = len(self.seen) >= _MAX_REPEATED
                        self.seen = None
            elif kind is float and not value.is_integer():
                # A placeholder such as -999.9 is judged after the scan.
                if value not in self.candidates:
                    self.seen = None
            elif len(self.seen) >= _MAX_KEYS:
                self.seen = None
                self.large = self.repeated <= _spare(_MAX_KEYS)
            else:
                self.seen.add(value)
        counts = self.histogram
        if counts is not None and value in counts:
            # Only previously screened values enter the histogram.
            counts[value] += 1
            return
        if value in self.candidates:
            # Decide after the scan, when the ordinary values are known.
            self.marked[value] = self.marked.get(value, 0) + 1
            return
        # The text matcher and Decimal conversion cannot apply to native
        # integers or floats below the first protected numeric range.
        if kind is int or kind is float:
            private = value >= _MIN_PRIVATE_NUMBER and not self.quantity and contains_private_number(value)
        else:
            private = not self.quantity and _sensitive_value(value)
        if private:
            self.private = True
            self.histogram = self.low = self.high = None
            return
        if isinstance(value, str):
            length = len(value)
            if length > self.longest:
                self.longest = length
            if value[0] == "-" and value[1:2].isdigit():
                self.minus = True
            elif length <= 5 and not self.capitals:
                self.capitals = value.isalpha() and value.isupper()
        if self.numeric or self.temporal:
            if self.low is None or value < self.low:
                self.low = value
            if self.high is None or value > self.high:
                self.high = value
        if counts is not None:
            if len(counts) < _MAX_DISTINCT:
                counts[value] = 1
            else:
                # Stop counting distinct values, never stop screening new ones.
                self.histogram = None

    def _codes(self):
        """Pair every declared code with its label and count, then add stored values that have no label."""
        counts = self.histogram
        codes = [{"code": code, "label": label, "count": None if counts is None else counts.get(code, 0)}
                 for code, label in self.domain.items()]
        if counts and self.longest <= _MAX_LABEL:
            codes += [{"code": value, "label": None, "count": count}
                      for value, count in counts.items() if value not in self.domain]
        return codes

    def opinions(self):
        """Judge each candidate from this column alone. None means that another column must confirm it."""
        totals = {}
        for value, count in self.marked.items():
            totals[missing.canonical(value)] = totals.get(missing.canonical(value), 0) + count
        words = _label_words(self.header["name"])[0] + _label_words(self.header["alias"])[0]
        money = bool(_MONEY_WORDS.intersection(words))
        empty = self.filled == sum(self.marked.values())
        return {value: None if value == 0 else missing.judge(
                    value, count, self.low, self.high, coordinate=self.coordinate, money=money,
                    minus=self.minus, capitals=self.capitals, empty=empty)
                for value, count in totals.items()}

    def settle(self, markers):
        """Keep the confirmed markers apart and return every other candidate to the values."""
        self.candidates = frozenset()
        seen, self.seen = self.seen, None
        for value, count in self.marked.items():
            known = missing.canonical(value)
            if known in markers:
                self.missing[known] = self.missing.get(known, 0) + count
            else:
                if isinstance(value, float) and not value.is_integer():
                    seen = None
                self.accept(value)
                self.filled -= 1
                self.repeated += count - 1
                if self.histogram is not None:
                    self.histogram[value] += count - 1
        self.seen = seen

    def finish(self, rows):
        field = dict(self.header, rows=rows, filled=self.filled, personal=self.private)
        if self.private:
            return field
        filled = self.filled - sum(self.missing.values())
        if self.large and rows <= 2 * filled:
            field["_large"] = True
        if self.seen is not None:
            # units_no or code_total stored as a decimal can be a count, so it can refer to a table but not identify a record.
            count = self.header["type"] in ("Single", "Double") and _DECIMAL_COUNT.search(self.header["name"])
            if self.filled == rows > 1 and not self.repeated and not self.missing:
                field["_unique"] = True
                if not count:
                    field["key"] = True
            self.seen.difference_update(
                [value for value in self.marked if missing.canonical(value) in self.missing])
            candidate = field.get("key") or _about_once(rows, filled, len(self.seen))
            if self.links or candidate and len(self.seen) <= _MAX_GENERAL:
                # Compared with the other tables, then discarded. It never reaches an output.
                field["_identifiers"] = self.seen
            elif candidate:
                field["_large"] = True
        self.seen = None
        counts = self.histogram
        field["distinct"] = None if counts is None else len(counts)
        if self.longest:
            field["longest"] = self.longest
        if self.low is not None:
            field["range"] = [self.low, self.high]
        if self.missing:
            field["missing"] = [{"value": value, "count": count}
                                for value, count in sorted(self.missing.items(), key=_sort_key)]
        if self.domain:
            codes = self._codes()
            if len(codes) > MAX_CODES:
                field["codes_omitted"] = len(codes)
            else:
                field["codes"] = codes
        if not counts or self.temporal or self.longest > _MAX_LABEL:
            return field
        if self.numeric and not self.domain and self.filled - sum(self.missing.values()) == len(counts):
            return field
        labels = {}
        for code, count in counts.items():
            label = self.domain.get(code, code)
            if isinstance(label, str) and len(label) > _MAX_LABEL:
                return field
            labels[label] = labels.get(label, 0) + count
        field["values"] = [[label, n] for label, n in sorted(labels.items(), key=_sort_key)]
        return field


# A portal keeps these styles. Where they are removed, the table stays readable.
_TABLE_STYLE = ' style="border-collapse:collapse;width:100%"'
_HEAD_STYLE = ' style="padding:6px 16px 6px 0;border-bottom:2px solid #444;text-align:left"'
_CELL_STYLE = ' style="padding:6px 16px 6px 0;border-bottom:1px solid #d9d9d9" valign="top"'
_ORIGINS = {
    "author": "were written by the author", "shared defaults": "come from the shared defaults",
    "other map": "come from another map", "data source": "come from the field aliases",
    "name rule": "were suggested from the field names", meanings.READABLE: "were suggested from the field names"}
_NAMING_WORDS = frozenset("code fid id objectid oid postcode zip zipcode".split())
_CODE_ENDS = frozenset("""apn bbl bin category cd class code fid fips geoid guid id ids identifier insee key nbr no num
    number priority quadkey rank ref siren siret status subtype type uuid weekday zoom""".split())
_PLACE_ENDS = frozenset("block borough district lot parcel precinct route tract ward zone".split())
_POSITIONS = frozenset("x y xcoord ycoord coordx coordy easting northing eastings northings".split())
# Crimes_by_district counts crimes.
_PER_WORDS = frozenset("by in per".split())
# These count or measure, whatever the last word says.
_COUNTING_WORDS = frozenset("amount average avg count max maximum mean median min minimum pct percent pop population sum total".split())
_ORDINARY_ENDS = frozenset("""acid arid avid covid fluid grid humid hybrid liquid mid overpaid paid prepaid rapid solid unpaid valid
    void""".split())
_MONEY_WORDS = frozenset({"amount", "charge", "cost", "fee", "price", "rate", "tariff"})


def _settle_markers(columns):
    """Confirm markers with the other columns of the table where one column is not enough."""
    public = [column for column in columns if not column.private]
    opinions = [column.opinions() for column in public]
    for column, own in zip(public, opinions):
        column.confirmed = {value for value, verdict in own.items() if verdict or verdict is None and value != 0
                            and any(other.get(value, False) is not False for other in opinions if other is not own)}
    # Zero in both halves of a coordinate pair, far from every other position, is an empty position.
    halves = {column.header["name"].casefold(): column for column in public if column.coordinate and column.marked.get(0)}
    for name, latitude in halves.items():
        longitude = halves.get(fieldrules.partner(name, halves))
        if (longitude and latitude.coordinate == "latitude" and latitude.marked[0] == longitude.marked[0]
                and all(c.low is not None and (c.low > 1 or c.high < -1) for c in (latitude, longitude))):
            latitude.confirmed.add(0)
            longitude.confirmed.add(0)
    for column in public:
        column.settle(column.confirmed)


def profile(fields, rows):
    """Consume a cursor once. The caller retains responsibility for its lifetime."""
    columns = [_Column(*field) for field in fields]
    table = meanings.Table([column.header["name"] for column in columns])
    for column in columns:
        name = column.header["name"]
        if _can_be_key(name, column.header["type"], table):
            column.seen = set()
        if column.numeric and table.documented_key(name):
            # A documented record number can look like an identity number.
            column.quantity = True
    # ArcPy returns tuples. Bind the schema once and ignore any trailing
    # cursor tokens without allocating an attribute slice for each row.
    consumers = tuple((i, column.accept) for i, column in enumerate(columns))
    total = 0
    for total, row in enumerate(rows, 1):
        for i, consume in consumers:
            consume(row[i])
    # Beside an identity number, birth date or login, a plain name column lists people, not places.
    if any(_label_matches(_IDENTITY_LABEL, c.header["name"], c.header["alias"]) for c in columns):
        for column in columns:
            if _label_matches(_BARE_NAME, column.header["name"], column.header["alias"]):
                column.private = True
    _settle_markers(columns)
    return [column.finish(total) for column in columns]


def _safe_domain(domain, quantity=False):
    """Describe a domain without a sensitive name or limit."""
    if not domain or looks_personal(domain.get("name")):
        return None
    limits = domain.get("range") or ()
    if not quantity and any(map(looks_personal, limits)):
        return None
    return dict(domain)


def attach_domains(layer, domains, subtypes=None):
    """Add domain definitions and the value lists that differ by subtype to a profiled layer."""
    fields = {field["name"]: field for field in layer["fields"]}
    for name, domain in domains.items():
        field = fields.get(name)
        described = _safe_domain(domain)
        if field and described and not field.get("personal"):
            field["domain"] = described
    omitted = any(field.get("codes_omitted") for field in fields.values())
    if subtypes and subtypes["field"] in fields:
        items = []
        for item in subtypes["items"]:
            own = []
            for entry in item["fields"]:
                described = _safe_domain(entry["domain"])
                if entry["field"] not in fields or not described:
                    continue
                record = {"field": entry["field"], "domain": described}
                labels = entry["codes"]
                if len(labels) > MAX_CODES:
                    record["codes_omitted"] = len(labels)
                    omitted = True
                elif labels:
                    record["codes"] = [{"code": code, "label": label} for code, label in labels.items()]
                own.append(record)
            items.append({"code": item["code"], "name": item["name"], "fields": own})
        layer["subtypes"] = {"field": subtypes["field"], "items": items}
    if omitted:
        layer["notes"].append(CODES_OMITTED)
    return layer


def visible_subtypes(layer):
    """Leave out personal fields, which can be recognized after the subtypes were attached."""
    subtypes = layer.get("subtypes")
    public = {field["name"] for field in layer["fields"] if field.get("personal") is False}
    if not subtypes or subtypes["field"] not in public:
        return None
    return dict(subtypes, items=[dict(item, fields=[f for f in item["fields"] if f["field"] in public])
                                 for item in subtypes["items"]])


def alias_meaning(name, alias):
    label = (alias or "").strip()
    if label.casefold() == name.casefold() or non_english_script(label) or looks_personal(label):
        return ""
    return label


def suggestion(name, alias, ftype, cod_ab=False, inherited=None, names=(), table=None):
    """Translate bare-name defaults to the rule engine's input vocabulary."""
    entry = inherited or {}
    meaning = (entry.get("meaning") or entry.get("meaning_en") or "").strip()
    unit = (entry.get("unit") or "").strip()
    shared = None
    if (meaning or unit) and not any(non_english_script(s) or looks_personal(s) for s in (meaning, unit)):
        shared = {"meaning": meaning, "unit": unit, "basis": entry.get("basis")}
    label = alias_meaning(name, alias)
    hint = fieldrules.suggest(name, alias, ftype, cod_ab, shared, label, names, table)
    if hint and not non_english_script(hint["meaning"]) and not looks_personal(hint["meaning"]):
        return hint
    return None


# A meaning from these sources can reveal a person that the field name does not.
_OUTSIDE = frozenset({"other map", "shared defaults", "data source"})


def suggests_person(name, hint, table):
    """Screen a meaning written elsewhere, and the name in full words. Generated wording is not evidence."""
    shown = hint.get("meaning") if hint.get("basis") in _OUTSIDE else ""
    return personal_name(shown, table.spelled_out(name))


def _singular(name):
    """Return one form for City and Cities, Branch and Branches, and House and Houses. It need not be a word."""
    if name.endswith("ies"):
        return name[:-3] + "y"
    if name.endswith("ie"):
        return name[:-2] + "y"
    if name.endswith("s") and not name.endswith(("ss", "us", "is")):
        name = name[:-1]
    return name[:-1] if name.endswith(("se", "xe", "ze", "che", "she", "oe")) else name


class _Name:
    """Divide the name of a layer into the table, its owner and its edition. A group stands before a backslash."""

    def __init__(self, layer_name, stems=()):
        self.group, _, rest = layer_name.rpartition("\\")
        versions = [[int(part) for part in version.split(".")] for version in _VERSION.findall(rest)]
        rest = _VERSION.sub(" ", rest)
        # 2022-23 is one school year, and May 2023 is 2023-05.
        rest = _SCHOOL_YEAR.sub(
            lambda found: found[1] if (int(found[1]) + 1) % 100 == int(found[2]) else found[0], rest)
        rest = _MONTH_NAME.sub(lambda found: f"{found[2]}-{_MONTHS.index(found[1][:3].lower()) + 1:02}", rest)
        dates = []
        for date in _DATE.finditer(rest):
            parts = date.groupdict("")
            # 05-06-2024 can be in May or in June.
            unclear = parts["day"] and int(parts["day"]) < 13
            dates.append("".join(part.zfill(2) for unit in (("year",) if unclear else ("year", "month", "day"))
                                 for name, part in parts.items() if part and name.startswith(unit)))
        # Regions_old (2024) leaves an empty pair of brackets.
        rest = re.sub(r"\(\s*\)", " ", _DATE.sub(" ", rest)).strip(" ._-")
        rest = re.sub(r"_\s+_", "_", rest)
        backup, stage, output, before = False, False, False, None
        while rest != before:
            before = rest
            rest = _FILE_ENDING.sub("", rest).strip(" ._-")
            if _STAGE.search(rest):
                stage, rest = True, _STAGE.sub("", rest)
            if _BACKUP.search(rest):
                backup, rest = True, _BACKUP.sub("", rest)
            made_by = _OUTPUT.search(rest)
            # Road_Project and a layer with a project_id hold projects, but Roads_Project holds roads.
            if made_by and made_by[1].lower() not in stems and (
                    made_by[1] not in ("Buffer", "Project", "Select", "Sort") or rest[:made_by.start()].endswith("s")):
                output, rest = True, rest[:made_by.start()]
        if not rest:
            # Parcels\\2024 is a table of parcels.
            self.group, _, rest = self.group.rpartition("\\")
        self.owned = rest
        self.table = _QUALIFIER.sub("", rest)
        # The names that all editions share, without and with the owner.
        # City and Cities have one short form, and so have Branch and Branches.
        self.base, self.full = (_singular(re.sub(r"[\W_]+", "", name).casefold()) for name in (self.table, rest))
        self.dates = set(dates)
        self.dated = bool(dates or versions or backup or stage or output)
        # Regions comes before Regions_Clip and Regions 2024, then Regions 2020 and Regions.bak.
        self.current = not backup, max(dates, default="9999"), max(versions, default=[math.inf]), not output

    def leave_number_out(self, plain, is_copy):
        """Regions_1 is a table of regions, and a copy when Regions is in the map too."""
        self.base, self.full = plain.base, plain.full
        self.dated = self.dated or plain.dated or is_copy
        self.current = plain.current[0] and self.current[0] and not is_copy, *self.current[1:]

    def is_original_of(self, plain):
        """Regions_1 can come from GIS.Regions, but GIS.Regions_1 does not come from HR.Regions."""
        return not self.dated and self.base == plain.base and (
            self.full == plain.full or self.full == self.base or plain.full == plain.base)

    def is_near(self, other):
        """Points 2023 and Points 2024 can be one table, but not in the groups Sites and Visits."""
        groups = self.group, other.group
        return not all(groups) or groups[0] == groups[1] or any(
            one.startswith(two + "\\") for one, two in (groups, groups[::-1]))

    def shared_group(self, other):
        """Count the levels of the group path that two layers share."""
        level = 0
        if not self.group or not other.group:
            return level
        for one, two in zip(self.group.split("\\"), other.group.split("\\")):
            if one != two:
                break
            level += 1
        return level

    def same_date(self, other):
        """2010 and 2010-05 are the same date."""
        return any(one.startswith(two) or two.startswith(one) for one in self.dates for two in other.dates)

    def is_newer(self, other):
        """Compare two editions. Nothing says whether 2024 or 2024-05 is newer."""
        date, known = self.current[1], other.current[1]
        if self.current[0] == other.current[0] and date != known and (date.startswith(known) or known.startswith(date)):
            return False
        return self.current > other.current


def _subject(table_name):
    """Return what one record of a layer is, by the whole name and by its last words.

    Bus stops gives busstop, then stop. The third result is the last word alone.
    Level 1 and Level 2 are two different subjects.
    """
    words, shapes, part_of = [], [], False
    # Walk-in clinics holds clinics.
    for word in _label_words(_JOINED.sub(r"\1\2", table_name))[0]:
        if word in _PREPOSITIONS and words:
            # Hospitals by region holds hospitals. Areas of concern holds only some areas.
            part_of = word == "of"
            break
        if word.isdecimal() and not words:
            if shapes:
                shapes[-1] += word
            continue
        if word.isalnum():
            (shapes if word in _SHAPE_WORDS else words).append(word)
    # Region lookup and Region names are lists of regions.
    while len(words) > 1 and words[-1] in _LIST_WORDS:
        words.pop()
    # The one word of a layer named Boundaries is its subject.
    words = words or shapes[-1:]
    if not words:
        return frozenset(), frozenset(), frozenset()
    last = words[-1]
    # Keep every reading: branches gives branch, sites gives site and species stays as it is.
    forms = {last}
    if last.endswith("s") and not last.endswith("ss"):
        forms.add(last[:-1])
        if last.endswith("ies"):
            forms.add(last[:-3] + "y")
        elif last.endswith(("ses", "xes", "zes", "ches", "shes", "oes")):
            forms.add(last[:-2])
    whole, *parts = ("".join(words[start:-1]) for start in range(len(words)))
    if part_of:
        whole, parts = None, [whole, *parts]
    return (frozenset(whole + form for form in forms if len(whole + form) > 2) if whole is not None else frozenset(),
            frozenset(part + form for part in parts for form in forms if len(part + form) > 2), frozenset(forms))


def _key_parts(name):
    """Divide region_id or id_region into its subject and the kind of identifier."""
    for pattern in _KEY_PARTS:
        parts = pattern.fullmatch(name.casefold())
        if parts:
            return re.sub(r"[\W_]+", "", parts["subject"]), _KEY_KINDS.get(parts["kind"], parts["kind"])
    return "", ""


def _is_own(stem, subject, last_word):
    """Say whether the stem of a field names the records of its own table. Accept reg in Regions."""
    word = glossary.SHORT.get(stem, "")
    if stem in subject or word in subject:
        return True
    if len(stem) < 3 or stem in glossary.PLAIN:
        return False
    # gov can be Governorates, close to government, but cat is a category and not one of the Catchments.
    start = word[:len(stem) + 1] or stem
    return any(form.startswith(start) for form in subject & last_word)


def _overlap(source, side):
    """Return the share of the values of one field found in another. Each pair is compared once."""
    shared = source.shared.get(side)
    if shared is None:
        if source.text == side.text:
            shared = len(source.values & side.values)
        else:
            # Text and numbers match when the text is a plain number.
            numbers = source.numbers(), side.numbers()
            shared = len(numbers[0] & numbers[1]) if None not in numbers else 0
        source.shared[side] = side.shared[source] = shared
    return shared / len(source.values)


class _Side:
    """One identifying field with its different values, and how its name relates to its own table."""

    def __init__(self, layer, field, values, title, subject, copy):
        self.layer, self.field, self.values, self.copy = layer, field, values, copy
        self.name = field["name"].casefold()
        self.unique = bool(field.get("_unique"))
        self.title = title
        self.text = any(isinstance(value, str) for value in values)
        self.shared = {}
        self._numbers = values
        self._converted = not self.text
        self.stem, self.kind = _key_parts(field["name"])
        self.whole, self.last, word = subject
        # 2 for region_id in Regions, 1 for region_id in Old regions and 0 otherwise.
        self.own = 2 if _is_own(self.stem, self.whole, word) else 1 if _is_own(self.stem, self.last, word) else 0
        if not self.own and field["type"] in ("Single", "Double") and _DECIMAL_COUNT.search(self.name):
            # Units_no in Buildings is a count, but region_no in Regions is not.
            self.unique = False
        # Regions holds each region about once. Land use repeats each land use code, so it can refer to a list of codes.
        self.main = self.own == 2 and (
            self.unique or _about_once(field["rows"], _filled(field), len(values)))

    def numbers(self):
        """Read text such as 7 as a number. Return nothing for 7 beside 007, which are different codes."""
        if not self._converted:
            numbers = {int(v) if isinstance(v, str) and len(v) <= _MAX_DIGITS and v.strip().isdecimal() else v
                       for v in self.values}
            self._numbers = numbers if len(numbers) == len(self.values) else None
            self._converted = True
        return self._numbers

    def is_same_table(self, side):
        """Regions, Regions 2020 and a copy of Regions never refer to each other."""
        return side.copy == self.copy or (
            self.title.base == side.title.base != "" and self.main
            or self.is_edition_of(side) and (self.title.dated or side.title.dated))

    def is_edition_of(self, side):
        """Tables of two owners are two tables, unless both are named after the field."""
        return self.title.base == side.title.base != "" and self.title.is_near(side.title) and (
            self.title.full == side.title.full or all(one.own == 2 or not one.stem for one in (self, side)))

    def order(self):
        """Of two tables of the same records, the one with the higher order is the main one."""
        return self.own == 2, len(self.values), self.own, len(self.layer["fields"])


def _comes_first(source, one, other):
    """Of two editions, take the one that is no backup, then the date, then the group of the source, then the newer.

    Population 2010 refers to Tracts 2010, and North Cities to the regions in the group North.
    """
    near = [source.shared_group(title) for title in (one, other)]
    if near[0] != near[1] and not one.is_near(other):
        return near[0] > near[1]
    if one.current[0] != other.current[0]:
        return one.current[0]
    dated = [source.same_date(title) for title in (one, other)]
    if dated[0] != dated[1]:
        return dated[0]
    return near[0] > near[1] if near[0] != near[1] else one.is_newer(other)


def _first_editions(source, family):
    """Leave out each table that another edition or a nearer group replaces.

    A map can repeat one name in hundreds of groups, so only those that can replace each other are compared.
    """
    if len(family) == 1:
        return family
    levels = {id(side): source.shared_group(side.title) for side in family}
    nearest = sorted(family, key=lambda side: -levels[id(side)])
    at, below = {}, {}
    for side in family:
        path = side.title.group
        at.setdefault(path, []).append(side)
        while path:
            below.setdefault(path, []).append(side)
            path = path.rpartition("\\")[0]

    def rivals(side):
        path = side.title.group
        yield from below.get(path, ()) if path else family
        while path:
            path = path.rpartition("\\")[0]
            yield from at.get(path, ())

    def is_replaced(side):
        level = levels[id(side)]
        for other in nearest:
            if levels[id(other)] <= level:
                break
            if _comes_first(source, other.title, side.title):
                return True
        return any(other is not side and other.is_edition_of(side) and _comes_first(source, other.title, side.title)
                   for other in rivals(side))

    return [side for side in family if not is_replaced(side)]


def _main(source, targets, same_records=False):
    """Return the current edition of the table with the best match, then the one with the most records.

    When two are equal, nothing is certain.
    """
    if not targets:
        return None
    families = {}
    for side in targets:
        families.setdefault(side.title.base or id(side), []).append(side)
    targets = [side for family in families.values() for side in _first_editions(source.title, family)]
    scores = [(_overlap(source, side), len(side.values)) for side in targets]
    # A layer can be in the map twice, for two scales. Any of the copies will do.
    top = max(scores, default=None)
    best = list({side.copy: side for side, score in zip(targets[::-1], scores[::-1]) if score == top}.values())[::-1]
    if len(best) == 1:
        return best[0]
    if not best:
        # North Regions.bak, South Regions 2024 and Regions 2020 each come before one of the others.
        return None
    named = [side for side in best if side.own]
    if same_records and len(named) == 1:
        return named[0]
    if source.unique and same_records:
        # Three tables of the same records have one main table.
        best.sort(key=_Side.order, reverse=True)
        if best[0].order() != best[1].order():
            return best[0]
    return None


def _copies(layers):
    """Number the layers, with one number for a layer that is shown twice.

    One layer can have two names, such as Parcels by zoning and Parcels by value. North Sites and South Sites
    can share a name and simple numbers, so all that is known must be equal.
    """
    keys = "name", "type", "rows", "filled", "distinct", "range", "longest", "values", "codes", "missing"
    known, numbers = {}, []
    for number, layer in enumerate(layers):
        # Without an extent, nothing shows that two tables hold the same places.
        if layer.get("extent_wgs84"):
            content = [[field.get(key) for key in keys] for field in layer["fields"]]
            same_place = known.setdefault((layer.get("count"), *layer["extent_wgs84"]), [])
            number = next((other for other, one in same_place if one == content), number)
            same_place.append((number, content))
        numbers.append(number)
    return numbers


def _same_name(source, sides):
    """Find the fields of the same name that hold the values of the source."""
    found = []
    for side in sides:
        if source.is_same_table(side) or _overlap(source, side) < _LINKED:
            continue
        # Regions never refers to a table about its regions.
        if source.main and side.own < 2:
            continue
        # Two tables of the same records are linked once: toward the one named after them, the more complete one,
        # or the one with more fields.
        if source.unique and _overlap(side, source) >= _LINKED and (
                source.order() >= side.order()):
            continue
        found.append(side)
    return found


def _has_field(layer, name):
    """A field that is empty in most rows does not say what its name means."""
    return any(field["name"].casefold() == name and field.get("rows", 0) <= 2 * _filled(field) for field in layer["fields"])


def _filled(field):
    """Count the rows with a value, without the placeholders."""
    return field.get("filled", 0) - sum(item["count"] for item in field.get("missing") or ())


def _other_name(source, keys, whole):
    """Find the key, such as id, of the table that the source is named after."""
    # In permits, insp can be the inspector.
    words = {source.stem, source.stem != "insp" and glossary.SHORT.get(source.stem)} - {"", None, False}
    found = {}
    for side in (side for word in words for side in keys.get((word, source.kind, whole), ())):
        # When Land use has its own land_use_id, that field and not id is what the name means.
        if source.is_same_table(side) or _has_field(side.layer, source.name):
            continue
        # The field units_no in Buildings counts the units, and unit_no names one.
        if source.kind == "number" and source.stem.endswith("s") and source.stem[:-1] in side.whole | side.last:
            continue
        if _overlap(source, side) < _LINKED_BY_NAME:
            continue
        if whole or _overlap(side, source) >= _USED:
            best = found.get(id(side.layer))
            if not best or (_overlap(source, side), bool(side.field.get("key"))) > (
                    _overlap(source, best), bool(best.field.get("key"))):
                found[id(side.layer)] = side
    return list(found.values())


def _is_replaced(source, damaged, sound):
    """Say whether a sound table comes before one with a bad row: another field, name or group, or a newer edition."""
    family = [side for side in sound if side.title.base == damaged.title.base]
    if not family:
        return bool(sound)
    return any(side.layer is damaged.layer or _comes_first(source.title, side.title, damaged.title) for side in family)


def _target(source, names, keys, large, imperfect, subjects):
    """Choose the one table that a field refers to, or nothing when several are equally likely."""
    same = _same_name(source, names.get(source.name, ()))
    words = source.stem, glossary.SHORT.get(source.stem)
    # The key of a table does not refer to a table of the same kind, unless that one has the same field.
    is_main = source.main or source.own and source.unique
    named = [] if is_main else _other_name(source, keys, True)
    exact = [side for side in same if side.own == 2]
    # The current table can call its key id where a backup calls it region_id.
    exact += [side for side in named if any(
        side.title.base == other.title.base and _comes_first(source.title, side.title, other.title) for other in exact)]
    # Regions with one repeated or empty region_id is still the table of regions, so no other table replaces it.
    for word in words:
        for damaged in imperfect.get((word, source.kind), ()):
            own_field = damaged.name != source.name and _has_field(damaged.layer, source.name)
            if (not own_field and _overlap(source, damaged) >= _LINKED and not source.is_same_table(damaged)
                    and not _is_replaced(source, damaged, exact or named)):
                return None
    too_large = [(whole, title) for word in words for whole, others, title in large.get((word, source.kind), ())
                 if title.base != source.title.base and source.name not in others]
    if exact:
        outdated = any(whole and all(
            title.base == side.title.base and title.is_near(side.title)
            and _comes_first(source.title, title, side.title) for side in exact) for whole, title in too_large)
        return None if outdated else _main(source, exact)
    if any(whole and not any(title.base == side.title.base and _comes_first(source.title, side.title, title) for side in named)
           for whole, title in too_large):
        # Old stops is no replacement for a table of stops that is too large to compare.
        return None
    target = _main(source, named)
    if target:
        return target
    # Fire stations and Weather sites can both hold station_id. The last word alone is weak proof.
    strong = [side for side in same if not side.own or _overlap(side, source) >= _USED]
    # The last word alone proves little. Leave it when the map has a layer of that very name, or two such tables.
    weak = [] if is_main or not subjects.isdisjoint(words) else _other_name(source, keys, False)
    if strong and weak and not any(side.own for side in strong):
        # Hospitals has one row for each of the Saudi regions. In Provinces, region_id can be the key itself.
        return None if any(side.field.get("key") for side in strong) else _main(source, weak)
    if strong or named or too_large:
        return _main(source, strong, True)
    if len({side.title.base for side in weak}) > 1:
        return None
    return _main(source, weak or same, not weak)


def _find_links(layers):
    """State which table each identifying field refers to, from the names and the values."""
    sides, large = [], {}
    stems_of = [{_key_parts(field["name"])[0] for field in layer["fields"]} - {""} for layer in layers]
    titles = [_Name(layer["name"], stems) for layer, stems in zip(layers, stems_of)]
    numbered = [_NUMBERED.sub("", title.owned) for title in titles]
    originals = [title for title in titles if not title.dated]
    subjects, plain_names = [], []
    for title, short, stems in zip(titles, numbered, stems_of):
        subject = _subject(title.table)
        # Admin1 with its own admin1_id is no copy of Admin.
        if short != title.owned and not stems & subject[0]:
            plain = _Name(short)
            shorter = _subject(plain.table)
            is_copy = any(other.is_original_of(plain) for other in originals if other is not title)
            others = {other.owned for one, other, held in zip(numbered, titles, stems_of)
                      if one == short and not held & shorter[0]} - {short, title.owned}
            # ArcGIS calls a second output Regions_1. Level_1 and Level_2 stay two subjects, and so does
            # District_5 with only an id, which can hold the sites in one district.
            named = stems & shorter[0]
            if is_copy or not others and named:
                plain_names.append((title, plain, is_copy))
                if named:
                    subject = tuple(one | other for one, other in zip(subject, shorter))
        if stems & subject[0]:
            # In Companies with a company_id, com_id is the key of something else.
            subject = *subject[:2], frozenset()
        subjects.append(subject)
    # The names change only now, so the order of the layers makes no difference.
    for title, plain, is_copy in plain_names:
        title.leave_number_out(plain, is_copy)
    for layer, title, subject, copy in zip(layers, titles, subjects, _copies(layers)):
        layer.pop("links", None)
        field_names = {field["name"].casefold() for field in layer["fields"] if _has_field(layer, field["name"].casefold())}
        for field in layer["fields"]:
            values = field.pop("_identifiers", None)
            if values and not field.get("personal"):
                sides.append(_Side(layer, field, values, title, subject, copy))
            elif field.pop("_large", False) and not field.get("personal"):
                stem, kind = _key_parts(field["name"])
                for whole, forms in ((True, subject[0]), (False, subject[1])):
                    if not stem or _is_own(stem, forms, subject[2]):
                        for form in forms:
                            large.setdefault((form, kind), []).append((whole, field_names - {field["name"].casefold()}, title))
            field.pop("_unique", None)
    known = set().union(*(subject[0] for subject in subjects))
    names, keys, imperfect = {}, {}, {}
    for side in sides:
        if not side.unique:
            if side.main or not side.stem and side.kind and _about_once(
                    side.field["rows"], _filled(side.field), len(side.values)):
                for form in side.whole:
                    imperfect.setdefault((form, side.kind), []).append(side)
            continue
        if side.name not in _GENERAL_NAMES:
            names.setdefault(side.name, []).append(side)
        if side.own or not side.stem:
            for whole, forms in ((True, side.whole), (False, side.last)):
                for form in forms:
                    keys.setdefault((form, side.kind, whole), []).append(side)
    for source in sides:
        target = _target(source, names, keys, large, imperfect, known) if len(source.values) > 1 else None
        if target:
            source.layer.setdefault("links", []).append(
                {"from": source.layer["name"], "from_field": source.field["name"],
                 "to": target.layer["name"], "to_field": target.field["name"]})


def _keep_one_key(layer, table):
    """Of the fields that could identify a record, keep the documented one, then the one named after the layer."""
    title, group = (re.sub(r"[\W_]+", "", name.casefold()) for name in layer["name"].rpartition("\\")[::-2])
    ranked = []
    for place, field in enumerate(layer["fields"]):
        if field.pop("key", False) and not field.get("personal"):
            name = field["name"].casefold()
            stem = re.sub(r"[\W_]+", "", re.sub(r"(?:id|code|key|number|no)$", "", name))
            named = name == "id" or len(stem) > 2 and (stem in title or title.rstrip("s") in stem)
            grouped = len(stem) > 2 and stem in group
            ranked.append((not table.documented_key(name), not named, not grouped, not name.endswith("id"), place))
    if ranked:
        layer["fields"][min(ranked)[-1]]["key"] = True


def suggest_fields(layers, inherited=None):
    """Add suggestions, one key for each table and the links between the tables. Call it once for all layers."""
    glossary = {key.casefold(): term for key, term in (inherited or {}).items()}
    for layer in layers:
        fields = layer["fields"]
        names = frozenset(f["name"].casefold() for f in fields)
        cod_ab = fieldrules.is_cod_ab(names)
        table = meanings.Table([f["name"] for f in fields])
        for field in fields:
            match = suggestion(field["name"], field.get("alias"), field["type"], cod_ab,
                               glossary.get(field["name"].casefold()), names, table)
            known = glossary.get(field["name"].casefold()) or {}
            if match and not known.get("unit") and fieldrules.contradicted(
                    match["unit"], fieldrules.coordinate(field["name"]), field.get("range")):
                match = dict(match, unit="")
            if match and any(match[key] for key in ("meaning", "role", "unit")):
                field["suggested"] = match
                if suggests_person(field["name"], match, table):
                    field["personal"] = True
                    for key in ("stats", "distinct", "range", "values", "longest", "codes", "codes_omitted", "domain", "missing", "key", "_identifiers", "_unique", "_large"):
                        field.pop(key, None)
            else:
                field.pop("suggested", None)
    for layer in layers:
        _keep_one_key(layer, meanings.Table([f["name"] for f in layer["fields"]]))
    _find_links(layers)
    return layers


def _override(answers, layer_name, field):
    return answers.get("fields", {}).get(f"{layer_name}/{field['name']}", {})


def meaning_basis(answer, layer_name, field):
    author = (_override(answer, layer_name, field).get("meaning_en") or "").strip()
    if author and not looks_personal(author) and not non_english_script(author):
        return author, "author"
    proposal = field.get("suggested", {})
    if proposal.get("meaning"):
        return proposal["meaning"], proposal["basis"]
    label = alias_meaning(field["name"], field.get("alias"))
    return label, "data source" if label else ""


def field_unit(answers, layer_name, field):
    return _override(answers, layer_name, field).get("unit") or field.get("suggested", {}).get("unit", "")


def missing_meanings(answers, layers):
    return [f"{layer['name']}/{field['name']}"
            for layer in layers for field in layer["fields"]
            if meaning_basis(answers, layer["name"], field)[1] in ("", meanings.READABLE)]


def _calendar_ranges(layers):
    for layer in layers:
        for field in layer["fields"]:
            if field.get("personal") or not field.get("range") or field["type"] not in _CALENDAR:
                continue
            low, high = field["range"]
            yield field.get("suggested", {}).get("role"), _utc(low), _utc(high)


def time_span(layers):
    """Observation coverage excludes the dates describing the dataset itself."""
    spans = [(lo, hi) for role, lo, hi in _calendar_ranges(layers)
             if role not in fieldrules.DATE_ROLES]
    if spans:
        return min(pair[0] for pair in spans), max(pair[1] for pair in spans)
    return None


def date_roles(layers):
    dates = {}
    for role, lo, hi in _calendar_ranges(layers):
        if role in fieldrules.DATE_ROLES:
            if role in ("validityBegins", "creation"):
                dates[role] = min(dates.get(role, lo), lo)
            else:
                dates[role] = max(dates.get(role, hi), hi)
    return {key: value.date().isoformat() for key, value in dates.items()}


def when_text(layers):
    notes = []
    span = time_span(layers)
    if span:
        start, stop = (x.date().isoformat() for x in span)
        notes.append(f"Covers {start}." if start == stop else f"Covers {start} to {stop}.")
    dates = date_roles(layers)
    for role, wording in (("creation", "Created"), ("publication", "Published"), ("revision", "Revised"),
                          ("validityBegins", "Valid from"), ("validityExpires", "Valid until")):
        if role in dates:
            notes.append(f"{wording} {dates[role]}.")
    return " ".join(notes)


def _sentence(text):
    text = text.strip()
    return text if not text or text.endswith((".", "!", "?")) else text + "."


def _brief(text):
    if len(text) <= 500:
        return text
    head = text[:501].rsplit(None, 1)[0]
    return head[:500].rstrip() + "…"


def _portal_text(text):
    """Spell out a less-than sign. A portal cuts plain text there because it could start markup."""
    text = re.sub(r"\s*<=\s*", " at most ", text)
    return re.sub(r"\s*<\s*", " less than ", text).strip()


def summary(answers, layers):
    parts = [_sentence(answers["purpose_en"])]
    if answers.get("area_en"):
        parts.append(_sentence("Area: " + answers["area_en"]))
    parts.append(when_text(layers))
    return _brief(_portal_text(" ".join(filter(None, parts))))


def _keywords(items):
    seen = set()
    result = []
    # A portal separates tags at each comma and reads angle brackets as markup.
    for word in (part for item in items for part in re.split(r"[,\u060c]", str(item))):
        word = " ".join(re.sub(r"[<>]", " ", word).split())
        key = word.casefold()
        if word and len(word) <= _MAX_LABEL and key not in seen and not non_english_script(word) and not looks_personal(word):
            seen.add(key)
            result.append(word)
            if len(result) == MAX_TAGS:
                break
    return result


def tags(answers, layers):
    """List the author's keywords first, then the area, topic, layers, subtypes and places."""
    words = answers.get("keywords_en") or []
    if isinstance(words, str):
        words = [words]
    topic = answers.get("topic_category") or ""
    names = [re.split(r"[\\/]", layer["name"])[-1].replace("_", " ") for layer in layers]
    kinds = [item["name"] for layer in layers for item in (visible_subtypes(layer) or {"items": ()})["items"]]
    places = {str(value) for layer in layers for field in layer["fields"]
              if not field.get("personal") and field.get("suggested", {}).get("role") == "place"
              for value, _ in field.get("values", ())}
    return _keywords([*words, answers.get("area_en") or "", *_TOPIC_TAGS.get(topic, (topic,)), *names, *kinds,
                      *sorted(places)])


def credits(answers):
    return _portal_text(" — ".join(filter(None, (answers.get("owner"), answers.get("source")))))


def _licence(answers):
    return fieldrules.LICENCES.get(answers.get("licence_id"), (answers.get("licence", ""), ""))


def licence_url(answers):
    return _licence(answers)[1]


def _link(url):
    """Link a URL. Publishing a service breaks a link that needs escaping, so show that URL as text."""
    text = escape(url)
    return f'<a href="{text}">{text}</a>' if text == url else text


def use_limitations(answers):
    """Return the terms of use as HTML, which a portal displays. Plain line breaks would run together."""
    name, url = _licence(answers)
    lines = [escape(line) for line in (answers.get("classification"), name) if line]
    if url:
        lines.append(_link(url))
    if forbids_copying(answers):
        lines.append(COPYING_NOTICE)
    if answers.get("limitations"):
        lines.append(escape(answers["limitations"]))
    lines.append("AI use: " + escape(answers.get("ai_use") or AI_USE_DEFAULT))
    return "\n".join(f"<p>{line}</p>" for line in lines)


def _fmt(value, digits=15, comma=",", seconds=False, days=True):
    if days and isinstance(value, datetime) and value.time() == time.min:
        # ArcGIS stores a plain date as midnight.
        return value.date().isoformat()
    if isinstance(value, datetime):
        return value.isoformat(" ", "seconds" if seconds else "minutes")
    if isinstance(value, (date, time)):
        return value.isoformat()
    if isinstance(value, float):
        # 3.6550000000000002 is stored for 3.655. Only digits after the point are rounded away.
        value = float(format(value, f".{digits if abs(value) < 1 else max(digits, len(str(int(abs(value)))))}g"))
        if 0 < abs(value) < 0.0001:
            return format(Decimal(repr(value)), "f")
    if isinstance(value, (int, float, Decimal)):
        if value == int(value):
            return format(int(value), comma)
        return format(value, comma)
    return str(value)


def _code_text(entry):
    code, label = _code(entry["code"]), entry["label"]
    text = code if str(label) == code else f"{code} = {'no label' if label is None else label}"
    if len(text) > _MAX_LABEL:
        text = text[:_MAX_LABEL].rstrip() + "…"
    count = entry.get("count")
    return text if count is None else f"{text} ({_fmt(count)})"


def _code(value):
    """Print a code as stored. A thousands separator would make it unusable in a query."""
    if isinstance(value, (int, float, Decimal)) and value == int(value):
        return str(int(value))
    return value.isoformat() if isinstance(value, (date, time)) else str(value)


def _codes_lines(codes):
    """Give each code its own line, or one line for a long list."""
    ordered = sorted(codes, key=lambda entry: -(entry.get("count") or 0))
    return _lines([_code_text(entry) for entry in ordered], " in the profile")


def _codes_text(codes):
    return ", ".join(_codes_lines(codes))


def _lines(items, where=""):
    more = len(items) - _SHOWN_CODES
    if len(items) <= _LISTED_LINES:
        return items
    return [", ".join(items[:_SHOWN_CODES]) + (f" and {_fmt(more)} more{where}" if more > 0 else "")]


def _domain_text(domain):
    if domain.get("varies_by_subtype"):
        return "Domain depends on the subtype"
    text = "Domain " + domain["name"]
    if domain.get("range"):
        text += ": allowed " + " – ".join(map(_fmt, domain["range"]))
    return text


def _records(count):
    return f"{_fmt(count)} {'record' if count == 1 else 'records'}"


def _measures(labels):
    return any(not (_COUNTING_WORDS | fieldrules.MEASURED).isdisjoint(_label_words(label)[0]) for label in labels)


def _names_something(label):
    """Say whether a label belongs to a code or an identifier, such as OWNERID, area code or census tract."""
    words = _label_words(label)[0]
    if not words or _COUNTING_WORDS.intersection(words) or _PER_WORDS.intersection(words[1:-1]):
        return False
    last = words[-1].rstrip("0123456789") or words[-1]
    if last in _CODE_ENDS or len(last) > 3 and last.endswith(("id", "code")) and last not in _ORDINARY_ENDS:
        return True
    # A route is named by its number, but the distance to a route is measured and trips_route counts trips.
    several = any(len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us")) for word in words)
    return not several and not _measures([label]) and not fieldrules.AMOUNTS.intersection(words) and bool(
        last in _PLACE_ENDS or words[0] in {"cod", "codigo"} or _NAMING_WORDS.intersection(words))


def _is_label(field):
    """Say whether a number names something, such as a year or an identifier. A median or a comma would mislead."""
    labels = field["name"], field.get("alias") or ""
    words = {word for label in labels for word in _label_words(label)[0]}
    # The meaning explains names such as boro_ct, a code for the census tract.
    explained = set(_label_words((field.get("suggested") or {}).get("meaning") or "")[0])
    # Kwh_year holds an amount for each year, but tax_year does not, so there only likely years count as years.
    amounts = {"amount", "count", "pop", "population", "sum", "total"} | fieldrules.MEASURED | fieldrules.AMOUNTS | fieldrules.UNIT_WORDS
    if (words | explained) & {"year", "yr"} and field.get("range") and field["type"] in NUMERIC:
        first, end = (1700, 2101) if (words | explained) & amounts else (1000, 3000)
        # An unknown year can be stored as 0, so the middle says more than the lowest value.
        low, high = field["range"]
        middle = field.get("stats", {}).get("median", high)
        if "per" not in words | explained and high < end and max(low, middle) >= first:
            return True
    return bool(field.get("key") or field.get("codes") or field.get("codes_omitted") or any(map(_names_something, labels))
                or explained & {"code", "identifier", "identification"} and not _measures(labels))


def _seems_coded(field, values, unit):
    """Say whether whole numbers with a few frequent values are likely classes, such as land use 11, 12 and 21."""
    words = _label_words(field["name"])[0]
    return bool(
        words and values and not unit and all(isinstance(value, int) for value, _ in values)
        and field.get("filled", 0) >= 5 * len(values) == 5 * field.get("stats", {}).get("unique", field.get("distinct") or 0)
        # Num_floors and bedrooms count, and their median says something.
        and not words[-1].endswith("s") and not {"num", "number", "no", "nbr", "nb", "n"} & set(words)
        and not _measures([field["name"], field.get("alias") or ""]))


def _writer(values, digits, comma):
    """Return a function that shortens values as long as different ones still look different."""
    different = set(values)
    # Beside a time, midnight is a time as well.
    days = not any(isinstance(value, datetime) and value.time() != time.min for value in different)
    for more in range(digits, 18, 2):
        show = functools.partial(_fmt, digits=more, comma=comma, seconds=more > digits, days=days)
        if len({show(value) for value in different}) == len(different):
            break
    return show


def _value_lines(field, link=None, unit=""):
    """Say in short lines of plain text what a field holds."""
    empty = field.get("rows", 0) - field.get("filled", 0)
    gaps = [f"Empty in {_records(empty)}"] if empty > 0 else []
    if field.get("personal"):
        return ["Personal data: values not shown", *gaps]
    lines = ["Key: different for every record"] if field.get("key") else []
    if link:
        lines.append(f"Refers to {link['to_field']} in {link['to']}")
    label, numeric = bool(link) or _is_label(field), field["type"] in NUMERIC
    stats = field.get("stats", {})
    distinct = stats.get("unique", field.get("distinct"))
    # Shorten a measurement, but never a number that names something.
    digits = 6 if field["type"] == "Single" else 15 if label else 7
    located = fieldrules.coordinate(field["name"]) or bool(_POSITIONS.intersection(_label_words(field["name"])[0]))
    values = [] if link or field.get("key") or field.get("codes") else field.get("values") or []
    # A few listed values say more than their range and median, and a long list of numbers says less.
    if numeric and not label and _seems_coded(field, values, unit):
        label = True
    if numeric and not label and len(values) > 5:
        values = []
    show = _writer([value for value, _ in values] or field.get("range") or [], digits, "" if label else ",")
    if field.get("codes"):
        lines += _codes_lines(field["codes"])
    elif len(values) == 1 and values[0][1] == field.get("rows") > 1:
        lines.append(f"Always {show(values[0][0])}" + (f" {unit}" if unit else ""))
    elif values and len(values) == distinct == field["filled"]:
        lines += [", ".join(show(value) for value, _ in values)]
    elif values:
        lines += _lines([f"{show(value)} ({_fmt(count)})" for value, count in values])
    elif field.get("range") and not (label and numeric and (link or field.get("key"))):
        low, high = map(show, field["range"])
        lines.append((low if low == high else f"{low} to {high}") + (f" {unit}" if unit else ""))
        if stats.get("median") is not None and numeric and not label and low != high and not located:
            lines.append(f"Median {show(stats['median'])}")
    elif distinct and not field.get("key") and not link:
        lines.append(f"{_fmt(distinct)} different values" if distinct > 1 else "One value")
    elif field["type"] == "String" and distinct is None and not lines and not field.get("codes_omitted"):
        lines.append(f"More than {_MAX_DISTINCT} different values")
    if field.get("codes_omitted"):
        lines.append(f"{_fmt(field['codes_omitted'])} codes, not listed")
    lines += [f"{_code(item['value'])} means no value ({_records(item['count'])})" for item in field.get("missing") or ()]
    lines += gaps
    if field.get("domain") and (field["domain"].get("varies_by_subtype") or not field.get("codes")):
        lines.append(_domain_text(field["domain"]))
    return lines


def _heading(text):
    # Publishing a service removes h3 but keeps bold paragraphs.
    return f'<p style="font-size:21px"><b>{escape(text)}</b></p>\n'


def _box(title, lines, color):
    """Put short lines on a coloured ground. They stay readable where a portal drops the colour."""
    if not lines:
        return ""
    body = "<br/>\n".join(map(escape, lines))
    return (f'<table style="width:100%;border-collapse:collapse;margin:12px 0"><tr>'
            f'<td style="background-color:{color};padding:10px 14px"><b>{title}</b><br/>\n{body}</td></tr></table>\n')


def some(names):
    """List a few names and count the others."""
    more = len(names) - _LISTED_LINES
    return _list_text(names if more <= 0 else [*names[:_LISTED_LINES], f"{_fmt(more)} more"])


def _table(headings, rows, width=""):
    """Write a table. Each cell is a list of lines, and a line in bold is a tuple of one text."""
    # The spaces and line breaks keep words apart where a service shows the text without its markup.
    columns = " ".join(f"<th{_HEAD_STYLE}{width if title == headings[0] else ''}>{title}</th>" for title in headings)
    body = []
    for row in rows:
        cells = (("<br/>\n".join(f"<b>{escape(line[0])}</b>" if isinstance(line, tuple) else escape(line) for line in cell))
                 for cell in row)
        body.append("<tr>" + " ".join(f"<td{_CELL_STYLE}>{cell}</td>" for cell in cells) + "</tr>\n")
    return f"<table{_TABLE_STYLE}><tr>{columns}</tr>\n{''.join(body)}</table>\n"


def _origin(basis):
    """Say in words where a meaning comes from."""
    if basis in _ORIGINS:
        return _ORIGINS[basis]
    return f"were {basis}" if basis.startswith("translated") else f"come from the {basis}"


def _origins_text(found):
    """State the source of the meanings once for the table. found holds pairs of a field and its basis."""
    groups = {}
    for name, basis in found:
        groups.setdefault(_origin(basis), []).append(name)
    if not groups:
        return ""
    *smaller, (most, _) = sorted(groups.items(), key=lambda item: len(item[1]))
    lines = [f"The {'meaning' if len(names) == 1 else 'meanings'} of {', '.join(names)} "
             f"{_singular_verb(origin) if len(names) == 1 else origin}." for origin, names in smaller]
    lines.append(f"The {'other ' if smaller else ''}meanings {most}.")
    return f"<p>{escape(' '.join(lines))}</p>\n"


def _singular_verb(text):
    verb, _, rest = text.partition(" ")
    return {"were": "was", "come": "comes"}[verb] + " " + rest


def field_table(answers, layer):
    rows, empty, found = [], [], []
    links = {link["from_field"]: link for link in layer.get("links") or []}
    for field in layer["fields"]:
        if not field["filled"]:
            empty.append(field["name"])
            continue
        name = layer["name"]
        meaning, basis = meaning_basis(answers, name, field)
        if meaning:
            found.append((field["name"], basis))
        unit = field_unit(answers, name, field)
        lines = _value_lines(field, links.get(field["name"]), unit)
        if unit and not any(line.endswith(" " + unit) for line in lines):
            lines.insert(0, f"Unit: {unit}")
        rows.append(([(meaning,), field["name"]] if meaning else [field["name"]], lines))
    result = _table(("Field", "Values"), rows, ' width="40%"') + _origins_text(found) if rows else ""
    if empty:
        noun = "field" if len(empty) == 1 else "fields"
        result += f"<p>No values in this dataset ({len(empty)} {noun}): {escape(', '.join(empty))}</p>\n"
    return result


def subtype_table(layer):
    subtypes = visible_subtypes(layer)
    if not subtypes:
        return ""
    rows = []
    for item in subtypes["items"]:
        lists = []
        for entry in item["fields"]:
            text = f"{entry['field']}: {_domain_text(entry['domain'])}"
            if entry.get("codes"):
                text += f" ({_codes_text(entry['codes'])})"
            elif entry.get("codes_omitted"):
                text += f" ({_fmt(entry['codes_omitted'])} codes, not listed)"
            lists.append(text)
        rows.append(([_code(item["code"])], [item["name"]], lists))
    heading = f"<p><b>Subtypes</b>: set by {escape(subtypes['field'])}</p>\n"
    return heading + _table(("Code", "Subtype", "Values that differ by subtype"), rows)


def _geometry(layer):
    kind = layer["geometry"]
    return "Table (no geometry)" if kind == "table" else kind[0].upper() + kind[1:]


def geometry_check_text(layer):
    status = layer.get("geometry_check")
    if status == "query layer":
        return "not checked (Esri Check Geometry cannot read query layers)"
    issues = layer.get("geometry_problems")
    if status == "done" and issues is not None:
        return f"checked ({_fmt(issues)} problems)"
    if status == "failed":
        return "check failed"
    return "not checked"


def _facts(items):
    return "".join(f"<p><b>{label}</b>: {_link(value) if label.endswith('URL') else escape(str(value))}</p>\n"
                   for label, value in items if value)


def _name(layer):
    return layer["name"] + "".join(f" ({key})" for key in ("filtered", "joined") if layer.get(key))


def _size(layer):
    kind, _, axes = layer["geometry"].partition(" ")
    kind = "record" if kind == "table" else kind.casefold().removesuffix("s")
    plural = "" if layer["count"] == 1 else "es" if kind == "multipatch" else "s"
    return f"{_fmt(layer['count'])} {kind}{plural}" + (f" {axes}" if axes else "")


def _filled_share(layer):
    """Return the share of all values that are filled, rounded down so that one gap never reads as 100%."""
    cells = sum(field.get("rows", 0) for field in layer["fields"])
    filled = sum(field.get("filled", 0) - sum(item["count"] for item in field.get("missing") or ())
                 for field in layer["fields"])
    return f"{_fmt(filled * 1000 // cells / 10)}% of the values are filled" if cells else ""


def layer_facts(answers, layer):
    """Return the size, the owner and the share of filled values on one line."""
    facts = _size(layer), answers.get("owner"), _filled_share(layer)
    return f"<p>{escape(' · '.join(filter(None, facts)))}</p>\n"


def _span(low, high, ends):
    """Write -5 to 3 as 5 west to 3 east."""
    low, high = round(low, 3), round(high, 3)
    numbers = [f"{abs(value):.3f}" for value in (low, high)]
    if low < 0 < high:
        return f"{numbers[0]} {ends[0]} to {numbers[1]} {ends[1]}"
    # West and south count away from zero, so the smaller number is the higher one.
    numbers = numbers[::-1] if low < 0 else numbers
    return f"{' to '.join(dict.fromkeys(numbers))} {ends[low >= 0]}"


def _compared(layer, checked):
    kind = layer["geometry"].partition(" ")[0]
    return "" if checked == layer["count"] else f" ({_fmt(checked)} of {_fmt(layer['count'])} {kind} compared)"


def _place_text(layer, place):
    kind = layer["geometry"].partition(" ")[0]
    count, outside, unmatched = place["checked"], place["outside"], place["unmatched"]
    where = f"their area in {place['to']}, according to {place['field']}"
    verb = "have their middle" if place["middle"] else "are"
    part = _compared(layer, count + unmatched)
    if outside:
        rest = f". {_fmt(unmatched)} more could not be checked" if unmatched else ""
        return f"{_fmt(outside)} of {_fmt(count)} {kind} {verb} outside {where}{rest}{part}"
    if unmatched:
        return f"{_fmt(count)} of {_fmt(count + unmatched)} {kind} could be checked, and all {verb} inside {where}{part}"
    return f"All {_fmt(count)} {kind} {verb} inside {where}{part}"


def _size_text(answers, layer, item):
    kind = layer["geometry"].partition(" ")[0]
    noun = "area" if kind == "polygons" else "length"
    # One row that fits says nothing about the others.
    part = _compared(layer, item["checked"])
    if not item["different"]:
        return f"{item['field']} matches the {noun} drawn on the map{part}"
    unit = next(field_unit(answers, layer["name"], field) for field in layer["fields"] if field["name"] == item["field"])
    stored, drawn = (" to ".join(dict.fromkeys(_fmt(float(value), 4) for value in item[key])) for key in ("stored", "drawn"))
    return (f"{item['field']} differs by more than {shapes.TOLERANCE:.0%} from the {noun} drawn on the map in "
            f"{_fmt(item['different'])} of {_fmt(item['checked'])} {kind}{part}: it says {stored} {unit}, and the map shows {drawn} {unit}")


def map_box(answers, layer):
    """Say where a layer is and which facts its shapes confirm."""
    if layer["geometry"] == "table":
        return ""
    lines = []
    if layer.get("extent_wgs84"):
        west, south, east, north = layer["extent_wgs84"]
        lines.append(f"{_span(west, east, ('west', 'east'))}, {_span(south, north, ('south', 'north'))}")
    if layer.get("crs"):
        lines.append(f"Coordinate system: {layer['crs']}")
    lines += [_place_text(layer, place) for place in layer.get("places") or () if not place["outside"]]
    lines += [_size_text(answers, layer, item) for item in layer.get("sizes") or () if not item["different"]]
    if layer.get("geometry_check") != "done" or layer.get("geometry_problems") is None:
        lines.append("Geometry " + geometry_check_text(layer))
    elif not layer["geometry_problems"]:
        lines.append("No geometry problems")
    if layer.get("multipart"):
        lines.append(f"{_fmt(layer['multipart'])} multipart")
    return _box("On the map", lines, "#e8f2ea")


def _personal(layer):
    return [field["name"] for field in layer["fields"] if field.get("personal")]


def check_box(answers, layer):
    """List what a person should look at before trusting or sharing a layer."""
    lines = []
    personal = [field["name"] for field in layer["fields"] if field.get("personal") and field["filled"]]
    if personal and answers.get("classification") == CLASSIFICATIONS[0]:
        lines.append(f"Classified as Public, but the data holds personal values in {some(personal)}")
    lines += [_place_text(layer, place) for place in layer.get("places") or () if place["outside"]]
    lines += [_size_text(answers, layer, item) for item in layer.get("sizes") or () if item["different"]]
    if layer.get("geometry_problems"):
        lines.append(f"{_fmt(layer['geometry_problems'])} geometry problems")
    if layer.get("empty_shapes"):
        lines.append(f"{_records(layer['empty_shapes'])} without a shape")
    # The table shows these too, so only they may be cut.
    markers = [f"{field['name']} holds {_code(item['value'])} instead of a value in {_records(item['count'])}"
               for field in layer["fields"] for item in field.get("missing") or ()]
    more = len(markers) - _LISTED_LINES
    if more > 1:
        markers[_LISTED_LINES:] = [f"{_fmt(more)} more fields hold such a marker, as the table shows"]
    lines += markers
    return _box("Check these", lines, "#fdf3dc")


def count_change(layer, before):
    number = layer["count"] - before
    return f"{_size(layer)}, {_fmt(abs(number))} {'more' if number > 0 else 'fewer'} than before"


def change_box(layer):
    found = layer.get("changes")
    return _box(f"Changed since the last run ({found['since']})", found["lines"], "#eef1f5") if found else ""


def privacy_box(answers, layers, whole):
    """State the classification and which fields hold personal data. Never call a layer free of it."""
    lines = [f"Classification: {answers['classification']}"] if answers.get("classification") else []
    if forbids_copying(answers):
        lines.append(COPYING_NOTICE)
    hidden = [(layer, names) for layer in layers if (names := _personal(layer))]
    lines += [f"Personal values are not shown{' for ' + _name(layer) if whole else ''}: {some(names)}"
              for layer, names in hidden[:_SHOWN_CODES]]
    if len(hidden) > _SHOWN_CODES:
        lines.append(f"Personal values are not shown for {_fmt(len(hidden) - _SHOWN_CODES)} more layers")
    if not hidden:
        lines.append("No personal fields were found. The check can miss some.")
    return _box("Security and privacy", lines, "#f1ecf7")


def _list_text(names):
    *start, last = names
    return f"{', '.join(start)} and {last}" if start else last


def _names(layers):
    names = [_name(layer) for layer in layers]
    more = len(names) - _SHOWN_CODES
    return _list_text(names if more <= 1 else [*names[:_SHOWN_CODES], f"{_fmt(more)} more"])


def _opening(answers, layers):
    """Tell in a few sentences what the map holds."""
    text = [_clip(_sentence(answers.get("purpose_en") or ""), MAX_DESCRIPTION // 12)]
    tables = sum(layer["geometry"] == "table" for layer in layers)
    parts = [f"{count} {noun}{'' if count == 1 else 's'}" for count, noun in
             ((len(layers) - tables, "layer"), (tables, "table")) if count]
    if parts:
        text.append(f"This map has {_list_text(parts)}: {_names(layers)}.")
    text.append(when_text(layers))
    return "".join(f"<p>{escape(line)}</p>\n" for line in (text[0], " ".join(filter(None, text[1:]))) if line)


def _clip(value, limit, address=False):
    """Shorten one long entry. Its full text stays in the answers file."""
    if not isinstance(value, str) or len(value) <= limit:
        return value
    # Half an address leads nowhere.
    return "" if address else value[:limit].rstrip() + "… (shortened)"


def _about(answers, whole, limit=MAX_DESCRIPTION):
    title, link = _licence(answers)
    details = (
        ("Purpose", None if whole else answers.get("purpose_en")), ("Area", answers.get("area_en")),
        ("Owner", answers.get("owner")), ("Contact", answers.get("contact")),
        ("Source", answers.get("source")), ("Source URL", answers.get("source_url")),
        ("Edition", answers.get("edition")), ("Processing history", answers.get("lineage")),
        ("Topic", answers.get("topic_category")), ("Update frequency", answers.get("update_frequency")),
        ("Licence", title), ("Licence URL", link), ("Limitations", answers.get("limitations")),
        ("AI use", answers.get("ai_use") or AI_USE_DEFAULT),
    )
    text = _heading("About") + _facts([(label, _clip(value, limit, label.endswith("URL"))) for label, value in details])
    # The terms always stay, so they may take at most half of the room.
    return text if len(text.encode("utf-8")) <= MAX_DESCRIPTION // 2 else _about(answers, whole, limit // 2)


def _sections(answers, layers, whole):
    """Yield groups of blocks. A block is text and its rank: 0 for what a layer cannot do without, 1 for other short
    texts and 2 for tables."""
    if whole:
        yield [(_opening(answers, layers), 0)]
        yield [(privacy_box(answers, layers, True), 0)]
    for layer in layers:
        yield [(_heading(_name(layer)) + layer_facts(answers, layer), 0),
               ("" if whole else privacy_box(answers, layers, False), 0),
               (map_box(answers, layer), 1), (field_table(answers, layer), 2), (subtype_table(layer), 2),
               (check_box(answers, layer), 0), (change_box(layer), 1)]


def _render(groups, about):
    """Omit whole blocks at the byte limit so HTML and Unicode remain intact. The terms of use always stay."""
    notice = "<p>Some details were omitted to fit the item description.</p>"
    sections = [(number, block, rank) for number, group in enumerate(groups) for block, rank in group if block]
    room = MAX_DESCRIPTION - len(notice) - len(about.encode("utf-8"))
    if sum(len(block.encode("utf-8")) for _, block, _ in sections) > room:
        # The fields matter more than the space between the columns.
        sections = [(number, block.replace(_CELL_STYLE, ""), rank) for number, block, rank in sections]
    sizes = [len(block.encode("utf-8")) for _, block, _ in sections]
    needed = {}
    for (number, _, rank), size in zip(sections, sizes):
        needed[number] = needed.get(number, 0) + (size if rank == 0 else 0)
    kept, opened = set(), set()
    # A layer without its warnings would look free of problems, and a box without its heading would seem to describe
    # the layer above it.
    for number, size in needed.items():
        if size <= room:
            room -= size
            opened.add(number)
    # A long table must not push out the facts about later layers.
    for turn in range(3):
        for place, (number, _, rank) in enumerate(sections):
            if rank == turn and number in opened and (rank == 0 or sizes[place] <= room):
                room -= sizes[place] if rank else 0
                kept.add(place)
    blocks = [block for place, (_, block, _) in enumerate(sections) if place in kept]
    if len(kept) < len(sections):
        blocks.append(notice)
    return "".join((*blocks, about))


def description(answers, layers):
    return _render(_sections(answers, layers, True), _about(answers, True))


def layer_text(a, lyr):
    geometry = _geometry(lyr)
    title = lyr["name"]
    prefix = f"{title}: {_size(lyr)}."
    return {
        "title": title,
        "summary": _brief(_portal_text(prefix) + " " + summary(a, [lyr])),
        "description": _render(_sections(a, [lyr], False), _about(a, False)),
        "tags": _keywords([*tags(a, [lyr])[:MAX_TAGS - 1], geometry.split(" (")[0]]),
    }
