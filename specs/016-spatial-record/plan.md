# Plan

1. **Standard file (FR1 to FR5).** Put aside. No file of the standards changes.
2. **Rules (FR6 to FR10).** Add the three rules to `checks.py` without ArcPy. `readers.check_rules` adds the shape as bytes and the point to the second read only when a rule needs them. Keep a 128-bit hash for each record, so that memory stays small.
3. **Text.** Extend the author guide and the lines of **Check these**.
4. **Tests.** Unit tests, the smoke test and the speed comparison at 200,000 rows with the box on and off.
5. **Comparison.** Draw at least 15 unread tables, freeze the toolbox first, and run both tools once.
6. **Review.** An independent review and an attempt to break it on the exact commit, then merge.

It is one pull request. It follows spec 015 and the test on an enterprise geodatabase.
