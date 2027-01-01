# Plan

1. **Values (FR1 to FR5), first pull request.** One function in `mdgen.py` decides after `suggest_fields` whether a field may show its values, and removes the list, the range, the statistics and the markers otherwise. All writers read the result, so no writer needs a rule of its own. Values stay in memory until meanings, keys and links are found. The form in `suggest_metadata.pyt` gets the tick. It is a new optional key in the answers, so old files stay valid.
2. **Meanings (FR6 to FR11), second pull request.** The words with two readings move to one table in `arabic.py` with what supports each reading. `fieldrules.py` compares name, alias and values before it returns a meaning. Units change in `fieldrules.unit_of`.
3. **Keys (FR12 to FR14), same pull request.** `_keep_one_key` and `_without_key` in `mdgen.py`.
4. **Documentation.** Author guide, SECURITY.md and README.
5. **Checks of each pull request.** Unit tests, the smoke test and the speed run in ArcGIS Pro 3.8, an independent review, and an attempt to break it on the exact commit.
6. **New blind trial.** The data is picked by title only after both pull requests are merged. The limits are fixed before the run, and it runs once.
7. **Verdict.** The independent reviewers get the new result and answer again.

Ready tools were looked at first: Presidio and DataProfiler can find personal data in values, but both need packages and language models that the author would have to install, and the final gate must not depend on recognizing a name. So the gate is one short list of allowed words. It builds on what is there: the domains and subtypes of the geodatabase, the SCOWL word lists and the existing readers of names and Arabic labels.

Risk: a wider rule can hide too much or change saved answers. So thousands of invented names and values are compared with the old version before each review.
