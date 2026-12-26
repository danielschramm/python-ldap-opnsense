# Helpers shared by sync_ldap_unbound.py and sync_ldap_kea.py

import argparse
import json


def apply_change(action, description, expected_result, api_call):
    """Run one API call. A failure is reported, but does not stop the remaining changes."""
    print(action + ": " + description)
    try:
        response = api_call()
    except Exception as e:
        print("  FAILED: " + repr(e))
        return
    if not isinstance(response, dict) or response.get('result') != expected_result:
        print("  FAILED: " + str(response))


def too_many_deletes(name, delete_count, total_count):
    """A wrong LDAP base or a failed LDAP search looks like "everything is stale"."""
    limit = max(5, total_count // 10)
    if delete_count <= limit:
        return False
    print("ABORT: " + str(delete_count) + " of " + str(total_count) + " " + name +
          " would be deleted (limit " + str(limit) + "). Nothing was changed.")
    print("Check the ldap settings in config.json, or use --force if this is intended.")
    return True


def run_script(main, description) -> int:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('--dry-run', action='store_true', help="only show what would be changed")
    parser.add_argument('--force', action='store_true', help="allow deleting many entries at once")
    args = parser.parse_args()
    with open('config.json', 'r') as config_file:
        config_data = json.load(config_file)
    return main(config_data, args.dry_run, args.force)
