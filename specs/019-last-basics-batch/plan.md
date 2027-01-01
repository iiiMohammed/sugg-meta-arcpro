# Plan

1. **One pull request**, because the parts are small and touch the same files.
   - Tick (FR1, FR2): `updateMessages` of the form, and the run messages and privacy text in `mdgen.py`.
   - Meanings (FR3 to FR9): the existing checks in `fieldrules.py` and the table of words with two readings in `arabic.py`. No new module.
   - Keys (FR10, FR11): the existing list of key names and the personal rules in `people.py`.
   - Words in the form (FR12, FR13): the messages, and the help file that ArcGIS Pro reads beside a Python toolbox, made by hand once.
2. **Compare** old and new on the layers of both trials and on thousands of invented names, before the review.
3. **Checks:** unit tests, an independent review, an attempt to break it, the smoke test, the speed run and the form by hand in ArcGIS Pro 3.8, all on the exact commit. Then merge.
4. **Trial:** the data is picked by title after the merge. Limits and keys are fixed first, it runs once, and two models that did not write the rules judge. A third settles differences.
5. **Verdict:** the independent reviewers answer again.

Risk: a rule that fills a gap can bring back a wrong guess. So FR9 needs a name and an alias that agree, and FR10 needs a different value in each record.
