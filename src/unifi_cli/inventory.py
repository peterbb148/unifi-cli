"""Operation inventory shared by generation, coverage checks and command registration."""

import json
from collections.abc import Callable, Iterable, Iterator
from importlib.resources import files
from typing import Literal, Self

import typer
from pydantic import BaseModel, ConfigDict, Field

Service = Literal["network", "site-manager"]


class Operation(BaseModel):
    """One named operation from an official UniFi specification."""

    model_config = ConfigDict(frozen=True)
    service: Service
    version: str
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS", "TRACE"]
    path: str
    operation_id: str = Field(min_length=1)

    @classmethod
    def from_spec(cls, service: Service, document: dict[str, object]) -> list[Self]:
        """Extract named HTTP operations, rejecting incomplete or ambiguous specifications."""
        info, paths = document["info"], document["paths"]
        if not str(document["openapi"]).startswith(("3.0.", "3.1.")):
            raise ValueError("Expected OpenAPI 3.0 or 3.1")
        if not isinstance(info, dict) or not info.get("version") or not isinstance(paths, dict):
            raise ValueError("Missing version or paths")
        result = []
        for path, item in sorted(paths.items()):
            for method, details in sorted(item.items()):
                if method in {
                    "summary",
                    "description",
                    "servers",
                    "parameters",
                } or method.startswith("x-"):
                    continue
                result.append(
                    cls.model_validate(
                        {
                            "service": service,
                            "version": info["version"],
                            "method": method.upper(),
                            "path": path,
                            "operation_id": details["operationId"],
                        }
                    )
                )
        if not result or len({op.operation_id for op in result}) != len(result):
            raise ValueError("Empty inventory or duplicate operation IDs")
        return result


def inventory() -> list[Operation]:
    """Load the packaged inventory without accessing the network."""
    data = files("unifi_cli").joinpath("operations.json").read_text(encoding="utf-8")
    return [Operation.model_validate(row) for row in json.loads(data)]


def uncovered(
    operations: Iterable[Operation], bindings: Iterable[tuple[str, Operation]]
) -> set[Operation]:
    """Return unmapped operations and reject duplicate or stale command registrations."""
    remaining = set(operations)
    commands: set[str] = set()
    for command, operation in bindings:
        if command in commands or operation not in remaining:
            raise ValueError(f"Duplicate command or invalid operation binding for {command}")
        remaining.remove(operation)
        commands.add(command)
    return remaining


def bind[F: Callable[..., object]](operation: Operation) -> Callable[[F], F]:
    """Mark a Typer callback with the operation it implements."""

    def decorate(callback: F) -> F:
        """Attach metadata without changing the signature Typer inspects."""
        callback.__dict__["unifi_operation"] = operation
        return callback

    return decorate


def bindings(app: typer.Typer, prefix: str = "") -> Iterator[tuple[str, Operation]]:
    """Walk explicitly named Typer commands before duplicate names can overwrite each other."""
    names: set[str] = set()
    entries: list[typer.models.CommandInfo | typer.models.TyperInfo] = [
        *app.registered_commands,
        *app.registered_groups,
    ]
    for entry in entries:
        if not entry.name or entry.name in names:
            raise ValueError(f"Missing or duplicate command name under {prefix or 'unifi'}")
        names.add(entry.name)
        command = f"{prefix}{entry.name}"
        if isinstance(entry, typer.models.TyperInfo):
            if entry.typer_instance is None:
                raise ValueError(f"Missing group for {command}")
            yield from bindings(entry.typer_instance, command + " ")
        else:
            operation = getattr(entry.callback, "unifi_operation", None)
            if not isinstance(operation, Operation):
                raise TypeError(f"Missing operation for {command}")
            yield command, operation
