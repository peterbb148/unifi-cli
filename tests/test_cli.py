"""Smoke tests for the CLI."""

from importlib.metadata import version

from rich.text import Text
from typer.testing import CliRunner

from unifi_cli.cli import app

runner = CliRunner()


def test_help() -> None:
    """Show the CLI purpose and version option."""
    result = runner.invoke(app, ["--help"], color=False)
    assert result.exit_code == 0
    help_text = Text.from_ansi(result.output).plain
    assert "Site Manager" in help_text
    assert "--version" in help_text


def test_version() -> None:
    """Read the version from the installed distribution."""
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert result.output.strip() == f"unifi {version('unifi-cli')}"


def test_unknown_command() -> None:
    """Reject unsupported commands with a usage error."""
    assert runner.invoke(app, ["unknown"]).exit_code == 2
