# python-ldap-opnsense
Script to push host data (DHCP, DNS) from Ldap to OpnSense via API.

The expected behaviour is described in [Requirements.md](Requirements.md), notes for contributors and agents are in [AGENTS.md](AGENTS.md).

Currently you can use the following 2 scripts to sync data:

**sync_ldap_kea.py** - synchronize host entries from LDAP to kea subnets in opensense - other DHCP settings from LDAP are currently ignored and need to be set in the Kea config. Reservations which are not in LDAP are deleted from the synchronized subnets.
* Hosts with the MAC `ff:ff:ff:ff:ff:ff` in LDAP have a static IP: they get a DNS entry in unbound, but no reservation in Kea.

**sync_ldap_unbound.py** - synchronize host entries from LDAP for hostname overrides in unbound. Overrides which are not in LDAP are deleted.

Options of both scripts:
* `--dry-run` only shows what would be changed.
* `--force` is needed to delete more than 10% of the entries (at least 5) in one run; for Kea this is checked per subnet. Without it the script stops, because this usually means that the LDAP settings in `config.json` do not cover all hosts.




Package dependencies - versions are just for info for a known working setup:
* python 3.12
* pyopnsense 0.4.0
* macaddress 2.0.2
  * Not django-macaddress
* ldap3 2.9.1
  * python-ldap is not reliable to install on windows or exotic targets.
