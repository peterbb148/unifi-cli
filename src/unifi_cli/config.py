"""Per-user connection settings. API keys are read only from the selected environment variable."""

import os
import re
import ssl
import tomllib
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, HttpUrl, SecretStr


class Target(StrEnum):
    """Explicit connection and credential selection."""

    SITE_MANAGER = "site-manager"
    LOCAL = "local"
    CONNECTOR = "connector"


class CliError(Exception):
    """User-facing failure with a stable exit code and sanitized message."""

    def __init__(self, message: str, code: int = 2) -> None:
        """Store only information suitable for stderr."""
        super().__init__(message)
        self.code = code


class Settings(BaseModel):
    """Non-secret settings in config.toml."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    local_url: HttpUrl | None = None
    ca_file: Path | None = None
    console_id: str | None = None


def config_dir() -> Path:
    """Resolve the same per-user location on every platform."""
    return Path.home() / ".config" / "unifi-cli"


def load_settings() -> Settings:
    """Read optional per-user settings without exposing invalid file contents."""
    try:
        with (config_dir() / "config.toml").open("rb") as stream:
            return Settings.model_validate(tomllib.load(stream))
    except FileNotFoundError:
        return Settings()
    except OSError, ValueError:
        raise CliError("Cannot read or validate config.toml") from None


def connection(target: Target, settings: Settings) -> tuple[str, SecretStr, ssl.SSLContext]:
    """Resolve a verified HTTPS origin, scoped API key and local trust settings."""
    base = "https://api.ui.com"
    context = ssl.create_default_context()
    if target == Target.LOCAL:
        url = settings.local_url
        if (
            not url
            or url.scheme != "https"
            or url.path != "/"
            or any(
                field is not None for field in (url.username, url.password, url.query, url.fragment)
            )
        ):
            raise CliError("Set local_url to an HTTPS console origin in config.toml")
        base = f"{url}proxy/network/integration"
        if settings.ca_file is not None:
            if not settings.ca_file.is_absolute():
                raise CliError("ca_file must be an absolute path")
            try:
                context.load_verify_locations(cafile=str(settings.ca_file))
            except OSError:
                raise CliError("Unable to load ca_file") from None
    elif target == Target.CONNECTOR:
        if not re.fullmatch(r"[a-zA-Z0-9_:-]+", settings.console_id or ""):
            raise CliError("Set a valid console_id in config.toml")
        base += f"/v1/connector/consoles/{settings.console_id}/proxy/network/integration"
    variable = f"UNIFI_{target.name}_API_KEY"
    key = os.environ.get(variable, "")
    if not key or not key.isascii() or not key.isprintable() or " " in key:
        raise CliError(f"Set {variable} to a valid API key")
    return base, SecretStr(key), context
