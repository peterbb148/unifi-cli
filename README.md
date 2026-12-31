# UniFi CLI

An independent Python and Typer command-line project for the official UniFi Site Manager
and Network APIs. This project is unaffiliated with Ubiquiti.

All 94 reviewed operations have named commands. See [Network coverage and examples](docs/network.md)
for 79 operations and [Site Manager coverage and examples](docs/site-manager.md) for 15.
Standalone binaries are planned.

## Run from source

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and Git.
The package requires Python 3.14 or newer. The checkout selects Python 3.14 via uv.

```sh
git clone https://github.com/peterbb148/unifi-cli.git
cd unifi-cli
uv sync --locked
uv run --locked unifi --help
uv run --locked unifi --version
uv run --locked unifi site-manager --help
uv run --locked unifi network --help
```

To install the executable on your PATH from the checkout, run `uv tool install .`.
Use `uv tool update-shell` if uv reports that its tool directory is missing from PATH.

## Roadmap

| Work | Tracking |
| --- | --- |
| [Commit checks and CI](CONTRIBUTING.md#commit-checks) | [#2](https://github.com/peterbb148/unifi-cli/issues/2) |
| [Shared client and OpenAPI coverage](CONTRIBUTING.md#operation-inventory) | [#3](https://github.com/peterbb148/unifi-cli/issues/3) |
| [Site Manager commands](docs/site-manager.md) | [#4](https://github.com/peterbb148/unifi-cli/issues/4) |
| [Network commands for local and Connector access](docs/network.md) | [#5](https://github.com/peterbb148/unifi-cli/issues/5) |
| Weekly checks of [Ubiquiti's API specifications](https://developer.ui.com/llms.txt) | [#6](https://github.com/peterbb148/unifi-cli/issues/6) |
| macOS, Windows and Ubuntu binaries for the two latest stable releases | [#7](https://github.com/peterbb148/unifi-cli/issues/7) |

See [Contributing](CONTRIBUTING.md), [Security](SECURITY.md) and the [MIT license](LICENSE).

## Connection settings

Site Manager uses a cloud key. Network defaults to local access. Pass `--target connector`
after a Network command to use the cloud route instead.
Help and version work without a configuration file. Client settings live under the
current user's home directory, independent of the working directory and installation path.

| Platform | File |
| --- | --- |
| macOS and Linux | `~/.config/unifi-cli/config.toml` |
| Windows | `%USERPROFILE%\.config\unifi-cli\config.toml` |

Use only the settings for the intended target. For example, a user with both Network
access methods could use this file.

```toml
local_ip = "192.0.2.1"
local_api_key = "<your local Network API key>"
local_verify_tls = true
# ca_file = "/absolute/path/to/local-ca.pem"
console_id = "example:123"
```

| Target | Settings | API key environment variable |
| --- | --- | --- |
| Site Manager | None | `UNIFI_SITE_MANAGER_API_KEY` |
| Local Network | `local_ip` or `local_url`, optional `local_api_key` and `ca_file` | `UNIFI_LOCAL_API_KEY` |
| Network via Connector | Console ID | `UNIFI_CONNECTOR_API_KEY` |

Replace the example IP and key before use. The key is stored in plaintext. Keep the file
private to your account (`chmod 600 ~/.config/unifi-cli/config.toml` on macOS and Linux).
An explicit `UNIFI_LOCAL_API_KEY` overrides the file, even if empty or invalid. Cloud
targets use their own environment variables exclusively.

`local_ip` accepts a bare IPv4 or IPv6 address and uses HTTPS on port 443. For a hostname
or custom port, replace that line with `local_url = "https://console.example.net:8443"`.
Set only one address field. By default the certificate must match the chosen address.
Cloud requests use `https://api.ui.com`. Local requests add `/proxy/network/integration`
to the origin. All targets require HTTPS and reject redirects.

For a private CA, set `ca_file` to an absolute path to the CA bundle. Setting
`local_verify_tls = false` disables certificate and hostname checks for direct Network
requests, ignores `ca_file` and emits a warning on stderr. Anyone impersonating the
console could receive your API key. Remove this setting or set it to `true` to restore
verification. Site Manager and Connector always verify TLS.

## API command conventions

The shared command handler emits indented JSON by default and compact, sorted JSON in
machine-readable mode. A single page preserves its response envelope. Combined pages
produce a JSON array, following Site Manager tokens or Network offsets. Generic Connector
requests support combined pages only for Network integration v1 paths and use offsets.
A successful HTTP 204 produces `null`. Errors go to stderr. Requests time out after 30 seconds of
network inactivity. Rate limits report the server's numeric retry delay when available.
The client never automatically replays requests.

Non-GET requests require interactive confirmation or explicit `--yes` for automation.
This includes read-only POST queries.

| Exit | Meaning |
| --- | --- |
| 0 | Success |
| 1 | API or response error, or declined confirmation |
| 2 | Usage, configuration or missing confirmation |
| 3 | Authentication or permission denied |
| 4 | Rate limited |
| 5 | Timeout or connection failure |

See the [Agent Skill](skills/unifi-cli/SKILL.md) for configuration guidance and
[operation inventory instructions](CONTRIBUTING.md#operation-inventory) for coverage.

The [weekly API monitor](CONTRIBUTING.md#api-monitor) compares published contracts
against the [reviewed coverage report](docs/api-coverage.md). Protect is monitored
only. Drive / UNAS Pro management is pending an official contract.
