"""Fail-closed nginx policy checks; runtime TLS tests supplement these."""
import importlib.util
from pathlib import Path
import unittest
from datetime import datetime,timezone,timedelta
from cryptography import x509
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.x509.oid import NameOID,ExtendedKeyUsageOID

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('device_auth_config',ROOT/'deploy/device-auth/device_auth_config.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

class DeviceAuthConfigTest(unittest.TestCase):
 def device(self,**updates):
  return dict(serial='12AB',fingerprint='AB'*20,enabled=True,**updates)
 def test_empty_registry_does_not_permit_certificate(self):
  result=module.render_gate([])
  self.assertIn('default 0;',result)
  self.assertNotIn(('ab'*20),result)
  self.assertNotIn('$http_',result)
  self.assertNotIn('map_hash_bucket_size',result)
 def test_verified_certificate_and_registered_identity_both_required(self):
  result=module.render_gate([self.device()])
  self.assertIn('map $ssl_client_fingerprint $alo_device_registered',result)
  self.assertIn('$ssl_client_verify:$alo_device_registered',result)
  self.assertIn('"'+('ab'*20)+'" 1;',result)
  self.assertIn('map $alo_device_allowed $alo_authenticated_ingress',result)
  self.assertNotIn('$alo_web_allowed',result)
  self.assertNotIn('"1:0" 1;',result)
 def test_disabled_identity_does_not_survive_as_authorized(self):
  item=self.device();item['enabled']=False
  self.assertNotIn(('ab'*20),module.render_gate([item]))
 def test_injected_or_ambiguous_inputs_are_rejected(self):
  for key,value in [('serial','12AB" 1; }'),('serial',''),('fingerprint','FF'),('enabled','false')]:
   item=self.device();item[key]=value
   with self.subTest(key=key,value=value),self.assertRaises(ValueError):module.render_gate([item])
 def test_duplicate_pin_is_rejected(self):
  with self.assertRaises(ValueError):module.render_gate([self.device(),self.device()])

class CertificateInspectionTest(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
 def cert(self,*,ca=False,eku=ExtendedKeyUsageOID.CLIENT_AUTH,expired=False):
  now=datetime.now(timezone.utc);subject=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'ALOHA-Test')])
  return (x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(self.key.public_key()).serial_number(0x0101)
   .not_valid_before(now-timedelta(days=2)).not_valid_after(now+timedelta(days=-1 if expired else 3))
   .add_extension(x509.BasicConstraints(ca=ca,path_length=None),True)
   .add_extension(x509.KeyUsage(True,False,False,False,False,ca,False,False,False),True)
   .add_extension(x509.ExtendedKeyUsage([eku]),False).sign(self.key,hashes.SHA256()).public_bytes(serialization.Encoding.PEM))
 def test_client_leaf_identified_without_private_key(self):
  item=module.inspect_certificate(self.cert())
  self.assertEqual(item['serial'],'0101');self.assertEqual(len(item['fingerprint']),40)
  self.assertEqual(len(item['sha256']),64);self.assertTrue(item['pem'].startswith('-----BEGIN CERTIFICATE-----'))
 def test_ca_server_and_expired_certificates_rejected(self):
  for args in [{'ca':True},{'eku':ExtendedKeyUsageOID.SERVER_AUTH},{'expired':True}]:
   with self.subTest(args=args),self.assertRaises(ValueError):module.inspect_certificate(self.cert(**args))
 def test_malformed_input_rejected(self):
  with self.assertRaises(ValueError):module.inspect_certificate(b'not a certificate')

if __name__=='__main__':unittest.main()
