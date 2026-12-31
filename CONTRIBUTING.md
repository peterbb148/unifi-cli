# Contributing

Start with a [GitHub issue](https://github.com/peterbb148/unifi-cli/issues).
Describe the problem, proposed change and how to verify it. Agree on the plan before coding.
For vulnerabilities, use [private reporting](SECURITY.md).

Create one branch per issue from current main in your clone. For example, for issue 42
use `git switch -c codex/42-example main`. Submit one pull request per issue.

After [setting up the checkout](README.md#run-from-source), run these checks locally.

```sh
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest
uv build
```

Use type hints, Google-style docstrings, four spaces and a 100-character line limit.
Include tests and update documentation with each behavior or delivery change.
Use synthetic examples and keep credentials and network identifiers out of fixtures and logs.
For dependency changes, regenerate and commit `uv.lock` with `uv lock`.

Link the issue in the PR with `Closes #42` (using your issue number), record verification
results and update the issue with completed and remaining work.

## Commit checks

Use Git 2.31 or newer for the all-files check (it uses `git ls-files --deduplicate`).
Install the hook once per clone and run the complete suite before opening a PR.

```sh
uv run --locked pre-commit install
uv run --locked pre-commit run --all-files
```

The hook scans staged text for secrets without verifying credentials over the network,
checks changed Python files with Ruff and runs strict mypy and pytest on every commit.
CI runs the same hooks across all tracked files on Ubuntu, macOS and Windows.
Use `uv run --locked ruff format .` to fix formatting and stage the changes again.
If a real secret is detected, remove it and revoke it if exposed.

PRs review runtime, development and unknown dependency scopes for vulnerabilities.
CodeQL scans Python and GitHub Actions.
CodeQL rescans main weekly. Dependabot checks uv and Actions dependencies weekly.
Pin actions to full commit SHAs and include the release tag in a comment.

## Operation inventory

The packaged inventory records method, path, operation ID, service and source version.
The reviewed baseline covers 15 Site Manager and 79 Network operations. All 94
operations have CLI commands. Regenerate from the [official index](https://developer.ui.com/llms.txt)
using the pinned inputs below in a POSIX shell. No console credentials are needed.

```sh
specs=$(mktemp -d)
curl -fsS https://developer.ui.com/site-manager/v1.0.0/openapi.json -o "$specs/site.json"
curl -fsS https://developer.ui.com/network/v11.1.69/openapi.json -o "$specs/network.json"
uv run --locked python scripts/inventory.py "$specs/site.json" "$specs/network.json"
git diff -- src/unifi_cli/operations.json
uv run --locked pytest tests/test_inventory.py
```

Name Typer groups and commands explicitly. Decorate each API callback with
`@bind(operation)` from `unifi_cli.inventory` and pass the same operation to
`unifi_cli.commands.execute`. Use the inventory's service and operation ID to identify it.
The coverage test walks the actual command tree. Register Network commands in
`src/unifi_cli/network.py` with the documented query parameters and body schema
and add a matching wire fixture to `tests/fixtures/network.json`. Supply the method, path,
query names, request body presence, success status and empty-response flag from the
reviewed spec. Update the coverage table and skill alongside commands. Keep tests offline.
