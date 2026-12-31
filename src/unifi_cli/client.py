"""Synchronous UniFi transport and pagination."""

import json
import re
from collections.abc import Iterator, Mapping
from typing import Any
from urllib.parse import quote

import httpx

from unifi_cli.config import CliError, Target, connection, load_settings
from unifi_cli.inventory import Operation


def route(operation: Operation, values: Mapping[str, str]) -> str:
    """Substitute one encoded path segment per parameter, including Connector wildcard paths."""
    path = operation.path
    names = re.findall(r"\{([^}]+)\}", path)
    wildcard = path.endswith("/*path")
    if set(values) != set(names) | ({"path"} if wildcard else set()):
        raise CliError("Incorrect path parameters")

    def segment(value: str) -> str:
        """Reject traversal and ambiguous path separators."""
        if value in ("", ".", "..") or "/" in value or "\\" in value:
            raise CliError("Invalid path segment")
        return quote(value, safe=":")

    for name in names:
        path = path.replace("{" + name + "}", segment(values[name]))
    if wildcard:
        path = path.removesuffix("*path") + "/".join(segment(v) for v in values["path"].split("/"))
    if not path.startswith("/v1/") or ".." in path.split("/"):
        raise CliError("Invalid API path")
    return path


# The Network contract defines these successful HTTP 200 responses without content.
EMPTY_NETWORK_RESPONSES = {
    "deleteAclRule",
    "removeDevice",
    "executeAdoptedDeviceAction",
    "executePortAction",
    "deleteDnsPolicy",
    "deleteFirewallPolicy",
    "deleteFirewallZone",
    "revokePersonalWifiPassword",
    "deleteNetwork",
    "deleteTrafficMatchingList",
    "deleteWifiBroadcast",
}


class Client:
    """One explicitly selected UniFi target for a command invocation."""

    def __init__(self, target: Target, *, transport: httpx.BaseTransport | None = None) -> None:
        """Load the selected credentials and create a verified, non-redirecting client."""
        self.target = target
        base, self._key, context = connection(target, load_settings())
        self._http = httpx.Client(
            base_url=base,
            verify=context,
            timeout=30,
            follow_redirects=False,
            transport=transport,
            trust_env=False,
            headers={"Accept": "application/json", "X-API-Key": self._key.get_secret_value()},
        )

    def close(self) -> None:
        """Release connections when the command completes."""
        self._http.close()

    def request(
        self,
        operation: Operation,
        *,
        path: Mapping[str, str] | None = None,
        params: httpx.QueryParams | None = None,
        body: object = None,
        confirmed: bool = False,
    ) -> Any:
        """Send a single operation without replaying failures or exposing response errors."""
        service = "site-manager" if self.target == Target.SITE_MANAGER else "network"
        if operation.service != service:
            raise CliError("Operation and selected target do not match")
        if operation.method != "GET" and not confirmed:
            raise CliError("Confirmation required")
        try:
            response = self._http.request(
                operation.method, route(operation, path or {}), params=params, json=body
            )
        except httpx.TimeoutException:
            raise CliError("Request timed out", 5) from None
        except httpx.RequestError:
            raise CliError(
                "Connection failed. Check the target and TLS configuration.", 5
            ) from None
        status = response.status_code
        if status == 429:
            delay = response.headers.get("Retry-After", "")
            hint = f" Retry after {delay} seconds." if re.fullmatch(r"[0-9]{1,10}", delay) else ""
            raise CliError(f"Rate limited (HTTP 429).{hint}", 4)
        if not response.is_success:
            raise CliError(
                f"UniFi request failed (HTTP {status})", 3 if status in (401, 403) else 1
            )
        if status == 204 or (
            status == 200
            and not response.content
            and operation.service == "network"
            and operation.operation_id in EMPTY_NETWORK_RESPONSES
        ):
            return None
        try:
            data = response.json()
        except ValueError:
            raise CliError("Invalid JSON response", 1) from None
        encoded_key = json.dumps(self._key.get_secret_value())[1:-1]
        if encoded_key in json.dumps(data, ensure_ascii=False):
            raise CliError("Response contains the selected credential", 1)
        return data

    def items(
        self,
        operation: Operation,
        *,
        path: Mapping[str, str] | None = None,
        params: httpx.QueryParams | None = None,
    ) -> Iterator[Any]:
        """Iterate list data using Site Manager tokens or Network offsets."""
        use_tokens = operation.service == "site-manager"
        if operation.operation_id == "ConnectorGet":
            if not path or not path.get("path", "").startswith("proxy/network/integration/v1/"):
                raise CliError("Unsupported Connector path for combined pagination")
            use_tokens = False
        query = httpx.QueryParams(params)
        seen = set(query.get_list("nextToken"))
        while True:
            page = self.request(operation, path=path, params=query)
            if not isinstance(page, dict) or not isinstance(page.get("data"), list):
                raise CliError("Invalid list response", 1)
            rows = page["data"]
            yield from rows
            if use_tokens:
                token = page.get("nextToken")
                if token is None or token == "":
                    return
                if not isinstance(token, str) or token in seen:
                    raise CliError("Invalid or repeated nextToken", 1)
                seen.add(token)
                query = query.set("nextToken", token)
            else:
                offset, total = page.get("offset"), page.get("totalCount")
                if (
                    type(offset) is not int
                    or type(total) is not int
                    or str(offset) != query.get("offset", "0")
                    or offset < 0
                    or total < 0
                ):
                    raise CliError("Invalid Network pagination", 1)
                if offset + len(rows) >= total:
                    return
                if not rows:
                    raise CliError("Network pagination stalled", 1)
                query = query.set("offset", str(offset + len(rows)))
