"""Command-line entry point."""

from importlib.metadata import version
from typing import Annotated

import typer

from unifi_cli import network, site_manager

app = typer.Typer(name="unifi", no_args_is_help=True, add_completion=False)
app.add_typer(site_manager.app, name="site-manager")
app.add_typer(network.app, name="network")


@app.callback(invoke_without_command=True)
def main(
    show_version: Annotated[
        bool, typer.Option("--version", help="Print the installed version and exit.", is_eager=True)
    ] = False,
) -> None:
    """UniFi Site Manager and Network CLI (independent project)."""
    if show_version:
        typer.echo(f"unifi {version('unifi-cli')}")
        raise typer.Exit()
