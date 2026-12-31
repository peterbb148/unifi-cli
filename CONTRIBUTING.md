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

## API monitor

The [API monitor](.github/workflows/api-monitor.yml) checks the
[official index](https://developer.ui.com/llms.txt) Mondays at 06:27 UTC and on
manual dispatch. Dispatches outside main and pull requests changing the monitor
or baseline run a read-only preview. Run `uv run --locked -m scripts.monitor` to compare locally.
The read-only comparison lists affected operations and schemas, including
same-version changes. No console connection or UniFi credentials are needed.

The monitor validates documents against bundled OpenAPI 3.0 and 3.1 schemas
before fingerprinting them. For 3.1 it also checks schema objects against
JSON Schema 2020-12. The current vendor contracts require three exceptions.
Network publishes an empty license object and schema names with spaces or
parentheses. Only names already in the reviewed baseline are exempt from the
naming rule. Protect omits the response description for HTTP 201 on
`POST /v1/arm-profiles`. The monitor still validates the contents of these schemas
and fingerprints the original documents unchanged.

The baseline records canonical document, operation and schema SHA-256 digests.
It retains the URL version independently of the document version. Protect currently
publishes version 0.0.0 inside its document and omits operation IDs. Service,
HTTP method and path identify operations. Missing required listings, malformed
contracts, redirects and download errors fail the run. Drive remains pending until
a contract appears. Its first discovery updates #16. Once its baseline is accepted,
disappearance is an error. Tracking a contract does not implement its commands.

### Publishing setup

Install a dedicated GitHub App on this repository with read/write access to Contents,
Issues and Pull requests. Set Actions variable `UNIFI_MONITOR_CLIENT_ID` and Actions
secret `UNIFI_MONITOR_PRIVATE_KEY` (the PEM private key). Keep the Actions setting
for creating and approving pull requests off. Only a changed contract on main
requests a short-lived installation token. Missing credentials fail publication.
After merge run `gh workflow run api-monitor.yml --ref main` and inspect the
API monitor job summary. An unchanged run skips all writes.

### Reviewing a proposal

The monitor reuses an open tracking issue and draft branch. It stops before
overwriting manual work. If the draft lacks the main commit used to generate
the proposal, rebase the draft onto main and rerun the workflow. The publisher
never force-pushes a rebase. To reproduce a proposal on a clean issue branch use
`uv run --locked -m scripts.monitor --prepare`. This replaces generated files.
The monitor stages the proposed inventory before loading fresh CLI processes
to generate and check the skill reference and calculate coverage. If a removed
or renamed operation ID prevents CLI startup, the draft flags the existing
reference as unverified. Repair those registrations before regenerating it.
Review the full upstream documents for compatibility, including changes with
no operation or schema differences. Every proposal is treated as potentially
breaking. CI fails while `api/REVIEW.md` exists.

1. Reconcile the inventory, implementations, tests, fixtures and documentation.
   Restore working bindings first if renamed or removed IDs prevent CLI startup.
2. Run `uv run --locked -m scripts.monitor --coverage` and
   `uv run --locked -m scripts.skill_reference`. Only registered Typer commands
   appear in the reference. Review hand-written skill guidance for changed behavior.
3. Remove `api/REVIEW.md` after review and stage all changes. Run
   `uv run --locked pre-commit run --all-files`. The offline
   `uv run --locked -m scripts.skill_reference --check` also runs in required CI.
4. Mark the PR ready, request Copilot review on the final revision, resolve findings
   and wait for human approval. The monitor never approves or merges.
