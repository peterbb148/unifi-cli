# UniFi CLI

An independent Python and Typer command-line project for the official UniFi Site Manager
and Network APIs. This project is unaffiliated with Ubiquiti.

**Development status** — The initial package supports `unifi --help` and `unifi --version`.
It makes no API requests and needs no credentials. Management commands and standalone
binaries are planned.

## Run from source

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and Git.
The package requires Python 3.12 or newer. The checkout selects Python 3.13 via uv.

```sh
git clone https://github.com/peterbb148/unifi-cli.git
cd unifi-cli
uv sync --locked
uv run --locked unifi --help
uv run --locked unifi --version
```

To install the executable on your PATH from the checkout, run `uv tool install .`.
Use `uv tool update-shell` if uv reports that its tool directory is missing from PATH.

## Roadmap

| Work | Tracking |
| --- | --- |
| Local hooks, continuous integration and security checks | [#2](https://github.com/peterbb148/unifi-cli/issues/2) |
| Shared client and OpenAPI coverage tests | [#3](https://github.com/peterbb148/unifi-cli/issues/3) |
| Site Manager commands | [#4](https://github.com/peterbb148/unifi-cli/issues/4) |
| Network commands for local and Connector access | [#5](https://github.com/peterbb148/unifi-cli/issues/5) |
| Weekly checks of [Ubiquiti's API specifications](https://developer.ui.com/llms.txt) | [#6](https://github.com/peterbb148/unifi-cli/issues/6) |
| macOS, Windows and Ubuntu binaries for the two latest stable releases | [#7](https://github.com/peterbb148/unifi-cli/issues/7) |

See [Contributing](CONTRIBUTING.md), [Security](SECURITY.md) and the [MIT license](LICENSE).
