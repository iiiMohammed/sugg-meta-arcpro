# Suggest Metadata for ArcGIS Pro constitution

Version 1.1.0, ratified 2026-12-22, revised 2027-01-01 (principle 1, for specification 020).

1. The toolbox runs offline inside ArcGIS Pro, and every feature that is on by default works without a network, a model or credentials. It never publishes a service or modifies source rows. Only a separate, optional tool may send names, aliases and types of fields to a model that the author chose, and only after the author has seen and approved the exact list. Values of the data are never sent.
2. Use English for all repository content, form labels, messages and generated prose. Preserve source identifiers and values. Keep personal field values out of metadata, logs and profiles.
3. Keep data analysis independent of ArcPy wherever possible. Keep saved answers, profile versions and provenance testable across consumers.
4. Use Spec Kit for changes. Approve a specification and plan before implementation. Review changes on a branch and test with synthetic data before submitting a pull request.
5. Changes to these principles require a documented revision and review of affected specifications.
