"""Viewer socket-profile routing without starting RViz or requiring ROS."""
import os
from pathlib import Path
import subprocess
import unittest
ROOT=Path(__file__).resolve().parents[1]
class ViewerTransportTests(unittest.TestCase):
    def configure(self, profile='bag', middleware='rmw_fastrtps_cpp', **settings):
        env=dict(os.environ)
        for name in ('PP_VIEWER_UDP_BUFFER','FASTRTPS_DEFAULT_PROFILES_FILE','FASTDDS_DEFAULT_PROFILES_FILE'):
            env.pop(name,None)
        env.update(TEST_ROOT=str(ROOT),TEST_PROFILE=profile,RMW_IMPLEMENTATION=middleware,**settings)
        return subprocess.run(['bash','-eu','-c',
            'project_dir=$TEST_ROOT; viewer_profile=$TEST_PROFILE; source "$project_dir/tools/viewer_transport.sh"; pp_configure_viewer_transport; printf "%s" "${FASTRTPS_DEFAULT_PROFILES_FILE:-}"'],
            env=env,capture_output=True,text=True,timeout=3)
    def test_bag_fastdds_selects_buffered_profile(self):
        r=self.configure();self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(r.stdout,str(ROOT/'docker/fastdds_viewer_udp.xml'))
    def test_other_viewers_and_opt_out_preserve_default(self):
        for kwargs in ({'profile':'coda'},{'profile':''},{'middleware':'rmw_zenoh_cpp'},{'PP_VIEWER_UDP_BUFFER':'0'}):
            r=self.configure(**kwargs);self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(r.stdout,'')
    def test_explicit_profiles_are_preserved(self):
        r=self.configure(FASTRTPS_DEFAULT_PROFILES_FILE='/custom.xml');self.assertEqual(r.stdout,'/custom.xml')
        r=self.configure(FASTDDS_DEFAULT_PROFILES_FILE='/custom.xml');self.assertEqual(r.stdout,'')
    def test_invalid_setting_is_rejected(self):
        r=self.configure(PP_VIEWER_UDP_BUFFER='auto');self.assertEqual(r.returncode,2)
    def test_xml_requests_per_socket_buffers_and_udp_only(self):
        import xml.etree.ElementTree as ET
        tree=ET.parse(ROOT/'docker/fastdds_viewer_udp.xml');ns={'f':'http://www.eprosima.com/XMLSchemas/fastRTPS_Profiles'}
        self.assertEqual(tree.find('.//f:type',ns).text,'UDPv4')
        self.assertEqual(tree.find('.//f:receiveBufferSize',ns).text,'4194304')
        self.assertEqual(tree.find('.//f:sendBufferSize',ns).text,'4194304')
        self.assertEqual(tree.find('.//f:useBuiltinTransports',ns).text,'false')
if __name__=='__main__':unittest.main()
