# Site Manager v1.0.0

**Coverage: 15 of 15 operations mapped, 0 unmapped.** This report covers the
[official Site Manager OpenAPI document](https://developer.ui.com/site-manager/v1.0.0/openapi.json).
The CLI fixtures exercise every command with synthetic success and error responses.
Live cloud access and device-specific support are unverified.

## Getting started

Create a Site Manager API key at [UniFi Site Manager](https://unifi.ui.com/) and inject
it into the process environment as `UNIFI_SITE_MANAGER_API_KEY`. Start with read-only
permissions. Do not pass keys as command arguments. All commands here use the Site Manager
key, including the generic Connector commands. Local configuration cannot disable cloud TLS.

```sh
unifi site-manager whoami
unifi site-manager hosts list --all --json
unifi site-manager sites list --page-size 10
unifi site-manager devices list --host-id HOST_ID --all
```

Use the host ID returned by `hosts list` and site IDs returned by `sites list`.
Every command accepts `--help` and `--json`. Without `--json` output is indented.
See [output and error conventions](../README.md#api-command-conventions).

## Command coverage and examples

Prefix each example with `unifi site-manager`. Replace uppercase identifiers with your
own IDs. Connector write examples use illustrative resource paths and require the target
application's documented path, payload and permission. Review the destination before confirming.

| Operation ID | HTTP | Example after `unifi site-manager` |
| --- | --- | --- |
| whoami | GET /v1/whoami | `whoami --json` |
| listHosts | GET /v1/hosts | `hosts list --page-size 10` |
| getHostByID | GET /v1/hosts/{id} | `hosts get HOST_ID` |
| listSites | GET /v1/sites | `sites list --next-token TOKEN` |
| listDevices | GET /v1/devices | `devices list --host-id HOST_A --host-id HOST_B --time 2026-06-15T07:21:27Z` |
| getISPMetrics | GET /v1/isp-metrics/{type} | `isp-metrics get 5m --duration 24h` |
| queryISPMetrics | POST /v1/isp-metrics/{type}/query | `isp-metrics query 1h --body sites.json` |
| listSDWanConfigs | GET /v1/sd-wan-configs | `sd-wan-configs list` |
| getSDWanConfigByID | GET /v1/sd-wan-configs/{id} | `sd-wan-configs get CONFIG_ID` |
| getSDWanConfigStatus | GET /v1/sd-wan-configs/{id}/status | `sd-wan-configs status CONFIG_ID` |
| ConnectorGet | GET /v1/connector/consoles/{id}/*path | `connector get HOST_ID proxy/network/integration/v1/sites --query limit=10` |
| ConnectorPost | POST /v1/connector/consoles/{id}/*path | `connector post HOST_ID proxy/APP/integration/v1/RESOURCE --body create.json` |
| ConnectorPut | PUT /v1/connector/consoles/{id}/*path | `connector put HOST_ID proxy/APP/integration/v1/RESOURCE/ID --body replace.json` |
| ConnectorPatch | PATCH /v1/connector/consoles/{id}/*path | `connector patch HOST_ID proxy/APP/integration/v1/RESOURCE/ID --body changes.json` |
| ConnectorDelete | DELETE /v1/connector/consoles/{id}/*path | `connector delete HOST_ID proxy/APP/integration/v1/RESOURCE/ID` |

### Lists and time ranges

Hosts, sites and devices accept `--page-size`, `--next-token` and `--all`.
A single page includes the response envelope. Use its `nextToken` to resume, or use
`--all` for one array of all remaining rows. Devices accept repeated `--host-id`
filters and an RFC 3339 last-processed timestamp via `--time`.

For ISP metrics use interval `5m` with duration `24h`, or `1h` with `7d` or `30d`.
For an absolute range omit duration and use RFC 3339 timestamps.

```sh
unifi site-manager isp-metrics get 1h --begin-timestamp 2026-06-01T00:00:00Z --end-timestamp 2026-06-02T00:00:00Z
```

For `isp-metrics query` provide a JSON file such as `sites.json`. Each entry requires
`hostId` and `siteId` and can include `beginTimestamp` and `endTimestamp`.

```json
{"sites": [{"hostId": "HOST_ID", "siteId": "SITE_ID"}]}
```

### Connector

Requires console firmware 5.0.3 or later and access to the console. Pass the application
path after the console ID. A single leading slash is optional. Supply query parameters
separately using repeated `--query KEY=VALUE` options. For GET, `--all` combines
offset-based lists under `proxy/network/integration/v1/`. The client handles JSON
responses and HTTP 204. Streaming and binary transfers are outside this command group.

POST, PATCH and PUT accept an optional `--body` file containing a UTF-8 JSON object.
All non-GET calls, including the ISP query, prompt for confirmation. Noninteractive
scripts must explicitly supply `--yes`.

### UNAS Pro visibility

The contract defines generic host fields such as `id`, `hardwareId`, `type` and
`reportedState`. Device records can expose `model`, `productLine`, `status` and
`version`. It does not specify whether a UNAS Pro will appear or define storage
management operations. See [#16](https://github.com/peterbb148/unifi-cli/issues/16).
