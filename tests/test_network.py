"""Network command wire contracts from the reviewed v11.1.69 OpenAPI snapshot."""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from typer.testing import CliRunner

from unifi_cli.cli import app
from unifi_cli.client import Client
from unifi_cli.config import Target
from unifi_cli.inventory import bindings

RUNNER = CliRunner()
SITE = "11111111-1111-4111-8111-111111111111"
ITEM = "22222222-2222-4222-8222-222222222222"
FILTER = f"id.eq({ITEM})"
BASE = {
    "local": "https://console.test/proxy/network/integration",
    "connector": "https://api.ui.com/v1/connector/consoles/abc:123/proxy/network/integration",
}
QUERY = {
    "offset": ("offset", "2"),
    "limit": ("limit", "3"),
    "filter": ("filter", FILTER),
    "sourceFirewallZoneId": ("source-firewall-zone-id", SITE),
    "destinationFirewallZoneId": ("destination-firewall-zone-id", ITEM),
    "force": ("force", "true"),
}
PAYLOAD = {"name": "fixture", "enabled": True, "nested": {"ids": [ITEM]}}


@dataclass
class Case:
    """Independent expected wire shape and public command name."""

    name: str
    id: str
    method: str
    path: str
    params: list[str]
    body: bool
    status: int
    empty: bool


CASES = [
    Case(**row)
    for row in json.loads(
        (Path(__file__).parent / "fixtures" / "network.json").read_text(encoding="utf-8")
    )
]


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Avoid developer credentials, configuration and working directories."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("UNIFI_LOCAL_API_KEY", "synthetic-local")
    monkeypatch.setenv("UNIFI_CONNECTOR_API_KEY", "synthetic-connector")
    directory = tmp_path / ".config" / "unifi-cli"
    directory.mkdir(parents=True)
    (directory / "config.toml").write_text(
        'local_url="https://console.test"\nconsole_id="abc:123"\n'
    )
    monkeypatch.chdir(tmp_path)
    Path("body.json").write_text(json.dumps(PAYLOAD))


def test_fixture_coverage() -> None:
    """Cover every registered Network operation exactly once."""
    registered = {(name, op.operation_id) for name, op in bindings(app) if op.service == "network"}
    assert len(registered) == len(CASES) == 79
    assert registered == {("network " + case.name, case.id) for case in CASES}


def request_args(case: Case) -> tuple[list[str], str]:
    """Build representative inputs independently from the CLI implementation."""
    args = ["network", *case.name.split(), "--json"]
    path = case.path
    for name in re.findall(r"{(\w+)}", case.path):
        flag = "site" if name == "siteId" else re.sub("[A-Z]", lambda m: "-" + m[0].lower(), name)
        value = {"siteId": SITE, "portIdx": "4"}.get(name, ITEM)
        args.extend(["--" + flag, value])
        path = path.replace("{" + name + "}", value)
    for name in case.params:
        flag, value = QUERY[name]
        args.append("--" + flag)
        if name != "force":
            args.append(value)
    if case.body:
        args.extend(["--body", "body.json"])
    return args, path


@pytest.mark.parametrize("case", CASES, ids=[c.id for c in CASES])
@pytest.mark.parametrize("target", ["local", "connector"])
def test_network_command(case: Case, target: str) -> None:
    """Exercise all endpoint and target combinations without contacting a console."""
    args, path = request_args(case)
    args += ["--target", target]
    sent: list[httpx.Request] = []
    response = {"id": ITEM} if not case.empty else None

    def respond(request: httpx.Request) -> httpx.Response:
        """Return the documented status with synthetic data or an empty success."""
        sent.append(request)
        if case.empty:
            return httpx.Response(case.status)
        return httpx.Response(case.status, json=response)

    client = Client(Target(target), transport=httpx.MockTransport(respond))
    with patch("unifi_cli.commands.Client", return_value=client) as factory:
        if case.method != "GET":
            denied = RUNNER.invoke(app, args)
            assert denied.exit_code == 2 and "--yes" in denied.stderr
            factory.assert_not_called()
            args.append("--yes")
        result = RUNNER.invoke(app, args)
        factory.assert_called_once_with(Target(target))
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == response
    assert len(sent) == 1
    request = sent[0]
    assert request.method == case.method
    assert str(request.url).split("?")[0] == BASE[target] + path
    assert request.headers["X-API-Key"] == "synthetic-" + target
    assert dict(request.url.params) == {name: QUERY[name][1] for name in case.params}
    if case.body:
        assert json.loads(request.content) == PAYLOAD
    else:
        assert request.content == b""


@pytest.mark.parametrize("case", CASES, ids=[c.id for c in CASES])
def test_network_errors(case: Case) -> None:
    """Keep API errors off stdout and do not echo server details on any operation."""
    args, _ = request_args(case)
    if case.method != "GET":
        args.append("--yes")
    transport = httpx.MockTransport(lambda request: httpx.Response(403, json={"detail": "private"}))
    with patch("unifi_cli.commands.Client", return_value=Client(Target.LOCAL, transport=transport)):
        result = RUNNER.invoke(app, args)
    assert result.exit_code == 3 and not result.stdout
    assert "HTTP 403" in result.stderr and "private" not in result.stderr


@pytest.mark.parametrize("target", ["local", "connector"])
def test_filtered_pages(target: str) -> None:
    """Preserve filters, site and limits while advancing a nonzero offset."""
    offsets = []

    def respond(request: httpx.Request) -> httpx.Response:
        """Return two single-item pages."""
        assert request.url.path.endswith(f"/sites/{SITE}/clients")
        assert request.url.params["filter"] == FILTER
        assert request.url.params["limit"] == "1"
        offset = int(request.url.params["offset"])
        offsets.append(offset)
        return httpx.Response(200, json={"offset": offset, "totalCount": 4, "data": [offset]})

    client = Client(Target(target), transport=httpx.MockTransport(respond))
    with patch("unifi_cli.commands.Client", return_value=client):
        result = RUNNER.invoke(
            app,
            [
                "network",
                "clients",
                "list",
                "--site",
                SITE,
                "--target",
                target,
                "--all",
                "--filter",
                FILTER,
                "--offset",
                "2",
                "--limit",
                "1",
            ],
        )
    assert result.exit_code == 0 and json.loads(result.stdout) == [2, 3]
    assert offsets == [2, 3]


@pytest.mark.parametrize(
    "args",
    [
        "devices list",
        "devices list --site invalid",
        f"devices list --site {SITE} --limit 201",
        "sites list --offset -1",
        "sites list --limit 0 --all",
        "info --target site-manager",
        f"wans list --site {SITE} --filter x",
        f"guests unauthorize-matching --site {SITE} --yes",
        f"vouchers delete-matching --site {SITE} --yes",
        f"networks create --site {SITE} --yes",
        f"firewall-policies ordering --site {SITE}",
        f"devices remove --site {SITE} --yes",
        f"vouchers list --site {SITE} --limit 1001",
    ],
)
def test_invalid_options(args: str) -> None:
    """Reject missing selectors and unsupported inputs before opening a client."""
    with patch("unifi_cli.commands.Client") as factory:
        result = RUNNER.invoke(app, ["network", *args.split()])
        assert result.exit_code == 2, result.output
        factory.assert_not_called()
