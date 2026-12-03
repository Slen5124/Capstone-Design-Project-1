"""Render a pinned nginx client-TLS gate without trusting HTTP headers."""
import re
from datetime import datetime,timedelta,timezone

def inspect_certificate(data,*,now=None):
    """Accept one approved, self-signed client leaf; never receive a private key."""
    from cryptography import x509
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes,serialization
    from cryptography.hazmat.primitives.asymmetric import rsa,padding
    from cryptography.x509.oid import ExtendedKeyUsageOID
    if not isinstance(data,bytes) or not 100<=len(data)<=16384 or b'PRIVATE KEY' in data:
        raise ValueError('Expected a public client certificate')
    try:
        certificate=(x509.load_pem_x509_certificate(data) if data.startswith(b'-----BEGIN CERTIFICATE-----')
                     else x509.load_der_x509_certificate(data))
        key=certificate.public_key()
        before=getattr(certificate,'not_valid_before_utc',None) or certificate.not_valid_before.replace(tzinfo=timezone.utc)
        after=getattr(certificate,'not_valid_after_utc',None) or certificate.not_valid_after.replace(tzinfo=timezone.utc)
        now=now or datetime.now(timezone.utc)
        eku=certificate.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
        usage=certificate.extensions.get_extension_for_class(x509.KeyUsage).value
        if (certificate.issuer!=certificate.subject or not isinstance(key,rsa.RSAPublicKey)
                or not 2048<=key.key_size<=4096 or certificate.signature_hash_algorithm.name!='sha256'
                or certificate.extensions.get_extension_for_class(x509.BasicConstraints).value.ca
                or list(eku)!=[ExtendedKeyUsageOID.CLIENT_AUTH] or not usage.digital_signature or usage.key_cert_sign
                or not before<=now<after or after>now+timedelta(days=90)):
            raise ValueError('Certificate is not an eligible self-signed client leaf')
        key.verify(certificate.signature,certificate.tbs_certificate_bytes,padding.PKCS1v15(),hashes.SHA256())
        serial=format(certificate.serial_number,'X')
        if len(serial)%2:serial='0'+serial
        return {'serial':serial,'fingerprint':certificate.fingerprint(hashes.SHA1()).hex(),
                'sha256':certificate.fingerprint(hashes.SHA256()).hex(),'enabled':True,
                'expires':after.isoformat(),'pem':certificate.public_bytes(serialization.Encoding.PEM).decode('ascii')}
    except (ValueError,TypeError,x509.ExtensionNotFound,InvalidSignature) as error:
        raise ValueError('Invalid public client certificate') from error

def render_gate(devices):
    pins=[];seen=set()
    for device in devices:
        serial=device.get('serial');fingerprint=device.get('fingerprint');enabled=device.get('enabled')
        if (not isinstance(serial,str) or not re.fullmatch('[0-9A-Fa-f]{1,40}',serial)
                or not isinstance(fingerprint,str) or not re.fullmatch('[0-9A-Fa-f]{40}',fingerprint)
                or type(enabled) is not bool):
            raise ValueError('Invalid device certificate pin')
        serial=serial.upper();fingerprint=fingerprint.lower();pin=fingerprint
        if pin in seen:raise ValueError('Duplicate device certificate pin')
        seen.add(pin)
        # The full-certificate fingerprint binds its serial. Two short maps fit nginx's existing 64-byte bucket.
        if enabled:pins.append('    "'+fingerprint+'" 1;')
    return ('# Generated from registered public certificates; HTTP headers never authenticate devices.\n'
        'map $ssl_client_fingerprint $alo_device_registered {\n'
        '    default 0;\n'+''.join(pin+'\n' for pin in pins)+'}\n'
        'map "$ssl_client_verify:$alo_device_registered" $alo_device_allowed {\n'
        '    default 0;\n    "SUCCESS:1" 1;\n}\n'
        'map $alo_device_allowed $alo_authenticated_ingress {\n'
        '    default 0;\n    1 1;\n}\n')
