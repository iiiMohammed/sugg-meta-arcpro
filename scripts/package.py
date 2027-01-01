# SPDX-License-Identifier: Apache-2.0
"""Build reproducible toolbox and source ZIPs from allow-listed Git blobs."""
import argparse
import hashlib
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APACHE_SHA256 = "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"
FILES = (
    "README.md",
    "config/metadata-defaults.example.json",
    "docs/author-guide.md",
    "docs/images/catalog-toolbox.png",
    "docs/images/showcase-buildings.png",
    "docs/images/showcase-districts.png",
    "docs/images/showcase-map.png",
    "docs/images/showcase-permits.png",
    "docs/images/showcase-stops.png",
    "docs/images/showcase-trees.png",
    "docs/images/tool-fields.png",
    "docs/images/tool-form.png",
    "src/suggest_metadata.SuggestMeanings.pyt.xml",
    "src/suggest_metadata.SuggestMetadata.pyt.xml",
    "src/suggest_metadata.pyt",
    "src/metadata_author/__init__.py",
    "src/metadata_author/ai.py",
    "src/metadata_author/arabic.py",
    "src/metadata_author/checks.py",
    "src/metadata_author/context.py",
    "src/metadata_author/exposure.py",
    "src/metadata_author/fieldrules.py",
    "src/metadata_author/glossary.py",
    "src/metadata_author/mdgen.py",
    "src/metadata_author/meanings.py",
    "src/metadata_author/missing.py",
    "src/metadata_author/people.py",
    "src/metadata_author/profile.py",
    "src/metadata_author/readers.py",
    "src/metadata_author/shapes.py",
    "src/metadata_author/standards.py",
    "src/metadata_author/words.py",
)
SOURCE_EXTRAS = (
    ".gitattributes",
    ".gitignore",
    "pytest.ini",
    "scripts/package.py",
    "tests/pro_map.py",
    "tests/showcase.py",
    "tests/smoke_pro.py",
    "tests/test_package.py",
    "tests/test_repository.py",
    "tests/test_showcase.py",
    "tests/unit/test_ai.py",
    "tests/unit/test_arabic.py",
    "tests/unit/test_basics.py",
    "tests/unit/test_checks.py",
    "tests/unit/test_context.py",
    "tests/unit/test_exposure.py",
    "tests/unit/test_fieldrules.py",
    "tests/unit/test_mdgen.py",
    "tests/unit/test_keys.py",
    "tests/unit/test_last_basics.py",
    "tests/unit/test_links.py",
    "tests/unit/test_meanings.py",
    "tests/unit/test_missing.py",
    "tests/unit/test_people.py",
    "tests/unit/test_profile.py",
    "tests/unit/test_readers.py",
    "tests/unit/test_shapes.py",
    "tests/unit/test_standards.py",
    "tests/unit/test_toolbox.py",
)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def contents_at(sha, source):
    tree = {}
    for entry in git("ls-tree", "-r", "-z", sha).split(b"\0"):
        if entry:
            metadata, name = entry.split(b"\t", 1)
            tree[name.decode()] = metadata.split()[0]
    paths = FILES + (SOURCE_EXTRAS if source else ())
    paths += tuple(name for name in ("LICENSE", "NOTICE") if name in tree)
    contents = {}
    for name in paths:
        if tree.get(name) not in (b"100644", b"100755"):
            raise SystemExit(f"Expected a regular committed file at {name}.")
        data = git("cat-file", "blob", f"{sha}:{name}")
        if name in ("LICENSE", "NOTICE") and not data.decode("utf-8-sig").strip():
            raise SystemExit(f"Empty {name} in the candidate.")
        contents[name] = data
    return contents


def build(output, review=False, source=False, license_sha256=None):
    if review and not output.name.endswith("-review.zip"):
        raise SystemExit("Use a filename ending in -review.zip for an internal build.")
    if git("rev-parse", "--show-prefix").strip():
        raise SystemExit("Build from a checkout with the project at its Git root.")
    sha = git("rev-parse", "HEAD").decode().strip()
    contents = contents_at(sha, source)
    if "LICENSE" not in contents:
        raise SystemExit("No software LICENSE in the candidate.")
    if hashlib.sha256(contents["LICENSE"]).hexdigest() != APACHE_SHA256:
        raise SystemExit("Expected the exact Apache-2.0 licence text.")
    if not review and (license_sha256 or "").lower() != APACHE_SHA256:
        raise SystemExit("Pass the approved LICENSE digest with --license-sha256.")
    with zipfile.ZipFile(output, "x") as archive:
        for name, data in contents.items():
            entry = zipfile.ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data)
    with zipfile.ZipFile(output) as archive:
        if archive.namelist() != list(contents) or any(archive.read(n) != data for n, data in contents.items()):
            raise RuntimeError("The package did not match the Git commit.")
    print(sha, len(contents), "files", hashlib.sha256(output.read_bytes()).hexdigest(), output.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--source", action="store_true", help="Include the packager and core verification suite.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--review", action="store_true", help="Internal testing only. Never distribute this build.")
    mode.add_argument("--license-sha256", help="SHA-256 of the software LICENSE from the approved rights record.")
    args = parser.parse_args()
    build(args.output, args.review, args.source, args.license_sha256)
