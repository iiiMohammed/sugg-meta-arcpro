# Project status

The lists of tasks were written while each specification was built, and some boxes stayed open. Version 0.2.0 holds all of these specifications. It passed the smoke test in ArcGIS Pro 3.8 before its release. Number 017 is not used.

[Spec 001](specs/001-standalone-toolbox/spec.md) covers standalone authoring and the format 1 pair that other tools read.

[Spec 003](specs/003-open-data-benchmark/spec.md) covers the [open data benchmark](benchmarks/open_data/README.md) used to compare suggestions before and after a change.

[Spec 002](specs/002-complete-profile/spec.md) adds codes, domains, subtypes, final meanings and portal-ready item metadata. Its [checklist](specs/002-complete-profile/tasks.md) shows what was checked.

[Spec 004](specs/004-missing-values-and-units/spec.md) separates placeholders such as `-999` from real values and suggests more units. Its [checklist](specs/004-missing-values-and-units/tasks.md) records verification.

[Spec 005](specs/005-units-for-measured-fields/spec.md) asks for units only for measured fields.

[Spec 006](specs/006-meanings-keys-and-links/spec.md) adds better field meanings, keys and links between tables, in three stages. Its [checklist](specs/006-meanings-keys-and-links/tasks.md) shows what is built.

[Spec 007](specs/007-readme-screenshots/spec.md) sets the rules for the README pictures.

[Spec 008](specs/008-known-limits/spec.md) states the known limits in the README.

[Spec 009](specs/009-readme-showcase/spec.md) shows what the tool finds by itself in an invented city.

[Spec 010](specs/010-readable-output/spec.md) rewrites the metadata text so that people can read it.

[Spec 011](specs/011-left-out-layers/spec.md) warns about layers that the tool leaves out and sets the public version number.

[Spec 012](specs/012-standard-files/spec.md) adds optional DCAT-AP 3 and Croissant 1.1 files. Its [checklist](specs/012-standard-files/tasks.md) shows what is built.

[Spec 014](specs/014-larger-dictionary/spec.md) adds a larger English dictionary and reads Arabic field names. It came with version 0.2.0.

[Spec 013](specs/013-context-and-source-descriptions/spec.md) uses the table around a field and the field definitions kept in the source.

[Spec 015](specs/015-record-checks/spec.md) lists the records that break the domains, subtypes and links of the data. Its [checklist](specs/015-record-checks/tasks.md) shows what is built.

[Spec 016](specs/016-spatial-record/spec.md) adds three rules for features and dates, finds more keys and hides more names of people. Its [checklist](specs/016-spatial-record/tasks.md) shows what is built.

[Spec 018](specs/018-finish-basics/spec.md) shows values only for fields that are known to be harmless, and leaves doubtful meanings open.

[Spec 019](specs/019-last-basics-batch/spec.md) is the last batch of the basics. Its figures are in the known limits of the [README](README.md).

[Spec 020](specs/020-ai-suggestions/spec.md) adds the optional and experimental tool that asks an AI model for field meanings. It is on main and not yet in a released version.
