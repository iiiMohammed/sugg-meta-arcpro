# Release verification

A merge is not a release. A green test run, a software licence file or a matching checksum alone does not authorize one: each release needs the owner's approval.

## Check provenance before distribution

Record the reviewed commit, evidence of permission, applicable terms and any required attribution for each included component. Treat missing evidence as a release blocker.

Review [component origins](provenance.md) against the allow-lists in the packager. Check that the included code, tests and documentation can be offered under [Apache-2.0](../LICENSE), with any attribution they need. Keep development tooling and its separate MIT licence outside the product. Supply ArcPy through the user's licensed Pro installation.

Both archive types require the official [Apache License 2.0 text](https://www.apache.org/licenses/LICENSE-2.0.txt). The expected SHA-256 is `cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30`. If a notice is required, commit it as `NOTICE` before building and verify its inclusion in both archives. Repeat verification after changes. The data licence picker concerns the dataset only.

## Verify a pinned candidate

1. Start from a clean checkout. Record `git rev-parse HEAD` and confirm it matches the reviewed commit. Inspect all tracked files, branches, tags, commit messages, authors and blobs. Run `gitleaks git --redact --log-opts="--all --full-history -m"`. Check for private references, personal information, infrastructure identifiers and language issues. `python scripts/check_public.py HEAD` finds the common ones.
2. Run `python -m pytest -q` with pytest installed. Run `propy.bat tests/smoke_pro.py` in a licensed ArcGIS Pro environment. Repeat with `--table-selection one`, `--table-selection multiple` and `--table-selection empty`. Record the Pro build, Python and pytest versions, commands, output and source SHA.
3. Build both internal archives below. The toolbox contains the runtime, example, author documentation and README pictures. The source archive adds a fixed list of files for rebuilding and testing. Both read committed blobs from HEAD and omit Git history, development plans, local settings and user data.

```powershell
python scripts/package.py toolbox-review.zip --review
python scripts/package.py source-review.zip --source --review
```

4. After the owner's approval, set `$approvedDigest` to the licence digest above and build both candidates. The script compares this digest with the exact committed licence bytes. It cannot authenticate the approval or establish rights.

```powershell
python scripts/package.py toolbox.zip --license-sha256 $approvedDigest
python scripts/package.py source.zip --source --license-sha256 $approvedDigest
```

## Test the exact artifacts

1. Repeat each build to a new filename and compare SHA-256 digests. Inspect both manifests, links, licence and notices. Extract each archive into its own empty folder and run `gitleaks dir --redact` there. Review every file for private references, language and rights. Run the core suite from the extracted source. Git-only checks must also pass in the clean checkout.
2. Run `propy.bat tests/smoke_pro.py pair --package extracted --large` from the checkout, with `extracted` pointing to the extracted toolbox and `pair` a new directory. Check the Park answers and profile, saved project, rerun, source integrity, selection restoration, field suppression and cancellation. Repeat the selection tests against the package using separate output folders.
3. In a clean licensed installation, open the extracted toolbox from Catalog with a disposable project. Exercise defaults, permanently locked items, invalid inputs and the Cancel button. Review geoprocessing history and messages. Use synthetic data only.
4. Pass the exact two saved files to the supported format 1 consumer in isolation. Verify full names, stable IDs and acceptance. Change one answer in a copy and confirm rejection. Record the consumer revision and results. Do not publish a service.
5. Keep the `privacy` check required on `main`. Publish only with the owner's approval of this release. Verify any staged download against the approved digest and repeat the clean installation tests on those downloaded bytes. Block distribution for any failed or missing gate. Retain the previous version and matching project and JSON backups for rollback.

## Reproduce the performance comparison

Use a licensed, isolated Windows session with a clean checkout of each revision. Run all sizes in one reservation. The comparison harness is development tooling and stays out of the distribution archives.

```powershell
propy.bat tests/benchmark_pro.py --baseline ../baseline --output ../benchmark.jsonl
```

Record both revisions, the application build and Python version. Read the final completion record before accepting the results. Each size has one warmup and five measured rounds per case in rotating order. Compare the median of the five trials for each mode. Report sampled process memory separately. It includes cached data and excludes child processes. Discard any interrupted or overlapping batch.

The fixtures are 10,000 points, 200,000 square polygons, one million points and five million points. The profiler reads the entire layer without extra statistics. The default run includes statistics. The full run adds geometry validation. Standalone statistics and geometry timings measure individual operations. Neither performs the complete authoring workflow.

## Multiple reference revisions

Add one `--reference PATH` per additional clean checkout to include its three modes in each round of the same batch. The first reference appears as `reference1` in the event log. Check that all recorded commit values are distinct. For four builds, the three modes plus two shared native controls give fourteen cases per size and 280 measured trials across the standard four sizes.

Use `--parallel-controls` to include the candidate with the Parallel Processing Factor explicitly set to `0` and `50%` in each round. With four revisions this gives 320 measured trials. Run with no initial factor set. Check that the candidate restores the environment and that both control runs produce the same answers and profile as the regular full run, allowing only a change in the run date. These comparisons measure end-to-end effects. A requested percentage does not establish the number of active workers.

## Check the published files

Download both archives from the release page and compare their SHA-256 with the approved digests. Extract them and run the core suite from the source archive.
