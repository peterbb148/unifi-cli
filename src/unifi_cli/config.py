"""Per-user connection settings and target-specific API credentials."""

import logging
import os
import re
import ssl
import tomllib
from enum import StrEnum
from ipaddress import ip_address
from pathlib import Path

from pydantic import BaseModel, ConfigDict, HttpUrl, SecretStr, StrictBool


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
    """Settings from config.toml with the local credential masked in representations."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    local_url: HttpUrl | None = None
    local_ip: str | None = None
    local_api_key: SecretStr | None = None
    local_verify_tls: StrictBool = True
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
    """Resolve the HTTPS origin, scoped API key and target-specific TLS settings."""
    base = "https://api.ui.com"
    context = ssl.create_default_context()
    if target == Target.LOCAL:
        url = settings.local_url
        if settings.local_ip is not None:
            if url is not None:
                raise CliError("Set only one of local_ip and local_url in config.toml")
            try:
                address = ip_address(settings.local_ip)
                host = f"[{address}]" if address.version == 6 else str(address)
                url = HttpUrl(f"https://{host}")
            except ValueError:
                raise CliError("Set local_ip to a valid IPv4 or IPv6 address") from None
        if (
            not url
            or url.scheme != "https"
            or url.path != "/"
            or any(
                field is not None for field in (url.username, url.password, url.query, url.fragment)
            )
        ):
            raise CliError("Set local_ip or an HTTPS local_url in config.toml")
        base = f"{url}proxy/network/integration"
        if not settings.local_verify_tls:
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
            logging.getLogger(__name__).warning(
                "Warning: TLS certificate verification is disabled for local Network requests."
            )
        elif settings.ca_file is not None:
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
    key = os.environ.get(variable)
    if key is None and target == Target.LOCAL and settings.local_api_key is not None:
        key = settings.local_api_key.get_secret_value()
        variable = "local_api_key in config.toml"
    elif key is None and target == Target.LOCAL:
        raise CliError("Set local_api_key in config.toml or UNIFI_LOCAL_API_KEY")
    if not key or not key.isascii() or not key.isprintable() or " " in key:
        raise CliError(f"Set {variable} to a valid API key")
    return base, SecretStr(key), context
