# python-ldap-opnsense
Script to push host data (DHCP, DNS) from Ldap to OpnSense via API.

The expected behaviour is described in [Requirements.md](Requirements.md), notes for contributors and agents are in [AGENTS.md](AGENTS.md).

Currently you can use the following 2 scripts to sync data:

**sync_ldap_kea.py** - synchronize host entries from LDAP to kea subnets in opensense - other DHCP settings from LDAP are currently ignored and need to be set in the Kea config. Reservations which are not in LDAP are deleted from the synchronized subnets.
* Hosts with the MAC `ff:ff:ff:ff:ff:ff` in LDAP have a static IP: they get a DNS entry in unbound, but no reservation in Kea.

**sync_ldap_unbound.py** - synchronize host entries from LDAP for hostname overrides in unbound. Overrides which are not in LDAP are deleted.

Options of both scripts:
* `--reload` reloads the service even if nothing was changed.
* `--dry-run` only shows what would be changed.
* `--force` is needed to delete more than 10% of the entries (at least 5) in one run; for Kea this is checked per subnet. Without it the script stops, because this usually means that the LDAP settings in `config.json` do not cover all hosts.




## Automatic sync on a Debian server

`sync_on_change.py` checks LDAP and runs both syncs only if a host or subnet was added, changed or deleted, and
once a day to correct manual changes in OPNsense. After a failure it retries after 2, 4, 8 ... up to 60 minutes, or
immediately after the next LDAP change. A systemd timer starts it every minute.

It needs an OpenLDAP server (`entryCSN` must be readable) and access to the OPNsense API. Run these commands as root
(tested file syntax only, written for Debian 12 bookworm):

```sh
apt install git python3-venv
git clone https://github.com/danielschramm/python-ldap-opnsense.git /opt/python-ldap-opnsense
cd /opt/python-ldap-opnsense
python3 -m venv venv
venv/bin/pip install -r requirements.txt
adduser --system --group --no-create-home --home /nonexistent ldap-opnsense

# configuration: contains passwords, only readable for the service
install -m 640 -o root -g ldap-opnsense config_example.json config.json
nano config.json
```

In `config.json`:
* `ldap_url`: `ldap://localhost:389` if LDAP runs on the same server.
* `ldap_start`: must cover all DHCP trees, e.g. `dc=mynet,dc=lan`. Hosts outside of it are deleted from Unbound.
* `ldap_user`: an account with read access is enough.
* `opnsense_verify_cert`: `true`, `false` or the path of the CA file which signed the certificate of OPNsense.

Check what would be changed. Continue only if both lists are correct:

```sh
runuser -u ldap-opnsense -- venv/bin/python sync_ldap_unbound.py --dry-run
runuser -u ldap-opnsense -- venv/bin/python sync_ldap_kea.py --dry-run
```

Start it. The first run always reloads Unbound and Kea once:

```sh
cp deploy/ldap-opnsense-sync.service deploy/ldap-opnsense-sync.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now ldap-opnsense-sync.timer
```

| Task | Command |
| :--- | :--- |
| Show the log | `journalctl -u ldap-opnsense-sync -f` |
| Last result (`failed` until the problem is solved) | `systemctl status ldap-opnsense-sync` |
| Force a complete run now | `rm -f /var/lib/ldap-opnsense-sync/sync_state.json; systemctl start ldap-opnsense-sync` |
| Pause / continue | `systemctl stop ldap-opnsense-sync.timer` / `systemctl start ldap-opnsense-sync.timer` |
| Update | stop the timer, `git pull`, `venv/bin/pip install -r requirements.txt`, start the timer |

If the log shows `ABORT`, more entries than usual would be deleted and nothing was changed. If the deletion is
intended, run the sync once by hand with `--force`.

## Dependencies

Package dependencies - versions are just for info for a known working setup:
* python 3.12
* pyopnsense 0.4.0
* macaddress 2.0.2
  * Not django-macaddress
* ldap3 2.9.1
  * python-ldap is not reliable to install on windows or exotic targets.
