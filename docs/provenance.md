# Component review

The standalone product targets [Apache-2.0](../LICENSE). The following inventory concerns the two archives built by [the packager](../scripts/package.py).

| Contents | Implementation basis and scope |
| --- | --- |
| `src/suggest_metadata.pyt` | New form, validation, local metadata updates and recoverable file replacement. The visible tool, parameter keys and file locations follow the authoring contract. |
| `src/metadata_author/readers.py` and package initializer | New integration with the ArcPy installation supplied by the user. Handles map queries, temporary views, selection state and statistics. No provider binaries or templates included. |
| `mdgen.py` | New field accumulator, screening rules and English text generation. Data examples come from the user's input at runtime. |
| `fieldrules.py` | New identifier parser with original field descriptions. Administrative column names and language suffixes are recognized for interoperability. The links and identifiers for data licences are choices for data authors. No third-party glossary, data files or licence picker text from an external application is bundled. |
| `meanings.py`, `glossary.py` and `arabic.py` | New rules, with word lists compiled for this project from the field names of public datasets. Field names of public formats are recognized for interoperability and described in this project's own short wording. No dataset is bundled. |
| `context.py` | New rules for this project. The field names of the UK Office for National Statistics and the US Census Bureau are recognized for interoperability. |
| `words.py` | English word lists from [SCOWL](http://wordlist.aspell.net/), in the selection of the npm package `wordlist-english` 1.2.1, up to size 60. They were shortened and divided anew. [NOTICE](../NOTICE) holds the required notices, and both archives include it. |
| `missing.py`, `checks.py` and `shapes.py` | New rules for this project: values that stand for no value, records that break a rule, and comparison of stored sizes and places with the shapes. |
| `exposure.py` and `people.py` | New rules for this project that decide which fields may show their values, with its own word lists. |
| `standards.py` | New writer for DCAT-AP 3 and Croissant 1.1. Names and addresses of the public code lists are used for interoperability. |
| `ai.py` | New client for the public OpenAI chat protocol with the Python standard library. No model, service or key is bundled. |
| `src/suggest_metadata.SuggestMetadata.pyt.xml` and `src/suggest_metadata.SuggestMeanings.pyt.xml` | Help text written for this project. |
| `profile.py` | New projection onto format 1. Retains existing property names, tool identifier, serialization rules and byte digest for interoperability. |
| README and its pictures | Invented city from `tests/showcase.py`, written for this project. The pictures are the project's own captures of ArcGIS Pro. No customer data. |
| Author guide and example defaults | Park inventory example written for this project. No customer data. |
| Source-only tests, settings and packager | New synthetic fixtures and Pro exercise, project regression cases and deterministic Git packaging. |

The [COD standards](https://knowledge.base.unocha.org/wiki/spaces/imtoolbox/pages/5717557250/COD%2BStandards) describe the administrative boundary naming convention. This project does not supply any boundary dataset. ArcGIS Pro and its Python environment must be installed and licensed separately.

The development checkout also contains Spec Kit 1.3.2 commands, templates and scripts. Keep its [MIT licence](third-party/spec-kit-MIT.txt) with those files. Both product archives omit the development integrations, specifications, comparison harness and Git history.

Before a release, record contributor authority and any required notices for the exact snapshot, following the [release checks](release.md).
