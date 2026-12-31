"""Contract inventory and command coverage tests."""

from collections import Counter

import pytest
import typer

from unifi_cli.cli import app
from unifi_cli.inventory import Operation, bind, bindings, inventory, uncovered


def test_published_inventory() -> None:
    """Track both reviewed baselines and the exact outstanding command count."""
    ops = inventory()
    assert Counter((op.service, op.version) for op in ops) == {
        ("network", "11.1.69"): 79,
        ("site-manager", "1.0.0"): 15,
    }
    assert len({(op.service, op.operation_id) for op in ops}) == len(ops)
    assert len({(op.service, op.method, op.path) for op in ops}) == len(ops)
    assert uncovered(ops, bindings(app)) == {op for op in ops if op.service == "network"}


@pytest.mark.parametrize("version", ["3.0.3", "3.1.0"])
def test_generation(version: str) -> None:
    """Ignore path metadata and generate the same order regardless of source order."""
    paths = {
        "/v1/b": {"get": {"operationId": "b"}},
        "/v1/a": {"parameters": [], "post": {"operationId": "a"}},
    }
    spec: dict[str, object] = {"openapi": version, "info": {"version": "1"}, "paths": paths}
    ops = Operation.from_spec("network", spec)
    assert [op.operation_id for op in ops] == ["a", "b"]
    spec["paths"] = dict(reversed(list(paths.items())))
    assert Operation.from_spec("network", spec) == ops
    paths["/v1/a"] = paths["/v1/b"]
    spec["paths"] = paths
    with pytest.raises(ValueError, match="duplicate"):
        Operation.from_spec("network", spec)


def test_bindings() -> None:
    """Detect missing, duplicate and stale mappings."""
    a, b = inventory()[:2]
    assert uncovered([a, b], [("first", a)]) == {b}
    assert not uncovered([a, b], [("first", a), ("second", b)])
    for invalid in [[("first", a), ("first", b)], [("first", a), ("other", a)]]:
        with pytest.raises(ValueError):
            uncovered([a, b], invalid)
    with pytest.raises(ValueError):
        uncovered([a], [("stale", b)])


def test_registered_coverage() -> None:
    """Count only registered leaf commands and detect collisions before Typer resolves them."""
    root, group = typer.Typer(), typer.Typer()
    root.add_typer(group, name="network")
    op = inventory()[-1]

    @group.command("example")
    @bind(op)
    def example() -> None:
        """Synthetic binding for registration tests."""

    assert list(bindings(root)) == [("network example", op)]
    group.command("example")(example)
    with pytest.raises(ValueError, match="duplicate"):
        list(bindings(root))
