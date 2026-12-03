"""PDF transfers can outlast request reads without writing a second response."""
import hashlib
import threading
from http.server import ThreadingHTTPServer
from types import SimpleNamespace

import httpx
import pytest

from test_portal_public_security import handler_class


@pytest.mark.parametrize('mime,want', [('application/pdf', 60), ('application/json', 10), ('text/html', 10)])
@pytest.mark.parametrize('failure', [None, BrokenPipeError, ConnectionResetError, TimeoutError])
def test_write_timeout_is_pdf_only_restored_and_failures_do_not_escape(mime, want, failure):
    cls = handler_class()
    handler = cls.__new__(cls)
    state = {'timeout': 10, 'writes': [], 'statuses': [], 'commits': 0, 'logs': []}
    handler.connection = SimpleNamespace(gettimeout=lambda: state['timeout'],
        settimeout=lambda value: state.update(timeout=value))
    def write(data):
        state['writes'].append((state['timeout'], data))
        if failure:
            raise failure('synthetic interrupted transfer')
    handler.wfile = SimpleNamespace(write=write)
    handler.command = 'GET'
    handler.body_read = False
    handler.close_connection = False
    handler.send_response = lambda status: state['statuses'].append(status)
    handler.send_header = lambda *args: None
    handler.end_headers = lambda: state.update(commits=state['commits'] + 1)
    handler.log_error = lambda *args: state['logs'].append(args)
    handler.send(b'%PDF-synthetic', mime=mime)
    assert state['writes'] == [(want, b'%PDF-synthetic')]
    assert state['timeout'] == 10 and cls.timeout == 10
    assert state['statuses'] == [200] and state['commits'] == 1
    assert handler.close_connection == bool(failure)
    assert bool(state['logs']) == bool(failure)


def test_full_report_sized_pdf_transfers_with_matching_hash():
    payload = b'%PDF-1.7\n' + b'x' * (9_509_292 - 9)
    cls = handler_class()
    class PDFHandler(cls):
        def do_GET(self):
            self.body_read = False
            self.send(payload, mime='application/pdf')
    server = ThreadingHTTPServer(('127.0.0.1', 0), PDFHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        response = httpx.get(f'http://127.0.0.1:{server.server_port}/report', timeout=15)
        assert response.status_code == 200
        assert len(response.content) == 9_509_292
        assert hashlib.sha256(response.content).digest() == hashlib.sha256(payload).digest()
        assert response.headers['content-type'] == 'application/pdf'
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
