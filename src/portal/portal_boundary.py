"""Explicit public origin and opt-in trust for a local reverse proxy."""
import ipaddress
import os
import re
from urllib.parse import urlsplit


class PortalBoundary:
    def __init__(self):
        origin = os.environ.get('ALO_PORTAL_PUBLIC_ORIGIN', '')
        self.public_origin = ''
        self.public_host = ''
        self._public_origins = {}
        if origin:
            self.public_host, self.public_origin = self._validated_origin(origin, 'ALO_PORTAL_PUBLIC_ORIGIN')
            self._public_origins[self.public_host] = self.public_origin
        additional = os.environ.get('ALO_PORTAL_ADDITIONAL_ORIGINS', '')
        if additional:
            if not self.public_origin:
                raise ValueError('ALO_PORTAL_ADDITIONAL_ORIGINS requires ALO_PORTAL_PUBLIC_ORIGIN')
            for value in additional.split(','):
                host, origin = self._validated_origin(value, 'ALO_PORTAL_ADDITIONAL_ORIGINS')
                self._public_origins[host] = origin
        flag = os.environ.get('ALO_PORTAL_TRUST_LOOPBACK_PROXY', '0')
        if flag not in {'0', '1'}:
            raise ValueError('ALO_PORTAL_TRUST_LOOPBACK_PROXY must be 0 or 1')
        self.trust_loopback_proxy = flag == '1'

    @staticmethod
    def _validated_origin(origin, setting):
        try:
            parsed = urlsplit(origin)
            host = parsed.hostname
            port = parsed.port
            authority = ('[' + host + ']' if host and ':' in host else host or '')
            if port is not None:
                authority += ':' + str(port)
            if (origin != 'https://' + parsed.netloc or not host or
                    parsed.netloc.lower() != authority or
                    parsed.username is not None or parsed.password is not None or
                    any(ch.isspace() for ch in origin) or '\\' in origin or
                    port is not None and not 1 <= port <= 65535):
                raise ValueError()
            try:
                ipaddress.ip_address(host)
            except ValueError:
                if not all(re.fullmatch(r'[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?', label)
                           for label in host.split('.')) or len(host) > 253:
                    raise ValueError()
        except ValueError:
            raise ValueError(setting + ' must be an exact HTTPS origin') from None
        host = parsed.netloc.lower()
        return host, 'https://' + host

    def origin(self, headers):
        values = headers.get_all('Host', [])
        if len(values) != 1:
            return None
        host = values[0].lower()
        if host in self._public_origins:
            return self._public_origins[host]
        match = re.fullmatch(r'(?:localhost|127\.0\.0\.1)(?::([1-9][0-9]{0,4}))?', host)
        if match and (match[1] is None or int(match[1]) <= 65535):
            return 'http://' + host
        return None

    def accepts(self, headers, *, require_origin=False):
        expected = self.origin(headers)
        origins = headers.get_all('Origin', [])
        return bool(expected and (origins == [expected] or not origins and not require_origin))

    def secure(self, headers):
        return self.origin(headers) in self._public_origins.values()

    def client_ip(self, headers, peer):
        values = headers.get_all('X-Real-IP', [])
        if self.trust_loopback_proxy and len(values) == 1:
            try:
                if ipaddress.ip_address(peer).is_loopback:
                    return str(ipaddress.ip_address(values[0]))
            except ValueError:
                pass
        return peer
