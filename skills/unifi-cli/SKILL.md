---
name: unifi-cli
description: Manage UniFi Network directly or via Connector and use Site Manager for hosts, sites, devices, ISP metrics, SD-WAN, console Connector requests and local configuration guidance.
---

See the [command reference](references/commands.md) for registered commands and options.

Run `unifi --version` and `unifi --help` to verify the installed executable and available commands.
Check `unifi network --help` or `unifi site-manager --help` before using these commands. Older installations
may only support help and version. Do not infer connectivity from help output.

- Start with `unifi site-manager whoami`. Use `hosts list` and `sites list` under
  `unifi site-manager` to obtain IDs. Use `devices list --host-id HOST_ID` for inventory.
  Use `--json` for compact output and `--all` to combine token-paginated lists.
- For ISP history, use `isp-metrics get 5m --duration 24h` or check `isp-metrics query --help`
  for per-site JSON input. Use `sd-wan-configs list` before `sd-wan-configs status CONFIG_ID`.
- Generic `site-manager connector` commands use the Site Manager key and an explicit host ID.
  Check the target resource and obtain authorization before mutations. Non-GET requests
  require confirmation, including the ISP query. Only use `--yes` for authorized automation.
- Do not assume a UNAS Pro is visible or manageable.

## Network

Use `unifi network info` to check the application version. Commands target Network 11.1.69.
Direct local access is the default. For remote access, append `--target connector` to every
command, including site discovery. Get the site UUID from `unifi network sites list --all --json`
on that target. Use an explicit `--site SITE_ID` and ask when the intended site is ambiguous.

- Start with `unifi network devices list --site SITE_ID --all --json` or the equivalent
  `clients list`. A single page has a data envelope. Combined pages return an array.
- Check command help for resource IDs and `--filter` support. Preview bulk changes by
  listing the matching resources first. Confirm the target and scope with the user.
- Use `--body FILE` for JSON object inputs when required. Never use `--force` or `--yes`
  without authorization. Keep WiFi passwords, vouchers and private outputs out of logs.

## Configuration

Resolve settings from the user's home directory, regardless of the working directory.
Use `~/.config/unifi-cli/config.toml` on macOS and Linux and
`%USERPROFILE%\.config\unifi-cli\config.toml` on Windows.

- Site Manager uses `UNIFI_SITE_MANAGER_API_KEY` and needs no configuration file.
- Local Network uses a bare IPv4 or IPv6 `local_ip` over HTTPS, or an HTTPS `local_url`
  for a hostname or custom port. Set exactly one. TLS verification defaults to enabled.
  An optional `ca_file` must be an absolute path to the local CA bundle.
  Only on explicit request, `local_verify_tls = false` skips certificate and hostname
  checks and ignores `ca_file` for direct Network requests. An impersonator could
  receive the key. Cloud targets always verify TLS.
  The plaintext `local_api_key` belongs in the private user file (mode 600 on macOS/Linux).
  An explicitly set `UNIFI_LOCAL_API_KEY` takes precedence even if invalid.
- Network through Connector uses `UNIFI_CONNECTOR_API_KEY` and `console_id`.

Keep keys out of commands, chat and logs. Check presence without printing values or the file.
Do not switch targets or borrow a different key if the selected target fails.
