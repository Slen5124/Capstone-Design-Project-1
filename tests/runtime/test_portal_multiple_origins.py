"""Exact public Host/Origin matching against the deployable boundary module."""
import importlib.util
from email.message import Message
from pathlib import Path

import pytest


SOURCE = (Path(__file__).resolve().parents[2] /
          'src/portal/portal_boundary.py')
spec = importlib.util.spec_from_file_location('multiple_origins_boundary', SOURCE)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

IP = 'https://192.0.2.10'
DOMAIN = 'https://aloha-project.example.test'


def headers(host, origin=None):
    result = Message()
    if host is not None:
        result['Host'] = host
    if origin is not None:
        result['Origin'] = origin
    return result


@pytest.fixture
def boundary(monkeypatch):
    monkeypatch.setenv('ALO_PORTAL_PUBLIC_ORIGIN', IP)
    monkeypatch.setenv('ALO_PORTAL_ADDITIONAL_ORIGINS', DOMAIN)
    monkeypatch.delenv('ALO_PORTAL_TRUST_LOOPBACK_PROXY', raising=False)
    return module.PortalBoundary()


@pytest.mark.parametrize('origin', [IP, DOMAIN])
def test_each_explicit_public_host_uses_its_own_https_origin(boundary, origin):
    request = headers(origin.removeprefix('https://'), origin)
    assert boundary.origin(request) == origin
    assert boundary.accepts(request, require_origin=True)
    assert boundary.secure(request)
    assert boundary.public_origin == IP
    assert boundary.public_host == '192.0.2.10'


@pytest.mark.parametrize('host,origin', [
    ('192.0.2.10', DOMAIN),
    ('aloha-project.example.test', IP),
    ('aloha-project.example.test', 'http://aloha-project.example.test'),
    ('aloha-project.example.test', DOMAIN + '.evil.test'),
    ('aloha-project.example.test.evil.test', DOMAIN),
    ('other.example.test', DOMAIN),
    ('aloha-project.example.test:443', DOMAIN),
    ('user@aloha-project.example.test', DOMAIN),
    (None, DOMAIN),
])
def test_cross_origin_and_unknown_host_requests_are_rejected(boundary, host, origin):
    request = headers(host, origin)
    request['X-Forwarded-Host'] = 'aloha-project.example.test'
    request['X-Forwarded-Proto'] = 'https'
    request['Forwarded'] = 'host=aloha-project.example.test;proto=https'
    assert not boundary.accepts(request, require_origin=True)


def test_multiple_additional_origins_are_exact_and_case_normalized(monkeypatch):
    monkeypatch.setenv('ALO_PORTAL_PUBLIC_ORIGIN', IP)
    monkeypatch.setenv('ALO_PORTAL_ADDITIONAL_ORIGINS', DOMAIN + ',https://SECOND.example.test:8443')
    boundary = module.PortalBoundary()
    request = headers('SECOND.example.test:8443', 'https://second.example.test:8443')
    assert boundary.origin(request) == 'https://second.example.test:8443'
    assert boundary.accepts(request, require_origin=True)
    assert boundary.secure(request)


@pytest.mark.parametrize('bad', [
    'http://other.example.test',
    'https://other.example.test/',
    'https://user:pass@other.example.test',
    'https://other.example.test/path',
    'https://other.example.test?query=1',
    'https://other.example.test#fragment',
    'https://other.example.test:99999',
    'https://other.example.test:invalid',
    'https://other.example.test:',
    'https://*.example.test',
    'https://other.example.test\\evil',
    ' https://other.example.test',
    'https://other.example.test\n',
    ',' + DOMAIN,
    DOMAIN + ',',
    DOMAIN + ', ' + DOMAIN,
])
def test_invalid_additional_origin_fails_closed(monkeypatch, bad):
    monkeypatch.setenv('ALO_PORTAL_PUBLIC_ORIGIN', IP)
    monkeypatch.setenv('ALO_PORTAL_ADDITIONAL_ORIGINS', bad)
    with pytest.raises(ValueError, match='ALO_PORTAL_ADDITIONAL_ORIGINS'):
        module.PortalBoundary()


def test_additional_origins_require_a_primary_origin(monkeypatch):
    monkeypatch.delenv('ALO_PORTAL_PUBLIC_ORIGIN', raising=False)
    monkeypatch.setenv('ALO_PORTAL_ADDITIONAL_ORIGINS', DOMAIN)
    with pytest.raises(ValueError, match='ALO_PORTAL_PUBLIC_ORIGIN'):
        module.PortalBoundary()


@pytest.mark.parametrize('host', ['localhost:18015', '127.0.0.1:18015'])
def test_management_tunnel_stays_http_and_never_becomes_secure(boundary, host):
    request = headers(host, 'http://' + host)
    assert boundary.origin(request) == 'http://' + host
    assert boundary.accepts(request, require_origin=True)
    assert not boundary.secure(request)


def test_duplicate_host_or_origin_headers_still_fail_closed(boundary):
    request = headers('aloha-project.example.test', DOMAIN)
    request['Host'] = '192.0.2.10'
    assert boundary.origin(request) is None
    assert not boundary.accepts(request)
    request = headers('aloha-project.example.test', DOMAIN)
    request['Origin'] = DOMAIN
    assert not boundary.accepts(request, require_origin=True)


def test_origin_is_optional_only_for_safe_default_contract(boundary):
    request = headers('aloha-project.example.test')
    assert boundary.accepts(request)
    assert not boundary.accepts(request, require_origin=True)


@pytest.mark.parametrize('peer,expected', [
    ('127.0.0.1', '198.51.100.12'),
    ('::1', '198.51.100.12'),
    ('198.51.100.99', '198.51.100.99'),
])
def test_additional_domain_does_not_expand_forwarded_ip_trust(monkeypatch, peer, expected):
    monkeypatch.setenv('ALO_PORTAL_PUBLIC_ORIGIN', IP)
    monkeypatch.setenv('ALO_PORTAL_ADDITIONAL_ORIGINS', DOMAIN)
    monkeypatch.setenv('ALO_PORTAL_TRUST_LOOPBACK_PROXY', '1')
    boundary = module.PortalBoundary()
    request = headers('aloha-project.example.test', DOMAIN)
    request['X-Real-IP'] = '198.51.100.12'
    assert boundary.client_ip(request, peer) == expected


def test_default_single_origin_behavior_does_not_change(monkeypatch):
    monkeypatch.setenv('ALO_PORTAL_PUBLIC_ORIGIN', IP)
    monkeypatch.delenv('ALO_PORTAL_ADDITIONAL_ORIGINS', raising=False)
    boundary = module.PortalBoundary()
    assert boundary.accepts(headers('192.0.2.10', IP), require_origin=True)
    assert not boundary.accepts(headers('aloha-project.example.test', DOMAIN))
