# Optional semantic conversation search — phase 1

For the PostgreSQL lexical deployment, read [the lexical setup](COPILOT_POSTGRES_LEXICAL.md)
alongside this document. References to SQLite below describe the default/legacy
phase-1 configuration, not a requirement for two active search databases.

The existing SQLite full-text index and private JSON conversation archives remain
in use. BGE-M3 can add semantic candidates for **past conversation lookup only**.
ChromaDB is not required. Current schedule, progress, review and report queries
continue using their existing source queries, not old answers.

## Data flow

1. Chat saving writes the original JSON file and PostgreSQL archive metadata,
   then updates the SQLite full-text index as before.
2. A separate indexing worker reads completed, valid archives for active users
   and memberships. It embeds the question and answer with BGE-M3, and writes
   a 1024-dimensional vector and original file ID in
   `copilot_search.turn_embeddings` in **the same PostgreSQL database**.
   Phase 1 embeds up to 1500 question characters and 4500 answer characters;
   very long answers may need chunked indexing in a later phase.
3. When the planner requests older conversation history, lexical and semantic
   candidate rankings are combined using reciprocal-rank fusion.
4. Candidate scope includes account, organization, site and schedule. Before
   returning up to three excerpts, the API rechecks original archive ownership,
   conversation scope, current file ID, ready status, and original file integrity.
   Search may cross reporting weeks in that same scope, and results carry dates.
5. Disabled/missing schema/invalid model output/embedding or DB error falls back
   to the existing SQLite search. No embedding is performed on chat save or API
   startup. A source update takes effect in SQLite immediately and in the vector
   index after a worker batch; outdated vectors cannot substitute for the new file.

## Isolated setup first

Use a disposable PostgreSQL database, test identities, synthetic archives and a
private BGE-M3 endpoint. This feature does not install extensions or migrate on
API startup. An administrator reviews and explicitly applies
`src/backend/migrations/copilot_semantic_search.sql` after installing pgvector.
It adds a dedicated schema/table, not columns or triggers on existing tables.
The extension is expected in `public`. Phase 1 uses scoped exact cosine search,
not an approximate vector index. Large-history load testing is still required.

Grant `USAGE` on `copilot_search` and `SELECT` on its table to the API role.
The worker also needs `INSERT, UPDATE` there and read access to the original
archive metadata and files. Do not give the API extension-install privileges.
Embedding vectors are also private data; do not publish or grant public access.

Set these in the API and worker service environment, not browser code:

```text
ALO_COPILOT_SEMANTIC_SEARCH=1
ALO_COPILOT_EMBED_URL=http://127.0.0.1:11434/api/embed
ALO_COPILOT_EMBED_VERSION=<APPROVED_MODEL_DIGEST_AND_TEXT_VERSION>
ALO_COPILOT_EMBED_TIMEOUT=2
ALO_COPILOT_EMBED_MAX_DISTANCE=0.5
```

The endpoint is Ollama-compatible and must serve `bge-m3`. Install the model on
the approved host beforehand. HTTP is accepted only for loopback; a remote
endpoint requires HTTPS. Redirects and environment proxies are not used. Do not
place credentials in the endpoint URL. Changing model weights or text preparation
requires a new embedding version and reindexing. The distance cutoff is an initial
setting, not a calibrated confidence score. Verify it with actual permitted data.

For the independent school-server gateway, set `ALO_COPILOT_EMBED_PROVIDER=gpu`
and `ALO_BGE_GPU_KEY_PATH` instead of using the HTTP endpoint. This transport uses
the existing pinned `ALO_QWEN_GPU_HOST`, `ALO_QWEN_GPU_PORT`, `ALO_QWEN_GPU_USER`
and `ALO_QWEN_GPU_KNOWN_HOSTS`, but a **different**, restricted embedding key.
The key must allow only `aloha-bge-gateway`; it must not grant a general shell.
The separate gateway accepts only bounded `status` and `embed` JSON requests.
The embedding process can use a separate Slurm CPU job; it need not reserve the
GPU used by Qwen. Configure resources and idle shutdown on the approved server.
Use a different embedding-space version for different engines/pooling settings.

When semantic search is enabled, topic-based history requests search the saved
archives rather than trusting a model-selected recent-turn number. The planner
may use `history_reference_only=true` only for a purely relative reference with
no subject/content constraint. Semantic retrieval receives the original user
question, while lexical retrieval can use the extracted topic. Recent and older
archives are both eligible for an explicit topic search; source checks still apply.

The API also retains its existing `ALO_ENABLE_COPILOT=1` setting. The worker
normally imports the existing `db.engine`. To use a separate approved worker
account for that **same database**, provide `ALO_COPILOT_INDEX_DATABASE_URL`
privately. Set `ALO_STORAGE_ROOT` to the same private archive storage root.

```text
python src/backend/copilot_vector_worker.py --limit 100
python src/backend/copilot_vector_worker.py --limit 100 --watch 30
```

The worker is deliberately separate from user requests. It retries missing
embeddings in later batches and skips already indexed file/model versions.
Run it with a process supervisor if automatic ongoing indexing is desired.
Original files and tables are never rewritten by this worker. Stale vector rows
are rejected at retrieval but not physically pruned in this phase; plan a scoped
index retention job before large-scale deployment.

To roll back, set `ALO_COPILOT_SEMANTIC_SEARCH=0` in the API and stop the vector
worker. Existing conversation files and SQLite search remain usable. Do not drop
the PostgreSQL vector extension: other features may come to depend on it.

## Verification

```text
python -m pytest -q tests/test_copilot_vector.py tests/test_copilot_history.py
```

The PostgreSQL integration suite requires `ALO_TEST_DISPOSABLE_DB=1` and
`ALO_TEST_PGVECTOR_URL` set to a loopback disposable database whose name ends in
`_test`. It creates its own random schema and applies the extension migration
inside that disposable database. It uses the real local BGE-M3 endpoint; only the
Qwen planner responses are mocked, so this is not a live Qwen quality test.

```text
python -m pytest -q tests/test_copilot_vector_postgres.py
```

Tests cover switch-off, malformed embeddings, unavailable model fallback, scoped
retrieval, old weeks, exclusion of recent turns, stale/deleted archives, reindex
idempotency and canonical progress queries. No production AWS deployment,
production pgvector package install or school-GPU embedding service is implied
by a local pass. Keep synthetic test results, embeddings and DB files out of Git.

Keyword indexing can also use PostgreSQL; see
[PostgreSQL keyword search](COPILOT_POSTGRES_LEXICAL.md) for migration, tests and
rollback. Original JSON files remain separate; moving them is not required.
