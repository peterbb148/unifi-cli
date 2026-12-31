"""Offline transport, configuration and CLI boundary tests."""

import json
import ssl
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
import typer
from typer.testing import CliRunner

from unifi_cli.client import Client, route
from unifi_cli.commands import execute
from unifi_cli.config import CliError, Settings, Target, config_dir, connection, load_settings
from unifi_cli.inventory import inventory

OPS = {op.operation_id: op for op in inventory()}
LOCAL = Target.LOCAL
CLOUD = Target.SITE_MANAGER
CONNECTOR = Target.CONNECTOR


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Isolate all credentials and settings from the developer account."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    for target in Target:
        monkeypatch.setenv(f"UNIFI_{target.name}_API_KEY", f"fixture-{target.value}")
    root = tmp_path / ".config" / "unifi-cli"
    root.mkdir(parents=True)
    file = root / "config.toml"
    file.write_text('local_url="https://console.test:8443"\nconsole_id="abc:123"\n')
    return file


def test_home(home: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Never read a different config from the working directory."""
    assert config_dir() == home.parent
    monkeypatch.chdir(tmp_path)
    Path("config.toml").write_text('console_id="wrong"')
    assert load_settings().console_id == "abc:123"
    home.write_text('unknown="sensitive"')
    with pytest.raises(CliError) as error:
        load_settings()
    assert "sensitive" not in str(error.value)
    home.unlink()
    assert load_settings() == Settings()


def test_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    """Reject missing target credentials even when the other keys are present."""
    monkeypatch.delenv("UNIFI_CONNECTOR_API_KEY")
    with pytest.raises(CliError, match="UNIFI_CONNECTOR_API_KEY"):
        Client(CONNECTOR)
    with pytest.raises(CliError, match="console_id"):
        connection(CONNECTOR, Settings())


@pytest.mark.parametrize(
    "url", ["http://console.test", "https://user@console.test", "https://console.test/path"]
)
def test_origin(url: str) -> None:
    """Require a bare HTTPS origin."""
    with pytest.raises(CliError):
        connection(LOCAL, Settings.model_validate({"local_url": url}))


def test_ca(tmp_path: Path) -> None:
    """Load additional trust only for local TLS and keep hostname verification."""
    settings = load_settings()
    settings.ca_file = tmp_path / "local.pem"
    with pytest.raises(CliError, match="ca_file"):
        connection(LOCAL, settings)
    with patch.object(ssl.SSLContext, "load_verify_locations") as load:
        _, secret, context = connection(LOCAL, settings)
        load.assert_any_call(cafile=str(settings.ca_file))
        assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
        assert "fixture-local" not in repr(secret)


@pytest.mark.parametrize(
    ("target", "url"),
    [
        (LOCAL, "https://console.test:8443/proxy/network/integration/v1/sites"),
        (
            CONNECTOR,
            "https://api.ui.com/v1/connector/consoles/abc:123/proxy/network/integration/v1/sites",
        ),
        (CLOUD, "https://api.ui.com/v1/sites"),
    ],
)
def test_pages(target: Target, url: str) -> None:
    """Check all URL and key combinations and preserve filters on subsequent requests."""
    requests: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        """Return two pages in the selected API format."""
        assert str(request.url).split("?")[0] == url
        assert request.headers["X-API-Key"] == f"fixture-{target.value}"
        assert request.url.params.get_list("filter") == ["a", "b"]
        assert request.extensions["timeout"]["read"] == 30
        index = len(requests)
        requests.append(request)
        assert index < 2
        if target == CLOUD:
            assert request.url.params.get("nextToken") == ("a+b" if index else None)
            return httpx.Response(
                200, json={"data": [index], "nextToken": "a+b" if not index else None}
            )
        assert request.url.params.get("offset", "0") == str(index)
        return httpx.Response(200, json={"data": [index], "offset": index, "totalCount": 2})

    op = OPS["listSites" if target == CLOUD else "getSiteOverviewPage"]
    with closing(Client(target, transport=httpx.MockTransport(respond))) as client:
        assert list(client.items(op, params=httpx.QueryParams("filter=a&filter=b"))) == [0, 1]


def test_routes() -> None:
    """Encode path values and reject traversal through the Connector wildcard."""
    op = OPS["ConnectorGet"]
    assert (
        route(op, {"id": "a b", "path": "proxy/network"})
        == "/v1/connector/consoles/a%20b/proxy/network"
    )
    for path in ["../other", "/host", "one//two"]:
        with pytest.raises(CliError):
            route(op, {"id": "abc", "path": path})


@pytest.mark.parametrize(
    ("status", "code"), [(401, 3), (403, 3), (429, 4), (500, 1), (302, 1), (200, 1)]
)
def test_errors(status: int, code: int) -> None:
    """Do not replay, follow redirects or print echoed keys."""
    calls = []

    def respond(request: httpx.Request) -> httpx.Response:
        """Simulate an upstream echo and untrusted redirect."""
        calls.append(request)
        return httpx.Response(
            status,
            headers={"Location": "https://other.test", "Retry-After": "42"},
            json={"message": request.headers["X-API-Key"]},
        )

    with closing(Client(CLOUD, transport=httpx.MockTransport(respond))) as client:
        with pytest.raises(CliError) as error:
            client.request(OPS["listSites"])
        assert error.value.code == code
        assert "fixture-site-manager" not in str(error.value)
        assert len(calls) == 1
        if status == 429:
            assert "42 seconds" in str(error.value)


def test_timeout() -> None:
    """Map timeout errors without leaking upstream details."""

    def respond(request: httpx.Request) -> httpx.Response:
        """Raise a synthetic read timeout."""
        raise httpx.ReadTimeout("sensitive")

    with closing(Client(CLOUD, transport=httpx.MockTransport(respond))) as client:
        with pytest.raises(CliError) as error:
            client.request(OPS["listSites"])
        assert error.value.code == 5 and "sensitive" not in str(error.value)


def test_stalled_pages() -> None:
    """Stop when either pagination protocol fails to advance."""
    for target, name in [(CLOUD, "listSites"), (LOCAL, "getSiteOverviewPage")]:
        transport = httpx.MockTransport(
            lambda req: httpx.Response(
                200, json={"data": [], "nextToken": "same", "offset": 0, "totalCount": 1}
            )
        )
        with closing(Client(target, transport=transport)) as client, pytest.raises(CliError):
            list(client.items(OPS[name]))


def test_confirmation_and_output() -> None:
    """Exercise the command boundary without registering a public management command."""
    calls = []

    def respond(request: httpx.Request) -> httpx.Response:
        """Assert the confirmed destructive request."""
        calls.append(request)
        assert request.method == "DELETE"
        assert request.url.path == "/proxy/network/integration/v1/sites/s/acl-rules/r"
        return httpx.Response(200, json={"z": 2, "a": 1})

    app = typer.Typer()
    op = OPS["deleteAclRule"]

    @app.command()
    def delete(yes: bool = False, compact: bool = False) -> None:
        """Invoke a synthetic delete command."""
        execute(op, LOCAL, path={"siteId": "s", "aclRuleId": "r"}, yes=yes, json_output=compact)

    runner = CliRunner()
    denied = runner.invoke(app, [])
    assert denied.exit_code == 2 and "--yes" in denied.stderr
    with closing(Client(LOCAL, transport=httpx.MockTransport(respond))) as client:
        with pytest.raises(CliError, match="Confirmation"):
            client.request(op)
        with pytest.raises(CliError, match="target"):
            client.request(OPS["listSites"])
        assert not calls
        with patch("unifi_cli.commands.Client", return_value=client):
            result = runner.invoke(app, ["--yes", "--compact"])
            assert result.exit_code == 0 and result.stdout.strip() == '{"a":1,"z":2}'
            assert json.loads(result.stdout) == {"a": 1, "z": 2}
    assert len(calls) == 1


def test_interactive_confirmation(capsys: pytest.CaptureFixture[str]) -> None:
    """Declining must never create a client, and confirmation permits one request."""
    op = OPS["deleteAclRule"]
    path = {"siteId": "s", "aclRuleId": "r"}
    with (
        patch("sys.stdin.isatty", return_value=True),
        patch("typer.confirm", side_effect=[False, True]),
        patch("unifi_cli.commands.Client") as factory,
    ):
        with pytest.raises(typer.Exit) as error:
            execute(op, LOCAL, path=path)
        assert error.value.exit_code == 1
        factory.assert_not_called()
        factory.return_value.request.return_value = {"ok": True}
        execute(op, LOCAL, path=path)
        factory.return_value.request.assert_called_once_with(
            op, path=path, params=None, body=None, confirmed=True
        )
        assert capsys.readouterr().out.strip() == '{\n  "ok": true\n}'


def test_empty_response_and_body() -> None:
    """Send a JSON body and accept a successful empty response."""

    def respond(request: httpx.Request) -> httpx.Response:
        """Validate a small synthetic POST."""
        assert request.method == "POST"
        assert json.loads(request.content) == {"name": "example"}
        return httpx.Response(204)

    with closing(Client(LOCAL, transport=httpx.MockTransport(respond))) as client:
        assert (
            client.request(
                OPS["createAclRule"], path={"siteId": "s"}, body={"name": "example"}, confirmed=True
            )
            is None
        )


def test_wildcard_network_pages() -> None:
    """Use Network offsets even when the generic Site Manager Connector proxies the list."""
    path = {"id": "abc:123", "path": "proxy/network/integration/v1/sites"}

    def respond(request: httpx.Request) -> httpx.Response:
        """Serve one Network row per page through the wildcard endpoint."""
        assert "nextToken" not in request.url.params
        offset = int(request.url.params.get("offset", "0"))
        return httpx.Response(200, json={"data": [offset], "offset": offset, "totalCount": 2})

    with closing(Client(CLOUD, transport=httpx.MockTransport(respond))) as client:
        assert list(client.items(OPS["ConnectorGet"], path=path)) == [0, 1]
        with pytest.raises(CliError, match="Unsupported"):
            list(client.items(OPS["ConnectorGet"], path={"id": "abc", "path": "other/list"}))


@pytest.mark.parametrize(
    ("ip", "host"), [("192.0.2.1", "192.0.2.1"), ("2001:db8::1", "[2001:db8::1]")]
)
def test_local_file(home: Path, monkeypatch: pytest.MonkeyPatch, ip: str, host: str) -> None:
    """Use only the configured local key and a verified HTTPS origin."""
    monkeypatch.delenv("UNIFI_LOCAL_API_KEY")
    value = "synthetic-file-value"
    home.write_text(f'local_ip="{ip}"\nlocal_api_key="{value}"\n')
    settings = load_settings()
    assert value not in repr(settings) and value not in settings.model_dump_json()
    base, key, context = connection(LOCAL, settings)
    assert base == f"https://{host}/proxy/network/integration"
    assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
    assert key.get_secret_value() == value
    monkeypatch.delenv("UNIFI_SITE_MANAGER_API_KEY")
    with pytest.raises(CliError, match="UNIFI_SITE_MANAGER_API_KEY"):
        connection(CLOUD, settings)
    settings.console_id = "abc"
    monkeypatch.delenv("UNIFI_CONNECTOR_API_KEY")
    with pytest.raises(CliError, match="UNIFI_CONNECTOR_API_KEY"):
        connection(CONNECTOR, settings)


def test_local_override(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Preserve existing URL setups and fail on an invalid explicit override."""
    invalid = "invalid value"
    home.write_text(f'local_url="https://console.test:8443"\nlocal_api_key="{invalid}"')
    settings = load_settings()
    assert connection(LOCAL, settings)[1].get_secret_value() == "fixture-local"
    monkeypatch.setenv("UNIFI_LOCAL_API_KEY", "")
    with pytest.raises(CliError, match="UNIFI_LOCAL_API_KEY"):
        connection(LOCAL, settings)
    monkeypatch.delenv("UNIFI_LOCAL_API_KEY")
    with pytest.raises(CliError, match="local_api_key") as error:
        connection(LOCAL, settings)
    assert invalid not in str(error.value)


def test_local_address_validation() -> None:
    """Reject ambiguous addresses and non-IP inputs before making requests."""
    settings = load_settings()
    settings.local_ip = "192.0.2.1"
    with pytest.raises(CliError, match="only one"):
        connection(LOCAL, settings)
    for invalid in ("", "console.test", "192.0.2.1:443", "https://192.0.2.1"):
        with pytest.raises(CliError, match="local_ip"):
            connection(LOCAL, Settings(local_ip=invalid))


def test_local_tls_opt_out(home: Path, caplog: pytest.LogCaptureFixture) -> None:
    """Only explicit TOML false disables verification, and only on direct connections."""
    home.write_text(home.read_text() + "local_verify_tls = false\n")
    settings = load_settings()
    for target in (CLOUD, CONNECTOR):
        _, _, context = connection(target, settings)
        assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
    assert not caplog.records
    settings.ca_file = home.parent / "unused.pem"
    _, _, context = connection(LOCAL, settings)
    assert not context.check_hostname and context.verify_mode == ssl.CERT_NONE
    assert "verification is disabled" in caplog.text
    with pytest.raises(CliError, match="HTTPS"):
        connection(
            LOCAL,
            Settings.model_validate(
                {"local_url": "http://console.test", "local_verify_tls": False}
            ),
        )


@pytest.mark.parametrize("value", ['"false"', "0"])
def test_reject_ambiguous_tls_option(home: Path, value: str) -> None:
    """Reject implicit type conversion for the TLS switch."""
    home.write_text(f"local_verify_tls = {value}\n")
    with pytest.raises(CliError):
        load_settings()
