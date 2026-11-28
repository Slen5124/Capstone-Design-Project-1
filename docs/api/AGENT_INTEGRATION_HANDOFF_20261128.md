# Agent integration handoff

This change publishes reviewed Agent/backend modules, tests, a frontend response
adapter and an optional loading stylesheet. It does not deploy to AWS, register
users, download models, apply SQL, change Vision training, or replace the team's
frontend shell. Existing report rendering code was already committed and is not
recommitted to increase the commit count.

## Request and retrieval paths

- `src/backend/copilot_request.py`: desired result, purpose, task and period
  interpretation followed by a smaller capability choice.
- `copilot_context.py` / `copilot_semantics.py`: independently verified task and
  time bindings; explicit current periods take priority over inherited context.
- `project_copilot.py`: authorized business handlers, report PDF retrieval,
  task/review sources, stored conversations and follow-up integration.
- `copilot_facts.py`: source-based output; absent progress is not zero and a
  missing comparison operand does not produce a numerical delta.
- `copilot_related.py`: supported unanswered follow-up facets, filtered using
  actual availability and prior dialogue. Zero to two questions are possible.
- `copilot_search.py`, `copilot_pg_lexical.py`, `copilot_vector.py`: lexical and
  BGE-M3 semantic retrieval of previous conversations, not current business facts.
- `copilot_vector_worker.py`: separate asynchronous indexing process.
- `src/llm_agent_module/gpu_embedding/`: restricted school-server embedding
  gateway/server templates. Model weights, account settings and keys are absent.

Current schedule/progress/review records come from authorized backend queries.
The embedding feature is conversation recall, not a general PDF/image/document
vector-RAG implementation. Original archive files remain the source of truth;
PostgreSQL holds metadata, lexical index and optional pgvector embeddings.

## Settings and dependencies

Set `ALO_ENABLE_COPILOT=1` and, for the new request path,
`ALO_COPILOT_REQUEST_CONTRACT=1`. Set `ALO_COPILOT_GROUNDED_FOLLOWUPS=1` to enable
grounded follow-up selection. Existing Qwen and authentication configuration is
still required. `COPILOT_CONTEXT_PLANNER.md` explains the legacy/optional paths.

Semantic search is disabled by default. Review `COPILOT_SEMANTIC_SEARCH.md` and
`COPILOT_POSTGRES_LEXICAL.md` before enabling it. In PostgreSQL mode both the API
and worker use `ALO_COPILOT_LEXICAL_BACKEND=postgres`. A semantic outage falls back
to the selected lexical backend; PostgreSQL mode does not silently open SQLite.
An administrator applies reviewed search migrations and least-privilege grants
in a separate test database first. These migrations are not business-schema
replacements and are never executed at API startup.

Use Python 3.12 and the dependencies in `src/backend/requirements.txt` and
`src/llm_agent_module/weekly_reports/requirements.txt`, plus pytest. Configure
`PYTHONPATH` with those two source directories. For example, in PowerShell:

```powershell
$env:PYTHONPATH = "$PWD/src/backend;$PWD/src/llm_agent_module/weekly_reports"
python -m pytest -q tests/test_copilot_request.py tests/test_copilot_related.py
node prototype/aloha-web/tests/qwen-chat.test.cjs
```

The frontend module preserves site/schedule/week scope and escapes output.
`prototype/aloha-web/src/qwen-chat-loading.css` is an optional stylesheet for a
consuming chat shell: load it and set `data-state="loading"` plus `aria-busy="true"`
on `.chat-answer` only while waiting. Clear the attributes/state on completion,
failure or context cancellation. The stylesheet supports reduced-motion users.
The repository publishes reusable modules; this commit does not overwrite
another teammate's UI or claim that this stylesheet is mounted in every shell.

## Verification and limits

Each feature commit is checked against a clean export of its staged contents,
not later uncommitted modules. Checks include secret/private-path scanning and
the relevant automated tests. Unit/API fixtures use synthetic records and mocked
Qwen responses. PostgreSQL/vector integration suites are opt-in and skipped when
an explicitly disposable database/model endpoint is not provided. Such skips
are not PostgreSQL or school-GPU validation successes.

Previous isolated-system checks reproduced 19 known failures after incremental
fixes and five normal controls; they do not establish accuracy on unseen prompts.
A same-answer follow-up comparison covered ten replies and was reviewed by the
implementing agent, not an independent evaluator. No new live AWS/PostgreSQL/
school-GPU/Vision end-to-end test is performed by these Git commits. Publishing
the request-contract code does not mean the production service has enabled it.

Deployment configuration, local ZIPs, real site data, photos, model weights,
operational logs, DB dumps, account keys/tokens and personal paths are excluded.
The old v9 `workflow_compat` module is not copied here: it is not the current
canonical-state workflow implementation and must not drive an automatic DB
migration. Coordinate the integration against the team's current DB/Vision
handoff documents before choosing a new ingestion contract.
