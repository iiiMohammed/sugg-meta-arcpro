# Performance targets

Each target is a limit, not a wish. When a change could slow down something in this table, run its command before and after the change on the same machine and put both numbers in the pull request. Over the target: fix it, or say in the pull request why the limit has to move.

To make something faster, first write the new, lower target here. Then change, measure and repeat until the measurement meets it, and update the baseline.

Baselines: 2026-12-25, on a 4-core Linux container.

| What | Baseline | Target | Command |
|---|---|---|---|
| Scan 100,000 rows with 6 fields, without the ArcPy cursor | 0.35 s median | at most 0.6 s | `python benchmarks/profile_speed.py` |

## Not measured yet

- The whole tool in ArcGIS Pro. `tests/benchmark_pro.py` compares two checkouts there. Target: the new version takes at most 10% longer than the one before it at 200,000 rows.
