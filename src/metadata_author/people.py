# SPDX-License-Identifier: Apache-2.0
"""Tell from an Arabic label whether a field holds data about one person.

The words use the Latin spelling of arabic.py, without the article.
"""

import re
from functools import lru_cache

from . import arabic

# A role at the start of a label usually holds a name, as in manager of the school.
_ROLES = frozenset("""
    AmAm m&*n xTyb wkyl HArs wly TAlb TAlbh mdrs mElmh mrAqb mstlm qA}d mEd bAHv rASd zA}r mtbrE wAqf nAZr $Agl sA}q
    mft$ mhnds m$rf ms&wl ms}wl mdyr mdyrh mryD Tbyb mAlk SAHb mstAjr mstfyd Emyl mstxdm mwZf mndwb mrAjE mstvmr kfyl wSy
    wryv mtwfy mSAb sAkn mwATn mHrr kAtb bA}E m&jr sjyn nAxb mr$H mEtmr r}ys Emdh
""".split())
# These also mean a landmark, an amount, a factor, a shared thing, an operator or a sign, so a word for a name must stand before them.
_ROLES_AFTER_NAME = _ROLES | frozenset("""
    mblg mqdm EAml m$trk mm$ mvmvl mmvl fny msAH Amyn $yx m$try EDw mSwr mrxS mqym HAj Alzwj zwj zwjh Ab wAld wAldh Am jd Abn
    EA}lh Asrh qbylh $xS mtqdm mqAwl mntfE mrsl Dyf mstlf mqtrD mdyn dA}n mwql Twyb
""".split())
_ROLES_WITH_ARTICLE = frozenset("m$trk mqym mtqdm".split())
_NAMES = frozenset("Asm twqyE lqb knyh".split())
_REACHED = frozenset("rqm jwAl mwbAyl hAtf tlyfwn bryd Aymyl hwyh EnwAn skn HsAb wAtsAb twASl".split())
_FULL_NAME = frozenset("rbAEy vlAvy xmAsy kAml Awl Axyr".split())
_ALWAYS = frozenset("jwAl mwbAyl wAtsAb Aymyl knyh AybAn hwyh".split())
# The count or the kind of one thing is public, and its values are still screened. The condition or a date of someone is not, and
# neither is a total or a share, which can be a salary or a disability.
_COUNTS_AND_KINDS = frozenset("Edd AEdAd nwE AnwAE f}h f}At tSnyf".split())
# The entity that owns or is responsible
_BODIES = (["jhh", "mAlkh"], ["jhh", "ms&wlh"], ["jhh", "ms}wlh"])
# These begin with a word for a person or a name and mean an office, an organization or a thing.
_NO_PERSON = (("mqdm", "xdmh"), ("mr$H", "myAh"), ("kAtb", "Edl"), ("AmAm", "m$rwE"), ("rqm", "mSwr"))
_SENTENCES = (
    ("mqdm", "Tlb"), ("mqdm", "blAg"), ("mqdm", "$kwy"), ("mrxS", "lh"), ("klmh", "mrwr"), ("klmh", "sr"), ("rqm", "sry"),
    ("rxSh", "qyAdh"), ("sjl", "mdny"), ("jhh", "AtSAl"), ("rb", "Asrh"), ("rb", "EA}lh"), ("tAryx", "mylAd"), ("mblg", "En"),
    ("rqm", "wZyfy"), ("mlf", "Tby"), ("bTAqh", "AHwAl"),
    ("rqm", "Eskry"), ("qyd", "mhny"), ("qyd", "mrAqb"), ("mlf", "wZyfy"), ("bTAqh", "Eml"), ("EDwyh", "tAmynyh"), ("fSylh", "dm"),
    ("nmw*j", "twqyE"), ("Slh", "qrAbh"), ("qryb", "llTwAr}"), ("lwHh", "syArh"), ("lwHh", "mrkbh"), ("$qh", "$Agl"), ("syArh", "$Agl"),
    ("mdxl", "blAg"), ("mnzl", "mblg"), ("nA}b", "r}ys"), ("nA}b", "mdyr"), ("Amyn", "mstwdE"), ("Amyn", "mxzn"), ("Asm", "bAlkAml"), ("Asm", "kAmlA"),
)


def _stem(token):
    return token[2:] if token.startswith("Al") and len(token) > 3 else token


@lru_cache(maxsize=4096)
def read(label):
    """Return True for one person, False for a count, a kind or a place, and None when these words do not decide."""
    tokens = [token for token in arabic.Label(label).tokens if not token.isdigit() and token != "Q"] if arabic.is_arabic(label) else []
    found = [_stem(token) for token in tokens]
    if not found:
        return None
    if set(zip(found, found[1:])).intersection(_SENTENCES) or found[-1] == "bwAsTh" and len(found) > 1:
        return True
    # The signature on a paper belongs to a person. The signing of a contract is an event.
    if found[0] == "twqyE" and not {"Eqd", "Eqwd", "AtfAq", "AtfAqyh", "m*krh"}.intersection(found[1:2]):
        return True
    if tokens[0] == "Asm" and found[1:2] == ["jywlwjy"]:
        # Name of the geologist. With two articles it is the geological name.
        return True
    head, after = found[0], found[1:]
    # A word after the first one can name a second thing, such as the owner and his telephone.
    if (head in _COUNTS_AND_KINDS and len(after) == 1 and not after[0].startswith("w") or found in _BODIES or found == ["rmz", "brydy"]):
        # Latin words beside the Arabic ones can name a person, so the older rules read them.
        return None if re.search("[A-Za-z]", label) else False
    if set(zip(found, found[1:])).intersection(_NO_PERSON):
        return None
    # The number, the telephone or the mobile number of someone can take two words.
    while head in _REACHED and after and after[0] in _REACHED:
        head, after = after[0], after[1:]
    if head in _ALWAYS or head in _ROLES or tokens[0][2:] in _ROLES_WITH_ARTICLE and tokens[0].startswith("Al"):
        return True
    if (head in _NAMES or head in _REACHED) and after and after[0] in _ROLES_AFTER_NAME:
        return True
    return True if head == "Asm" and after and after[0] in _FULL_NAME else None


def words(label):
    """Return the words of an Arabic label without the article, in the Latin spelling of arabic.py."""
    return [_stem(token) for token in arabic.Label(label).tokens] if arabic.is_arabic(label) else []


def may_teach(label):
    """Say whether a label can mean a teacher. In most maps the same word means a landmark."""
    return words(label) in (["mElm"], ["Asm", "mElm"])


def about_school(label):
    return bool({"mdrsh", "TAlb", "TlAb", "txSS"}.intersection(words(label)))
