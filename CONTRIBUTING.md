# Contributing

Read [docs/development.md](docs/development.md) before you change anything. It has the test commands and the release steps.

## Where to look

- Run the tests for a change: [Testing a change](docs/development.md#testing-a-change).
- Run the whole suite in parallel: [Parallel test runner](docs/development.md#parallel-test-runner).
- Check the gate against its oracle and mutants: [Oracle and mutation tests](docs/development.md#oracle-and-mutation-tests).
- Change what the gate allows or denies: [Changing the gate's behaviour on purpose](docs/development.md#changing-the-gates-behaviour-on-purpose).
- Cut a release: [Release steps](docs/development.md#release-steps).

## Three rules

1. **One feature, two commits.** The first commit is the change. The second bumps the version across the manifests.
2. **Work in a worktree.** Real sessions run the hooks from the main tree, so a half-edited hook runs in someone's analysis.
3. **Push and tag only on request.** The installed plugin follows `origin/main`, so a push is a release.

The reasons and the other standing choices are in [docs/decisions.md](docs/decisions.md).
