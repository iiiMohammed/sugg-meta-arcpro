# SPDX-License-Identifier: Apache-2.0
"""Create an empty map from a local file, so a test never requests the active portal's basemap."""
import json
from pathlib import Path


def document(name):
    return {"type": "CIMMapDocument", "version": "3.0.0", "build": 0,
            "mapDefinition": {"type": "CIMMap", "name": name, "uRI": f"CIMPATH={name}/{name}.json", "mapType": "Map",
                              "layers": [], "spatialReference": {"wkid": 4326, "latestWkid": 4326}}}


def empty_map(project, folder, name):
    path = Path(folder) / (name + ".mapx")
    path.write_text(json.dumps(document(name)), encoding="utf-8")
    created = project.importDocument(str(path), include_layout=False)
    assert created.name == name and not created.listLayers(), "The imported map is not empty"
    return created
