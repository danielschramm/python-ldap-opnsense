#!/bin/env python3
import ipaddress
import sys

from ldap_server_connection import LdapServerConnection
from opnsense_client_kea import OpnSenseClientKeaDhcpv4
from opnsense_client_kea import OpnSenseClientKeaService
from sync_common import ABORTED, apply_change, connect, reload_service, run_script, too_many_deletes

# LDAP marker for hosts with a static ip: they get a DNS entry (unbound), but no DHCP reservation
STATIC_IP_MAC = 'ff:ff:ff:ff:ff:ff'

def get_subnet_uuid(kea, subnet_name):
    subnet_list = kea.search_subnet()
    for sn in subnet_list['rows']:
        if subnet_name == sn['subnet']:
            return sn['uuid']

def get_reservations_in_subnet(kea, subnet_uuid):
    reservations=[]
    for host in kea.search_reservation()['rows']:
        if host['subnet'] == subnet_uuid:
            reservations.append(host)
    return reservations

def to_host_reservation(ldap_result, subnet_uuid):
    # reservation = {'reservation': {
    #            'description': 'huhu desc',
    #            'hostname': 'huhuhu',
    #            'hw_address': 'bb:aa:aa:aa:aa:aa',
    #            'ip_address': '172.20.0.2',
    #            'subnet': 'b04ba618-3398-467c-a766-a009c21ce3d5'
    #        }}
    ip = None
    ip_arecord=None
    ip_fixed_address=None

    try:
        ip_arecord=ipaddress.ip_address(ldap_result['aRecord'][0])
        if ip_arecord.version == 4:
            ip = ip_arecord
    except:
        print("No arecord IP found")

    try:
        for statement in ldap_result['dhcpStatements']:
            if statement.startswith('fixed_address'):
                ip_str = statement.split(' ')[1]
                ip_fixed_address = ipaddress.ip_address(ip_str)
                if ldap_result['fixed_address'].version == 4:
                    if ip != ldap_result['fixed_address']:
                        print("IP mismatch in ldap entry for: " + ldap_result['associatedDomain'][0])
                    ip = ip_fixed_address
    except:
        print("No fixed_address ip found")

    hostname = ldap_result['associatedDomain'][0].split('.')[0]
    hw_address=''
    try:
        hw_address = str(ldap_result['dhcpHWAddress']).split(' ')[1].split('\'')[0]
    except:
        print("no hw address found.")

    return_val = {
#          'reservation': {
                    'description': '',
                    'hostname': hostname,
                    'hw_address': hw_address,
                    'ip_address': str(ip),
                    'subnet': subnet_uuid
#                }
        }
    return return_val


def is_reservation_in_list(reservation, list):
    for r in list:
        if(r['hw_address'].lower() == reservation['hw_address'].lower()
            and r['hostname'] == reservation['hostname']
            and r['ip_address'] == reservation['ip_address']):
                return True

    return False

def describe(reservation):
    return reservation['hostname'] + " mac: " + reservation['hw_address'] + " ip: " + reservation['ip_address']

def plan_changes(ldap_reservations, kea_reservations):
    """Return (reservations to delete, reservations to add)"""
    to_delete = [kr for kr in kea_reservations if not is_reservation_in_list(kr, ldap_reservations)]
    to_add = [lr for lr in ldap_reservations if not is_reservation_in_list(lr, kea_reservations)]
    return to_delete, to_add

def get_ldap_reservations(ls, host_dns, subnet_uuid):
    reservations = []
    for host_dn in host_dns:
        for ldap_host in ls.get_dhcp_hosts_subnet(host_dn):
            reservation = to_host_reservation(ldap_host['attributes'], subnet_uuid)
            if reservation['hw_address'] == '':
                print("skipped, no reservation possible without mac: " + describe(reservation))
            elif reservation['hw_address'].lower() == STATIC_IP_MAC:
                print("skipped, static ip: " + describe(reservation))
            else:
                reservation['ldap_uri'] = ls.get_uri(ldap_host['dn'])
                reservations.append(reservation)
    return reservations

def add_reservation(kea, reservation):
    # ldap_uri is only for our own messages, kea does not know it
    data = {key: value for key, value in reservation.items() if key != 'ldap_uri'}
    return kea.add_reservation({'reservation': data})

def print_ldap_duplicates(validations, reservation, ldap_reservations):
    """Show all LDAP entries of the subnet sharing a value which was rejected by kea"""
    for key in validations: # e.g. reservation.hw_address
        field = key.split('.')[-1]
        if field not in ('hw_address', 'ip_address', 'hostname'):
            continue
        value = reservation[field].lower()
        same = [lr for lr in ldap_reservations if lr[field].lower() == value]
        if len(same) > 1:
            print("  LDAP entries with " + field + " " + reservation[field] + ":")
            for lr in same:
                print("    " + lr['ldap_uri'])

#ldap_host entry:
#{'attributes': {'aRecord': ['172.20.10.241'], 'dhcpHWAddress': b'ethernet 30:46:9a:04:fe:c6', 'dhcpStatements': ['fixed-address 172.20.10.241'], 'cn': ['010_241_switch_CSS326-24G-2S'], 'associatedDomain': ['switch_CSS326-24G-2S.ptest.local'], 'dhcpHostDN': []},
# 'dn': 'cn=010_241_switch_CSS326-24G-2S,cn=TestNet,dc=pinguin,dc=lan',
# 'raw_attributes': {'aRecord': [b'172.20.10.241'], 'dhcpHWAddress': [b'ethernet 30:46:9a:04:fe:c6'], 'dhcpStatements': [b'fixed-address 172.20.10.241'], 'cn': [b'010_241_switch_CSS326-24G-2S'], 'associatedDomain': [b'switch_CSS326-24G-2S.ptest.local'], 'dhcpHostDN': []},
# 'raw_dn': b'cn=010_241_switch_CSS326-24G-2S,cn=TestNet,dc=pinguin,dc=lan',
# 'type': 'searchResEntry'}

def main(config_dict, dry_run=False, force=False, reload=False) -> int:
    """Make the kea reservations match the LDAP host entries of each subnet"""

    print("Open LDAP Connection:")
    ls = LdapServerConnection(config_dict)
    kea = connect(OpnSenseClientKeaDhcpv4, config_dict)

    # plan all subnets first, so nothing is changed if one of them looks wrong
    ldap_subnets = {}
    deletes = []
    adds = []
    old_uuids = set()
    new_uuids = set()
    return_value = 0
    abort = False
    for config_dn in ls.get_dhcp_dn_list():
        subnet = ls.get_dhcp_config(config_dn)
        subnet_name = str(subnet['cn'][0]) + "/" + str(subnet['dhcpNetMask'])
        print("Subnet " + subnet_name)
        subnet_uuid = get_subnet_uuid(kea, subnet_name)
        if subnet_uuid is None:
            print("ERROR subnet does not exist in kea, skipped: " + subnet_name)
            return_value = 1
            continue
        ldap_reservations = get_ldap_reservations(ls, subnet['dhcpHostDN'], subnet_uuid)
        kea_reservations = get_reservations_in_subnet(kea, subnet_uuid)
        to_delete, to_add = plan_changes(ldap_reservations, kea_reservations)
        ldap_subnets[subnet_uuid] = ldap_reservations
        deletes.extend(to_delete)
        adds.extend(to_add)
        old_uuids.update(kr['uuid'] for kr in kea_reservations)
        if not force and too_many_deletes("reservations in " + subnet_name,
                                          len(to_delete), len(kea_reservations)):
            abort = True

    if dry_run:
        for kr in deletes:
            print("would delete: " + describe(kr))
        for lr in adds:
            print("would add: " + describe(lr))
    if abort:
        return ABORTED
    if dry_run:
        return return_value

    # delete first: a changed host reuses the ip or mac of its old reservation
    for kr in deletes:
        apply_change("delete", describe(kr), 'deleted', lambda: kea.del_reservation(kr['uuid']))
    for lr in adds:
        validations = apply_change("add", describe(lr), 'saved', lambda: add_reservation(kea, lr))
        print_ldap_duplicates(validations, lr, ldap_subnets[lr['subnet']])

    # read back what is really configured now
    for subnet_uuid, ldap_reservations in ldap_subnets.items():
        kea_reservations = get_reservations_in_subnet(kea, subnet_uuid)
        new_uuids.update(kr['uuid'] for kr in kea_reservations)
        still_stale, still_missing = plan_changes(ldap_reservations, kea_reservations)
        for kr in still_stale:
            print("ERROR still present: " + describe(kr) + " " + kr['uuid'])
        for lr in still_missing:
            print("ERROR still missing: " + describe(lr))
        if still_stale or still_missing:
            return_value = 1

    if reload or old_uuids != new_uuids:
        reload_service("kea", connect(OpnSenseClientKeaService, config_dict, timeout=120))

    return return_value

if __name__ == '__main__':
    sys.exit(run_script(main, "Sync LDAP hosts to kea reservations"))
