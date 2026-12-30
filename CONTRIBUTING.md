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
