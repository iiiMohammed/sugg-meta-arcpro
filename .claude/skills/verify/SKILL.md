---
name: verify
description: "Check a change to the metadata toolbox by running it and trying to break it. Use before committing any change to what the product does, but not for docs, specs or tests alone."
---

Run everything from the repository root. Invented data only: never a real project or map.

1. Offline: `python -m pytest -q` with pytest installed. For the rule you changed, call it on an invented layer and read the text it writes. Try to break it: no fields, all values empty, a personal field (its values must stay hidden), Arabic names, very long values, a selection.
2. **Package**: `python scripts/package.py --review <new folder>/toolbox-review.zip` builds from committed files, so make a local commit first and amend it if the check fails. Open the ZIP and check that your file is in it. A review ZIP is never distributed.
3. **Toolbox or ArcPy readers**: in a licensed ArcGIS Pro prompt run `propy.bat tests/smoke_pro.py`. Then open the tool yourself on a copy of a project, run it twice, and check that the second run keeps the saved answers.
   Opening the tool from its dialog needs someone at the screen. When you cannot do it, say so in the pull request.
4. Without ArcGIS Pro, say plainly in the pull request that this run was not done.
5. Say what you ran and what it showed, including what you did not run. If it did not start, give the error. Passing tests alone are not a check.

If a step here is wrong or missing, fix this file in the same change.
