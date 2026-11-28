# Typed dialogue context before retrieval

## Request-contract path

`ALO_COPILOT_REQUEST_CONTRACT=1` selects `copilot_request.py`; keep
`ALO_COPILOT_GROUNDED_FOLLOWUPS=1` for the supported follow-up selector. Existing
Qwen connection and site authentication settings are still required. No new
model, database, business-data migration or FE layout change is added.

The first call separates the desired result, purpose, domain, current versus
inherited task, period and quoted filter constraints. The second call chooses
from a smaller applicable capability set. Coarse purpose/domain labels are
hypotheses: receiving a PDF is distinguished from instructions, and a polite
record request is distinguished from a permission question. General explanatory
requests without a task cannot select handlers that require a task record.
Missing goals trigger clarification; missing records are returned as missing.

Task bindings are checked against authorized current mentions or server-owned
ledger entries. Verified per-clause IDs survive a multi-task request. Periods
are linked independently of task IDs; a current literal period takes priority,
and an inherited verified period does not become the UI default when the task
changes. Report modes and other quoted conditions are extracted independently
and cannot be reset by capability selection. The model cannot submit the
internal trusted-binding argument.

Automatic tool choice can return prose instead of function arguments. A bounded
format/contract repair preserves the model's interpretation of the current
request as an untrusted hint, removes old conversational prose from the repair,
and keeps only the authorized ledger/catalog for references. That hint is never
displayed as a factual answer. Facts, source links, role checks and calculations
still come from existing scoped backend handlers. Validation diagnostics remain
private. Each stage has at most one format/contract repair; an evaluator does
not reroll a user-visible answer to replace a failed test.

If an otherwise valid request still paraphrases a citation after that repair,
the unverified quote is cleared and recorded as a private warning. This does
not discard an authorized task/period ledger. Capability selection still reads
the original question. Schema failures, unauthorized entities and unverified
data remain failures; a citation warning never supplies a fact or grants access.

This path does not use the older boolean self-review to approve a reply. A
model's critique can contradict its own boolean decision; that decision is not
proof that the result answers the question. The previous planner remains
available when this switch is off.

Follow-up filtering uses canonical answered facets, actual progress/evidence and
workflow prerequisites. The provider already named in a percentage or manager
narrative is not asked again. A concept/permission explanation stays answered
across periods. An unrestricted all-period inventory covers later generic
inventory suggestions. Missing PDFs do not establish missing photos; unknown
progress does not establish a provider. Completed or pending review work does
not receive a generic new-submission suggestion. Fewer than two supported
unanswered questions may be returned instead of unrelated padding.

Validation is deliberately focused: known failed conversations and affected
recommendations are reproduced with original prior turns, while normal control
flows check week changes, missing-data comparisons and compound tasks. Prior
answers/results are retained. This is regression reproduction, not a new
held-out accuracy benchmark. Saved factual answers can also be held constant
while the recommendation module alone is checked. Consult the separate private
test report for actual outcomes and rollout status.

```text
python -m pytest -q tests/test_copilot_request.py tests/test_copilot_related.py
```

## Current conversational candidate

Enable the complete candidate with all five switches below. Keep them off when
using the legacy planner. Deploy only after reviewing live first-response
evaluation; passing schema/unit checks is not a semantic-accuracy guarantee.

```text
ALO_COPILOT_CONTEXT_PLANNER=1
ALO_COPILOT_SINGLE_PLAN=1
ALO_COPILOT_SEMANTIC_PLAN=1
ALO_COPILOT_REVIEW_PLAN=1
ALO_COPILOT_DIALOGUE_MESSAGES=1
```

The first model call receives the authorized task catalog, a bounded ledger of
verified subjects/absolute periods, and actual user/assistant messages from the
recent five pairs. The final user message is the current request. It restates
the desired answer and emits typed semantic requests, rather than matching an
utterance against per-sentence rules. The server compiles each requested result
to an existing authorized read handler. A compound question can produce up to
four requests with separate tasks and periods.

The ledger retains recent subjects across a help detour. It does not collapse
a list of several tasks into an arbitrary individual task. Explicit current
task/week references outrank inherited ones. Context frames have typed domains,
so a schedule-list period cannot accidentally bind to an unrelated individual
task. Schedule date columns do not require a second unidentified-task lookup.
Unknown entities or genuinely missing comparison periods still need a
clarification. Missing records are answered as missing, not as 0%.

After a factual answer is rendered, one optional model review checks whether it
answers the requested purpose, task, period and population. It can propose at
most one read-plan correction; the same server compiler validates the correction.
It cannot edit a fact, grant permission or execute a write. A failed review
preserves the factual reply and records private diagnostics. This bounded check
does not eliminate model interpretation errors.

Related questions use verified resource availability and unanswered facets for
each requested task/period. Missing progress does not get a provenance question;
a known 0% is still an available reading. When a compound answer concerns two
tasks, recommendations retain their names and distinguish their unanswered
facets. An already confirmed task may still have a useful **read-only** HQ-status
question if that information has not been shown. If fewer than two supported
questions remain, the API returns fewer instead of padding with unrelated
capabilities. Clients must accept zero to two suggestions.

These changes use existing authorized history and business reads. They add no
database migration, business-data write, UI redesign or new model installation.
The live experiment uses an isolated database copy and actual configured Qwen;
local regressions use synthetic fixtures/mocked model plans. Keep live traces,
credentials and real project evidence outside this public tree.

The older two-stage goal/planner path described below remains available without
`ALO_COPILOT_SINGLE_PLAN`; it is not the call sequence of this full candidate.

`ALO_COPILOT_CONTEXT_PLANNER=1` enables an isolated replacement for the legacy
planner/goal-check/short-week routing path. Disabling it retains the legacy path.
It does not change membership, business tables, retrieval authorization or the
configured Qwen provider. It adds no database or vector-store migration.

The first Qwen call states the requested outcome, subject and relationship to the
previous request. The next call fills the lookup arguments using the authorized
catalog and the server's resolved conversation frames. Both calls receive a
function schema, rather than relying solely on prose-form JSON instructions.
Function arguments are validated locally. This is a planning function only; the
model cannot execute an arbitrary API, SQL statement, approval or upload.

The coarse goal labels are diagnostic and cannot overwrite a valid concrete
lookup with a write redirect or a different-site guess. The lookup call reads the original
question first and treats goal labels as planning hypotheses. Restatements stay
in the original language to avoid translation changing the requested metric or
period. The function schema requires task, period, scope, report filters, answer
facet and guide focus explicitly.

The compiler owns identity and temporal bindings. Explicit catalog matches and
structured IDs are validated independently. An ID already verified in the
single relevant dialogue frame is usable without repeating its name in every
message, even when the model incorrectly labels that reference as a new request.
The same principle applies to a model-proposed period that exactly matches the
verified relevant frame, even if its relationship label is wrong. An unverified
period cannot silently replace the UI selection. Multiple candidates remain
ambiguous. Literal time references take priority over
the screen default; inherited periods are stored as absolute reporting Mondays.
A single frame cannot be discarded because a model emits a one-based index.
The function schema limits frame indexes to the actual range, and entity hints
can identify a unique frame in a compound request.

Frames preserve the requested outcome, task IDs and resolved periods. They are
saved in the existing private turn JSON and loaded only from server-owned,
authorized history. An invalid planner response does not erase a task explicitly
identified against the authorized catalog. Recent conversation text remains
context, never evidence of current progress. Percentages, dates, review reasons,
report availability and percentage-point differences still come from the
existing scoped backend lookups/calculations. Missing comparison periods trigger
a clarification instead of an invented pair. A missing required period is stored
as missing, not filled by the selected UI week. All-period extent is a typed,
authorized lookup scope; a missing quote does not turn it into a selected-week
lookup. Reporting-week spans cannot become
submission-attempt numbers.

Guide questions can select typed facets (permissions, definitions, submission
fields and approval location) instead of always dumping a whole document
section. Permissions describe the actual current site role and never grant it.
Recommendation candidates use the same resolved context and resource checks;
they do not authorize new actions. Canonical answered facets suppress repeated
rejection-history questions across different internal labels. Source access,
measurement provenance and manager report text are separate facets. A schedule
link alone never proves a photo is available. Detailed audit fields are private and excluded
from the public history response.

Old JSON turns are not rewritten. Where possible their existing query plans are
converted into frames; a reference that cannot be resolved safely still needs a
clarification. Unit tests are not proof of live semantic accuracy. The private
live evaluation records new bilingual multi-turn first responses, including
failures, separately from development/retired candidate runs. Consult its actual
score before enabling the flag; do not equate valid function arguments with a
correct understanding of the question.

```text
python -m pytest -q tests/test_copilot_context.py tests/test_copilot_related.py tests/test_copilot_history.py tests/test_copilot_report_open.py
```

The existing pinned GPU connection and private identity settings are required for
live Qwen tests. Never put those values, private dialogue traces, real site data
or the isolated test-account tokens in a public repository.

Reporting periods normalize numeric, English cardinal/ordinal and Korean
numbered forms before binding. This is number/date representation handling,
not a per-question intent trigger. Equivalent semantic queries are deduplicated
before execution. Task-level manager narratives have a separate semantic
outcome from saved weekly PDF documents.

A separate candidate uses `ALO_COPILOT_SINGLE_PLAN=1` and
`ALO_COPILOT_SEMANTIC_PLAN=1`: Qwen emits a requested answer type, such as
`hq_completion_state` or `manager_report_text`, with task/period bindings.
`copilot_semantics.py` maps this meaning to the existing handler deterministically;
the model does not independently choose an ambiguous low-level operation.
The selected semantic target is saved in private dialogue frames.
`ALO_COPILOT_REVIEW_PLAN=1` checks whether the factual reply meets the requested
meaning and permits at most one recompiled read-plan correction. It cannot edit
numbers, records, privileges or execute writes. Review failures preserve the
verified reply, and review diagnostics stay private. These switches are off by
default; actual live evaluation and deployment status must be consulted before
claiming them active. Explicit submission versions select their own evidence;
opening a discussed rejection preserves the original source rather than replacing
it with the latest resubmission.
