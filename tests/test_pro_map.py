# SPDX-License-Identifier: Apache-2.0
"""Offline checks for the map used by the licensed tests."""
import json
from pathlib import Path
from types import SimpleNamespace as Obj

import pytest
from pro_map import empty_map


def project(layers=()):
    def load(path, include_layout):
        source = json.loads(Path(path).read_text(encoding="utf-8"))["mapDefinition"]
        assert include_layout is False and source["layers"] == []
        return Obj(name=source["name"], listLayers=lambda: list(layers))
    return Obj(importDocument=load)


def test_map_comes_from_a_local_file_without_layers(tmp_path):
    assert empty_map(project(), tmp_path, "Park").name == "Park"
    with pytest.raises(AssertionError):
        empty_map(project(["Basemap"]), tmp_path, "Park")


@pytest.mark.parametrize("name", ["smoke_pro.py", "benchmark_pro.py"])
def test_licensed_tests_never_create_a_default_map(name):
    assert "createMap" not in Path(__file__).with_name(name).read_text(encoding="utf-8")
