# Report worker

API-only report job claimant and deterministic PDF renderer. No direct database login or unrestricted URL downloads. Install `requirements.txt`; provide the service token through systemd credentials or a protected private file. See `deploy/report` for disabled-by-default installation templates. Tests use synthetic photos and disposable storage. Fonts and real photos/reports are external private deployment assets.
