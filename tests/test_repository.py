# SPDX-License-Identifier: Apache-2.0
"""Development files and dependency boundaries for each release snapshot."""
import hashlib
import json
import subprocess
import unicodedata
from pathlib import Path

import pytest

from metadata_author import mdgen

BASE = Path(__file__).resolve().parents[1]
LICENCE = "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"


def test_release_runtime_has_an_explicit_licence():
    assert hashlib.sha256((BASE / "LICENSE").read_bytes()).hexdigest() == LICENCE
    for module in (BASE / "src").rglob("*.py*"):
        if module.suffix in {".py", ".pyt"}:
            header = module.read_text(encoding="utf-8").splitlines()[:3]
            assert "# SPDX-License-Identifier: Apache-2.0" in header


def check_picture(name):
    """Pictures live in one folder and carry pixels only, without text, time or camera records."""
    assert name.startswith("docs/images/"), name
    data = (BASE / name).read_bytes()
    assert data.startswith(b"\x89PNG\r\n\x1a\n"), name
    kinds, start = set(), 8
    while start < len(data):
        kinds.add(data[start + 4:start + 8])
        start += int.from_bytes(data[start:start + 4], "big") + 12
    assert start == len(data) and kinds == {b"IHDR", b"IDAT", b"IEND"}, name


@pytest.mark.skipif(not (BASE / ".git").exists(), reason="Needs tracked paths from a Git checkout")
def test_repository_writing_and_attribution():
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=BASE)
    paths = tracked.decode().split("\x00")
    for name in paths:
        if not name:
            continue
        if name.endswith(".png"):
            check_picture(name)
            content = ""
        else:
            content = (BASE / name).read_text(encoding="utf-8-sig")
        for c in set(content + name):
            assert not c.isalpha() or "LATIN" in unicodedata.name(c, ""), name
    if any(name.startswith((".claude/", ".specify/")) for name in paths):
        notice = "docs/third-party/spec-kit-MIT.txt"
        assert notice in paths
        assert "MIT License" in (BASE / notice).read_text(encoding="utf-8")


def test_configuration_template_can_be_used_across_maps():
    sample = json.loads((BASE / "config/metadata-defaults.example.json").read_bytes())
    assert sample["classification"] in mdgen.CLASSIFICATIONS and sample["update_frequency"] in mdgen.FREQUENCIES
    assert not {"title_en", "purpose_en", "licence", "licence_id"}.intersection(sample)
    assert all(key and "/" not in key and entry["meaning_en"] and isinstance(entry["unit"], str)
               for key, entry in sample["fields"].items())
    assert not mdgen.looks_personal(json.dumps(sample))
