"""Emit a reviewable HTTPS demo proxy. Does not install, start or open a port."""
import argparse,ipaddress
from pathlib import Path
parser=argparse.ArgumentParser();parser.add_argument('--ip',required=True);parser.add_argument('--output',type=Path,required=True)
args=parser.parse_args();ip=ipaddress.IPv4Address(args.ip)
config=r'''
# Candidate only: validate with nginx -t + real TLS/browser tests before activation.
# Include in the nginx http context. The public target is ONLY the isolated demo portal.
map $request_method $aloha_login_key { default ""; POST $binary_remote_addr; }
limit_req_zone $aloha_login_key zone=aloha_login:1m rate=6r/m;
limit_req_zone $binary_remote_addr zone=aloha_requests:5m rate=15r/s;
limit_conn_zone $binary_remote_addr zone=aloha_per_ip:1m;
limit_conn_zone $server_name zone=aloha_total:1m;
log_format aloha_safe '$remote_addr $request_method $uri $status $request_time';

server {
    listen 80 default_server;
    server_name PUBLIC_IP;
    if ($host != PUBLIC_IP) { return 444; }
    location ^~ /.well-known/acme-challenge/ {
        root /var/lib/alo-acme;
        try_files $uri =404;
    }
    location / { return 308 https://PUBLIC_IP$request_uri; }
}
server {
    listen 443 ssl default_server;
    server_name _;
    ssl_reject_handshake on;
}
server {
    listen 443 ssl;
    server_name PUBLIC_IP;
    if ($host != PUBLIC_IP) { return 444; }
    ssl_certificate /etc/letsencrypt/live/PUBLIC_IP/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/PUBLIC_IP/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    server_tokens off;
    client_max_body_size 21m;
    client_header_timeout 10s;
    client_body_timeout 20s;
    keepalive_timeout 15s;
    send_timeout 30s;
    limit_conn aloha_per_ip 8;
    limit_conn aloha_total 40;
    limit_req zone=aloha_requests burst=40 nodelay;
    limit_req_status 429;
    access_log /var/log/nginx/aloha-professor.log aloha_safe;
    add_header X-Content-Type-Options nosniff always;
    add_header X-Frame-Options DENY always;
    add_header Referrer-Policy same-origin always;
    add_header Permissions-Policy 'camera=(self), microphone=(), geolocation=()' always;
    add_header Content-Security-Policy "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'" always;
    # The demo uses pre-issued accounts; do not expose registration/admin setup.
    location = /signup { return 404; }
    location ^~ /api/account-requests { return 404; }
    location = /account-requests { return 404; }
    location = /login {
        limit_req zone=aloha_requests burst=40 nodelay;
        limit_req zone=aloha_login burst=4 nodelay;
        include /etc/nginx/snippets/aloha-demo-proxy.conf;
    }
    location / { include /etc/nginx/snippets/aloha-demo-proxy.conf; }
}
'''.replace('PUBLIC_IP',str(ip))
args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(config,encoding='utf-8')
args.output.with_name('aloha-demo-proxy.conf').write_text('''# Only trusted nginx supplies these headers. Never proxy directly to DB/API/model ports.
proxy_pass http://127.0.0.1:18025;
proxy_http_version 1.1;
proxy_set_header Host $host;
proxy_set_header X-Real-IP $remote_addr;
proxy_set_header X-Forwarded-For "";
proxy_set_header Forwarded "";
proxy_set_header X-Forwarded-Proto https;
proxy_set_header Connection "";
proxy_request_buffering on;
proxy_connect_timeout 5s;
proxy_read_timeout 90s;
proxy_send_timeout 30s;
''',encoding='utf-8')
print('Candidate config written; no server changes performed')
