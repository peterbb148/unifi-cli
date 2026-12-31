"""End-to-end Typer requests against synthetic Site Manager responses."""

import json
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from rich.text import Text
from typer.testing import CliRunner

from unifi_cli.cli import app
from unifi_cli.client import Client
from unifi_cli.config import Target
from unifi_cli.inventory import bindings

RUNNER = CliRunner()
PREFIX = ["site-manager"]
STAMP = "2026-06-15T07:21:27Z"
PROXY = "/v1/connector/consoles/h:1/proxy/network/integration/v1/sites"
PAGE = "pageSize=2&nextToken=a%2Bb"
PAYLOAD = {"sites": [{"hostId": "h", "siteId": "s"}]}
CASES = [
    ("whoami", "GET", "/v1/whoami", ""),
    ("hosts list --page-size 2 --next-token a+b", "GET", "/v1/hosts", PAGE),
    ("hosts get h:1", "GET", "/v1/hosts/h:1", ""),
    ("sites list --page-size 2 --next-token a+b", "GET", "/v1/sites", PAGE),
    (
        f"devices list --host-id h --host-id i --time {STAMP} --page-size 2 --next-token a+b",
        "GET",
        "/v1/devices",
        f"{PAGE}&hostIds[]=h&hostIds[]=i&time={STAMP}",
    ),
    ("sd-wan-configs list", "GET", "/v1/sd-wan-configs", ""),
    ("sd-wan-configs get cfg", "GET", "/v1/sd-wan-configs/cfg", ""),
    ("sd-wan-configs status cfg", "GET", "/v1/sd-wan-configs/cfg/status", ""),
    ("isp-metrics get 1h --duration 7d", "GET", "/v1/isp-metrics/1h", "duration=7d"),
    ("isp-metrics query 5m --body input.json", "POST", "/v1/isp-metrics/5m/query", ""),
    (
        "connector get h:1 /proxy/network/integration/v1/sites --query limit=2 --query tag=a=b --query tag=c",
        "GET",
        PROXY,
        "limit=2&tag=a%3Db&tag=c",
    ),
    ("connector delete h:1 proxy/network/integration/v1/sites/s", "DELETE", PROXY + "/s", ""),
    (
        "connector patch h:1 proxy/network/integration/v1/sites/s --body input.json",
        "PATCH",
        PROXY + "/s",
        "",
    ),
    (
        "connector put h:1 proxy/network/integration/v1/sites/s --body input.json",
        "PUT",
        PROXY + "/s",
        "",
    ),
    ("connector post h:1 proxy/network/integration/v1/sites --body input.json", "POST", PROXY, ""),
]


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Isolate config, request files and credentials on all platforms."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("UNIFI_SITE_MANAGER_API_KEY", "synthetic-cloud-fixture")
    monkeypatch.chdir(tmp_path)
    Path("input.json").write_text(json.dumps(PAYLOAD))


def test_fixture_coverage() -> None:
    """Require one distinct CLI fixture for every registered Site Manager command."""
    commands = {name for name, op in bindings(app) if op.service == "site-manager"}
    assert len(commands) == len(CASES) == 15
    for args, *_ in CASES:
        matched = [
            name for name in commands if ("site-manager " + args + " ").startswith(name + " ")
        ]
        assert len(matched) == 1
        commands.remove(matched[0])
    assert not commands


@pytest.mark.parametrize(("args", "method", "path", "query"), CASES)
@pytest.mark.parametrize("status", [200, 403])
def test_command(args: str, method: str, path: str, query: str, status: int) -> None:
    """Verify wire format, confirmation, help and sanitized responses for each command."""
    sent: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        """Capture an actual HTTPX request without leaving the process."""
        sent.append(request)
        return httpx.Response(
            status, json={"result": 1} if status == 200 else {"detail": "sensitive"}
        )

    client = Client(Target.SITE_MANAGER, transport=httpx.MockTransport(respond))
    argv = PREFIX + args.split()
    with patch("unifi_cli.commands.Client", return_value=client) as factory:
        help_result = RUNNER.invoke(app, [*argv, "--help"])
        assert help_result.exit_code == 0 and "--json" in Text.from_ansi(help_result.stdout).plain
        if method != "GET":
            denied = RUNNER.invoke(app, argv)
            assert denied.exit_code == 2 and "--yes" in denied.stderr
            argv.append("--yes")
        factory.assert_not_called()
        result = RUNNER.invoke(app, [*argv, "--json"])
        factory.assert_called_once_with(Target.SITE_MANAGER)
    assert len(sent) == 1
    request = sent[0]
    assert request.method == method
    assert str(request.url).split("?")[0] == "https://api.ui.com" + path
    assert request.url.params == httpx.QueryParams(query)
    assert request.headers["X-API-Key"] == "synthetic-cloud-fixture"
    if "--body" in argv:
        assert json.loads(request.content) == PAYLOAD
    else:
        assert request.content == b""
    if status == 200:
        assert result.exit_code == 0 and result.stdout.strip() == '{"result":1}'
    else:
        assert result.exit_code == 3 and not result.stdout
        assert "HTTP 403" in result.stderr and "sensitive" not in result.stderr


@pytest.mark.parametrize("command", ["hosts list", "devices list", "sites list"])
def test_all_pages(command: str) -> None:
    """Keep the original page size and encode the next token exactly once."""

    def respond(request: httpx.Request) -> httpx.Response:
        """Return two synthetic pages."""
        assert request.url.params["pageSize"] == "1"
        if "nextToken" not in request.url.params:
            return httpx.Response(200, json={"data": [1], "nextToken": "a+b"})
        assert request.url.params["nextToken"] == "a+b"
        return httpx.Response(200, json={"data": [2]})

    client = Client(Target.SITE_MANAGER, transport=httpx.MockTransport(respond))
    with patch("unifi_cli.commands.Client", return_value=client):
        result = RUNNER.invoke(app, [*PREFIX, *command.split(), "--all", "--page-size", "1"])
    assert result.exit_code == 0 and json.loads(result.stdout) == [1, 2]


@pytest.mark.parametrize(
    "args",
    [
        "hosts list --page-size 0",
        "isp-metrics get 5m --duration 7d",
        "isp-metrics get 1h --duration 7d --end-timestamp now",
        "isp-metrics query 5m --body missing.json --yes",
        "isp-metrics query 5m --body bad.json --yes",
        "connector post c test --body invalid.json --yes",
        "connector get c /path?query=value",
        "connector get c path --query invalid",
    ],
)
def test_invalid(args: str) -> None:
    """Reject invalid inputs before acquiring credentials or issuing a request."""
    Path("bad.json").write_text('{"sites":[{"siteId":"s"}]}')
    Path("invalid.json").write_text('{"sensitive"')
    with patch("unifi_cli.commands.Client") as factory:
        result = RUNNER.invoke(app, [*PREFIX, *args.split()])
        assert result.exit_code == 2 and "sensitive" not in result.output
        factory.assert_not_called()


def test_metrics_range() -> None:
    """Map explicit RFC 3339 bounds to the two documented query names."""
    end = "2026-06-15T08:21:27Z"
    with patch("unifi_cli.site_manager.execute") as execute:
        result = RUNNER.invoke(
            app,
            [
                *PREFIX,
                "isp-metrics",
                "get",
                "5m",
                "--begin-timestamp",
                STAMP,
                "--end-timestamp",
                end,
            ],
        )
    assert result.exit_code == 0
    assert execute.call_args.kwargs["params"] == httpx.QueryParams(
        {"beginTimestamp": STAMP, "endTimestamp": end}
    )


def test_missing_cloud_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Do not use the local key for a cloud command."""
    monkeypatch.delenv("UNIFI_SITE_MANAGER_API_KEY")
    monkeypatch.setenv("UNIFI_LOCAL_API_KEY", "synthetic-other-target")
    result = RUNNER.invoke(app, [*PREFIX, "whoami"])
    assert result.exit_code == 2 and "UNIFI_SITE_MANAGER_API_KEY" in result.stderr
    assert not result.stdout and "synthetic-other-target" not in result.stderr


def test_nonfinite_json() -> None:
    """Reject non-JSON numeric values before sending any request."""
    Path("invalid.json").write_text('{"value":NaN}')
    with patch("unifi_cli.commands.Client") as factory:
        result = RUNNER.invoke(
            app, [*PREFIX, "connector", "post", "c", "path", "--body", "invalid.json", "--yes"]
        )
        assert result.exit_code == 2
        factory.assert_not_called()
