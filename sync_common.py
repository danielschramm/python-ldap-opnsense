# Helpers shared by sync_ldap_unbound.py and sync_ldap_kea.py

import argparse
import json

ABORTED = 2  # exit code: stopped by the delete limit, nothing was changed


def connect(client_class, config_dict, timeout=30):
    """opnsense_verify_cert: true, false or the path of a CA file"""
    return client_class(config_dict['api_key'], config_dict['api_secret'], config_dict['opnsense_url'],
                        verify_cert=config_dict.get('opnsense_verify_cert', False), timeout=timeout)


def reload_service(name, service):
    """Same call as "Apply" in the web interface: write the service config and restart the service"""
    print("reload " + name)
    response = service.reconfigure()
    if not isinstance(response, dict) or response.get('status') != 'ok':
        raise RuntimeError(name + " reload failed: " + str(response))


def apply_change(action, description, expected_result, api_call):
    """Run one API call. A failure is reported, but does not stop the remaining changes.

    Returns the validation errors of the API as {field: messages}, empty if there are none.
    """
    print(action + ": " + description)
    try:
        response = api_call()
    except Exception as e:
        print("  FAILED: " + repr(e))
        return {}
    if not isinstance(response, dict) or response.get('result') != expected_result:
        print("  FAILED: " + str(response))
        if isinstance(response, dict):
            return response.get('validations') or {}
    return {}


def too_many_deletes(name, delete_count, total_count):
    """A wrong LDAP base or a failed LDAP search looks like "everything is stale"."""
    limit = max(5, total_count // 10)
    if delete_count <= limit:
        return False
    print("ABORT: " + str(delete_count) + " of " + str(total_count) + " " + name +
          " would be deleted (limit " + str(limit) + "). Nothing was changed.")
    print("The LDAP search probably does not cover all hosts. Check ldap_start (unbound) or "
          "ldap_dhcp_config_dn_list (kea) in config.json.")
    print("--force DELETES all of these entries. Check the list with --dry-run first.")
    return True


def run_script(main, description) -> int:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('--dry-run', action='store_true', help="only show what would be changed")
    parser.add_argument('--force', action='store_true', help="allow deleting many entries at once")
    parser.add_argument('--reload', action='store_true', help="reload the service even if nothing was changed")
    args = parser.parse_args()
    with open('config.json', 'r') as config_file:
        config_data = json.load(config_file)
    return main(config_data, args.dry_run, args.force, args.reload)
