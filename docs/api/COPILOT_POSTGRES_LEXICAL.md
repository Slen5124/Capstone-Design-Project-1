# PostgreSQL conversation keyword search

Conversation keyword search can use the existing PostgreSQL database together
with the optional pgvector semantic index. ChromaDB is not required. Original
conversation JSON files and their authorized file metadata remain authoritative.
This change does not move the original JSON files into PostgreSQL.

## Enable after verification

1. Back up the SQLite search database with SQLite's online backup API. Keep its
   original file; it is a rollback asset, not a second active search backend.
2. Have the database administrator apply
   `src/backend/migrations/copilot_lexical_search.sql` in the existing API database.
   Grant the approved API/index worker roles schema USAGE and
   SELECT/INSERT/UPDATE/DELETE on `copilot_search.turn_lexical` only.
3. Set `ALO_COPILOT_LEXICAL_BACKEND=postgres` for both the API and the existing
   indexing worker. The default remains `sqlite` for local/offline compatibility.
4. Rebuild the keyword index from the authorized archives before switching the
   API. `copilot_search.rebuild(service)` dispatches according to this setting.
5. Restart the API and indexing worker. Test new chat writes, topic retrieval,
   cross-user/site/schedule isolation, original PDF access and short follow-ups.

The existing worker repairs missed keyword writes before requesting embeddings.
It uses the same database and archive root as the API. A BGE service outage does
not prevent PostgreSQL keyword retrieval or keyword index repair. PostgreSQL
mode never silently opens SQLite as a fallback. Search errors log a generic
message without database credentials; they do not invent a conversation result.

## Ranking and storage

The tokenizer, Korean bigrams and existing aliases are unchanged. PostgreSQL
stores fixed-size hashed term keys, per-document question/answer term counts,
document length and source-file pointers, with a GIN inverted index. These hashes
are **not anonymization**; treat the table as private conversation data.
BM25 uses the existing question:answer weight of 2:1. Equal scores are ordered
by conversation time and turn ID, which can differ from SQLite insertion order.
This is candidate retrieval; permission and source-file checks still run before
any saved conversation is returned. There is no change to Qwen intent planning,
task progress calculation, report generation or frontend layout.

The table has no dependency on BGE availability or pgvector installation.
Keyword and vector retrieval can be enabled independently. Both use PostgreSQL
when their respective options are enabled.

## Tests and rollback

Run the existing history/vector unit tests for default SQLite compatibility.
The opt-in integration suite needs a **disposable loopback** PostgreSQL database
whose name contains `stage` or ends in `_test`, never an operational database.
Apply the migration as administrator first, then privately set:

```text
ALO_TEST_DISPOSABLE_DB=1
ALO_TEST_PG_LEXICAL_URL=<private disposable database URL>
ALO_TEST_LEXICAL_MIGRATION=<absolute path to copilot_lexical_search.sql>
PYTHONPATH=<absolute path to src/backend>
python tests/test_pg_lexical.py
```

Tests create and clean up random synthetic schemas/index versions. They compare
48 Korean/English keyword queries against SQLite, check permissions, recent-turn
exclusion, stale file pointers, replacements, deletion/rebuild and verify that
PostgreSQL mode does not open SQLite. Keyword-only benchmark recall does not
measure full Qwen or BGE chatbot accuracy. Real AWS/Qwen/GPU deployment must be
verified separately; local test success alone is not evidence of that.

To roll back, restore the previous application code/configuration, set the API
and worker keyword backend to `sqlite`, and restart. Rebuild SQLite from the
original JSON archives to include conversations written after the switch.
Do not delete archives or drop PostgreSQL tables/extensions to roll back.
Do not commit credentials, original conversations, benchmark outputs, database
copies or operational environment identifiers.
