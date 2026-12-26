#!/bin/env python3
# Runs both syncs if the LDAP entries changed since the last run. Meant to be started every
# minute by deploy/ldap-opnsense-sync.timer. Never uses --force.

import json
import os
import sys
import time

import sync_ldap_kea
import sync_ldap_unbound
from ldap_server_connection import LdapServerConnection
from sync_common import ABORTED

SYNCS = {'unbound': sync_ldap_unbound.main, 'kea': sync_ldap_kea.main}
FULL_SYNC_SECONDS = 24 * 3600  # corrects manual changes in opnsense
MAX_RETRY_SECONDS = 3600


def load_state(path):
    try:
        with open(path, 'r') as state_file:
            return json.load(state_file)
    except (FileNotFoundError, ValueError):
        return {}


def save_state(path, state):
    with open(path + '.tmp', 'w') as state_file:
        json.dump(state, state_file)
    os.replace(path + '.tmp', path)


def is_due(state, fingerprint, now):
    if fingerprint != state.get('fingerprint'):
        return True
    if state.get('failures', 0) > 0:
        return now >= state['next_try']
    return now - state.get('last_success', 0) >= FULL_SYNC_SECONDS


def run_sync(name, config_dict, state, state_path) -> bool:
    """A sync which did not finish is marked as pending, so the next run always reloads the service"""
    pending = state.setdefault('pending', {})
    was_pending = pending.get(name, True)
    pending[name] = True
    save_state(state_path, state)
    print("=== sync " + name)
    try:
        result = SYNCS[name](config_dict, reload=was_pending)
    except Exception as e:
        print("ERROR sync " + name + " failed: " + repr(e))
        return False
    pending[name] = was_pending if result == ABORTED else False
    return result == 0


def main(config_dict, state_path) -> int:
    state = load_state(state_path)
    try:
        # read before the sync: a change made during the sync is found by the next run
        fingerprint = LdapServerConnection(config_dict).get_fingerprint()
    except Exception as e:
        print("ERROR reading LDAP failed: " + repr(e))
        return 1

    if not is_due(state, fingerprint, time.time()):
        return 1 if state.get('failures', 0) > 0 else 0

    if fingerprint != state.get('fingerprint'):
        state['failures'] = 0
    state['fingerprint'] = fingerprint
    # stays like this if the process is killed: retried by the next run
    state['failures'] = state.get('failures', 0) + 1
    state['next_try'] = 0

    results = [run_sync(name, config_dict, state, state_path) for name in SYNCS]
    if all(results):
        state['failures'] = 0
        state['last_success'] = time.time()
        print("=== done")
    else:
        delay = min(60 * 2 ** min(state['failures'], 10), MAX_RETRY_SECONDS)
        state['next_try'] = time.time() + delay
        print("=== FAILED, next try in " + str(delay // 60) + " minutes or after the next LDAP change")
    save_state(state_path, state)
    return 0 if all(results) else 1


if __name__ == '__main__':
    with open('config.json', 'r') as config_file:
        config_data = json.load(config_file)
    # STATE_DIRECTORY is set by systemd
    sys.exit(main(config_data, os.path.join(os.environ.get('STATE_DIRECTORY', '.'), 'sync_state.json')))
