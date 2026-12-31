"""Network command registrations for the reviewed UniFi Network API."""

import re
from inspect import Parameter, Signature
from pathlib import Path
from typing import Any, Literal
from uuid import UUID

import httpx
import typer

from unifi_cli.commands import execute, read_body
from unifi_cli.config import Target
from unifi_cli.inventory import bind, inventory

app = typer.Typer(no_args_is_help=True, help="Manage UniFi Network directly or via Connector.")
OPS = {op.operation_id: op for op in inventory() if op.service == "network"}
groups: dict[str, typer.Typer] = {}
GROUP_HELP = {
    "countries": "Look up supported countries.",
    "dpi-applications": "List applications for traffic identification.",
    "dpi-categories": "List application categories for traffic identification.",
    "pending-devices": "Find devices awaiting adoption.",
    "sites": "Discover local site UUIDs.",
    "acl-rules": "Manage access control rules and ordering.",
    "clients": "Inspect connected clients and manage guest access.",
    "device-tags": "Look up device tags.",
    "devices": "Manage adoption, statistics, device and port actions.",
    "dns-policies": "Manage DNS policies.",
    "firewall-policies": "Manage firewall policies and ordering between zones.",
    "firewall-zones": "Inspect and manage firewall zones.",
    "guests": "Manage hotspot access and personal WiFi passwords.",
    "vouchers": "Create, inspect and delete hotspot vouchers.",
    "networks": "Manage networks and inspect their references.",
    "radius-profiles": "List RADIUS profiles.",
    "lags": "Inspect link aggregation groups.",
    "mc-lag-domains": "Inspect multi-chassis link aggregation domains.",
    "switch-stacks": "Inspect switch stacks.",
    "traffic-matching-lists": "Manage traffic matching lists.",
    "vpn-servers": "List VPN servers.",
    "site-to-site-vpn-tunnels": "List site-to-site VPN tunnels.",
    "wans": "List WAN interfaces.",
    "wifi-broadcasts": "Manage wireless broadcasts.",
}


def option(
    name: str, annotation: object, default: object, help_text: str, **kwargs: Any
) -> Parameter:
    """Describe one typed keyword option in the Typer callback signature."""
    return Parameter(
        name,
        Parameter.KEYWORD_ONLY,
        annotation=annotation,
        default=typer.Option(default, "--" + name.replace("_", "-"), help=help_text, **kwargs),
    )


def parameter_name(key: str) -> str:
    """Use --site for site selection and kebab-case for the remaining API parameters."""
    if key == "siteId":
        return "site"
    return re.sub(r"([A-Z])", r"_\1", key).lower()


def query_option(key: str, operation_id: str) -> Parameter:
    """Apply the endpoint's bounds and required query options."""
    if key == "offset":
        return option(key, int, None, "Zero-based starting offset.", min=0)
    if key == "limit":
        maximum = 1000 if operation_id == "getVouchers" else 200
        return option(key, int, None, "Maximum records per page.", min=0, max=maximum)
    if key == "filter":
        required = operation_id in {"deleteVouchers", "unauthorizeGuests"}
        return option(key, str, ... if required else None, "UniFi Network filter expression.")
    if key == "force":
        return option(key, bool, False, "Request forced deletion. Confirmation is still required.")
    if key in {"sourceFirewallZoneId", "destinationFirewallZoneId"}:
        return option(parameter_name(key), UUID, ..., f"Required {key} UUID.")
    raise ValueError(f"Unknown Network query parameter: {key}")


def register(
    operation_id: str, command: str, summary: str, *, query: str = "", body: str | None = None
) -> None:
    """Bind a reviewed CLI name and input schema to the packaged operation."""
    operation = OPS[operation_id]
    path_keys = re.findall(r"\{([^}]+)\}", operation.path)
    query_keys = query.split()
    parameters = [
        option(
            "target",
            Literal["local", "connector"],
            "local",
            "Select a connection explicitly. Defaults to local.",
        )
    ]
    for key in path_keys:
        if key == "portIdx":
            parameters.append(option("port_idx", int, ..., "Physical port index."))
        else:
            parameters.append(option(parameter_name(key), UUID, ..., f"Required {key} UUID."))
    parameters.extend(query_option(key, operation_id) for key in query_keys)
    if "offset" in query_keys:
        parameters.append(
            option(
                "all",
                bool,
                False,
                "Combine remaining pages into one array.",
            )
        )
    if body:
        parameters.append(option("body", Path, ..., f"UTF-8 JSON object file for {body}."))
    if operation.method != "GET":
        parameters.append(option("yes", bool, False, "Confirm this change without prompting."))
    parameters.append(option("json", bool, False, "Print compact, sorted JSON."))

    def invoke(**values: Any) -> None:
        """Translate typed CLI options into the corresponding path, query and JSON body."""
        path = {key: str(values[parameter_name(key)]) for key in path_keys}
        params = {}
        for key in query_keys:
            value = values[parameter_name(key)]
            if value is None or value is False:
                continue
            if key == "filter" and not value.strip():
                raise typer.BadParameter("--filter must not be blank")
            params[key] = "true" if value is True else str(value)
        if values.get("all") and values.get("limit") == 0:
            raise typer.BadParameter("--all requires a positive page size")
        execute(
            operation,
            Target(values["target"]),
            path=path,
            params=httpx.QueryParams(params),
            body=read_body(values["body"]) if body else None,
            yes=values.get("yes", False),
            all_pages=values.get("all", False),
            json_output=values["json"],
        )

    # Typer reads inspect.signature before parsing, so unsupported flags are never exposed.
    invoke.__dict__["__signature__"] = Signature(parameters, return_annotation=None)
    group, _, name = command.rpartition(" ")
    if group and group not in groups:
        groups[group] = typer.Typer(no_args_is_help=True)
        app.add_typer(groups[group], name=group, help=GROUP_HELP[group])
    groups.get(group, app).command(name, help=summary)(bind(operation)(invoke))


register("getCountries", "countries list", "List Countries", query="offset limit filter")
register(
    "getDpiApplications",
    "dpi-applications list",
    "List DPI Applications",
    query="offset limit filter",
)
register(
    "getDpiApplicationCategories",
    "dpi-categories list",
    "List DPI Application Categories",
    query="offset limit filter",
)
register("getInfo", "info", "Get Application Info")
register(
    "getPendingDevicePage",
    "pending-devices list",
    "List Devices Pending Adoption",
    query="offset limit filter",
)
register("getSiteOverviewPage", "sites list", "List Local Sites", query="offset limit filter")
register("getAclRulePage", "acl-rules list", "List ACL Rules", query="offset limit filter")
register("createAclRule", "acl-rules create", "Create ACL Rule", body="ACL rule update")
register("getAclRuleOrdering", "acl-rules ordering", "Get User-Defined ACL Rule Ordering")
register(
    "updateAclRuleOrdering",
    "acl-rules update-ordering",
    "Reorder User-Defined ACL Rules",
    body="ACL rule ordering",
)
register("deleteAclRule", "acl-rules delete", "Delete ACL Rule")
register("getAclRule", "acl-rules get", "Get ACL Rule")
register("updateAclRule", "acl-rules update", "Update ACL Rule", body="ACL rule update")
register(
    "getConnectedClientOverviewPage",
    "clients list",
    "List Connected Clients",
    query="offset limit filter",
)
register("getConnectedClientDetails", "clients get", "Get Connected Client Details")
register(
    "executeConnectedClientAction",
    "clients action",
    "Execute Client Action",
    body="Client action request",
)
register("getDeviceTagPage", "device-tags list", "List Device Tags", query="offset limit filter")
register(
    "getAdoptedDeviceOverviewPage",
    "devices list",
    "List Adopted Devices",
    query="offset limit filter",
)
register(
    "adoptDevice", "devices adopt", "Adopt Devices", body="IntegrationDeviceAdoptionRequestDto"
)
register("removeDevice", "devices remove", "Remove (Unadopt) Device")
register("getAdoptedDeviceDetails", "devices get", "Get Adopted Device Details")
register(
    "executeAdoptedDeviceAction",
    "devices action",
    "Execute Adopted Device Action",
    body="Device action request",
)
register(
    "executePortAction", "devices port-action", "Execute Port Action", body="Port action request"
)
register(
    "getAdoptedDeviceLatestStatistics", "devices statistics", "Get Latest Adopted Device Statistics"
)
register("getDnsPolicyPage", "dns-policies list", "List DNS Policies", query="offset limit filter")
register(
    "createDnsPolicy",
    "dns-policies create",
    "Create DNS Policy",
    body="Create or update DNS policy",
)
register("deleteDnsPolicy", "dns-policies delete", "Delete DNS Policy")
register("getDnsPolicy", "dns-policies get", "Get DNS Policy")
register(
    "updateDnsPolicy",
    "dns-policies update",
    "Update DNS Policy",
    body="Create or update DNS policy",
)
register(
    "getFirewallPolicies",
    "firewall-policies list",
    "List Firewall Policies",
    query="offset limit filter",
)
register(
    "createFirewallPolicy",
    "firewall-policies create",
    "Create Firewall Policy",
    body="Create or update firewall policy",
)
register(
    "getFirewallPolicyOrdering",
    "firewall-policies ordering",
    "Get User-Defined Firewall Policy Ordering",
    query="sourceFirewallZoneId destinationFirewallZoneId",
)
register(
    "updateFirewallPolicyOrdering",
    "firewall-policies update-ordering",
    "Reorder User-Defined Firewall Policies",
    query="sourceFirewallZoneId destinationFirewallZoneId",
    body="IntegrationFirewallPolicyOrderingDto",
)
register("deleteFirewallPolicy", "firewall-policies delete", "Delete Firewall Policy")
register("getFirewallPolicy", "firewall-policies get", "Get Firewall Policy")
register(
    "patchFirewallPolicy",
    "firewall-policies patch",
    "Patch Firewall Policy",
    body="Patch firewall policy",
)
register(
    "updateFirewallPolicy",
    "firewall-policies update",
    "Update Firewall Policy",
    body="Create or update firewall policy",
)
register(
    "getFirewallZones", "firewall-zones list", "List Firewall Zones", query="offset limit filter"
)
register(
    "createFirewallZone",
    "firewall-zones create",
    "Create Custom Firewall Zone",
    body="Create or update firewall zone",
)
register("deleteFirewallZone", "firewall-zones delete", "Delete Custom Firewall Zone")
register("getFirewallZone", "firewall-zones get", "Get Firewall Zone")
register(
    "updateFirewallZone",
    "firewall-zones update",
    "Update Firewall Zone",
    body="Create or update firewall zone",
)
register(
    "unauthorizeGuests",
    "guests unauthorize-matching",
    "End Hotspot Guest Access by Filter",
    query="filter",
)
register("getGuests", "guests list", "List Hotspot Guests", query="offset limit filter")
register("unauthorizeGuest", "guests unauthorize", "End Hotspot Guest Access")
register("getGuest", "guests get", "Get Hotspot Guest Details")
register("revokePersonalWifiPassword", "guests revoke-password", "Revoke Personal WiFi Password")
register("issuePersonalWifiPassword", "guests issue-password", "Issue Personal WiFi Password")
register("deleteVouchers", "vouchers delete-matching", "Delete Vouchers", query="filter")
register("getVouchers", "vouchers list", "List Vouchers", query="offset limit filter")
register(
    "createVouchers",
    "vouchers create",
    "Generate Vouchers",
    body="Hotspot voucher creation request",
)
register("deleteVoucher", "vouchers delete", "Delete Voucher")
register("getVoucher", "vouchers get", "Get Voucher Details")
register("getNetworksOverviewPage", "networks list", "List Networks", query="offset limit filter")
register("createNetwork", "networks create", "Create Network", body="Create or update Network")
register("deleteNetwork", "networks delete", "Delete Network", query="force")
register("getNetworkDetails", "networks get", "Get Network Details")
register("updateNetwork", "networks update", "Update Network", body="Create or update Network")
register("getNetworkReferences", "networks references", "Get Network References")
register(
    "getRadiusProfileOverviewPage",
    "radius-profiles list",
    "List Radius Profiles",
    query="offset limit filter",
)
register("getLagPage", "lags list", "List LAGs", query="offset limit filter")
register("getLag", "lags get", "Get LAG Details")
register(
    "getMcLagDomainPage", "mc-lag-domains list", "List MC-LAG Domains", query="offset limit filter"
)
register("getMcLagDomain", "mc-lag-domains get", "Get MC-LAG Domain")
register(
    "getSwitchStackPage", "switch-stacks list", "List Switch Stacks", query="offset limit filter"
)
register("getSwitchStack", "switch-stacks get", "Get Switch Stack")
register(
    "getTrafficMatchingLists",
    "traffic-matching-lists list",
    "List Traffic Matching Lists",
    query="offset limit filter",
)
register(
    "createTrafficMatchingList",
    "traffic-matching-lists create",
    "Create Traffic Matching List",
    body="Create or update traffic matching list",
)
register(
    "deleteTrafficMatchingList", "traffic-matching-lists delete", "Delete Traffic Matching List"
)
register("getTrafficMatchingList", "traffic-matching-lists get", "Get Traffic Matching List")
register(
    "updateTrafficMatchingList",
    "traffic-matching-lists update",
    "Update Traffic Matching List",
    body="Create or update traffic matching list",
)
register("getVpnServerPage", "vpn-servers list", "List VPN Servers", query="offset limit filter")
register(
    "getSiteToSiteVpnTunnelPage",
    "site-to-site-vpn-tunnels list",
    "List Site-To-Site VPN Tunnels",
    query="offset limit filter",
)
register("getWansOverviewPage", "wans list", "List WAN Interfaces", query="offset limit")
register(
    "getWifiBroadcastPage",
    "wifi-broadcasts list",
    "List Wifi Broadcasts",
    query="offset limit filter",
)
register(
    "createWifiBroadcast",
    "wifi-broadcasts create",
    "Create Wifi Broadcast",
    body="Wifi broadcast create or update",
)
register("deleteWifiBroadcast", "wifi-broadcasts delete", "Delete Wifi Broadcast", query="force")
register("getWifiBroadcastDetails", "wifi-broadcasts get", "Get Wifi Broadcast Details")
register(
    "updateWifiBroadcast",
    "wifi-broadcasts update",
    "Update Wifi Broadcast",
    body="Wifi broadcast create or update",
)
