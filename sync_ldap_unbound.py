#!/bin/env python3
import argparse
import json
import sys

from ldap_server_connection import LdapServerConnection
from opnsense_client_unbound import OpnSenseClientUnboundSettings, OpnSenseClientUnboundService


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


def apply_change(action, override, expected_result, api_call):
    """Run one API call. A failure is reported, but does not stop the remaining changes."""
    print(action + ": " + describe(override))
    try:
        response = api_call()
    except Exception as e:
        print("  FAILED: " + repr(e))
        return
    if not isinstance(response, dict) or response.get('result') != expected_result:
        print("  FAILED: " + str(response))


def main(config_dict, dry_run=False, force=False) -> int:
    """Make the unbound host overrides match the LDAP host entries"""

    print("Open LDAP Connection:")
    ls = LdapServerConnection(config_dict)
    ldap_overrides = []
    for e in ls.get_hosts_list():
        ldap_overrides.extend(to_host_overrides(e))

    print("Open OpnSense Connection:")
    ops = OpnSenseClientUnboundSettings(config_dict['api_key'], config_dict['api_secret'],
                                        config_dict['opnsense_url'])
    opnsense_overrides = ops.searchHostOverride()['rows']
    to_delete, to_add = plan_changes(ldap_overrides, opnsense_overrides)

    if dry_run:
        for oo in to_delete:
            print("would delete: " + describe(oo))
        for lo in to_add:
            print("would add: " + describe(lo['host']))

    # A wrong ldap_start or a failed LDAP search looks like "everything is stale".
    delete_limit = max(5, len(opnsense_overrides) // 10)
    if len(to_delete) > delete_limit and not force:
        print("ABORT: " + str(len(to_delete)) + " of " + str(len(opnsense_overrides)) +
              " overrides would be deleted (limit " + str(delete_limit) + "). Nothing was changed.")
        print("Check ldap_start / ldap_search in config.json, or use --force if this is intended.")
        return 1

    if dry_run:
        return 0

    for oo in to_delete:
        apply_change("delete", oo, 'deleted', lambda: ops.delHostOverride(oo['uuid']))
    for lo in to_add:
        apply_change("add", lo['host'], 'saved', lambda: ops.addHostOverride(lo))

    # read back what is really configured now
    still_stale, still_missing = plan_changes(ldap_overrides, ops.searchHostOverride()['rows'])
    for oo in still_stale:
        print("ERROR still present: " + describe(oo) + " " + oo['uuid'])
    for lo in still_missing:
        print("ERROR still missing: " + describe(lo['host']))

    unbound_service = OpnSenseClientUnboundService(
        config_dict['api_key'], config_dict['api_secret'],
        config_dict['opnsense_url'])
    unbound_service.restart()

    return 1 if still_stale or still_missing else 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="Sync LDAP hosts to unbound host overrides")
    parser.add_argument('--dry-run', action='store_true', help="only show what would be changed")
    parser.add_argument('--force', action='store_true', help="allow deleting many overrides at once")
    args = parser.parse_args()
    with open('config.json', 'r') as config_file:
        config_data = json.load(config_file)
    sys.exit(main(config_data, args.dry_run, args.force))
