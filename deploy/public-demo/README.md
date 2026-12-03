# Professor demo HTTPS candidate

Candidate only. No public service, certificate, account or firewall rule is created by this directory. Follow `docs/planning/2026-12-02-professor-release-security.md` and the live AWS continuity instructions first.

Generate reviewed IPv4 config (Python standard library only):

```powershell
python deploy/public-demo/render_nginx.py --ip YOUR_STATIC_IPV4 --output PRIVATE_REVIEW_FOLDER/aloha-professor.conf
```

The output's server blocks belong in the nginx http context. Its included `aloha-demo-proxy.conf` belongs in `/etc/nginx/snippets/`. Validate paths with `nginx -t`. Do not activate the TLS block without a trusted certificate/key and an explicitly configured demo portal boundary.

The proxy targets only the isolated demo's 127.0.0.1:18025. It must never point at the loopback unauthenticated legacy API, model endpoint, or DB. Main and demo portal implementations differ: do not blindly overwrite demo live_portal.py with the main file. Public signup and account-approval routes are deliberately excluded from this candidate.

Portal deployment must include portal_boundary.py, explicit HTTPS origin `ALO_PORTAL_PUBLIC_ORIGIN=https://YOUR_STATIC_IPV4`, and `ALO_PORTAL_TRUST_LOOPBACK_PROXY=1` only behind the local proxy. nginx overwrites X-Real-IP and removes arbitrary forwarded headers. Preserve the demo cookie name and existing loopback port/API target.

IP certificates: verify Certbot5.4+, test staging first, then request the trusted certificate and install reload/renewal monitoring. Example shape from the official Let's Encrypt instructions (review before running; no email/credentials embedded):

```text
certbot certonly --staging --preferred-profile shortlived --webroot --webroot-path /var/lib/alo-acme --ip-address YOUR_STATIC_IPV4
```

Remove staging only after ACME validation works. IP certificates expire after approximately6days; the automatic renewal and `nginx -t`/reload hook are launch gates, not optional follow-up. Do not share a staging/self-signed certificate URL with instructions to ignore browser warnings.

This template has not passed actual nginx/TLS/browser validation. The CSP permits existing inline scripts/styles and must be checked on all five pages, file previews and form flows. No WAF/DDoS or cumulative upload quota is added by this template.
