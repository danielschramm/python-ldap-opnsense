# Requirements

What the sync scripts must do. LDAP is the only source of truth; OPNsense is made to match it.
Field mapping and API details are in [Implementation.md](Implementation.md), usage is in [README.md](README.md).

## Types of LDAP hosts

| LDAP entry (`dhcpHost`) | DNS (Unbound) | DHCP (Kea) |
| :--- | :--- | :--- |
| Real MAC in `dhcpHWAddress` | host override | reservation |
| MAC `ff:ff:ff:ff:ff:ff` = marker for a static IP | host override | **none**, never sent to Kea |
| No MAC | host override | none |

* The static IP marker is intentional. It must not be reported as a duplicate or as an error.
* If a host is changed to the marker, its existing Kea reservation is stale and gets deleted.

## Both sync scripts

* **S1** Add entries which are in LDAP but not in OPNsense.
* **S2** Delete entries which are in OPNsense but not in LDAP. This includes manually created ones.
* **S3** Delete before adding, because a changed host reuses the IP or MAC of its old entry.
* **S4** Plan all changes before the first write.
* **S5** Stop without any change if more than 10% of the entries (at least 5) would be deleted. A wrong
  LDAP base or a failed search looks like "everything is stale". `--force` overrides this.
* **S6** `--dry-run` shows the planned changes and writes nothing.
* **S7** Check the API reply of every add and delete. A failure is printed and does not stop the other changes.
* **S8** Read the entries back after the changes and print what is still stale or missing.
* **S9** Restart the service after S8, so that a slow restart cannot skip the check.
* **S10** Exit code 0 only if OPNsense matches LDAP (or the dry run found no problem), otherwise 1.
* **S11** Never print credentials or the content of `config.json`.

## Unbound (`sync_ldap_unbound.py`)

* **U1** One override for every `associatedDomain` of a host, pointing to its `aRecord`.
* **U2** The MAC is not used, so static IP hosts get their DNS entry.
* **U3** Overrides are equal if host name, domain, server and enabled are equal. Duplicates are deleted.
* **U4** Hosts are searched below `ldap_start`. It must cover **all** DHCP trees, e.g. `dc=mynet,dc=lan`
  and not only `cn=DHCPConfig,dc=mynet,dc=lan`. Hosts outside of it are seen as stale.

## Kea (`sync_ldap_kea.py`)

* **K1** Only the subnets in `ldap_dhcp_config_dn_list` are synchronized. Other Kea subnets are not touched.
* **K2** A subnet must already exist in Kea, otherwise it is reported and skipped.
* **K3** The hosts of a subnet are read from all of its `dhcpHostDN` entries.
* **K4** Reservations are equal if MAC (ignoring case), host name and IP are equal.
* **K5** The limit of S5 is checked per subnet. If one subnet exceeds it, no subnet is changed.
* **K6** If Kea rejects a duplicate, print the URIs of all LDAP entries in the subnet sharing the value.

## Known gaps

* Unbound: a host whose `associatedDomain` has no domain part is planned with an empty domain on every run.
* Unbound: IPv6 is not supported. `to_host_overrides` uses the type `AAA` and does not set the address.
* Kea: only `aRecord` is used for the IP. The code looks for `fixed_address`, but LDAP contains
  `fixed-address`, so the precedence described in Implementation.md does not work.
* Kea: a host IP outside of its subnet is not detected before sending it.
* There are no automated tests in the repository.
