# Contributing

Read [docs/development.md](docs/development.md) before you change anything. It has the test commands and the release steps.

## Where to look

- Run the tests for a change: [Testing a change](docs/development.md#testing-a-change).
- Run the whole suite in parallel: [Parallel test runner](docs/development.md#parallel-test-runner).
- Check the gate against its oracle and mutants: [Oracle and mutation tests](docs/development.md#oracle-and-mutation-tests).
- Change what the gate allows or denies: [Changing the gate's behaviour on purpose](docs/development.md#changing-the-gates-behaviour-on-purpose).
- Cut a release: [Release steps](docs/development.md#release-steps).
- Run the release verdict: `python3.12 tests/run_suite.py release --verdict PATH [--tag vX.Y.Z]` runs the whole suite, checks that the versions and the tag agree, and writes the verdict file. Quote that file in the release notes. No person or agent types the verdict.
- The version bump covers five files: the four manifests and `CITATION.cff`.
- Before the tag, fill `TODO-ORCID`, `TODO-DOI` and `TODO-NAME-FORM` in `CITATION.cff`, then run `cffconvert --validate`. The dev machine does not have `cffconvert`.

## Three rules

1. **One feature, two commits.** The first commit is the change. The second bumps the version across the four manifests and `CITATION.cff`.
2. **Work in a worktree.** Real sessions run the hooks from the main tree, so a half-edited hook runs in someone's analysis.
3. **Push and tag only on request.** The installed plugin follows `origin/main`, so a push is a release. 1.0.0 is tagged from `release/1.0`, never from `main`.

The reasons and the other standing choices are in [docs/decisions.md](docs/decisions.md).
