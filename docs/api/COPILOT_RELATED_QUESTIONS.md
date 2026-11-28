# Recommendations based on the completed answer

Set `ALO_COPILOT_GROUNDED_FOLLOWUPS=1` in the chatbot API service to enable the
post-answer generator. The legacy path remains available when the flag is off
for compatibility and rollback. No database migration or frontend change is
required; two plain-text suggestions are returned and saved in the existing turn.

The API first finishes its authorized lookups and builds the verified answer.
Only then does it ask Qwen to rank follow-ups, supplying the current question,
actual answer, structured query context (without predicted suggestions), and a
candidate pool built from supported operations and verified entity names.
It does not use a planner's guesses about an answer not yet produced.

Candidates are phrased in the answer's language and contain verified task names
where appropriate. Qwen selects two distinct indices, prioritizing an unanswered
detail and a practical next step. It cannot insert new question text, numbers,
tasks or UI features into the output. Duplicate/out-of-range/noninteger indices
are rejected. Original questions are removed from the pool. Source-only sites
use archive-related options. This controls the available recommendations, not
user rights. Ranking still requires live usefulness review; it is not a guarantee
that every selection is semantically ideal.

If ranking fails, supported alternatives use the structured operation and verified
task identity. The old keyword-priority fallback is not used in this enabled path.
The verified answer is never replaced by recommendation output; model failures
cannot discard it.

This adds one Qwen call to a successful answer, so request latency can increase.
Keep the existing pinned GPU/client configuration and private credentials. Only
the question, bounded verified answer and lookup capability context go to the
configured model; no new provider or external service is introduced.

The new recommendations apply to new answers. Existing historical turns keep
their original recommendations. Removing the flag restores the legacy path and
does not rewrite any saved conversation.

```text
python -m pytest -q tests/test_copilot_related.py tests/test_copilot_history.py tests/test_copilot_report_open.py
```

Local tests mock model output and cover actual-answer input, persisted suggestions,
rejection of model-invented text and invalid indices, language-specific candidates,
repeated questions, source-only capability restrictions, and preserving answers
on model failure. Validate live Qwen selections separately for relevance;
passing mechanical filters alone is not a semantic accuracy measurement.

The ranker also receives the last three dialogue pairs from the server-owned
history and scoped prerequisite facts. Already answered facets are removed only
when task identity and reporting periods match; a different week's reading is
not treated as already answered. This uses structured operations, not a list of
special cases for user phrases.

Prerequisite checks suppress evidence links when that task has no evidence,
rejection follow-ups when it has no rejection, completion confirmation questions
when completion is already confirmed, PDF inspection when no readable PDF is
available, and report-creation suggestions for a viewer. Multiple report PDFs do
not produce an ambiguous singular photo-audit suggestion. Unknown facts remain
unknown. Recommendations do not grant permission or create missing material.
Verified task names and reporting dates are carried into task-specific questions
where available to reduce dependence on the selected screen's week.

Private turn archives retain `suggestion_audit` (candidate facets, resolved
facets, availability and bounded dialogue count). The public history response
does not expose this internal diagnostic field. Existing archive storage and
authorization boundaries are unchanged. Availability lookups use the same
authorized site/schedule context as the answer; failure leaves availability
unknown and preserves the answer.

The 100-case live evaluation is stored separately from the public source tree
because it uses private project records. Its first responses must be preserved
before any fixes discovered by evaluation. Local regression tests use mocked
model output and are not evidence that live Qwen always understands references,
ambiguous goals, or new phrasings correctly.

Further prerequisite filters distinguish a historical rejection from a request
that still needs resubmission: confirmed work does not get another resubmission
suggestion. Viewers do not get change-request attachment/result navigation.
An unresolved task gets actual task-list/ID-discovery options rather than
invented details for an unverified entity. Weekly schedule suggestions carry the
verified reporting date, including a schedule clause in a compound answer.
Multi-period task suggestions name both periods. A ready final report suggests
opening the saved PDF/approval check instead of submitting supposedly missing
photos. Opening an original record is marked answered so its location is not
immediately recommended again.

Evaluation on 100 fixed bilingual questions (53 Korean, 47 English) used isolated
accounts in an AWS database copy and the configured live Qwen provider. The first
answers were preserved: 69 met the full requested outcome, 7 were partial, 23
failed, and 1 hit a missing staging file. A later turn was affected by that file
failure. Recommendation-only refinements were then ranked against those same
saved answers: useful question slots increased from 123/200 to 136/200, and
both-useful pairs from 47/100 to 58/100. This was an agent-reviewed, single-run
qualitative comparison, not independent human evaluation or a statistical
guarantee. It does not show that primary answer accuracy improved: routing was
unchanged. Remaining failures include reference/task retention, reporting-period
binding, submission-attempt confusion and guide answers that omit permissions.
Generic but weakly related suggestions also remain. Local regression checks
pass separately; they do not replace these live results.
