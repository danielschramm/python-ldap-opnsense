import json
import sys
from pprint import pprint

# STATUS:
# Development of this module was stopped as Kea in OpnSense is lacking features I need.

from pyopnsense_json import PyopnsenseJson

class OpnSenseClientKeaCtrlAgent(PyopnsenseJson):
    def get(self):
        return self._get("kea/CtrlAgent/get")
    def add_peer(self, peer):
        return self.post_json("kea/CtrlAgent/addPeer", peer)
    def del_peer(self, uuid):
        return self.post_json(f"kea/CtrlAgent/delPeer/{uuid}", "")
    def set(self, data):
        return self.post_json("kea/CtrlAgent/set", data)

class OpnSenseClientKeaDhcpv4(PyopnsenseJson):
#TODO addPeer addReservation  delPeer($uuid)
# delSubnet($uuid) downloadReservations getPeer($uuid=null) getReservation($uuid=null)
# searchPeer searchReservation  set setPeer($uuid)
# setReservation($uuid) setSubnet($uuid) uploadReservations
    def get(self):
        return self._get("kea/Dhcpv4/get")
    def search_subnet(self, param=""):
        return self._get("kea/Dhcpv4/searchSubnet/" + param)
    def search_reservation(self, param=""):
        return self._get("kea/Dhcpv4/searchReservation/" + param)
    def get_subnet(self, uuid=""):
        return self._get("kea/Dhcpv4/getSubnet/" + uuid)
    def add_reservation(self, reservation):
        return self.post_json("kea/Dhcpv4/addReservation/",reservation)
    def add_subnet(self, subnet):
        return self.post_json("kea/Dhcpv4/addSubnet/",subnet)
    def upload_reservations(self, reservations):
        return self.post_json("kea/Dhcpv4/uploadReservations/",reservations)
    def del_reservation(self, uuid=""):
        return self.post_json("kea/Dhcpv4/delReservation/" + uuid,"")
    def add_peer(self, peer):
        return self.post_json("kea/Dhcpv4/addPeer", peer)
    def del_peer(self, uuid):
        return self.post_json(f"kea/Dhcpv4/delPeer/{uuid}", "")
    def del_subnet(self, uuid):
        return self.post_json(f"kea/Dhcpv4/delSubnet/{uuid}", "")
    def download_reservations(self):
        return self.post_json("kea/Dhcpv4/downloadReservations/", "")
    def get_peer(self, uuid=None):
        return self._get(f"kea/Dhcpv4/getPeer/{uuid}" if uuid else "kea/Dhcpv4/getPeer")
    def get_reservation(self, uuid=None):
        return self._get(f"kea/Dhcpv4/getReservation/{uuid}" if uuid else "kea/Dhcpv4/getReservation")
    def search_peer(self, param=""):
        return self._get(f"kea/Dhcpv4/searchPeer/{param}")
    def set_peer(self, uuid, peer):
        return self.post_json(f"kea/Dhcpv4/setPeer/{uuid}", peer)
    def set_reservation(uuid, reservation):
        return self.post_json(f"kea/Dhcpv4/setReservation/{uuid}", reservation)
    def set_subnet(uuid, subnet):
        return self.post_json(f"kea/Dhcpv4/setSubnet/{uuid}", subnet)


class OpnSenseClientKeaLeases4(PyopnsenseJson):
    # complete.
    def search(self):
        return self._get("kea/Leases4/search")

class OpnSenseClientKeaService(PyopnsenseJson):
    # missing: reconfigure restart start stop
    def status(self):
        return self._get("kea/Service/status")
    def reconfigure(self):
        return self.post_json("kea/Service/reconfigure", "")
    def restart(self):
        return self.post_json("kea/Service/restart", "")
    def start(self):
        return self.post_json("kea/Service/start", "")
    def stop(self):
        return self.post_json("kea/Service/stop", "")




def test_connection(config_dict):
    kea = OpnSenseClientKeaDhcpv4(
        config_dict['api_key'], config_dict['api_secret'],
        config_dict['opnsense_url'])
    #pprint(kea.get())
    pprint(kea.search_subnet())
    reservation = {'reservation': {
        'description': 'huhu desc',
        'hostname': 'huhuhu',
        'hw_address': 'bb:aa:aa:aa:aa:aa',
        'ip_address': '172.20.0.2',
        'subnet': 'b04ba618-3398-467c-a766-a009c21ce3d5'
    }}
    kea.add_reservation(reservation)
    pprint(kea.search_reservation())
    #pprint(kea.get_subnet("b04ba618-3398-467c-a766-a009c21ce3d5"))
#    kea_agent = OpnSenseClientKeaCtrlAgent(
#        config_dict['api_key'], config_dict['api_secret'],
#        config_dict['opnsense_url'])
#    pprint(kea_agent.get())
#    kea_leases = OpnSenseClientKeaLeases4(
#        config_dict['api_key'], config_dict['api_secret'],
#        config_dict['opnsense_url'])
#    pprint(kea_leases.search())
#    kea_status = OpnSenseClientKeaService(
#        config_dict['api_key'], config_dict['api_secret'],
#        config_dict['opnsense_url'])
#    pprint(kea_status.status())

if __name__ == '__main__':
    print("Library file. Just start for demo functionality")
    with open('config.json', 'r') as config_file:
        config_data = json.load(config_file)
        #pprint(config_data)
        sys.exit(test_connection(config_data))  # next section explains the use of sys.exit


