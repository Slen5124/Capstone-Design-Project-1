# Retrieve a saved report from chat

`report_open` is a read-only Qwen query-plan operation. It requests an existing
PDF to read, open or download, including a contextual request for its link.
It is distinct from `guide` (instructions), `report_status` (generation/approval),
`report_readiness` (prerequisites), and `write_redirect` (request to generate).
No per-sentence keyword handler is used for this operation.

Both `report_open` and `report_status` support `report_scope:"all"` for a saved
PDF inventory across every week of the authorized site and schedule. The default
`weeks` scope preserves specific-week lookups. In all-period mode the backend
does not resolve or fall back to the UI week: a week mentioned to remove an old
restriction cannot narrow the inventory again. Other sites/schedules remain
excluded. The catalogue checks the latest readable draft/final per week, states
this counting rule, and shows at most 20 PDFs with the exact total/period count.
Missing PDFs are distinguished from generation metadata without a readable file.
`weeks:["all"]` is normalized into the same all-period contract before downstream
week resolution. An explicit short week follow-up resets the report scope to
`weeks`. Goal validation receives the structured query arguments as well as the
operation name, so period/type constraints are not lost between model calls.

The backend resolves the user's authorized site, schedule and requested week,
then finds the latest readable PDF in that scope. Without an explicit version
type, draft and final are eligible; the returned type/revision is always named.
An explicit final-only request cannot return a draft. Missing metadata, a report
still being generated, and a PDF which cannot be verified are not treated as the
same outcome. File type, original file size, SHA256, visibility and PDF header
are checked before a `report_pdf` source record is returned.

Qwen does not invent URLs, download files to its own filesystem, or generate a
new report through this lookup. The source record contains verified file IDs,
site/schedule/week, revision and mode. The frontend requests the existing file
endpoint through its authenticated API client, using the current user's access.
Raw API tokens and public storage URLs are never inserted into the chat answer.

The chat renderer labels PDF-only sources **보고서 열기**. The integrated FE's
source dialog provides **저장된 PDF 열기** and **PDF 다운로드**, both backed by an
authenticated Blob URL. For mixed sources it keeps **원본 보기** and the existing
source picker. The source dialog revokes Blob URLs when closed. A saved turn
keeps its original revision; a new request can obtain the latest revision.

The repository's prototype is a partial FE integration, not the complete deployed
portal. Its `qwen-chat-model.js` exposes the source/button contract. A host FE
must implement its existing source handler, fetch `record.record_id` using
`api.file(record.site_code, record.record_id)`, and expose open/download links.
Do not construct a link from untrusted model text or bypass file authorization.

Planner inputs prioritize mandatory tool policy and verified context. Optional
routing examples are omitted if necessary to leave space for task names within
the GPU gateway's message limit.

```text
python -m pytest -q tests/test_copilot_report_open.py tests/test_copilot.py tests/test_copilot_history.py
node prototype/aloha-web/tests/qwen-chat.test.cjs
```

These local tests use synthetic artifacts and mocked planner outputs. They cover
unapproved drafts, final-only/missing results, another week, another site or
schedule, viewer download, corrupt/replaced files, invalid source IDs and prompt
length. They do not establish live AWS/Qwen success; verify those separately.
