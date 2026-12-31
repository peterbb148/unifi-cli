# Network command coverage

**79 of 79 operations mapped, 0 unmapped** against the official
[UniFi Network v11.1.69 OpenAPI specification](https://developer.ui.com/network/v11.1.69/openapi.json).
The API uses the `v1` integration paths. The Network application version controls which
operations and fields are available. Check `unifi network info` and your controller's
[Network > Integrations documentation](https://help.ui.com/hc/en-us/articles/30076656117655-Getting-Started-with-the-Official-UniFi-API)
before using an operation on a different version. A successful version check alone does
not establish full compatibility.

## Choose a target and site

See [connection settings](../README.md#connection-settings). Put options after the command.
`--target local` is the default. For direct HTTPS, use a local Network API key and
the console IP or URL. For remote access, use `--target connector`, a configured
`console_id` and `UNIFI_CONNECTOR_API_KEY`. Connector requires console firmware 5.0.3
or newer and permission to access that console. It always verifies TLS.
The CLI never switches targets automatically.

```sh
unifi network info --target local
unifi network sites list --all --json
unifi network sites list --target connector --all --json
```

Copy the Network site UUID from the chosen target's site list into `SITE_ID` in the
examples. Every site-scoped command requires `--site`. For remote requests, include
`--target connector` on each command. Obtain the other UUIDs from the corresponding
resource lists on that site. Port indexes are integers.

```sh
unifi network devices list --site SITE_ID --limit 10 --offset 0
unifi network devices list --site SITE_ID --filter "state.eq('ONLINE')" --all
unifi network clients list --site SITE_ID --target connector --all --json
unifi network devices statistics --site SITE_ID --device-id DEVICE_ID
```

## Options and changes

- Every command supports `--help` and `--json`. A single page preserves its response
  envelope. `--all` returns the remaining rows from the requested offset as an array.
  See [output and exit codes](../README.md#api-command-conventions).
- List commands accept `--offset` (nonnegative) and `--limit` (0–200, vouchers 0–1000).
  Use a positive limit with `--all`. Omit these flags to use controller defaults.
  All lists except WAN interfaces support `--filter`. Quote the expression for your shell.
  Each resource defines its own filterable properties.
- For writes with a body, provide a UTF-8 JSON object via `--body FILE`. The table
  identifies the request schema in the linked OpenAPI document. The CLI checks JSON
  syntax and object shape. The controller validates resource-specific fields. For example,
  the input for `vouchers create` can contain `{"name":"Visitor","timeLimitMinutes":60}`.
- Non-GET commands prompt before sending. Use `--yes` only for intentional noninteractive
  changes. Network and WiFi broadcast deletion also accept `--force`. This asks the
  controller to force deletion and still requires confirmation. Successful operations
  documented with an empty response return `null`.
- Bulk voucher deletion and guest unauthorization require a nonempty `--filter`.
  Inspect the matching list first. Each guest bulk request affects at most 500 devices.
  The CLI sends one request per invocation. Issuing a personal WiFi password replaces
  the existing one. Treat returned passwords, vouchers and configuration as sensitive.

## Operation map

Prefix each example with `unifi network`. Replace uppercase placeholders and supply
the indicated files. Write examples change the selected controller if confirmed.

| Operation ID | Method and path | Example arguments | Request schema |
| --- | --- | --- | --- |
| getCountries | GET `/v1/countries` | `countries list --all` | — |
| getDpiApplications | GET `/v1/dpi/applications` | `dpi-applications list --all` | — |
| getDpiApplicationCategories | GET `/v1/dpi/categories` | `dpi-categories list --all` | — |
| getInfo | GET `/v1/info` | `info` | — |
| getPendingDevicePage | GET `/v1/pending-devices` | `pending-devices list --all` | — |
| getSiteOverviewPage | GET `/v1/sites` | `sites list --all` | — |
| getAclRulePage | GET `/v1/sites/{siteId}/acl-rules` | `acl-rules list --site SITE_ID --all` | — |
| createAclRule | POST `/v1/sites/{siteId}/acl-rules` | `acl-rules create --site SITE_ID --body createAclRule.json` | ACL rule update |
| getAclRuleOrdering | GET `/v1/sites/{siteId}/acl-rules/ordering` | `acl-rules ordering --site SITE_ID` | — |
| updateAclRuleOrdering | PUT `/v1/sites/{siteId}/acl-rules/ordering` | `acl-rules update-ordering --site SITE_ID --body updateAclRuleOrdering.json` | ACL rule ordering |
| deleteAclRule | DELETE `/v1/sites/{siteId}/acl-rules/{aclRuleId}` | `acl-rules delete --site SITE_ID --acl-rule-id ACL_RULE_ID` | — |
| getAclRule | GET `/v1/sites/{siteId}/acl-rules/{aclRuleId}` | `acl-rules get --site SITE_ID --acl-rule-id ACL_RULE_ID` | — |
| updateAclRule | PUT `/v1/sites/{siteId}/acl-rules/{aclRuleId}` | `acl-rules update --site SITE_ID --acl-rule-id ACL_RULE_ID --body updateAclRule.json` | ACL rule update |
| getConnectedClientOverviewPage | GET `/v1/sites/{siteId}/clients` | `clients list --site SITE_ID --all` | — |
| getConnectedClientDetails | GET `/v1/sites/{siteId}/clients/{clientId}` | `clients get --site SITE_ID --client-id CLIENT_ID` | — |
| executeConnectedClientAction | POST `/v1/sites/{siteId}/clients/{clientId}/actions` | `clients action --site SITE_ID --client-id CLIENT_ID --body executeConnectedClientAction.json` | Client action request |
| getDeviceTagPage | GET `/v1/sites/{siteId}/device-tags` | `device-tags list --site SITE_ID --all` | — |
| getAdoptedDeviceOverviewPage | GET `/v1/sites/{siteId}/devices` | `devices list --site SITE_ID --all` | — |
| adoptDevice | POST `/v1/sites/{siteId}/devices` | `devices adopt --site SITE_ID --body adoptDevice.json` | IntegrationDeviceAdoptionRequestDto |
| removeDevice | DELETE `/v1/sites/{siteId}/devices/{deviceId}` | `devices remove --site SITE_ID --device-id DEVICE_ID` | — |
| getAdoptedDeviceDetails | GET `/v1/sites/{siteId}/devices/{deviceId}` | `devices get --site SITE_ID --device-id DEVICE_ID` | — |
| executeAdoptedDeviceAction | POST `/v1/sites/{siteId}/devices/{deviceId}/actions` | `devices action --site SITE_ID --device-id DEVICE_ID --body executeAdoptedDeviceAction.json` | Device action request |
| executePortAction | POST `/v1/sites/{siteId}/devices/{deviceId}/interfaces/ports/{portIdx}/actions` | `devices port-action --site SITE_ID --device-id DEVICE_ID --port-idx 1 --body executePortAction.json` | Port action request |
| getAdoptedDeviceLatestStatistics | GET `/v1/sites/{siteId}/devices/{deviceId}/statistics/latest` | `devices statistics --site SITE_ID --device-id DEVICE_ID` | — |
| getDnsPolicyPage | GET `/v1/sites/{siteId}/dns/policies` | `dns-policies list --site SITE_ID --all` | — |
| createDnsPolicy | POST `/v1/sites/{siteId}/dns/policies` | `dns-policies create --site SITE_ID --body createDnsPolicy.json` | Create or update DNS policy |
| deleteDnsPolicy | DELETE `/v1/sites/{siteId}/dns/policies/{dnsPolicyId}` | `dns-policies delete --site SITE_ID --dns-policy-id DNS_POLICY_ID` | — |
| getDnsPolicy | GET `/v1/sites/{siteId}/dns/policies/{dnsPolicyId}` | `dns-policies get --site SITE_ID --dns-policy-id DNS_POLICY_ID` | — |
| updateDnsPolicy | PUT `/v1/sites/{siteId}/dns/policies/{dnsPolicyId}` | `dns-policies update --site SITE_ID --dns-policy-id DNS_POLICY_ID --body updateDnsPolicy.json` | Create or update DNS policy |
| getFirewallPolicies | GET `/v1/sites/{siteId}/firewall/policies` | `firewall-policies list --site SITE_ID --all` | — |
| createFirewallPolicy | POST `/v1/sites/{siteId}/firewall/policies` | `firewall-policies create --site SITE_ID --body createFirewallPolicy.json` | Create or update firewall policy |
| getFirewallPolicyOrdering | GET `/v1/sites/{siteId}/firewall/policies/ordering` | `firewall-policies ordering --site SITE_ID --source-firewall-zone-id SOURCE_ID --destination-firewall-zone-id DESTINATION_ID` | — |
| updateFirewallPolicyOrdering | PUT `/v1/sites/{siteId}/firewall/policies/ordering` | `firewall-policies update-ordering --site SITE_ID --source-firewall-zone-id SOURCE_ID --destination-firewall-zone-id DESTINATION_ID --body updateFirewallPolicyOrdering.json` | IntegrationFirewallPolicyOrderingDto |
| deleteFirewallPolicy | DELETE `/v1/sites/{siteId}/firewall/policies/{firewallPolicyId}` | `firewall-policies delete --site SITE_ID --firewall-policy-id FIREWALL_POLICY_ID` | — |
| getFirewallPolicy | GET `/v1/sites/{siteId}/firewall/policies/{firewallPolicyId}` | `firewall-policies get --site SITE_ID --firewall-policy-id FIREWALL_POLICY_ID` | — |
| patchFirewallPolicy | PATCH `/v1/sites/{siteId}/firewall/policies/{firewallPolicyId}` | `firewall-policies patch --site SITE_ID --firewall-policy-id FIREWALL_POLICY_ID --body patchFirewallPolicy.json` | Patch firewall policy |
| updateFirewallPolicy | PUT `/v1/sites/{siteId}/firewall/policies/{firewallPolicyId}` | `firewall-policies update --site SITE_ID --firewall-policy-id FIREWALL_POLICY_ID --body updateFirewallPolicy.json` | Create or update firewall policy |
| getFirewallZones | GET `/v1/sites/{siteId}/firewall/zones` | `firewall-zones list --site SITE_ID --all` | — |
| createFirewallZone | POST `/v1/sites/{siteId}/firewall/zones` | `firewall-zones create --site SITE_ID --body createFirewallZone.json` | Create or update firewall zone |
| deleteFirewallZone | DELETE `/v1/sites/{siteId}/firewall/zones/{firewallZoneId}` | `firewall-zones delete --site SITE_ID --firewall-zone-id FIREWALL_ZONE_ID` | — |
| getFirewallZone | GET `/v1/sites/{siteId}/firewall/zones/{firewallZoneId}` | `firewall-zones get --site SITE_ID --firewall-zone-id FIREWALL_ZONE_ID` | — |
| updateFirewallZone | PUT `/v1/sites/{siteId}/firewall/zones/{firewallZoneId}` | `firewall-zones update --site SITE_ID --firewall-zone-id FIREWALL_ZONE_ID --body updateFirewallZone.json` | Create or update firewall zone |
| unauthorizeGuests | DELETE `/v1/sites/{siteId}/hotspot/guests` | `guests unauthorize-matching --site SITE_ID --filter "id.eq(ITEM_ID)"` | — |
| getGuests | GET `/v1/sites/{siteId}/hotspot/guests` | `guests list --site SITE_ID --all` | — |
| unauthorizeGuest | DELETE `/v1/sites/{siteId}/hotspot/guests/{guestId}` | `guests unauthorize --site SITE_ID --guest-id GUEST_ID` | — |
| getGuest | GET `/v1/sites/{siteId}/hotspot/guests/{guestId}` | `guests get --site SITE_ID --guest-id GUEST_ID` | — |
| revokePersonalWifiPassword | DELETE `/v1/sites/{siteId}/hotspot/guests/{guestId}/personal-wifi-password` | `guests revoke-password --site SITE_ID --guest-id GUEST_ID` | — |
| issuePersonalWifiPassword | POST `/v1/sites/{siteId}/hotspot/guests/{guestId}/personal-wifi-password` | `guests issue-password --site SITE_ID --guest-id GUEST_ID` | — |
| deleteVouchers | DELETE `/v1/sites/{siteId}/hotspot/vouchers` | `vouchers delete-matching --site SITE_ID --filter "id.eq(ITEM_ID)"` | — |
| getVouchers | GET `/v1/sites/{siteId}/hotspot/vouchers` | `vouchers list --site SITE_ID --all` | — |
| createVouchers | POST `/v1/sites/{siteId}/hotspot/vouchers` | `vouchers create --site SITE_ID --body createVouchers.json` | Hotspot voucher creation request |
| deleteVoucher | DELETE `/v1/sites/{siteId}/hotspot/vouchers/{voucherId}` | `vouchers delete --site SITE_ID --voucher-id VOUCHER_ID` | — |
| getVoucher | GET `/v1/sites/{siteId}/hotspot/vouchers/{voucherId}` | `vouchers get --site SITE_ID --voucher-id VOUCHER_ID` | — |
| getNetworksOverviewPage | GET `/v1/sites/{siteId}/networks` | `networks list --site SITE_ID --all` | — |
| createNetwork | POST `/v1/sites/{siteId}/networks` | `networks create --site SITE_ID --body createNetwork.json` | Create or update Network |
| deleteNetwork | DELETE `/v1/sites/{siteId}/networks/{networkId}` | `networks delete --site SITE_ID --network-id NETWORK_ID` | — |
| getNetworkDetails | GET `/v1/sites/{siteId}/networks/{networkId}` | `networks get --site SITE_ID --network-id NETWORK_ID` | — |
| updateNetwork | PUT `/v1/sites/{siteId}/networks/{networkId}` | `networks update --site SITE_ID --network-id NETWORK_ID --body updateNetwork.json` | Create or update Network |
| getNetworkReferences | GET `/v1/sites/{siteId}/networks/{networkId}/references` | `networks references --site SITE_ID --network-id NETWORK_ID` | — |
| getRadiusProfileOverviewPage | GET `/v1/sites/{siteId}/radius/profiles` | `radius-profiles list --site SITE_ID --all` | — |
| getLagPage | GET `/v1/sites/{siteId}/switching/lags` | `lags list --site SITE_ID --all` | — |
| getLag | GET `/v1/sites/{siteId}/switching/lags/{lagId}` | `lags get --site SITE_ID --lag-id LAG_ID` | — |
| getMcLagDomainPage | GET `/v1/sites/{siteId}/switching/mc-lag-domains` | `mc-lag-domains list --site SITE_ID --all` | — |
| getMcLagDomain | GET `/v1/sites/{siteId}/switching/mc-lag-domains/{mcLagDomainId}` | `mc-lag-domains get --site SITE_ID --mc-lag-domain-id MC_LAG_DOMAIN_ID` | — |
| getSwitchStackPage | GET `/v1/sites/{siteId}/switching/switch-stacks` | `switch-stacks list --site SITE_ID --all` | — |
| getSwitchStack | GET `/v1/sites/{siteId}/switching/switch-stacks/{switchStackId}` | `switch-stacks get --site SITE_ID --switch-stack-id SWITCH_STACK_ID` | — |
| getTrafficMatchingLists | GET `/v1/sites/{siteId}/traffic-matching-lists` | `traffic-matching-lists list --site SITE_ID --all` | — |
| createTrafficMatchingList | POST `/v1/sites/{siteId}/traffic-matching-lists` | `traffic-matching-lists create --site SITE_ID --body createTrafficMatchingList.json` | Create or update traffic matching list |
| deleteTrafficMatchingList | DELETE `/v1/sites/{siteId}/traffic-matching-lists/{trafficMatchingListId}` | `traffic-matching-lists delete --site SITE_ID --traffic-matching-list-id TRAFFIC_MATCHING_LIST_ID` | — |
| getTrafficMatchingList | GET `/v1/sites/{siteId}/traffic-matching-lists/{trafficMatchingListId}` | `traffic-matching-lists get --site SITE_ID --traffic-matching-list-id TRAFFIC_MATCHING_LIST_ID` | — |
| updateTrafficMatchingList | PUT `/v1/sites/{siteId}/traffic-matching-lists/{trafficMatchingListId}` | `traffic-matching-lists update --site SITE_ID --traffic-matching-list-id TRAFFIC_MATCHING_LIST_ID --body updateTrafficMatchingList.json` | Create or update traffic matching list |
| getVpnServerPage | GET `/v1/sites/{siteId}/vpn/servers` | `vpn-servers list --site SITE_ID --all` | — |
| getSiteToSiteVpnTunnelPage | GET `/v1/sites/{siteId}/vpn/site-to-site-tunnels` | `site-to-site-vpn-tunnels list --site SITE_ID --all` | — |
| getWansOverviewPage | GET `/v1/sites/{siteId}/wans` | `wans list --site SITE_ID --all` | — |
| getWifiBroadcastPage | GET `/v1/sites/{siteId}/wifi/broadcasts` | `wifi-broadcasts list --site SITE_ID --all` | — |
| createWifiBroadcast | POST `/v1/sites/{siteId}/wifi/broadcasts` | `wifi-broadcasts create --site SITE_ID --body createWifiBroadcast.json` | Wifi broadcast create or update |
| deleteWifiBroadcast | DELETE `/v1/sites/{siteId}/wifi/broadcasts/{wifiBroadcastId}` | `wifi-broadcasts delete --site SITE_ID --wifi-broadcast-id WIFI_BROADCAST_ID` | — |
| getWifiBroadcastDetails | GET `/v1/sites/{siteId}/wifi/broadcasts/{wifiBroadcastId}` | `wifi-broadcasts get --site SITE_ID --wifi-broadcast-id WIFI_BROADCAST_ID` | — |
| updateWifiBroadcast | PUT `/v1/sites/{siteId}/wifi/broadcasts/{wifiBroadcastId}` | `wifi-broadcasts update --site SITE_ID --wifi-broadcast-id WIFI_BROADCAST_ID --body updateWifiBroadcast.json` | Wifi broadcast create or update |

## Verification scope

Each operation has offline HTTP fixtures for direct and Connector routing, path and
query parameters, body forwarding, successful output and error handling. Non-GET tests
check that an unconfirmed invocation sends no request. The fixture bodies test transport
and do not certify every possible application payload.

Read-only checks on Network 11.1.65 verified `info`, `sites list`, `devices list` and
`clients list`. Combined device and client pages matched the totals reported by the
controller. No live mutations or cloud Connector requests were made.
