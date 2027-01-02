# SPDX-License-Identifier: Apache-2.0
"""The archives contain only approved paths and committed bytes."""
import hashlib
import importlib.util
import posixpath
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("source", [False, True])
def test_package_matches_git_and_rebuilds_identically(tmp_path, source):
    if not (ROOT / ".git").exists():
        pytest.skip("Package comparison requires a Git checkout")

    def build(name):
        path = tmp_path / name
        flags = ["--source"] if source else []
        subprocess.run([sys.executable, "scripts/package.py", "--review", *flags, str(path)], cwd=ROOT, check=True)
        return path

    first = build("first-review.zip")
    assert first.read_bytes() == build("second-review.zip").read_bytes()
    expected = {"README.md", "docs/author-guide.md", "config/metadata-defaults.example.json",
                "src/suggest_metadata.pyt", "src/suggest_metadata.SuggestMetadata.pyt.xml", "src/metadata_author/__init__.py", "src/metadata_author/readers.py",
                "src/metadata_author/profile.py", "src/metadata_author/fieldrules.py", "src/metadata_author/mdgen.py",
                "src/metadata_author/missing.py", "src/metadata_author/arabic.py", "src/metadata_author/glossary.py",
                "src/metadata_author/meanings.py", "src/metadata_author/shapes.py", "src/metadata_author/context.py", "src/metadata_author/exposure.py",
                "src/metadata_author/checks.py", "src/metadata_author/people.py",
                "src/metadata_author/standards.py", "src/metadata_author/words.py", "src/metadata_author/ai.py", "src/suggest_metadata.SuggestMeanings.pyt.xml"}
    expected.update(f"docs/images/{name}.png" for name in (
        "catalog-toolbox", "showcase-buildings", "showcase-districts", "showcase-map", "showcase-permits",
        "showcase-stops", "showcase-trees", "tool-fields", "tool-form"))
    if source:
        expected.update({".gitattributes", ".gitignore", "pytest.ini", "scripts/package.py", "tests/pro_map.py",
                         "tests/showcase.py", "tests/smoke_pro.py", "tests/test_package.py", "tests/test_showcase.py",
                         "tests/test_repository.py", "tests/unit/test_arabic.py", "tests/unit/test_basics.py", "tests/unit/test_people.py", "tests/unit/test_checks.py", "tests/unit/test_context.py", "tests/unit/test_exposure.py",
                         "tests/unit/test_fieldrules.py", "tests/unit/test_mdgen.py",
                         "tests/unit/test_missing.py", "tests/unit/test_keys.py", "tests/unit/test_last_basics.py", "tests/unit/test_links.py",
                         "tests/unit/test_missing.py", "tests/unit/test_meanings.py",
                         "tests/unit/test_profile.py", "tests/unit/test_readers.py", "tests/unit/test_shapes.py",
                         "tests/unit/test_standards.py", "tests/unit/test_toolbox.py", "tests/unit/test_ai.py"})
    expected.add("LICENSE")
    names = subprocess.check_output(["git", "ls-tree", "--name-only", "HEAD"], cwd=ROOT).decode().splitlines()
    expected.update({"LICENSE", "NOTICE"}.intersection(names))
    with zipfile.ZipFile(first) as archive:
        assert len(archive.namelist()) == len(expected) and set(archive.namelist()) == expected
        for path in expected:
            data = archive.read(path)
            assert data == subprocess.check_output(["git", "show", "HEAD:" + path], cwd=ROOT)
            if path.endswith(".md"):
                text = data.decode()
                for link in re.findall(r"\]\(([^)]+)\)", text) + re.findall(r'<img src="([^"]+)"', text):
                    if "://" not in link and not link.startswith("#"):
                        assert posixpath.normpath(posixpath.join(posixpath.dirname(path), link)) in expected


@pytest.mark.parametrize("review", [True, False])
def test_missing_or_substituted_terms_stop_the_build(packager, tmp_path, review):
    module, files = packager
    target = tmp_path / "tools-review.zip"
    del files["LICENSE"]
    with pytest.raises(SystemExit, match="No software LICENSE"):
        module.build(target, review=review)
    files["LICENSE"] = b"Different terms"
    supplied = hashlib.sha256(files["LICENSE"]).hexdigest()
    with pytest.raises(SystemExit, match="Apache-2.0"):
        module.build(target, review=review, license_sha256=supplied)
    assert not target.exists()


@pytest.fixture
def packager(monkeypatch):
    """Exercise invalid and future licensed trees without editing the checkout."""
    spec = importlib.util.spec_from_file_location("package", ROOT / "scripts/package.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    files = {name: b"fixture" for name in module.FILES + module.SOURCE_EXTRAS}
    files.update({"LICENSE": (ROOT / "LICENSE").read_bytes(), "NOTICE": b"Fixture notice", "metadata/Transit.json": b"private"})

    def git(*args):
        if args == ("rev-parse", "--show-prefix"):
            return b"\n"
        if args[0] == "rev-parse":
            return b"revision"
        if args[0] == "ls-tree":
            return b"".join(f"100644 blob id\t{name}\0".encode() for name in files)
        assert args[:2] == ("cat-file", "blob")
        return files[args[2].split(":", 1)[1]]

    monkeypatch.setattr(module, "git", git)
    return module, files


@pytest.mark.parametrize("source", [False, True])
def test_check_approved_licence_before_opening_archive(packager, tmp_path, source):
    module, files = packager
    output = tmp_path / "distribution.zip"
    for digest in (None, "0" * 64):
        with pytest.raises(SystemExit, match="approved LICENSE"):
            module.build(output, source=source, license_sha256=digest)
        assert not output.exists()
    valid = hashlib.sha256(files["LICENSE"]).hexdigest()
    module.build(output, source=source, license_sha256=valid)
    with zipfile.ZipFile(output) as archive:
        assert archive.read("LICENSE") == files["LICENSE"]
        assert archive.read("NOTICE") == files["NOTICE"]
        assert "metadata/Transit.json" not in archive.namelist()


@pytest.mark.parametrize("name", ["LICENSE", "NOTICE"])
def test_empty_legal_file_rejected(packager, tmp_path, name):
    module, files = packager
    files[name] = b"\xef\xbb\xbf \r\n"
    with pytest.raises(SystemExit, match=f"Empty {name}"):
        module.build(tmp_path / "distribution.zip", license_sha256=hashlib.sha256(files["LICENSE"]).hexdigest())


def test_symlink_cannot_substitute_for_licence(packager, tmp_path, monkeypatch):
    module, _ = packager
    git = module.git

    def symlink(*args):
        data = git(*args)
        return data.replace(b"100644 blob id\tLICENSE", b"120000 blob id\tLICENSE")

    monkeypatch.setattr(module, "git", symlink)
    with pytest.raises(SystemExit, match="regular committed file at LICENSE"):
        module.build(tmp_path / "test-review.zip", review=True)


def test_review_mode_requires_labelled_filename(packager, tmp_path):
    module, _ = packager
    with pytest.raises(SystemExit, match="-review.zip"):
        module.build(tmp_path / "distribution.zip", review=True)

@pytest.mark.skipif(not shutil.which("git"), reason="Needs Git to create an enclosing checkout")
def test_nested_extraction_cannot_read_from_a_parent_repository(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    nested = tmp_path / "download" / "scripts"
    nested.mkdir(parents=True)
    script = nested / "package.py"
    shutil.copyfile(ROOT / "scripts" / "package.py", script)
    output = tmp_path / "local-review.zip"
    result = subprocess.run([sys.executable, str(script), str(output), "--review"],
                            cwd=tmp_path, text=True, capture_output=True, check=False)
    assert result.returncode and "Git root" in result.stderr
    assert not output.exists()
