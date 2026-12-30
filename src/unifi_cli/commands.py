"""Shared Typer output, confirmation and error boundary for API commands."""

import json
import sys
from collections.abc import Mapping
from contextlib import closing

import httpx
import typer

from unifi_cli.client import Client, route
from unifi_cli.config import CliError, Target
from unifi_cli.inventory import Operation


def execute(
    operation: Operation,
    target: Target,
    *,
    path: Mapping[str, str] | None = None,
    params: httpx.QueryParams | None = None,
    body: object = None,
    all_pages: bool = False,
    json_output: bool = False,
    yes: bool = False,
) -> None:
    """Run a named command with predictable stdout, stderr and process exit codes."""
    try:
        if operation.method != "GET" and not yes:
            if not sys.stdin.isatty():
                raise CliError("Noninteractive requests require --yes")
            resource = route(operation, path or {})
            if not typer.confirm(f"{operation.method} {resource} on {target.value}?", err=True):
                raise CliError("Cancelled", 1)
            yes = True
        with closing(Client(target)) as client:
            if all_pages:
                if operation.method != "GET":
                    raise CliError("Pagination requires a list operation")
                result = list(client.items(operation, path=path, params=params))
            else:
                result = client.request(
                    operation, path=path, params=params, body=body, confirmed=yes
                )
        if json_output:
            typer.echo(json.dumps(result, sort_keys=True, separators=(",", ":")))
        else:
            typer.echo(json.dumps(result, sort_keys=True, indent=2, ensure_ascii=False))
    except CliError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(exc.code) from None
