# Implementation Details

This document describes the implementation details of the synchronization process between LDAP entries and OpenSense Kea DHCP, utilizing the `OpnSenseClientKeaDhcpv4` client from `opnsense_client_kea.py`.

## Data Field Mapping

The synchronization logic maps specific LDAP attributes to the structure required by the Kea DHCP API.

| Kea Reservation Field | Source / Logic |
| :--- | :--- |
| `hostname` | Extracted from the `associatedDomain` attribute (the first segment before the first dot). |
| `hw_address` | Extracted from the `dhcpHWAddress` attribute (the MAC address part of the string). |
| `ip_address` | Derived from the `aRecord` attribute. If a `fixed_address` is specified within the `dhcpStatements`, that value takes precedence. |
| `subnet` | The Kea Subnet UUID, determined by matching the LDAP subnet's name and netmask. |
| `description` | Hardcoded to an empty string (`''`). |

## Fields Not Synchronized

The following data is either ignored or explicitly not mapped during the synchronization process:

* **From LDAP:**
    * `cn`: Used for identifying subnets in the local process but not included in the Kea reservation.
    * `dhcpHostDN`: Used for LDAP navigation but not mapped to any Kea field.
    * All other LDAP attributes (e.g., `type`, `dn`, `raw_attributes`, `raw_dn`) are ignored.
* **To Kea:**
    * `description`: This field is always sent as an empty string and is not populated from any LDAP attribute.

## PyOpenSense
The library pyopensense is outdated and does not cover all possibilities from the latest opensense API.
The API is documented here: https://docs.opnsense.org/development/api.html.
For the Kea DHCP this page is the entry point: https://docs.opnsense.org/development/api/core/kea.html.
When API calls are needed, which are not part of the pyopensense release, the file opensense_client_kea.py extends the
library possibilities with additional functionality.
