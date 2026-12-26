#!/bin/env python3
import sys

from ldap_server_connection import LdapServerConnection
from opnsense_client_unbound import OpnSenseClientUnboundSettings, OpnSenseClientUnboundService
from sync_common import ABORTED, apply_change, connect, reload_service, run_script, too_many_deletes


#{'description': '',
#           'domain': 'pinguin.internal',
#           'enabled': '1',
#           'hostname': 'arbeit',
#           'mx': '',
#           'mxprio': '',
#           'rr': 'A (IPv4 address)',
#           'server': '10.10.10.15',
#           'uuid': '59a973b0-cb82-4fd2-9746-8e5e53bbc66c'}

def to_host_overrides(ldap_result):
    ip = None
    overrides = []
    for i in range(len(ldap_result['associatedDomains'])):
        try:
            if ldap_result['aRecord'].version == 4:
                rr = 'A'
                ip = ldap_result['aRecord']
                try:
                    if ldap_result['fixed_address'].version == 4:
                        if ip != ldap_result['fixed_address']:
                            print("IP mismatch in ldap entry for: " + ldap_result['associatedDomains'][i])
                except:
                    pass  # no need for redundant ip entry
            elif ldap_result['aRecord'].version == 6:
                rr = 'AAA'

            hostname = ldap_result['associatedDomains'][i].split('.')[0]
            domainname = '.'.join(ldap_result['associatedDomains'][i].split('.')[1:])
            return_val = {
                'host': {
                    'enabled': '1',
                    'hostname': hostname,
                    'domain': domainname,
                    'mx': '',
                    'mxprio': '',
                    'rr': rr,
                    'server': str(ip),
                    'description': ''
                }
            }
            overrides.append(return_val)
        except:
            print("No aRecord or other error for host: " + ldap_result['associatedDomains'][i])
    return overrides


def compare_overrides(first, second):
    return_value = True
    compare_attributes = ['domain', 'hostname', 'enabled', 'server']
    for ca in compare_attributes:
        if first[ca] != second[ca]:
            return_value = False
    return return_value


def is_in_list(override, override_list):
    return any(compare_overrides(override, other) for other in override_list)


def plan_changes(ldap_overrides, opnsense_overrides):
    """Return (rows to delete, overrides to add). Stale and duplicate rows are deleted."""
    wanted = [lo['host'] for lo in ldap_overrides]
    keep = []
    to_delete = []
    for oo in opnsense_overrides:
        if is_in_list(oo, wanted) and not is_in_list(oo, keep):
            keep.append(oo)
        else:
            to_delete.append(oo)

    to_add = []
    for lo in ldap_overrides:
        if not is_in_list(lo['host'], keep + [a['host'] for a in to_add]):
            to_add.append(lo)
    return to_delete, to_add


def describe(override):
    return override['hostname'] + '.' + override['domain'] + ' -> ' + override['server']


def main(config_dict, dry_run=False, force=False, reload=False) -> int:
    """Make the unbound host overrides match the LDAP host entries"""

    print("Open LDAP Connection:")
    ls = LdapServerConnection(config_dict)
    ldap_overrides = []
    for e in ls.get_hosts_list():
        ldap_overrides.extend(to_host_overrides(e))

    print("Open OpnSense Connection:")
    ops = connect(OpnSenseClientUnboundSettings, config_dict)
    opnsense_overrides = ops.searchHostOverride()['rows']
    to_delete, to_add = plan_changes(ldap_overrides, opnsense_overrides)

    if dry_run:
        for oo in to_delete:
            print("would delete: " + describe(oo))
        for lo in to_add:
            print("would add: " + describe(lo['host']))

    if not force and too_many_deletes("overrides", len(to_delete), len(opnsense_overrides)):
        return ABORTED

    if dry_run:
        return 0

    for oo in to_delete:
        apply_change("delete", describe(oo), 'deleted', lambda: ops.delHostOverride(oo['uuid']))
    for lo in to_add:
        apply_change("add", describe(lo['host']), 'saved', lambda: ops.addHostOverride(lo))

    # read back what is really configured now
    new_overrides = ops.searchHostOverride()['rows']
    still_stale, still_missing = plan_changes(ldap_overrides, new_overrides)
    for oo in still_stale:
        print("ERROR still present: " + describe(oo) + " " + oo['uuid'])
    for lo in still_missing:
        print("ERROR still missing: " + describe(lo['host']))

    if reload or {oo['uuid'] for oo in opnsense_overrides} != {oo['uuid'] for oo in new_overrides}:
        reload_service("unbound", connect(OpnSenseClientUnboundService, config_dict, timeout=120))

    return 1 if still_stale or still_missing else 0


if __name__ == '__main__':
    sys.exit(run_script(main, "Sync LDAP hosts to unbound host overrides"))
