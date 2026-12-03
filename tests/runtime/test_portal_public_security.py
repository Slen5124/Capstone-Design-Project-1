"""Public HTTPS boundaries using synthetic accounts and an isolated HTTP server."""
import ast
import importlib
import socket
import threading
from contextlib import contextmanager
from email.message import Message
from http.cookies import SimpleCookie
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

import httpx
import pytest

from test_portal_auth import account_record, portal_auth

SOURCE = Path(__file__).resolve().parents[2] / 'src/portal/live_portal.py'


def handler_class():
    tree = ast.parse(SOURCE.read_text(encoding='utf-8-sig'))
    nodes = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom)) or
             isinstance(n, ast.ClassDef) and n.name == 'Handler']
    ns = {'__name__': 'public_boundary_test'}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), 'exec'), ns)
    ns.update(MAX_REQUEST_BYTES=25 * 1024 * 1024, request=lambda *a, **kw: (b'{}', 200))
    return ns['Handler']


@pytest.fixture
def portal_factory(monkeypatch):
    @contextmanager
    def start(origin=None):
        monkeypatch.delenv('ALO_PORTAL_PUBLIC_ORIGIN', raising=False)
        monkeypatch.delenv('ALO_PORTAL_TRUST_LOOPBACK_PROXY', raising=False)
        if origin is not None:
            monkeypatch.setenv('ALO_PORTAL_PUBLIC_ORIGIN', origin)
        record = account_record('professor')
        store = portal_auth.AuthStore({'professor': record})
        server = ThreadingHTTPServer(('127.0.0.1', 0), handler_class())
        server.auth = store
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{server.server_port}'
        try:
            with httpx.Client(base_url=base, follow_redirects=False) as client:
                yield client, store, base
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)
    return start


def test_default_tunnel_login_and_logout_keep_http_cookie_compatibility(portal_factory):
    with portal_factory() as (client, _, base):
        response = client.post('/login', headers={'Origin': base}, data={
            'username': 'professor', 'password': 'field-secret'})
        assert response.status_code == 303
        assert 'Secure' not in response.headers['set-cookie']
        csrf = client.get('/session').json()['csrf']
        assert client.post('/logout', headers={'Origin': base}, data={'csrf': csrf}).status_code == 303


def test_public_https_login_logout_and_signup_cookies_are_secure(portal_factory):
    with portal_factory('https://portal.example.test') as (client, store, _):
        headers = {'Host': 'portal.example.test', 'Origin': 'https://portal.example.test'}
        response = client.post('/login', headers=headers, data={
            'username': 'professor', 'password': 'field-secret'})
        assert response.status_code == 303
        cookie = SimpleCookie(response.headers['set-cookie'])
        session = store.lookup(cookie['alo_portal_session'].value)
        assert cookie['alo_portal_session']['secure']
        response = client.post('/logout', headers=headers | {'Cookie':
            'alo_portal_session=' + session['token']}, data={'csrf': session['csrf']})
        assert response.status_code == 303
        assert SimpleCookie(response.headers['set-cookie'])['alo_portal_session']['secure']
        assert store.lookup(session['token']) is None
        signup = client.get('/signup', headers=headers)
        assert signup.status_code == 200
        assert SimpleCookie(signup.headers['set-cookie'])['alo_signup_csrf']['secure']


@pytest.mark.parametrize('host,origin', [
    ('evil.example.test', 'https://evil.example.test'),
    ('portal.example.test.evil.test', 'https://portal.example.test.evil.test'),
    ('portal.example.test', 'http://portal.example.test'),
    ('portal.example.test', 'https://evil.example.test'),
    ('portal.example.test:443', 'https://portal.example.test'),
    ('localhost:invalid', 'http://localhost:invalid'),
])
def test_unexpected_hosts_and_origins_are_rejected(portal_factory, host, origin):
    with portal_factory('https://portal.example.test') as (client, _, _):
        response = client.post('/login', headers={'Host': host, 'Origin': origin,
            'X-Forwarded-Proto': 'https'}, data={'username': 'professor', 'password': 'field-secret'})
        assert response.status_code in {401, 403}
        assert 'set-cookie' not in response.headers


def test_public_configuration_preserves_loopback_cookie_and_rejects_duplicate_host(portal_factory):
    with portal_factory('https://portal.example.test') as (client, _, base):
        response = client.post('/login', headers={'Origin': base}, data={
            'username': 'professor', 'password': 'field-secret'})
        assert response.status_code == 303
        assert 'Secure' not in response.headers['set-cookie']
        connection = HTTPConnection('127.0.0.1', int(base.rsplit(':', 1)[1]), timeout=2)
        try:
            connection.putrequest('GET', '/login', skip_host=True)
            connection.putheader('Host', 'localhost')
            connection.putheader('Host', 'portal.example.test')
            connection.putheader('Connection', 'close')
            connection.endheaders()
            assert connection.getresponse().status == 403
        finally:
            connection.close()


@pytest.mark.parametrize('origin', [
    'http://portal.example.test', 'https://portal.example.test/',
    'https://user:password@portal.example.test', 'https://portal.example.test/path',
    'https://portal.example.test?query=1', 'https://portal.example.test#fragment',
    'https://portal.example.test:99999', 'https://portal.example.test:invalid',
    'https://portal.example.test:', 'https://[::1]suffix',
    'https://portal.example.test\\evil', ' https://portal.example.test',
])
def test_invalid_public_origin_fails_closed(monkeypatch, origin):
    monkeypatch.setenv('ALO_PORTAL_PUBLIC_ORIGIN', origin)
    with pytest.raises(ValueError):
        importlib.import_module('portal_boundary').PortalBoundary()


@pytest.mark.parametrize('trusted,peer,value,want', [
    (False, '127.0.0.1', '198.51.100.12', '127.0.0.1'),
    (True, '198.51.100.11', '198.51.100.12', '198.51.100.11'),
    (True, '127.0.0.1', '198.51.100.12', '198.51.100.12'),
    (True, '::1', '2001:db8::12', '2001:db8::12'),
    (True, '127.0.0.1', '198.51.100.12, 198.51.100.13', '127.0.0.1'),
    (True, '127.0.0.1', 'not-an-ip', '127.0.0.1'),
])
def test_real_ip_requires_explicit_trusted_loopback_proxy(monkeypatch, trusted, peer, value, want):
    monkeypatch.delenv('ALO_PORTAL_PUBLIC_ORIGIN', raising=False)
    monkeypatch.setenv('ALO_PORTAL_TRUST_LOOPBACK_PROXY', '1' if trusted else '0')
    boundary = importlib.import_module('portal_boundary').PortalBoundary()
    headers = Message()
    headers['X-Real-IP'] = value
    assert boundary.client_ip(headers, peer) == want
    headers['X-Real-IP'] = '198.51.100.99'
    assert boundary.client_ip(headers, peer) == peer


def test_successful_and_unknown_username_login_requests_share_ip_budget(monkeypatch):
    monkeypatch.setattr(portal_auth, 'LOGIN_REQUEST_LIMIT', 4, raising=False)
    now = [1000.0]
    record = account_record('professor')
    store = portal_auth.AuthStore({'professor': record}, clock=lambda: now[0])
    store.login('professor', 'field-secret', '198.51.100.1')
    for username in ('unknown-1', 'unknown-2', 'unknown-3'):
        with pytest.raises(portal_auth.AuthError):
            store.login(username, 'wrong', '198.51.100.1')
    with pytest.raises(portal_auth.AuthError):
        store.login('professor', 'field-secret', '198.51.100.1')
    assert store.login('professor', 'field-secret', '198.51.100.2')
    now[0] += 61
    assert store.login('professor', 'field-secret', '198.51.100.1')


def test_one_account_cannot_evict_another_accounts_session(monkeypatch):
    monkeypatch.setattr(portal_auth, 'MAX_SESSIONS', 5)
    professor, pending = account_record('professor'), account_record('pending')
    store = portal_auth.AuthStore({'professor': professor, 'pending': pending})
    first = store.login('professor', 'field-secret', '198.51.100.1')
    pending_sessions = [store.login('pending', 'field-secret', '198.51.100.2') for _ in range(8)]
    assert store.lookup(first['token']) is not None
    assert sum(store.lookup(s['token']) is not None for s in pending_sessions) == 4


def test_login_request_tracking_is_bounded_and_expired_ips_do_not_block(monkeypatch):
    monkeypatch.setattr(portal_auth, 'MAX_RATE_KEYS', 3)
    now = [1000.0]
    store = portal_auth.AuthStore({}, clock=lambda: now[0])
    for index in range(20):
        with pytest.raises(portal_auth.AuthError):
            store.login('unknown', 'wrong', f'198.51.100.{index}')
    assert len(store._login_requests) <= 3
    now[0] += 61
    record = account_record('professor')
    store._accounts['professor'] = record
    assert store.login('professor', 'field-secret', '198.51.100.0')
    assert len(store._login_requests) == 1


def test_incomplete_request_headers_release_the_socket(portal_factory):
    with portal_factory() as (_, _, base):
        with socket.create_connection(('127.0.0.1', int(base.rsplit(':', 1)[1])), timeout=12) as connection:
            connection.sendall(b'GET /login HTTP/1.1\r\nHost: localhost\r\n')
            assert connection.recv(1) == b''
