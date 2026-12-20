import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch,Mock
import zipfile

src=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('verifier',src/'verifier.py')
v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)

class VerifierTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.files=self.root/'files';self.files.mkdir()
        for name in (v.PAYLOAD,v.SIGNATURE,v.PUBLIC_KEY): shutil.copy2(src/name,self.files/name)
    def tearDown(self): self.temp.cleanup()
    def scratch(self):
        return Path(tempfile.mkdtemp(dir=self.root))
    def test_authentic_package(self):
        folder=self.scratch()
        p=v.verify_files(self.files,folder)
        self.assertEqual(p.read_bytes(),(src/v.PAYLOAD).read_bytes())
        d=self.scratch();result=v.extract_verified(p,d)
        self.assertTrue(result.is_file())
        self.assertTrue((result.parent/'security.py').is_file())
        self.assertTrue((result.parent/'ui/Widget.qml').is_file())
        self.assertIn('<default>55</default>',(result.parent/'main.xml').read_text())
    def change(self,name):
        path=self.files/name;data=bytearray(path.read_bytes());data[-3]^=1;path.write_bytes(data)
    def test_payload_modified(self):
        self.change(v.PAYLOAD)
        with self.assertRaisesRegex(v.VerificationError,'empreinte'):v.verify_files(self.files,self.scratch())
    def test_signature_modified(self):
        self.change(v.SIGNATURE)
        with self.assertRaisesRegex(v.VerificationError,'signature'):v.verify_files(self.files,self.scratch())
    def test_public_key_modified(self):
        self.change(v.PUBLIC_KEY)
        with self.assertRaisesRegex(v.VerificationError,'clé publique'):v.verify_files(self.files,self.scratch())
    def test_missing_signature(self):
        (self.files/v.SIGNATURE).unlink()
        with self.assertRaises(v.VerificationError):v.verify_files(self.files,self.scratch())
    def test_symlink_rejected(self):
        (self.files/v.PAYLOAD).unlink();(self.files/v.PAYLOAD).symlink_to(src/v.PAYLOAD)
        with self.assertRaises(v.VerificationError):v.verify_files(self.files,self.scratch())
    def test_zip_traversal_rejected(self):
        p=self.root/'traversal.zip'
        with zipfile.ZipFile(p,'w') as z:z.writestr('Bing-Radar/../../outside','x')
        with self.assertRaises(v.VerificationError):v.extract_verified(p,self.scratch())
        self.assertFalse((self.root/'outside').exists())
    def test_no_install_when_canceled(self):
        dialog=Mock();dialog.verify_ok.return_value=False
        with patch.object(v,'Dialog',return_value=dialog),patch.object(v,'HERE',self.files),patch.object(v,'start_installer') as run:
            self.assertEqual(v.main(),0);run.assert_not_called();dialog.verify_ok.assert_called_once()
    def test_invalid_is_blocked_before_confirmation(self):
        self.change(v.SIGNATURE);dialog=Mock()
        with patch.object(v,'Dialog',return_value=dialog),patch.object(v,'HERE',self.files),patch.object(v,'start_installer') as run:
            self.assertEqual(v.main(),1);run.assert_not_called();dialog.verify_ok.assert_not_called();dialog.error.assert_called_once()
    def test_verified_program_runs_after_confirmation(self):
        dialog=Mock();dialog.verify_ok.return_value=True
        def verify_start(script):
            self.assertTrue(script.is_file());self.assertEqual(script.name,'installer.py')
            self.assertTrue(dialog.verify_ok.called)
            return 0
        with patch.object(v,'Dialog',return_value=dialog),patch.object(v,'HERE',self.files),patch.object(v,'start_installer',side_effect=verify_start) as run:
            self.assertEqual(v.main(),0);run.assert_called_once()
    def test_isolated_python_executes_verified_local_module(self):
        p=self.root/'installer.py';(self.root/'security.py').write_text('MARKER=17')
        p.write_text('import security; assert security.MARKER==17')
        self.assertEqual(v.start_installer(p),0)

if __name__=='__main__':unittest.main()
