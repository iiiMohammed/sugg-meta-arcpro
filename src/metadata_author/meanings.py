# SPDX-License-Identifier: Apache-2.0
"""Write a field meaning from its name, using word lists and published field standards only.

Every short form must be known. One unknown part leaves the meaning empty for the author.
"""
import re
from functools import lru_cache

from .glossary import DETAILS, FOREIGN, KEYS, PLAIN, SHORT, STANDARDS, UNIT_VARIES, WHOLE

# The basis of a name that is already plain English. The author still has to say what it means.
READABLE = "field name"

_LANGUAGES = {
    "ar": "Arabic", "bn": "Bengali", "de": "German", "el": "Greek", "en": "English", "es": "Spanish", "fa": "Persian",
    "fr": "French", "he": "Hebrew", "hi": "Hindi", "hu": "Hungarian", "id": "Indonesian", "it": "Italian",
    "ja": "Japanese", "ko": "Korean", "nl": "Dutch", "pl": "Polish", "pt": "Portuguese", "ru": "Russian",
    "sv": "Swedish", "tr": "Turkish", "uk": "Ukrainian", "ur": "Urdu", "vi": "Vietnamese", "zh": "Chinese",
    "zht": "Traditional Chinese",
}
_DONE = frozenset("""approved arrived assigned built certified closed collected completed created deleted due edited ended
    entered expired filed installed issued inspected last loaded modified opened paid planted published received
    recorded registered removed reported resolved reviewed revised signed started submitted updated verified""".split())
_LEADING = {"average": "Average", "minimum": "Minimum", "maximum": "Maximum", "median": "Median", "total": "Total"}
_HEADS = frozenset("code count date description id identifier name number status type".split())
# These qualify the head that follows, so "start date" must not become "date of the start".
_QUALIFIERS = frozenset("""alternate begin common create current effective end english exempt expiration expiry family final first full gross last
    legal local long main middle net next new old open original other parent preferred previous primary secondary short
    start sub target unique vacant valid ZIP""".split())
_UNITS = frozenset("acres centimeters feet hectares inches kilograms kilometers meters metres miles millimeters pounds tonnes tons".split())
_ADJECTIVE = re.compile(r"(?!(?:hospital|animal|material|mineral|terminal|canal|signal|total|interval|meal|metal|journal)$).+(?:al|ed|ing|ive|ic|ary|ory|ous|able|ible|ual)"
                        r"(?<!building)(?<!crossing)(?<!parking)(?<!category)(?<!territory)(?<!history)(?<!factory)(?<!library)(?<!boundary)(?<!clinic)(?<!traffic)(?<!housing)(?<!filing)(?<!hearing)(?<!salary)(?<!topic)")


def _tokens(name):
    name = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", name)
    return re.findall(r"[^\W\d_]+|\d+", name.casefold())


@lru_cache(maxsize=4096)
def _split(token):
    """Divide a joined word such as lastupdate. Return an empty tuple unless every part is a known word."""
    if len(token) < 6:
        return ()
    best = {0: ()}
    for end in range(1, len(token) + 1):
        for start in range(max(0, end - 16), end):
            part = token[start:end]
            # Two letters are too easy to find by chance, except the endings for an identifier and a code.
            known = (part in PLAIN and len(part) > 2) or (part in SHORT and len(part) > 3) or (part == "id" and end == len(token))
            if start in best and known and (end not in best or len(best[start]) + 1 < len(best[end])):
                best[end] = (*best[start], part)
    found = best.get(len(token), ())
    return found if 1 < len(found) <= 4 else ()


def _expand(tokens):
    """Return English words and whether a short form was replaced, or None when a part is unknown."""
    words, changed = [], False
    for token in tokens:
        if token.isdigit():
            words.append(token)
        elif token == "no" and words and token is tokens[-1]:
            words.append("number")
            changed = True
        elif token in SHORT:
            words.append(SHORT[token])
            changed = True
        elif token in PLAIN or (len(token) > 5 and token[-1] == "s" and token[:-1] in PLAIN):
            words.append(token)
        else:
            parts = _split(token)
            if not parts:
                return None
            for part in parts:
                words.append(SHORT.get(part, part))
            changed = True
    return [w for i, w in enumerate(words) if not (w == "code" and i and words[i - 1].endswith(" code"))], changed


def _language(all_tokens):
    """Name the language of a table from words that belong to one language list only."""
    votes, shares = {}, {}
    for language, entry in FOREIGN.items():
        own = {t for t in all_tokens if t in entry["words"] and t not in PLAIN and t not in SHORT}
        votes[language] = sum(1 + (len(t) > 4) for t in own)
        shares[language] = len(own) / max(1, len(all_tokens))
    ranked = sorted(votes, key=votes.get, reverse=True)
    if votes[ranked[0]] >= 3 and shares[ranked[0]] >= 0.12 and votes[ranked[0]] > votes[ranked[1]]:
        return ranked[0]
    return ""


def _translate(tokens, language):
    entry = FOREIGN[language]
    units, known, front = [], False, ""
    for token in tokens:
        if token in entry["skip"]:
            continue
        word = entry["words"].get(token)
        if word is None:
            if not (token.isdigit() or token in PLAIN or token in SHORT):
                return None
            word = SHORT.get(token, token)
        else:
            known = True
        if token in entry["before"]:
            front = f"{front} {word}".strip()
            continue
        units.append(f"{front} {word}".strip())
        front = ""
    if front:
        units.append(front)
    if not known or not units:
        return None
    if len(units) > 2 and not _HEADS.intersection((units[0], units[-1])):
        return None
    # nom_commune puts the head first. commune_nom already follows the English order.
    if entry["reverse"] and not (len(units) > 1 and units[-1] in _HEADS and units[0] not in _HEADS):
        units.reverse()
    return units


def _qualifies(word):
    return word in _QUALIFIERS or word.split()[0].isupper() or bool(_ADJECTIVE.fullmatch(word))


def _plural(text):
    if text.endswith(("s", "people", "children", "men", "staff", "population", "equipment", "ing")):
        return text
    return text[:-1] + "ies" if re.search(r"[^aeiou]y$", text) else text + "s"


def _upper(text):
    return text[0].upper() + text[1:]


def _phrase(words, numeric, temporal):
    """Turn the words into a short definition."""
    year = ""
    if "percent" in words and any(w.isdigit() and len(w) < 4 for w in words):
        # The number can be a percentile, a bracket or an age, so the name alone does not say.
        return ""
    if len(words) > 1 and re.fullmatch(r"(?:19|20)\d\d", words[-1]):
        words, year = words[:-1], f", {words[-1]}"
    if len(words) > 2 and words[-1].isdigit() and len(words[-1]) < 3:
        words, year = words[:-1], f" {int(words[-1])}"
    if any(w.isdigit() for w in words):
        # A number inside the name can belong to either neighbour, so keep the order of the name.
        crowded = words[0].isdigit() or year or any(a.isdigit() and b.isdigit() for a, b in zip(words, words[1:]))
        return "" if crowded else _upper(" ".join(words))
    if not numeric and {"minimum", "maximum"}.intersection(words):
        # In a text field, min can also mean lower case.
        return ""
    if len(words) > 1 and words[-1] in _LEADING:
        words = [words[-1], *words[:-1]]
    head, rest = words[-1], words[:-1]
    if words[-1] == "yes or no" and rest:
        return _upper(" ".join(rest)) + " (yes or no)" + year
    if words[0] in ("is", "has") and rest:
        return ("Whether this is " if words[0] == "is" else "Whether it has ") + " ".join(words[1:]) + year
    if words[0] in ("number", "count") and len(words) > 1 and (numeric or words[0] == "count"):
        return "Number of " + " ".join(words[2 if words[1] == "of" else 1:]) + year
    if words[0] == "percent" and len(words) > 1:
        return ("Percentage " if _qualifies(words[-1]) else "Percentage of ") + " ".join(words[2 if words[1] == "of" else 1:]) + year
    if words[0] in _LEADING and len(words) > 1:
        return " ".join((_LEADING[words[0]], *words[1:])) + year
    if rest and head in _UNITS and numeric:
        rest = rest[:-1] if len(rest) > 1 and rest[-1] == "in" else rest
        return f"{_upper(' '.join(rest))} in {head}{year}"
    joined = any(w in ("of", "and", "or", "per", "to", "by", "in", "on", "from", "for", "with", "at", "the", "date") for w in rest)
    if rest and not joined:
        if head in ("date", "time") and rest[-1] in _DONE:
            return f"{_upper(head)} {' '.join(rest)}{year}"
        if head in _DONE and temporal and head != "last":
            return f"Date {' '.join(words)}{year}"
        # Keep qualifiers beside the head: candidate last name is the last name of the candidate.
        kind = [head]
        while rest and _qualifies(rest[-1]):
            kind.insert(0, rest[-1])
            rest = rest[:-1]
        kind = " ".join(kind)
        if rest and head in ("name", "abbreviation", "description", "status", "date"):
            return f"{_upper(kind)} of the {' '.join(rest)}{year}"
        if rest and head == "code":
            return f"{_upper(kind)} for the {' '.join(rest)}{year}"
        if rest and head in ("id", "identifier"):
            return f"{_upper(kind[:len(kind) - len(head)] + 'identifier')} of the {' '.join(rest)}{year}"
        if rest and head in ("type", "category", "class"):
            return f"{_upper(kind)} of {' '.join(rest)}{year}"
        if rest and head == "count":
            return f"Number of {_plural(' '.join(rest))}{year}"
        if rest and head == "percent":
            return f"Percentage of {' '.join(words[:-1])}{year}"
    return _upper(" ".join("identifier" if w == "id" else w for w in words)) + year


def same_text(meaning, name):
    """Say whether two labels differ only in case, spaces or punctuation."""
    return re.sub(r"[\W_]+", "", meaning or "").casefold() == re.sub(r"[\W_]+", "", name).casefold()


_CLOCK = {"mo": "Month", "dy": "Day", "hr": "Hour", "mn": "Minute", "sec": "Second"}


class Table:
    """Hold what the column names of one table say about each other."""

    def __init__(self, names):
        folded = self.names = {name.casefold() for name in names}
        self.standards = [(title, entry["fields"]) for title, entry in STANDARDS.items()
                          if len(folded & entry["signature"]) >= entry["needs"]]
        # A lone name_id is an identifier. Beside name_fr and name_ja it is the Indonesian name.
        ends = {n[5:] for n in folded if n.startswith("name_")} & _LANGUAGES.keys() - {"id"}
        self.languages = _LANGUAGES if len(ends) > 2 else {k: v for k, v in _LANGUAGES.items() if k != "id"}
        bare = {re.sub(r"\W|_", "", n) for n in folded}
        self.clock = _CLOCK if len(bare & (_CLOCK.keys() | {"yr", "year", "sec"})) > 2 else {}
        self.language = _language({t for name in names for t in _tokens(name)})

    def detail(self, name):
        """Return the unit and date role that a recognized standard documents for a field."""
        for title, fields in self.standards:
            units, roles = DETAILS.get(title, ({}, {}))
            if name.casefold() in fields:
                return units.get(name.casefold(), ""), roles.get(name.casefold(), "")
        return "", ""

    def without_unit(self, name):
        """Say whether a recognized standard defines this field as something without a unit."""
        name = name.casefold()
        title = next((title for title, fields in self.standards if name in fields), None)
        return bool(title) and not self.detail(name)[0] and name not in UNIT_VARIES.get(title, ())

    def documented_key(self, name):
        """Say whether a recognized standard names this field as the identifier of a record."""
        return any(name.casefold() in KEYS.get(title, ()) for title, _ in self.standards)

    def spelled_out(self, name):
        """Return the name in full English words, to screen a short or foreign label for personal data."""
        tokens = _tokens(name)
        words = _translate(tokens, self.language) if self.language else None
        if not words:
            words = (_expand(tokens) or ([],))[0]
        return " ".join(words)

    def meaning(self, name, data_type):
        """Return (meaning, basis) or two empty strings."""
        key = name.casefold()
        for title, fields in self.standards:
            if key in fields:
                return fields[key], title
        if key in WHOLE:
            return WHOLE[key], "name rule"
        if key.strip("_") in self.clock:
            return self.clock[key.strip("_")], "name rule"
        numeric = data_type in ("SmallInteger", "Integer", "BigInteger", "Single", "Double")
        temporal = data_type in ("Date", "DateOnly", "TimestampOffset")
        tokens = _tokens(name)
        if not tokens or len(tokens) > 7 or tokens[0].isdigit():
            return "", ""
        base, _, ending = key.rpartition("_")
        # gender_ar is the Arabic text when gender or gender_en stands beside it.
        paired = data_type == "String" and ending == tokens[-1] and (
            {base, f"{base}_en"} & self.names - {key} or ending == "en" and self.names & {f"{base}_{c}" for c in _LANGUAGES.keys() - {"en", "id"}})
        if len(tokens) > 1 and tokens[-1] in self.languages and (paired or tokens[-2] in ("name", "label", "title")):
            start = _expand(tokens[:-1])
            if start:
                return f"{_upper(' '.join(start[0]))} in {_LANGUAGES[tokens[-1]]}", "name rule"
        if self.language:
            words = _translate(tokens, self.language)
            if words:
                text = _phrase(words, numeric, temporal)
                if text and not same_text(text, name):
                    return text, f"translated from {self.language}"
        found = _expand(tokens)
        if not found:
            return "", ""
        text = _phrase(found[0], numeric, temporal)
        if not text:
            return "", ""
        return text, READABLE if same_text(text, name) else "name rule"
