---
type: Domain
title: "Trust Ladder: Sampled Batch Review and Automatic Intake Closure"
description: "Trust-ladder policy for records and intake: sampled batch approval of record responsiveness, the Ready-to-discard elusion check, group acceptance of redaction proposals, and automatic closure of spam or non-request email cases. Covers the ReviewBatch, RedactionBatch, and IntakeAutoApplication models, the trust-policy settings, the staff APIs, and the invariants that keep a model from applying any outcome without a trusted mode."
tags: [domain, record-review, batch-review, trust-ladder, responsiveness, redaction, intake-classification, automatic-closure]
openwiki:
  roles: [domain, workflow]
  change_kinds: [batch-review, trust-policy, review-workflow, redaction-batch, intake-auto-closure]
  source_paths: [apps/records/review_batches.py, apps/records/redaction_batches.py, apps/records/intake_trust.py, apps/api/resources/review_batches.py, apps/api/resources/redaction_batches.py, apps/records/models.py, apps/configuration/registry.py, apps/configuration/services.py, apps/records/advisory_ai.py, apps/records/services.py, apps/records/scoping.py, apps/records/triage.py, frontend/src/case/BatchReview.tsx, frontend/src/case/RedactionProposals.tsx]
  symbols: [ReviewBatch, RedactionBatch, IntakeAutoApplication, create_cluster_batch, create_discard_batch, decide_batch, discard_candidates, policy, ReviewBatchViewSet, proposal_groups, create_redaction_batch, decide_redaction_batch, build_ready_redacted_records, RedactionBatchViewSet, auto_apply_intake_label, AUTO_LABEL_SETTINGS, auto_close_non_request]
  test_paths: [apps/records/tests/test_review_batches.py, apps/records/tests/test_redaction_batches.py, apps/records/tests/test_intake_trust.py, apps/records/tests/test_compliance.py, apps/records/tests/test_footage.py, frontend/src/case/BatchReview.test.tsx, frontend/src/case/RedactionProposals.test.tsx]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-28T08:16:23.949Z
sources:
  - id: openwiki-source-8037e2358a2c4f9b2c722a11
    resource: repo://AGENTS.md
  - id: openwiki-source-89ab41c252db33231dee2cb5
    resource: repo://apps/api/resources/redaction_batches.py
  - id: openwiki-source-0cf5999d2fbd2a2d539c3b3e
    resource: repo://apps/api/resources/review_batches.py
  - id: openwiki-source-e64a6fa5c900a6dc9bacea2b
    resource: repo://apps/configuration/registry.py
  - id: openwiki-source-61576f862b5b74c070832d02
    resource: repo://apps/configuration/services.py
  - id: openwiki-source-a076f7a2a2aa9cd04138bd1d
    resource: repo://apps/records/advisory_ai.py
  - id: openwiki-source-763e3df6e5bc8102980d976a
    resource: repo://apps/records/decision_batches.py
  - id: openwiki-source-980a5b2bd9e31a9ef9cb2584
    resource: repo://apps/records/intake_trust.py
  - id: openwiki-source-5e3c835dac3925cc1adf696d
    resource: repo://apps/records/migrations/0055_review_batches.py
  - id: openwiki-source-852c95854b1a353a4176cbe4
    resource: repo://apps/records/models.py
  - id: openwiki-source-991c3302a730642b75f8f610
    resource: repo://apps/records/notifications.py
  - id: openwiki-source-681b66eadfaeccdbbe8c820e
    resource: repo://apps/records/redaction_batches.py
  - id: openwiki-source-81470391be7801c8ed7eeb35
    resource: repo://apps/records/review_batches.py
  - id: openwiki-source-98b0e8f9032016477ac08945
    resource: repo://apps/records/review.py
  - id: openwiki-source-68353ffeab71f6d15faf0577
    resource: repo://apps/records/scoping.py
  - id: openwiki-source-523e968c38ffb7bfe320c53c
    resource: repo://apps/records/services.py
  - id: openwiki-source-542c7f7cebf1632e06816af5
    resource: repo://apps/records/tests/test_compliance.py
  - id: openwiki-source-c819f754c6992857ed053017
    resource: repo://apps/records/tests/test_intake_trust.py
  - id: openwiki-source-2ec205c58941db7b43afb1f9
    resource: repo://apps/records/triage.py
  - id: openwiki-source-2d648343e8c3d4b1037aed3b
    resource: repo://apps/records/vault_collections.py
generated: { by: "openwiki/0.9.0", at: "2026-12-28T08:16:23.949Z" }
---

# Trust Ladder: Sampled Batch Review

The trust ladder lets a named reviewer decide many records in one action, but only after
judging a random sample of them. The Records Officer chooses the policy. A model suggestion
never applies on its own: the reviewer's judgment is what becomes the legal outcome. The
same sampling rule governs two surfaces: responsiveness batches over records (this page's
main sections) and [redaction proposal groups](#redaction-proposal-groups), which accept
proposed redaction boxes. The same policy also governs one intake decision: the automatic
closure of spam and non-request email cases, covered in [automatic intake closure](#automatic-intake-closure).

## Ladder levels

The ladder has three levels: `suggest`, `batch`, and `auto`. A level is not one global switch.
Each setting offers only the levels its outcome family can use, as listed in the
[policy settings](#policy-settings) table. Every setting starts at `suggest`, which is the
safe value: a person decides everything.

```mermaid
stateDiagram-v2
    [*] --> Suggest
    Suggest --> Batch: batch saved with a reason
    Batch --> Suggest: suggest saved with a reason
    Suggest --> Auto: auto saved with a reason
    Auto --> Suggest: suggest saved with a reason
    Batch --> Auto: non-responsive only
    Auto --> Batch: non-responsive only
```

Caption: the states for one setting. Responsive and redaction settings never reach `auto`, and the scope
and intake-label settings never reach `batch`. A level changes only through the settings store, never as a
side effect of a batch, an intake run, or an AI proposal.

| Level | Permits | Refuses |
|---|---|---|
| `suggest` | A person decides each record, case, or proposed redaction. An AI proposal may be shown and preselected, but it is never submitted on its own. A reviewer may still decide proposals they select by hand on a group page. | Any sample-based batch or group acceptance, staged discard, or unattended outcome for that family. |
| `batch` | After a random sample is judged, one reviewer may apply one outcome to a cluster of records, or accept a redaction group. Only the reviewer's judgments decide, and a disagreement blocks. | Applying an outcome the sample did not match, judging records outside the sample, and changing a record reviewed after the batch opened. Responsive has no automatic path, so a stored `auto` reads as `batch`. |
| `auto` | Non-responsive: stages Ready to discard records and opens an elusion sample that a reviewer still decides. Scope: starts the Vault collection after automatic scoping completes. Spam or non-request intake labels: closes an email-created case that is still received, as non-request, with no officer. | Responsive, redaction, any other intake label, any denial, any requester-facing message, and any step that is a human-only handoff. |

No level widens a human-only handoff. The [invariants](#invariants) section lists the rule.

## Policy settings

The policy lives in the in-app settings store ([configuration](../architecture/configuration.md)).
The in-app switches are audited settings. Every change goes through one write path that requires an
Application Admin and a written reason of at least 10 characters, appends an immutable history row,
and writes an audit row. The trust settings are therefore district-tunable, but never silently changed. They never widen the human-only handoffs in
[AGENTS.md rule 6](../../AGENTS.md). The registry in `apps/configuration/registry.py` declares the ten settings:

| Setting | Values | Default |
|---|---|---|
| `PRR_TRUST_RESPONSIVE_MODE` | `suggest`, `batch` (no automatic mode) | `suggest` |
| `PRR_TRUST_NON_RESPONSIVE_MODE` | `suggest`, `batch`, `auto` | `suggest` |
| `PRR_TRUST_REDACTION_MODE` | `suggest`, `batch` (no automatic mode) | `suggest` |
| `PRR_TRUST_SCOPE_MODE` | `suggest`, `auto` (collection from a proposed scope; see [collection and Vault](collection-and-vault.md#iterative-scoping-from-intake-intent)) | `suggest` |
| `PRR_TRUST_INTAKE_SPAM_MODE` | `suggest`, `auto` (spam only) | `suggest` |
| `PRR_TRUST_INTAKE_NON_REQUEST_MODE` | `suggest`, `auto` (not a records request only) | `suggest` |
| `PRR_TRUST_INTAKE_AUTO_MIN_CONFIDENCE` | 50-100 percent, shared by both intake labels | 95 |
| `PRR_TRUST_NON_RESPONSIVE_AUTO_MIN_CONFIDENCE` | 50-100 percent | 95 |
| `PRR_TRUST_BATCH_SAMPLE_SIZE` | 1-200 records | 10 |
| `PRR_TRUST_ELUSION_SAMPLE_SIZE` | 1-500 records | 30 |

`trust_mode(state)` in `apps/records/review_batches.py` reads the mode for one outcome, and
`policy()` returns the whole policy for the staff UI. The registry offers responsive only
`suggest` and `batch`, and a stored `auto` is still read as `batch`. The service reads these values when a batch opens. It does
not re-read them when a batch is decided (see [watch-outs](#watch-outs)).

## Two batch kinds

`ReviewBatch` in [`apps/records/models.py`](../../apps/records/models.py) has two kinds. Opening
either one decides nothing, and each writes a `review.batch_created` audit row.

- **Cluster approval** (`create_cluster_batch`). A reviewer proposes one outcome for the
  unreviewed records of one cluster. The service requires the mode for that outcome to be
  `batch` or `auto`, requires every record to belong to one request, and drops records that are
  not `unreviewed`. A cluster above `MAX_BATCH_RECORDS` (2000) is refused, and the reviewer must
  narrow it. The sample is drawn with `random.SystemRandom` when the batch opens.
- **Ready to discard** (`create_discard_batch`, `discard_candidates`). Only available when
  `PRR_TRUST_NON_RESPONSIVE_MODE` is `auto`. The pile is the unreviewed records whose standing
  AI suggestion is `non_responsive` at or above the confidence floor, read through
  `annotate_latest_suggestion` in [`apps/records/agreement.py`](../../apps/records/agreement.py).
  The proposed outcome is always `non_responsive`, and the sample is the elusion sample.

## Deciding a batch

`decide_batch(batch_id, actor=..., judgments=...)` runs in one transaction and locks the batch
row:

1. `_require_reviewer(actor)` passes, and the batch is still `open`.
2. The judgment keys must equal the sample set exactly, and each judgment is `responsive` or
   `non_responsive`.
3. Each sampled record that is still unreviewed is reviewed with its own judgment through
   `_review_record` in [`apps/records/review.py`](../../apps/records/review.py). Every judgment is
   an ordinary single review with its own audit row.
4. Only if every judgment equals `proposed_state` does the rest of the batch apply. Each
   remaining unreviewed record gets `_review_record(..., bulk=True)` in the reviewer's name. A
   record reviewed after the batch opened is skipped and counted, never overturned.
5. The batch stores the judgments, the outcome (`applied` or `blocked`), the applied and skipped
   counts, and the decider. `review.batch_decided` is audited, and a discard batch also records
   `elusion_responsive_found` (the number of disagreeing judgments).

```mermaid
stateDiagram-v2
    [*] --> open: create_cluster_batch or create_discard_batch
    open --> applied: decide_batch, every sampled judgment matches the proposal
    open --> blocked: decide_batch, one sampled judgment differs
    applied --> [*]
    blocked --> [*]
```

Caption: a batch is decided once. `blocked` leaves the unjudged records unreviewed for per-record review.

```mermaid
sequenceDiagram
    participant R as Reviewer in staff app
    participant API as ReviewBatchViewSet
    participant S as review_batches service
    participant V as review service
    R->>API: POST cluster batch or discard batch
    API->>S: create_cluster_batch or create_discard_batch
    S-->>API: open batch with a random sample
    API-->>R: batch with sample records
    R->>API: POST decide with a judgment for every sample
    API->>API: human_only_handoff refuses token callers
    API->>S: decide_batch
    S->>V: _review_record for each sampled record
    alt every judgment matches proposed_state
        S->>V: _review_record bulk for each remaining unreviewed record
        S-->>API: applied
    else one judgment differs
        S-->>API: blocked, sample reviews kept, rest left unreviewed
    end
```

Caption: opening a batch and deciding it are separate requests. Only the decide step can apply
an outcome, and it is the reviewer's judgment that applies it.

## Redaction proposal groups

The same sampling rule applies to proposed redaction boxes. A redaction proposal comes from
the advisory model (see [advisory AI](advisory-ai.md)) and never changes the record by
itself. `apps/records/redaction_batches.py` accepts them as a group, one exemption and one
pattern on one case at a time.

- **Grouping.** `proposal_groups()` lists the pending proposals, meaning proposals on
  `responsive` records with no `RedactionProposalDecision` yet. Largest group first.
- **Opening.** `create_redaction_batch()` requires a reviewer and
  `PRR_TRUST_REDACTION_MODE=batch`, and refuses a group larger than `MAX_GROUP_PROPOSALS`
  (2000). It also refuses any group that overlaps a **blocked** batch, so a rejected group is
  decided one proposal at a time. Opening draws a `SystemRandom` sample of
  `PRR_TRUST_BATCH_SAMPLE_SIZE` proposals. It accepts nothing.
- **Deciding.** `decide_redaction_batch()` locks the batch. The judgments must cover the
  sample exactly, and each rejection needs a reason of at least 10 characters. Each sampled
  accept goes through `redaction_ai.accept_redaction_proposal`, so it becomes an ordinary
  `create_redaction` with the proposal's own box and exemption citation. Each sampled reject
  goes through `reject_redaction_proposal`. Only if every sampled proposal was accepted are
  the rest accepted; any that are no longer decidable are skipped and counted. One rejection
  makes the batch `blocked`, keeps the sample decisions, and leaves the rest pending.
- **Selected decisions.** `decide_selected_proposals()` accepts, or dismisses with one reason, the
  proposals a reviewer picked on a group's own page, up to `MAX_SELECTED_PROPOSALS` (50) at a
  time. This is not acceptance by sample, so it needs no trust setting: every proposal decided
  was listed to the reviewer and chosen by them. Each one is its own decision, and one that can
  no longer be decided is named with its reason without stopping the others.
- **Building.** `build_ready_redacted_records()` renders the redacted PDF for each responsive
  record on the case that has active redactions. A record that cannot be rendered is named with
  its reason and does not stop the others.

The staff API is `RedactionBatchViewSet` in
[`apps/api/resources/redaction_batches.py`](../../apps/api/resources/redaction_batches.py).
Its capabilities are `redaction_batches.groups` (`GET /api/staff/redaction-batches/groups/`),
`redaction_batches.create` (`POST /api/staff/redaction-batches/`),
`redaction_batches.decide` (`POST /api/staff/redaction-batches/{id}/decide/`, human-only and
high risk), and `redaction_batches.build` (`POST /api/staff/redaction-batches/build/`). A token
caller receives the handoff for decide and build. The accept-as-group rule keeps each accepted
proposal a separate, exemption-backed redaction. The distinct second-review gate no longer
exists (see [record review](record-review-and-handling.md#the-second-review-gate-has-been-removed)),
so a group decision is not checked for a second reviewer.

Focused tests are in `apps/records/tests/test_redaction_batches.py`:
`test_pending_proposals_are_grouped_by_exemption_and_pattern`,
`test_accepting_the_sample_accepts_the_group_one_redaction_each`,
`test_one_rejection_blocks_the_group_and_keeps_the_sample_decisions`,
`test_second_review_stays_required_and_only_ready_records_are_built`,
`test_suggest_mode_allows_no_group_acceptance`, and
`test_token_callers_are_handed_off_for_decide_and_build`.

Minimal validation: `PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_redaction_batches --settings=config.test_settings`.

## Automatic intake closure

Intake classification is advisory, and its label changes nothing about a case unless the
label's trust mode is `auto`. `apps/records/intake_trust.py` is the only path that closes a
case without a person. It can apply only `spam` and `non_request`, each governed by its own
mode setting (`AUTO_LABEL_SETTINGS`). Every other label, such as a merge, follow-up, related
request, or new request, stays with an officer or an approved
[decision batch](decision-batches.md).

The automatic path never denies a request and never sends a requester-facing letter. Its only
outcome is the non-request closure (`closed_non_request`). On the system closure path,
`services.transition()` refuses any other destination and records no actor. This follows Rule 6 of the
[compliance rules](../../docs/compliance-rules.md), which limits automated requester-facing messages to
the safety-net acknowledgment and the non-statutory submission receipt.

`advisory_ai.execute_advisory_run` calls `intake_trust.auto_apply_intake_label(run.pk)` when an
intake-classification run completes. The function returns without acting unless every condition holds:

- the label's mode setting is `auto`, and the run was created automatically rather than by an officer;
- the run completed, and its confidence in percent is at least `PRR_TRUST_INTAKE_AUTO_MIN_CONFIDENCE`;
- the run is the case's latest intake classification, the case is still `received`, and no officer
  feedback or earlier automatic application exists for it.

```mermaid
flowchart TD
    A[Intake classification run completes] --> B{Label is spam or non_request and its mode is auto?}
    B -- no --> Z[Nothing changes, the case stays with a person]
    B -- yes --> C{Confidence at or above the floor, latest run, case still received, no feedback?}
    C -- no --> Z
    C -- yes --> D[services.auto_close_non_request in one transaction]
    D --> E{Closure accepted? Email-created case with no unresolved delivery}
    E -- no --> Z
    E -- yes --> F[IntakeAutoApplication row and intake.auto_applied audit with no actor]
    F --> G[Records Officers emailed, no requester mail, one reopen undoes it]
```

Caption: the closure is a status event, so `reopen_request` undoes it. The
`IntakeAutoApplication` row ties the closure to the classification that caused it. A web-form
case is never closed this way.

Focused tests are in `apps/records/tests/test_intake_trust.py`:
`test_spam_above_the_floor_closes_the_case_with_no_human_actor`,
`test_below_the_floor_changes_nothing`, `test_other_labels_are_never_applied`,
`test_a_web_form_case_is_never_closed`, `test_a_run_an_officer_asked_for_is_not_applied`,
`test_an_older_run_is_not_applied`, `test_a_run_is_applied_once`,
`test_the_day_five_safety_net_does_not_reach_an_automatic_closure`, and
`test_one_reopen_undoes_it_and_the_read_says_so`. `apps/records/tests/test_compliance.py`
pins that only this ladder closes a case without a person, in
`test_only_the_intake_trust_ladder_closes_a_case_without_a_person`.

Minimal validation: `PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_intake_trust --settings=config.test_settings`.
Choose this path when a change touches the intake label's trust mode or its closure. For a change to the
classification itself, read [advisory AI](advisory-ai.md#boundary) first.

## Footage and other automation

The ladder does not govern footage. No `PRR_TRUST_*` setting changes camera holds. The footage
triage that runs at intake auto-holds cameras under rule 7 whatever the trust mode, and it never
denies (see [footage](footage.md)). The ladder touches footage in one indirect way. An automatic
intake closure is a non-request closing transition, and `CLOSED_NON_REQUEST` is one of the
statuses whose footage holds are released at closing. The closure schedules
`release_due_footage_preservations` on commit, so a footage hold on a case the ladder closed
becomes eligible for the automatic release at once. Any change to that path belongs in a
review of [footage](footage.md) as well as this page.

Among the trust settings, `PRR_TRUST_SCOPE_MODE` is the one that starts external Vault work
unattended. With `auto`, a completed automatic scoping session starts the collection on commit,
recorded as started automatically. With `suggest`, a Records Officer starts it. The
[collection and Vault](collection-and-vault.md) page covers the collection itself. Advisory
runs otherwise only propose; see [advisory AI](advisory-ai.md).

## Staff API and capabilities

`ReviewBatchViewSet` in [`apps/api/resources/review_batches.py`](../../apps/api/resources/review_batches.py)
is registered as `review-batches` and is discovered automatically by `apps/api/urls.py`. Only
Records Officers and Reviewers may use it (`_REVIEW_ROLES`). Service `PermissionDenied` maps to
403, and `ValidationError` maps to 400.

| Capability (`apps/api/capabilities.py`) | Endpoint | Execution |
|---|---|---|
| `review_batches.policy` | `GET /api/staff/review-batches/policy/?request=` | Read: the policy and the discard-pile count |
| `review_batches.create` | `POST /api/staff/review-batches/` | Opens a cluster batch; decides nothing |
| `review_batches.discard` | `POST /api/staff/review-batches/discard/` | Opens the Ready to discard batch; decides nothing |
| `review_batches.decide` | `POST /api/staff/review-batches/{id}/decide/` | `human_only`; a token caller gets the handoff from `human_only_handoff` |

Deciding is human-only because it is a legal judgment, the same rule that
[compliance](compliance.md) applies to other human-only actions. The capability declares the
constraints `human_legal_judgment`, `interactive_staff_session`, and `append_only_audit`. See
[agent parity](../architecture/agent-parity.md) for how a capability reaches a token caller.

Staff UI: the **Approve cluster as ...** action in
[`frontend/src/case/RecordClusters.tsx`](../../frontend/src/case/RecordClusters.tsx) opens
`BatchReviewPanel` in [`frontend/src/case/BatchReview.tsx`](../../frontend/src/case/BatchReview.tsx).
The panel lists each sampled record by file name, with a judgment selector for each. Its
**Record judgments** action stays disabled until every sample has a judgment, and a file name
calls the parent's `onOpen` handler for that record. `DiscardBatchCard` in the same file opens the Ready to discard
batch. Policy comes from `useTrustPolicy` in `frontend/src/case/trustPolicy.ts`. After a
decision the panel invalidates the record, facet, cluster, and trust-policy queries.

## Invariants

- **Responsive is never automatic.** No `auto` value exists for it, and the database refuses a
  discard batch that proposes anything but `non_responsive` (`review_batch_discard_is_non_responsive`).
  The constraint `review_batch_proposed_state_allowed` limits outcomes to the two review states.
- **Nothing is staged unless non-responsive is `auto`.** `discard_candidates` returns an empty
  set in any other mode.
- **The sample is the whole decision.** `decide_batch` accepts judgments only for the sample, and
  it applies the outcome only when every one matches the proposal. One disagreement blocks.
- **Only unreviewed records are touched.** Opening and deciding both select `unreviewed` records,
  so withheld, duplicate, superseded, and already-decided records are left as they are.
- **The AI applies nothing.** The batch never sets `AdvisoryRun.applied`. A release remains a
  separate human action; see [installments and release](installments-and-release.md).
- **Reviewer rules still hold.** Each applied record goes through the same review service as a
  single decision, so the [record review](record-review-and-handling.md) rules for redaction and
  citation are unchanged.
- **Trust settings never widen rule 6.** District tuning chooses only which automatic levels are
  offered, within the table above. The batch decide endpoint and the redaction group decide and
  build endpoints still hand a token caller a `human_only_handoff`, whatever the trust mode.
- **Only spam and non-request close without a person, and only in `auto`.** No other intake label
  has an automatic path, and a closure is refused unless the case is still `received` and was created
  from email. The closure never sends mail to the requester, and the ladder never denies a request.

## Behavior test matrix

All tests are in `apps/records/tests/test_review_batches.py`. Run that module for each row.

| Behavior | Test or class |
|---|---|
| Opening draws the sample from unreviewed records only | `ClusterBatchTests.test_a_sample_is_drawn_from_the_unreviewed_records` |
| Full agreement applies the outcome to every record in the reviewer's name | `ClusterBatchTests.test_full_agreement_applies_the_outcome_to_every_record_in_the_reviewers_name` |
| One disagreement blocks and records only the sample | `ClusterBatchTests.test_one_disagreement_blocks_the_batch_and_records_only_the_sample` |
| Every sampled record must be judged, and nothing else | `ClusterBatchTests.test_every_sampled_record_must_be_judged_and_nothing_else` |
| A decided batch cannot be decided again | `ClusterBatchTests.test_a_batch_is_decided_once` |
| A record reviewed after opening is skipped, not overturned | `ClusterBatchTests.test_a_record_reviewed_meanwhile_is_skipped_not_overturned` |
| Only reviewers, one request, and unreviewed records | `ClusterBatchTests.test_only_reviewers_and_one_case_and_unreviewed_records` |
| Responsive is never automatic, whatever is stored | `ClusterBatchTests.test_responsive_is_never_automatic_whatever_is_stored` |
| Suggest mode allows no batch | `ClusterBatchTests.test_suggest_mode_allows_no_batch` |
| Only high-confidence non-responsive unreviewed records are staged | `DiscardBatchTests.test_only_high_confidence_non_responsive_unreviewed_records_are_staged` |
| A clean elusion sample applies the discard | `DiscardBatchTests.test_a_clean_elusion_sample_applies_the_discard` |
| One responsive find in the elusion sample blocks the discard | `DiscardBatchTests.test_one_responsive_find_in_the_elusion_sample_blocks_the_discard` |
| Nothing is staged unless non-responsive is `auto` | `DiscardBatchTests.test_nothing_is_staged_unless_non_responsive_is_auto` |
| The database refuses a responsive discard | `DiscardBatchTests.test_the_database_refuses_a_responsive_discard` |
| A reviewer opens and decides a cluster batch over the API | `ApiTests.test_a_reviewer_opens_and_decides_a_cluster_batch` |
| An intake clerk is refused | `ApiTests.test_an_intake_clerk_may_not` |

Capability parity for `review_batches.*` is checked by `apps/api/tests/test_agent_capabilities.py`,
not by this module. The UI handling of sampled and blocked outcomes is in
`frontend/src/case/BatchReview.test.tsx`.

## Watch-outs

- `decide_batch` does not re-read the trust policy. A mode changed between opening and deciding
  does not revoke an open batch, because the policy gates opening, not the decision.
- The sample is drawn at random when the batch opens, and it is stored on the batch. Changing the
  sample size later does not redraw it.
- The elusion arithmetic is in the registry text: with no finding in 30 sampled records, the pile's
  miss rate is below about 10 percent at 95 percent confidence. Larger samples catch rarer misses.

## Change guidance

- Start in `apps/records/review_batches.py`, and keep every applied decision on the review service
  (`_review_record`). Do not write `RecordItem.review_state` directly.
- A new batch outcome or a new trust mode needs a registry entry, a capability row with its
  execution class, and a test in `test_review_batches.py`. Keep `responsive` non-automatic.
- A change to the decide endpoint must keep `human_only_handoff` ahead of the judgment check, so a
  token caller never reaches the service.
- A change that alters a staff screen needs the capability registration in the same change
  (AGENTS.md rule 10). The capability parity test fails on drift.

Minimal validation:

```bash
PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_review_batches --settings=config.test_settings
cd frontend && bun run test -- src/case/BatchReview.test.tsx
```

Run `apps.api.tests.test_agent_capabilities` as well when a capability row changes. Run
`apps.records.tests.test_review_throughput` when the shared review service changes, because bulk
review also calls it.
