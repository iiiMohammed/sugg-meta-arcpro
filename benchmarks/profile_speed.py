# SPDX-License-Identifier: Apache-2.0
"""Time the pure Python row scan on synthetic rows (PERFORMANCE.md). No ArcGIS needed.

    python benchmarks/profile_speed.py

It leaves out the ArcPy cursor. `tests/benchmark_pro.py` times the whole tool in ArcGIS Pro.
"""
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from metadata_author import mdgen  # noqa: E402

ROWS, TRIALS = 100_000, 5
FIELDS = [("objectid", "OBJECTID", "OID", None), ("name", "Name", "String", None), ("kind", "Kind", "String", None),
          ("height_m", "Height", "Double", None), ("lanes", "Lanes", "Integer", None), ("notes", "Notes", "String", None)]


def rows():
    return ((i, f"Road {i % 5000}", ("main", "side", "ramp")[i % 3], i % 977 / 10, i % 6, None if i % 4 else "Routine")
            for i in range(ROWS))


def main():
    data = list(rows())
    seconds = []
    for trial in range(TRIALS + 1):
        start = time.perf_counter()
        result = mdgen.profile(FIELDS, iter(data))
        if trial:  # the first is a warm-up
            seconds.append(time.perf_counter() - start)
        assert [f["rows"] for f in result] == [ROWS] * len(FIELDS)
    middle = statistics.median(seconds)
    print(f"{ROWS:,} rows x {len(FIELDS)} fields: median {middle:.2f} s, slowest {max(seconds):.2f} s, "
          f"{ROWS * len(FIELDS) / middle:,.0f} values per second")


if __name__ == "__main__":
    main()
