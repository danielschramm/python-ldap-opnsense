# Guide for agents and contributors

Python scripts which push host data from LDAP to OPNsense: DNS to Unbound, DHCP to Kea.

**Read [Requirements.md](Requirements.md) before changing sync behaviour.**

## Keep the documents up to date

Update them in the same commit as the code:

| Change | File |
| :--- | :--- |
| Rule or behaviour, known gap found or fixed | `Requirements.md` |
| Field mapping, API details | `Implementation.md` |
| Usage, options, dependencies | `README.md`, `requirements.txt`, `config_example.json` |
| File layout, pitfalls, decisions | this file |

## Files

| File | Purpose |
| :--- | :--- |
| `sync_ldap_unbound.py` | sync DNS host overrides |
| `sync_ldap_kea.py` | sync DHCP reservations |
| `sync_common.py` | shared: command line, API client creation, API reply check, service reload, delete limit |
| `sync_on_change.py` | started every minute: runs both syncs if LDAP changed |
| `deploy/` | systemd service and timer, installation is described in `README.md` |
| `ldap_server_connection.py` | LDAP search and conversion |
| `opnsense_client_unbound.py`, `opnsense_client_kea.py` | API endpoints |
| `pyopnsense_json.py` | adds JSON POST to the outdated pyopnsense library |
| `ldap_opnsense.py`, `opnsense_connection.py`, `neighbor_settings_controller_client.py` | sync of ARP neighbors, no dry run |
| `ldap_dhcp.py`, `ldap_dhcp_obsolete.py` | old experiments |

## Safety

* The scripts work on a live firewall. Use `--dry-run`. Real runs, `--force` and service restarts need
  the approval of the user.
* `ldap_opnsense.py` and running `opnsense_client_kea.py` directly write to OPNsense without asking.
* `config.json` contains credentials and is ignored by git. Never print or commit it. The repository is
  on GitHub, so keep real host names, IPs and MACs out of code and documents.

## Pitfalls

* A Kea reservation has the subnet **UUID** in `subnet` and the name in `%subnet`. Comparing the wrong one
  matches nothing: nothing is deleted and everything is added again.
* A rejected change is still HTTP 200 with `{'result': 'failed', 'validations': {...}}`. Success is `saved`
  for add and `deleted` for delete.
* `_post` raises on HTTP errors. `post_json` does not, it returns a `failed` result.
* The API client has a default timeout of 5 seconds, which a service reload can exceed. Create clients with
  `connect()` from `sync_common.py`.
* Use `reconfigure` ("Apply" in the web interface) and not `restart` to activate changes. `restart` does not
  write the service configuration through the API and returns no clear result.
* The server has Python 3.11 (Debian 12). Do not use newer syntax.
* `ldap_url` may be given without `ldap://`.
* Never keep `--force` in a saved run configuration (e.g. PyCharm). It switches off the delete limit for every run.
* Unbound uses `ldap_start`, Kea uses `ldap_dhcp_config_dn_list`. One can be right while the other is wrong.

## Checking a change

There are no tests in the repository. At least:

1. `python -m py_compile` for the changed files.
2. Run `main()` with fake LDAP and OPNsense classes: stale and duplicate entries, failed and timed out calls,
   delete limit, static IP marker.
3. Run both scripts with `--dry-run` and check every planned delete.

## Decisions

| Date | Decision |
| :--- | :--- |
| 2026-12-26 | MAC `ff:ff:ff:ff:ff:ff` marks a static IP: DNS entry, but no Kea reservation. |
| 2026-12-26 | Stop before mass deletions, `--force` to override. |
| 2026-12-26 | Verify the result by reading it back, before the service restart. |
| 2026-12-26 | Detect changes by polling `entryCSN` every minute instead of `syncprov`: no change to the LDAP server. |
| 2026-12-26 | Reload a service with `reconfigure`, and only if something changed, to avoid DNS and DHCP interruptions. |
