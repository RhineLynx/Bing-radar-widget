import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
import installer as inst
import service as svc

SAMPLE = {'name':'Paris','admin1':'Île-de-France','country':'France','country_code':'FR','latitude':48.85,'longitude':2.35,'timezone':'Europe/Paris','id':1}
OTHER = {'name':'Paris','admin1':'Texas','country':'États-Unis','country_code':'US','latitude':33.66,'longitude':-95.55,'timezone':'America/Chicago','id':2}
class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
    def tearDown(self): self.temp.cleanup()
    def test_blank_search_and_exact_selection(self):
        d=Mock(); d.entry.return_value='Paris';d.choose.return_value=1;d.ask.return_value=True
        with patch.object(inst,'search',return_value=[SAMPLE,OTHER]):
            config=inst.choose_location(d)
        self.assertEqual(d.entry.call_args.args[1],'')
        self.assertEqual(config['selected']['id'],2)
        self.assertEqual(config['country_code'],'US')
        path=self.root/'location.json';path.write_text(json.dumps(config))
        stored=svc.load_location_config(path)
        with patch.object(svc,'fetch_json') as net:
            loc=svc.resolve_location(stored,self.root/'resolved.json')
        net.assert_not_called()
        self.assertEqual(loc['longitude'],-95.55)
        self.assertEqual(loc['timezone'],'America/Chicago')
    def test_dialog_cancel(self):
        d=Mock();d.entry.return_value=None
        with patch.object(inst,'search') as net: self.assertIsNone(inst.choose_location(d))
        net.assert_not_called()
    def test_same_city_names_change_key(self):
        a={'query':'Paris','country_code':'','selected': SAMPLE}
        b={'query':'Paris','country_code':'','selected': OTHER}
        self.assertNotEqual(svc.location_key(a),svc.location_key(b))
    def test_install_both_major_versions(self):
        for major in (5,6):
            root=self.root/str(major);data=root/'data';cfg=root/'config';cache=root/'cache'/inst.APP
            app=data/'plasma/plasmoids'/inst.PLUGIN
            directory=data/inst.APP
            paths={'DATA':data,'CONFIG':cfg,'CACHE':cache,'INSTALL':directory,'APPLET':app,
              'LOCATION':cfg/inst.APP/'location.json','TOKEN_PATH':cfg/inst.APP/'access-token','UNIT':cfg/'systemd/user'/f'{inst.APP}.service',
              'AUTOSTART':cfg/'autostart'/f'{inst.APP}.desktop','MENU':data/'applications'/f'{inst.APP}-configuration.desktop',
              'UNINSTALL_MENU':data/'applications'/f'{inst.APP}-desinstallation.desktop'}
            with patch.multiple(inst,**paths),patch.object(inst,'stop_service'),patch.object(inst,'run'):
                inst.install_files(major,{'query':'Paris','country_code':'FR','selected':SAMPLE})
                self.assertEqual(json.loads((app/'metadata.json').read_text())['KPlugin']['Id'],inst.PLUGIN)
                self.assertTrue((app/'contents/ui/main.qml').is_file())
                self.assertTrue((app/'contents/ui/Widget.qml').is_file())
                self.assertTrue((app/'contents/config/main.xml').is_file())
                self.assertTrue((directory/'installer.py').is_file())
                self.assertTrue((directory/'security.py').is_file())
                import security
                token=security.read_token(paths['TOKEN_PATH'])
                local=app/'contents/ui/LocalSettings.qml'
                self.assertIn(token,local.read_text())
                self.assertEqual(local.stat().st_mode & 0o777,0o600)
                self.assertEqual(app.stat().st_mode & 0o777,0o700)
                self.assertEqual(cache.stat().st_mode & 0o777,0o700)
                self.assertIn((cache/'media').resolve().as_uri(),local.read_text())
                self.assertIn('<default>55</default>',(app/'contents/config/main.xml').read_text())
                self.assertIn('NoNewPrivileges=yes',paths['UNIT'].read_text())
                self.assertIn('MemoryMax=512M',paths['UNIT'].read_text())
                self.assertTrue(paths['UNIT'].is_file())
                self.assertTrue(paths['AUTOSTART'].is_file())
                self.assertTrue(paths['MENU'].is_file())
                self.assertEqual(json.loads(paths['LOCATION'].read_text())['selected']['name'],'Paris')
                inst.install_files(major,{'query':'Paris','country_code':'US','selected':OTHER})
                self.assertEqual(json.loads(paths['LOCATION'].read_text())['selected']['id'],2)
                self.assertEqual(security.read_token(paths['TOKEN_PATH']),token)
                self.assertFalse(any(app.parent.glob('.bing-radar-*')))
                dialog=Mock();dialog.ask.return_value=True
                with patch.object(inst,'remove_widget'):
                    inst.uninstall(dialog)
                self.assertFalse(app.exists())
                self.assertFalse(directory.exists())
                self.assertFalse(paths['MENU'].exists())
