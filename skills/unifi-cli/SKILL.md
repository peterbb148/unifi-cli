---
name: unifi-cli
description: Check the independent unifi CLI installation and explain its per-user connection settings. Use for UniFi CLI configuration questions or version checks.
---

Run `unifi --version` and `unifi --help` to verify the installed executable and available commands.
This revision exposes help and version only. The shared API client is internal.
Do not claim access to a console or a working connection from these checks.

Resolve settings from the user's home directory, regardless of the working directory.
Use `~/.config/unifi-cli/config.toml` on macOS and Linux and
`%USERPROFILE%\.config\unifi-cli\config.toml` on Windows.

- Site Manager uses `UNIFI_SITE_MANAGER_API_KEY` and needs no configuration file.
- Local Network uses a bare IPv4 or IPv6 `local_ip` over HTTPS, or an HTTPS `local_url`
  for a hostname or custom port. Set exactly one. The certificate must match the address.
  An optional `ca_file` must be an absolute path to the local CA bundle.
  The plaintext `local_api_key` belongs in the private user file (mode 600 on macOS/Linux).
  An explicitly set `UNIFI_LOCAL_API_KEY` takes precedence even if invalid.
- Network through Connector uses `UNIFI_CONNECTOR_API_KEY` and `console_id`.

Keep keys out of commands, chat and logs. Check presence without printing values or the file.
Do not switch targets or borrow a different key if the selected target fails.
