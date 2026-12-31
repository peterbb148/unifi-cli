"""Offline API monitor, review gate and publication contracts."""

import json
import shutil
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest

from scripts import monitor, publish, skill_reference
from unifi_cli.inventory import inventory

INDEX = "\n".join(
    f"[{name} OpenAPI Spec](https://developer.ui.com/{slug}/v1.2.3/openapi.json)"
    for name, slug in (
        ("Site Manager", "site-manager"),
        ("Network", "network"),
        ("Protect", "protect"),
    )
)
DRIVE = "\n[UNAS Pro OpenAPI Spec](https://developer.ui.com/drive/v2.0.0/openapi.json)"


def document() -> monitor.Document:
    """Supply an anonymous operation as published by Protect."""
    return {
        "openapi": "3.1.0",
        "info": {"title": "API", "version": "0.0.0"},
        "paths": {"/items": {"get": {"responses": {"200": {"description": "OK"}}}}},
        "components": {"schemas": {"Item": {"type": "string"}}},
    }


def test_reviewed_contracts() -> None:
    """Block pending changes and stale generated artifacts on all CI platforms."""
    assert not monitor.REVIEW.exists(), "Resolve api/REVIEW.md before merging"
    current = json.loads(monitor.BASELINE.read_bytes())
    assert monitor.REQUIRED <= current.keys()
    ops = inventory()
    for service in monitor.IMPLEMENTED:
        observed = {f"{op.method} {op.path}" for op in ops if op.service == service}
        assert observed == current[service]["operations"].keys()
        assert {op.version for op in ops if op.service == service} == {
            current[service]["info_version"]
        }
    assert monitor.REPORT.read_text(encoding="utf-8") == monitor.coverage(current, ops)
    skill_reference.generate(check=True)


@pytest.mark.parametrize(
    "index",
    [
        "",
        INDEX + DRIVE.replace("developer.ui.com", "developer.ui.com.bad"),
        INDEX.replace("v1.2.3", "latest"),
        INDEX + DRIVE.replace("Spec]", "file]"),
        INDEX + INDEX,
    ],
)
def test_bad_index(index: str) -> None:
    """Reject malformed or ambiguous discovery and host spoofing."""
    with pytest.raises(ValueError):
        monitor.discover(index)


@pytest.mark.parametrize("version", ["3.0.3", "3.1.0"])
@pytest.mark.parametrize("service", ["protect", "drive"])
def test_invalid_schema(version: str, service: str) -> None:
    """Reject invalid JSON Schema types before fingerprinting anonymous operations."""
    doc = document()
    doc["openapi"] = version
    doc["components"]["schemas"]["Item"]["type"] = "not-a-type"
    with (
        patch.object(monitor, "digest", side_effect=AssertionError("premature digest")),
        pytest.raises(ValueError, match="components/schemas"),
    ):
        monitor.snapshot(service, monitor.discover(INDEX + DRIVE)[service], doc)


def test_network_schema_exceptions() -> None:
    """Allow known vendor names without exempting their schema contents or new names."""
    doc = document()
    doc["info"]["license"] = {}
    doc["components"]["schemas"] = {"ACL rule": {"type": "object"}}
    monitor.validate_contract("network", doc)
    doc["components"]["schemas"]["ACL rule"]["type"] = "invalid"
    with pytest.raises(ValueError, match="ACL rule/type"):
        monitor.validate_contract("network", doc)
    doc["components"]["schemas"] = {"New name": {"type": "object"}}
    with pytest.raises(ValueError, match="New name"):
        monitor.validate_contract("network", doc)


def test_protect_response_exception() -> None:
    """Accept the one missing vendor description only at its published location."""
    doc = document()
    doc["paths"] = {"/v1/arm-profiles": {"post": {"responses": {"201": {}}}}}
    monitor.validate_contract("protect", doc)
    with pytest.raises(ValueError, match="description"):
        monitor.validate_contract("drive", doc)
    doc["paths"]["/v1/arm-profiles"]["post"]["responses"]["400"] = {}
    with pytest.raises(ValueError, match="description"):
        monitor.validate_contract("protect", doc)


def test_read_only_report(proposal: monitor.Snapshot, capsys: pytest.CaptureFixture[str]) -> None:
    """Expose same-version changes without writing a proposal."""
    current = json.loads(monitor.BASELINE.read_bytes())
    current["protect"]["schemas"]["Item"] = monitor.digest("old")
    proposal["protect"]["schemas"]["Item"] = monitor.digest("new")
    monitor.BASELINE.write_text(json.dumps(current), encoding="utf-8")
    with (
        patch.object(monitor, "fetch", return_value=(proposal, inventory())),
        patch("sys.argv", ["monitor"]),
    ):
        monitor.main()
    assert "schemas changed: `Item`" in capsys.readouterr().out
    assert json.loads(monitor.BASELINE.read_bytes()) == current
    assert not monitor.REVIEW.exists()


def test_fetch() -> None:
    """Check all published APIs even when Drive is absent."""

    def respond(request: httpx.Request) -> httpx.Response:
        """Return synthetic vendor contracts without network calls."""
        if str(request.url) == monitor.INDEX:
            return httpx.Response(200, text=INDEX)
        doc = document()
        if not request.url.path.startswith("/protect/"):
            doc["paths"]["/items"]["get"]["operationId"] = "listItems"
        return httpx.Response(200, json=doc)

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        current, ops = monitor.fetch(client)
    assert current.keys() == monitor.REQUIRED
    assert {op.service for op in ops} == set(monitor.IMPLEMENTED)
    assert "awaiting" in monitor.coverage(current, ops)


@pytest.mark.parametrize("status", [302, 503])
def test_fetch_error(status: int) -> None:
    """A failed or redirected download must never be treated as absence."""

    def respond(request: httpx.Request) -> httpx.Response:
        """Fail on the first specification."""
        return (
            httpx.Response(200, text=INDEX)
            if str(request.url) == monitor.INDEX
            else httpx.Response(status)
        )

    with (
        httpx.Client(transport=httpx.MockTransport(respond)) as client,
        pytest.raises(httpx.HTTPStatusError),
    ):
        monitor.fetch(client)


def test_protect() -> None:
    """Detect new releases and same-version schema, operation and metadata edits."""
    url = monitor.discover(INDEX)["protect"]
    doc = document()
    original = monitor.snapshot("protect", url, doc)
    assert original["published"] == "v1.2.3" and original["info_version"] == "0.0.0"
    before = {"protect": original}
    assert monitor.changes(before, before) == []
    released = monitor.snapshot("protect", url.replace("v1.2.3", "v1.2.4"), doc)
    assert monitor.changes(before, {"protect": released})
    doc["components"]["schemas"]["Item"]["type"] = "integer"
    changed = {"protect": monitor.snapshot("protect", url, doc)}
    assert "schemas changed" in str(monitor.changes(before, changed))
    doc["paths"]["/items"]["get"]["responses"]["200"]["description"] = "Other"
    doc["paths"]["/new"] = doc["paths"]["/items"]
    after = {"protect": monitor.snapshot("protect", url, doc)}
    assert "operations changed" in str(monitor.changes(changed, after))
    assert "operations added" in str(monitor.changes(changed, after))
    assert "operations removed" in str(monitor.changes(after, changed))
    doc["paths"]["/items"]["get"]["responses"] = {}
    with pytest.raises(ValueError, match="responses"):
        monitor.snapshot("protect", url, doc)


@pytest.fixture
def proposal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> monitor.Snapshot:
    """Run proposal generation against an isolated copy of the CLI and its inventory."""
    for folder in ("scripts", "src/unifi_cli", "skills/unifi-cli", "api", "docs"):
        shutil.copytree(folder, tmp_path / folder, ignore=shutil.ignore_patterns("__pycache__"))
    monkeypatch.setenv("PYTHONPATH", str(tmp_path / "src"))
    monkeypatch.chdir(tmp_path)
    baseline: monitor.Snapshot = json.loads(monitor.BASELINE.read_bytes())
    return baseline


def test_updated_path_parameter(proposal: monitor.Snapshot) -> None:
    """Load new path options even when the parent process already cached the CLI."""
    ops = inventory()
    index = next(i for i, op in enumerate(ops) if op.operation_id == "getCountries")
    old = ops[index]
    ops[index] = old.model_copy(update={"path": old.path + "/{itemId}"})
    current = json.loads(monitor.BASELINE.read_bytes())
    paths = current["network"]["operations"]
    del paths[f"GET {old.path}"]
    paths[f"GET {ops[index].path}"] = monitor.digest("updated")
    assert monitor.prepare(proposal, current, ops)
    reference = skill_reference.REFERENCE.read_text(encoding="utf-8")
    command = reference.split("### `unifi network countries list`")[1].split("###")[0]
    assert "`--item-id` (UUID, required)" in command
    assert "| 79 | 79 | 0 |" in monitor.REPORT.read_text(encoding="utf-8")


def test_removed_binding(proposal: monitor.Snapshot) -> None:
    """Keep a reviewable draft when a removed ID would prevent CLI startup."""
    ops = inventory()
    old = next(op for op in ops if op.operation_id == "getCountries")
    ops.remove(old)
    current = json.loads(monitor.BASELINE.read_bytes())
    del current["network"]["operations"][f"GET {old.path}"]
    assert monitor.prepare(proposal, current, ops)
    assert "reference is unverified" in monitor.REVIEW.read_text(encoding="utf-8")


def test_drive(proposal: monitor.Snapshot, monkeypatch: pytest.MonkeyPatch) -> None:
    """Propose Drive once without advertising a nonexistent command."""
    before = proposal
    url = monitor.discover(INDEX + DRIVE)["drive"]
    current = {**before, "drive": monitor.snapshot("drive", url, document())}
    assert monitor.prepare(before, current, inventory())
    assert "New service: drive" in monitor.REVIEW.read_text()
    assert "unifi drive" not in skill_reference.REFERENCE.read_text()
    assert not monitor.prepare(current, current, inventory())
    with pytest.raises(ValueError, match="disappeared"):
        monitor.changes(current, before)
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setenv("GITHUB_SHA", "main-sha")
    with patch.object(
        publish, "gh", side_effect=["issue", "", "[]", "url/23", "[]", "", "", "[]", "url/24"]
    ) as gh:
        publish.publish()
    calls = gh.call_args_list
    assert calls[1].args[:3] == ("issue", "edit", "16")
    assert "--draft" in calls[-1].args and "Closes #23" in calls[-1].args[-1]
    proposal = json.loads(calls[6].kwargs["payload"])["variables"]["input"]
    assert proposal["expectedHeadOid"] == "main-sha"
    assert proposal["branch"]["branchName"] == "codex/23-api-update"
    issue = json.dumps(
        [
            {
                "title": publish.TITLE,
                "number": 23,
                "body": calls[3].args[-1],
                "author": {"is_bot": True},
            }
        ]
    )
    refs = json.dumps([{"ref": "refs/heads/codex/23-api-update", "object": {"sha": "bot-sha"}}])
    message = "\n\n".join(proposal["message"].values())
    last = json.dumps({"author": {"type": "Bot"}, "commit": {"message": message}})
    with patch.object(
        publish, "gh", side_effect=[publish.MARKER, issue, refs, last, "ahead", "[{}]"]
    ) as gh:
        publish.publish()
    assert all(call.args[1] not in {"create", "edit", "graphql"} for call in gh.call_args_list)
    with monitor.REVIEW.open("a", encoding="utf-8") as report:
        report.write("Updated contract\n")
    with patch.object(
        publish, "gh", side_effect=[publish.MARKER, issue, "", refs, last, "ahead", "", "[{}]"]
    ) as gh:
        publish.publish()
    assert gh.call_args_list[2].args[:3] == ("issue", "edit", "23")
    assert (
        json.loads(gh.call_args_list[6].kwargs["payload"])["variables"]["input"]["expectedHeadOid"]
        == "bot-sha"
    )
    with (
        patch.object(publish, "gh", side_effect=[refs, last, "diverged"]) as gh,
        pytest.raises(RuntimeError, match="Rebase"),
    ):
        publish.commit("owner/repo", "new-main", "codex/23-api-update")
    assert gh.call_args.args == (
        "api",
        "repos/owner/repo/compare/new-main...bot-sha",
        "--jq",
        ".status",
    )
    with (
        patch.object(publish, "gh", side_effect=[refs, '{"commit":{"message":"manual"}}']),
        pytest.raises(RuntimeError, match="manual"),
    ):
        publish.commit("owner/repo", "main-sha", "codex/23-api-update")


def test_stale_reference(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Catch missing or stale command documentation without live credentials."""
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit, match="Stale"):
        skill_reference.generate(check=True)
