# Report worker deployment

This package is an API-only deterministic report worker. It polls the current
`/api/v1/sites/{site}/report-jobs` contract, downloads assets into a fresh
per-job temporary directory, verifies each SHA-256 and size, uploads the PDF,
and posts the current result contract. The temporary directory is removed when
the job returns; there is no persistent photo or report cache.

The unit is deliberately disabled by default. Do not create an enablement
symlink until the API, mapping, renderer, and acceptance gates have passed.

## Credential setup

Create a dedicated `alo-report` service account and keep the token outside the
repository. Store it as `/etc/alo-report/report.token`, owned by `root:root`
with mode `0600`. The unit passes it through systemd `LoadCredential`; the
worker rejects `ALO_PROJECT_AGENT_TOKEN` and never reads a token from an
environment variable. Do not print the token while installing or diagnosing.

Copy `worker.conf.example` to `/etc/alo-report/worker.conf`. It contains only
the literal loopback API origin and the explicitly approved site codes. The
worker rejects remote API origins even when they use HTTPS; keep any external
access behind the existing SSH tunnel.

The current local API does not expose the legacy `/api/v1/agent-projects` or
`/heartbeat` routes, so this worker intentionally does not call them. It keeps
the 15-minute claim safe by enforcing a 12-minute per-job deadline. If a real
report can exceed that limit, add and verify a heartbeat contract before
increasing it.

Installation and `systemctl enable --now` are intentionally not performed by
the repository test workflow. AWS or production changes require a separate,
reviewed rollout step.

The initial report-worker resource profile is `MemoryHigh=768M`,
`MemoryMax=1536M`, and `CPUQuota=50%`. These values are configuration to
verify on the target Linux host; Windows local development has no systemd
claim and does not prove that the unit is active.
