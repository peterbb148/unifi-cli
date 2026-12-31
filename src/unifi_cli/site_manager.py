"""Named Site Manager v1 commands."""

import json
from pathlib import Path
from typing import Annotated, Literal

import httpx
import typer

from unifi_cli.commands import execute
from unifi_cli.config import Target
from unifi_cli.inventory import bind, inventory

app = typer.Typer(no_args_is_help=True, help="Query UniFi Site Manager and proxy console requests.")
hosts = typer.Typer(no_args_is_help=True)
sites = typer.Typer(no_args_is_help=True)
devices = typer.Typer(no_args_is_help=True)
metrics = typer.Typer(no_args_is_help=True)
sd_wan = typer.Typer(no_args_is_help=True)
connector = typer.Typer(no_args_is_help=True)
app.add_typer(hosts, name="hosts", help="Inspect consoles visible to this account.")
app.add_typer(sites, name="sites", help="List managed sites.")
app.add_typer(devices, name="devices", help="List devices by host.")
app.add_typer(metrics, name="isp-metrics", help="Retrieve ISP metrics by time or site.")
app.add_typer(sd_wan, name="sd-wan-configs", help="Inspect SD-WAN configurations and status.")
app.add_typer(connector, name="connector", help="Forward JSON requests to a specified console.")

OPS = {op.operation_id: op for op in inventory() if op.service == "site-manager"}
CLOUD = Target.SITE_MANAGER
JsonOutput = Annotated[bool, typer.Option("--json", help="Print compact, sorted JSON.")]
PageSize = Annotated[int | None, typer.Option(min=1, help="Number of items per page.")]
NextToken = Annotated[str | None, typer.Option(help="Continue from this pagination token.")]
AllPages = Annotated[bool, typer.Option("--all", help="Combine all remaining pages into an array.")]
Yes = Annotated[bool, typer.Option("--yes", help="Confirm this non-GET request without prompting.")]
Interval = Annotated[Literal["5m", "1h"], typer.Argument(help="Metric sampling interval.")]
Body = Annotated[Path | None, typer.Option("--body", help="Path to a UTF-8 JSON object file.")]
Console = Annotated[str, typer.Argument(help="Site Manager console (host) ID.")]
ProxyPath = Annotated[
    str, typer.Argument(help="Application path, e.g. proxy/network/integration/v1/sites.")
]
Query = Annotated[
    list[str] | None, typer.Option("--query", help="Repeat KEY=VALUE for query parameters.")
]


def page_params(page_size: int | None, next_token: str | None) -> httpx.QueryParams:
    """Omit unspecified parameters so the server controls defaults."""
    params = {}
    if page_size is not None:
        params["pageSize"] = str(page_size)
    if next_token is not None:
        params["nextToken"] = next_token
    return httpx.QueryParams(params)


@app.command("whoami")
@bind(OPS["whoami"])
def whoami(json_output: JsonOutput = False) -> None:
    """Show the identity associated with the Site Manager key."""
    execute(OPS["whoami"], CLOUD, json_output=json_output)


@hosts.command("list")
@bind(OPS["listHosts"])
def list_hosts(
    page_size: PageSize = None,
    next_token: NextToken = None,
    all_pages: AllPages = False,
    json_output: JsonOutput = False,
) -> None:
    """List visible hosts and their reported state."""
    execute(
        OPS["listHosts"],
        CLOUD,
        params=page_params(page_size, next_token),
        all_pages=all_pages,
        json_output=json_output,
    )


@hosts.command("get")
@bind(OPS["getHostByID"])
def get_host(host_id: str, json_output: JsonOutput = False) -> None:
    """Show the host identified by HOST_ID."""
    execute(OPS["getHostByID"], CLOUD, path={"id": host_id}, json_output=json_output)


@sites.command("list")
@bind(OPS["listSites"])
def list_sites(
    page_size: PageSize = None,
    next_token: NextToken = None,
    all_pages: AllPages = False,
    json_output: JsonOutput = False,
) -> None:
    """List sites with their host and site IDs."""
    execute(
        OPS["listSites"],
        CLOUD,
        params=page_params(page_size, next_token),
        all_pages=all_pages,
        json_output=json_output,
    )


@devices.command("list")
@bind(OPS["listDevices"])
def list_devices(
    host_id: Annotated[
        list[str] | None, typer.Option(help="Filter by host ID. Repeat for multiple hosts.")
    ] = None,
    time: Annotated[
        str | None, typer.Option(help="Last processed device timestamp (RFC 3339).")
    ] = None,
    page_size: PageSize = None,
    next_token: NextToken = None,
    all_pages: AllPages = False,
    json_output: JsonOutput = False,
) -> None:
    """List devices grouped by host."""
    params = page_params(page_size, next_token)
    for value in host_id or []:
        params = params.add("hostIds[]", value)
    if time is not None:
        params = params.set("time", time)
    execute(OPS["listDevices"], CLOUD, params=params, all_pages=all_pages, json_output=json_output)


@sd_wan.command("list")
@bind(OPS["listSDWanConfigs"])
def list_configs(json_output: JsonOutput = False) -> None:
    """List SD-WAN configurations."""
    execute(OPS["listSDWanConfigs"], CLOUD, json_output=json_output)


@sd_wan.command("get")
@bind(OPS["getSDWanConfigByID"])
def get_config(config_id: str, json_output: JsonOutput = False) -> None:
    """Show a specific SD-WAN configuration."""
    execute(OPS["getSDWanConfigByID"], CLOUD, path={"id": config_id}, json_output=json_output)


@sd_wan.command("status")
@bind(OPS["getSDWanConfigStatus"])
def config_status(config_id: str, json_output: JsonOutput = False) -> None:
    """Show status for an SD-WAN configuration."""
    execute(OPS["getSDWanConfigStatus"], CLOUD, path={"id": config_id}, json_output=json_output)


@metrics.command("get")
@bind(OPS["getISPMetrics"])
def get_metrics(
    interval: Interval,
    begin_timestamp: Annotated[
        str | None, typer.Option(help="Earliest timestamp (RFC 3339).")
    ] = None,
    end_timestamp: Annotated[str | None, typer.Option(help="Latest timestamp (RFC 3339).")] = None,
    duration: Annotated[
        str | None, typer.Option(help="24h for 5m, or 7d or 30d for 1h. Excludes timestamps.")
    ] = None,
    json_output: JsonOutput = False,
) -> None:
    """Fetch ISP metrics for a relative or absolute time range."""
    if duration is not None:
        if begin_timestamp is not None or end_timestamp is not None:
            raise typer.BadParameter("--duration cannot be combined with timestamps")
        if duration not in {"5m": ("24h",), "1h": ("7d", "30d")}[interval]:
            raise typer.BadParameter("Use 24h for 5m or 7d/30d for 1h")
    values = {
        "beginTimestamp": begin_timestamp,
        "endTimestamp": end_timestamp,
        "duration": duration,
    }
    params = httpx.QueryParams({k: v for k, v in values.items() if v is not None})
    execute(
        OPS["getISPMetrics"], CLOUD, path={"type": interval}, params=params, json_output=json_output
    )


def read_body(file: Path) -> dict[str, object]:
    """Read an object without including file contents in diagnostics."""
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
        json.dumps(data, allow_nan=False, ensure_ascii=False).encode("utf-8")
    except OSError, ValueError:
        raise typer.BadParameter("Cannot read --body as UTF-8 JSON") from None
    if not isinstance(data, dict):
        raise typer.BadParameter("--body must contain a JSON object")
    return data


@metrics.command("query")
@bind(OPS["queryISPMetrics"])
def query_metrics(
    interval: Interval,
    body: Annotated[
        Path, typer.Option("--body", help="JSON file with a sites array of hostId/siteId pairs.")
    ],
    yes: Yes = False,
    json_output: JsonOutput = False,
) -> None:
    """Query ISP metrics for selected sites by POST."""
    data = read_body(body)
    rows = data.get("sites")
    if (
        not isinstance(rows, list)
        or not rows
        or any(
            not isinstance(row, dict)
            or not all(isinstance(row.get(k), str) and row[k] for k in ("hostId", "siteId"))
            for row in rows
        )
    ):
        raise typer.BadParameter("--body requires sites with hostId and siteId")
    execute(
        OPS["queryISPMetrics"],
        CLOUD,
        path={"type": interval},
        body=data,
        yes=yes,
        json_output=json_output,
    )


def forward(
    operation_id: str,
    console_id: str,
    path: str,
    query: list[str] | None,
    json_output: bool,
    *,
    body: Path | None = None,
    yes: bool = False,
    all_pages: bool = False,
) -> None:
    """Build a console request with explicit path segments and repeated query values."""
    params = httpx.QueryParams()
    for pair in query or []:
        key, sep, value = pair.partition("=")
        if not key or not sep:
            raise typer.BadParameter("--query requires KEY=VALUE")
        params = params.add(key, value)
    if "?" in path or "#" in path:
        raise typer.BadParameter(
            "Supply a path without a query or fragment. Use --query for parameters."
        )
    execute(
        OPS[operation_id],
        CLOUD,
        path={"id": console_id, "path": path.removeprefix("/")},
        params=params,
        body=read_body(body) if body is not None else None,
        yes=yes,
        all_pages=all_pages,
        json_output=json_output,
    )


@connector.command("get")
@bind(OPS["ConnectorGet"])
def connector_get(
    console_id: Console,
    path: ProxyPath,
    query: Query = None,
    all_pages: AllPages = False,
    json_output: JsonOutput = False,
) -> None:
    """Forward GET. Combined pages require a Network integration v1 list."""
    forward("ConnectorGet", console_id, path, query, json_output, all_pages=all_pages)


@connector.command("delete")
@bind(OPS["ConnectorDelete"])
def connector_delete(
    console_id: Console,
    path: ProxyPath,
    query: Query = None,
    yes: Yes = False,
    json_output: JsonOutput = False,
) -> None:
    """Forward DELETE to the specified console resource."""
    forward("ConnectorDelete", console_id, path, query, json_output, yes=yes)


@connector.command("post")
@bind(OPS["ConnectorPost"])
def connector_post(
    console_id: Console,
    path: ProxyPath,
    body: Body = None,
    query: Query = None,
    yes: Yes = False,
    json_output: JsonOutput = False,
) -> None:
    """Forward POST with an optional JSON object."""
    forward("ConnectorPost", console_id, path, query, json_output, body=body, yes=yes)


@connector.command("put")
@bind(OPS["ConnectorPut"])
def connector_put(
    console_id: Console,
    path: ProxyPath,
    body: Body = None,
    query: Query = None,
    yes: Yes = False,
    json_output: JsonOutput = False,
) -> None:
    """Forward PUT with an optional JSON object."""
    forward("ConnectorPut", console_id, path, query, json_output, body=body, yes=yes)


@connector.command("patch")
@bind(OPS["ConnectorPatch"])
def connector_patch(
    console_id: Console,
    path: ProxyPath,
    body: Body = None,
    query: Query = None,
    yes: Yes = False,
    json_output: JsonOutput = False,
) -> None:
    """Forward PATCH with an optional JSON object."""
    forward("ConnectorPatch", console_id, path, query, json_output, body=body, yes=yes)
