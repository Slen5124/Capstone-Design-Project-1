import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from contextlib import nullcontext
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class CertificateAdminTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('certificate_admin', ROOT/'deploy/device-auth/local_admin.py')
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self.module.ROOT = self.directory
        self.lock_patch = patch.object(self.module, 'registry_lock', side_effect=lambda: nullcontext())
        self.lock_patch.start()
        self.rows = [dict(label='graph-pc', sha256='a'*64, enabled=True, expires='2030-01-01T00:00:00+00:00', pem='PUBLIC-CERTIFICATE-NOT-FOR-UI'),
                     dict(label='expired', sha256='b'*64, enabled=True, expires='2020-01-01T00:00:00+00:00'),
                     dict(label='revoked', sha256='c'*64, enabled=False, expires='2030-01-01T00:00:00+00:00')]
        self.save()

    def tearDown(self):
        self.lock_patch.stop()
        self.temp.cleanup()

    def save(self):
        (self.directory/'registry.json').write_text(json.dumps({'devices':self.rows}))

    def test_list_only_public_metadata_and_distinguishes_expired(self):
        data = self.module.manage('list', {})
        self.assertEqual([x['status'] for x in data['devices']], ['active','expired','revoked'])
        self.assertNotIn('pem', data['devices'][0])
        self.assertNotIn('PUBLIC-CERTIFICATE', json.dumps(data))
        self.assertEqual(data['devices'][0]['sha256'], 'a'*64)

    def test_revoke_requires_matching_identity_and_never_changes_others(self):
        for data in ({'sha256':'a'*64,'confirm_label':'wrong'}, {'sha256':'x','confirm_label':'graph-pc'}, {'sha256':'a'*64,'confirm_label':'graph-pc','command':'x'}):
            with self.assertRaises(ValueError):self.module.manage('disable', data)
        with patch.object(self.module, 'revoke_certificate', return_value={'enabled':False}) as revoke:
            self.assertEqual(self.module.manage('disable', {'sha256':'a'*64,'confirm_label':'graph-pc'}), {'enabled':False})
            revoke.assert_called_once_with('a'*64)
        with patch.object(self.module, 'revoke_certificate') as revoke:
            self.assertFalse(self.module.manage('disable', {'sha256':'c'*64,'confirm_label':'revoked'})['enabled'])
            revoke.assert_not_called()
        self.assertEqual(json.loads((self.directory/'registry.json').read_text())['devices'], self.rows)


if __name__ == '__main__':unittest.main()
