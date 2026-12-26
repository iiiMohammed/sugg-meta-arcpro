# SPDX-License-Identifier: Apache-2.0
"""Offline map metadata authoring for ArcGIS Pro."""

# A selected standalone table needs a live ArcPy handle even between tool
# invocations. Keep it across reader reloads and release it on deselection.
if "_selected_tables" not in globals():
    _selected_tables = {}
