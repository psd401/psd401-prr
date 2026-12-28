---
type: Domain
title: "Decision Batches: Agent Proposals and Human Approval"
description: "Decision batches let an agent or colleague propose staff decisions with their evidence for a person to approve or reject. Covers the six batch kinds including release approval, role gates, the service each approval runs, append-only proposal and decision rows, the staff API, MCP proposal tools, and the Decisions queue."
tags: [domain, decision-batches, human-approval, agent-proposals, release-approval, mcp, audit]
openwiki:
  roles: [domain, workflow]
  change_kinds: [decision-batch, human-approval, agent-proposal, public-api]
  source_paths: [apps/records/decision_batches.py, apps/records/release_approvals.py, apps/api/resources/decision_batches.py, apps/records/models.py, apps/api/capabilities.py, integrations/mcp/tools.py, frontend/src/pages/Decisions.tsx]
  symbols: [DecisionBatch, DecisionBatchDecision, propose_decision_batch, approve_decision_batch, reject_decision_batch, DecisionBatchViewSet, _KIND_ROLES, _VALIDATORS, _execute, validate_release_request, confirm_release_approval, may_approve_releases]
  test_paths: [apps/records/tests/test_decision_batches.py, apps/records/tests/test_release_approvals.py, apps/api/tests/test_mcp_decision_batch_tools.py, frontend/src/pages/Decisions.test.tsx]
  invariants:
    - "A proposal changes nothing except its own append-only row, its audit entry, and (for a release) the approver notice sent after commit; only a person's approval runs a service."
    - "A batch is decided at most once, and a refused service leaves the batch proposed with no decision row."
  validation_commands: ["PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_decision_batches --settings=config.test_settings"]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-28T08:16:23.949Z
sources:
  - id: openwiki-source-8037e2358a2c4f9b2c722a11
    resource: repo://AGENTS.md
  - id: openwiki-source-7186cedf8dd9a024723fe541
    resource: repo://apps/api/capabilities.py
  - id: openwiki-source-a85bceea45fffe15ec230f0b
    resource: repo://apps/api/handoffs.py
  - id: openwiki-source-e1f34db92a0010b460d7da3d
    resource: repo://apps/api/resources/decision_batches.py
  - id: openwiki-source-8a6adb33cae86e61ab58fc23
    resource: repo://apps/api/tests/test_mcp_decision_batch_tools.py
  - id: openwiki-source-f7c2801d8d72abf235735dc9
    resource: repo://apps/records/collection_supersession.py
  - id: openwiki-source-763e3df6e5bc8102980d976a
    resource: repo://apps/records/decision_batches.py
  - id: openwiki-source-852c95854b1a353a4176cbe4
    resource: repo://apps/records/models.py
  - id: openwiki-source-991c3302a730642b75f8f610
    resource: repo://apps/records/notifications.py
  - id: openwiki-source-681b66eadfaeccdbbe8c820e
    resource: repo://apps/records/redaction_batches.py
  - id: openwiki-source-89566623646e0bb8da9d09d6
    resource: repo://apps/records/release_approvals.py
  - id: openwiki-source-81470391be7801c8ed7eeb35
    resource: repo://apps/records/review_batches.py
  - id: openwiki-source-2cb628d61373aa38469b8386
    resource: repo://apps/records/tests/test_decision_batches.py
  - id: openwiki-source-07bbd86ea5bb5a1bc5f59fde
    resource: repo://frontend/src/nav.ts
  - id: openwiki-source-185d55005563ba31d2649f4c
    resource: repo://frontend/src/pages/Decisions.tsx
  - id: openwiki-source-ff1924affe0fcfa99a5aae4b
    resource: repo://integrations/mcp/tools.py
generated: { by: "openwiki/0.9.0", at: "2026-12-28T08:16:23.949Z" }
---

# Decision Batches

A decision batch is a set of staff decisions that a proposer holding the kind's role
proposes, with the evidence for them, so that a person can approve or reject the whole set.
The proposer is a Reviewer or a Records Officer, depending on the kind; the Records Officer
kinds also include a release request. The proposer may act through an attributed personal
token or a staff session. The proposal is only a record.

Human approval is a guard, not a suggestion. A person approves each batch in the staff
application. A batch is applied only when a person holding the kind's role approves it there,
and the approval runs the same service the staff UI runs for that outcome, as that person. A
token caller that calls the approve route is refused with a 403 `human_approval_required`
handoff, and no MCP tool approves or rejects a batch. The MCP proposal tool only proposes a
batch; a person approves it in the staff app. This is the mechanism behind the rule that a
token caller may propose a decision but never make one; see
[agent parity](../architecture/agent-parity.md) for how the handoff reaches a token caller.

The service module is `apps/records/decision_batches.py`. Its docstring states the contract:
`propose_decision_batch` changes nothing but the new row and its audit, so an attributed
personal token may call it, while `approve_decision_batch` and `reject_decision_batch` are the
human decision made in the staff application. The service functions check the approver's
kind role, whether the batch is already decided, and, for a release, the release-approver
rules. They do not check how the caller authenticated; the refusal of token callers happens
at the staff API boundary.

## Batch kinds

Each kind has a payload shape, a role gate (`_KIND_ROLES`), and an approval executor
(`_execute`). The payload of five kinds is validated by one function per kind in
`_VALIDATORS`. A `release` batch is validated and approved by the release module instead.

| Kind (`DecisionBatch.Kind`) | Payload | Who may propose and decide | Approval runs |
|---|---|---|---|
| `review` | `record_item_ids` (1 to 500, all on one request) and `state` (`responsive` or `non_responsive`) | Reviewer or Records Officer | `review.bulk_review_records` |
| `supersede` | `collection_task_id` and a substantive `reason` (at least 20 characters) | Records Officer | `collection_supersession.supersede_collection` |
| `scope_and_collect` | `count_run_id`, `expected_input_sha256`, optional `rescope_reason` | Records Officer | `vault_collections.queue_vault_collection`, or `scoping.rescope` when `rescope_reason` is set |
| `redaction_group` | `request_number`, an active `exemption_id`, and `pattern` | Reviewer or Records Officer | `redaction_batches.create_redaction_batch`, which opens the sampled check and accepts nothing |
| `intake_label` | `request_number`, `label` (`duplicate_of` or `non_request` only), `reason`, and `target_case_number` for `duplicate_of` | Records Officer | `services.merge_requests` or `services.close_email_non_request`; neither sends requester mail |
| `release` | `installment_id`, `is_final`; the service also freezes `sequence`, `package_manifest_sha256`, and `record_item_ids` at proposal | Records Officer; the approver must be a named release approver (or any other Records Officer when none are named) and not the asker | `release_approvals.confirm_release_approval`, which releases and sends nothing |

`review` batches approve as an ordinary bulk decision. They are not the sampled judgment of
the [trust ladder](trust-ladder.md), which is a separate batch type with its own rules. A
`redaction_group` approval only opens the sampled check. The reviewer's sample judgments then
decide the group, as described in [trust ladder](trust-ladder.md#redaction-proposal-groups).

### Release approval

A `release` batch is an on-request approval of one prepared installment package, not a
decision about records. Asking is optional: a package nobody asked about releases as it
always has. Once an officer asks, that package cannot be released until an approver approves
the exact package they were shown. `validate_release_request` refuses the request unless the
installment exists, is not closed, is built but not yet released or revoked, has no other
live request, and has at least one approver other than the asker. It then stores the package
manifest digest and the record ids the approver will see.

Approval checks that the package is unchanged (`confirm_release_approval` re-validates the
prepared snapshot). A package that changed after approval is refused, and the officer must
send it back and ask again. Approving releases nothing and sends nothing: the officer who asked
still presses Release and send, and the requester's notice goes out only then.

A rejection of a release is labelled "Send back" in the Decisions queue. It records a
`rejected` decision, and the package stays unreleased. It can be corrected by reopening the
package and asking again.

## Lifecycle

`propose_decision_batch(kind, payload, actor=..., evidence_summary=...)` checks, in order: the
kind is known, the evidence is non-empty and at most 4,000 characters, the actor holds the
kind's role (`_require_kind_role`), and the per-kind validator accepts the payload (for a
release, `validate_release_request`). It then writes a `DecisionBatch` row and a
`decision_batch.proposed` audit entry. For a release, an approver notice is queued to send
only after the transaction commits.

`approve_decision_batch(batch_id, actor=...)` runs `_undecided`, which checks that the batch
is undecided and that the actor holds the kind's role. A release adds two checks: the actor
is not the person who asked, and the actor may approve releases. The approval then runs the
executor inside a transaction that locks the batch row, and writes a `DecisionBatchDecision`
with outcome `approved`, the executor's `result`, and a `decision_batch.approved` audit entry.
A `PermissionDenied` raised by an underlying service is re-raised as a `ValidationError` after
that transaction rolls back, so a refused service writes no decision and leaves the executor's
effects undone. `scope_and_collect` is the exception: its services commit and then dispatch a
worker, so it runs outside the outer transaction. Its services are idempotent for a repeated
approval of the same count. A release decision also queues a notice to the officer who asked,
after commit.

`reject_decision_batch` needs a reason of at least 10 characters. It writes a `rejected`
decision and changes nothing else in the batch's own data. For a release, that is the
send-back described above.

A batch's state is not stored on the batch. `batch_state` reads its one decision row, so a
batch with no decision is `proposed`, and the staff API reports the decision's outcome.

```mermaid
stateDiagram-v2
    [*] --> proposed: propose_decision_batch
    proposed --> approved: approve_decision_batch, executor succeeds
    proposed --> rejected: reject_decision_batch with a reason (release: sent back)
    approved --> [*]
    rejected --> [*]
```

Caption: a batch's state is derived from its single decision row. An approval that the
executor refuses leaves the batch `proposed`, with no decision row written.

```mermaid
sequenceDiagram
    participant A as Proposer (personal token, kind role)
    participant P as Approver in Decisions queue (staff session)
    participant API as DecisionBatchViewSet
    participant S as decision_batches service
    participant X as kind service
    A->>API: POST decision-batches (kind, payload, evidence)
    API->>S: propose_decision_batch
    S-->>API: proposed batch (row and audit only)
    A->>API: POST approve (token caller)
    API-->>A: 403 human_approval_required
    P->>API: POST approve (staff session)
    API->>S: approve_decision_batch as the approver
    S->>X: run the kind's service as the approver
    X-->>S: result
    S-->>API: approved decision with result
```

Caption: the proposer's request ends at the proposal, and a token caller who tries to approve
gets a handoff. The batch is applied only by a separate approval request made by a person in
the staff session.

## Staff API, capabilities, and visibility

`DecisionBatchViewSet` in [`apps/api/resources/decision_batches.py`](../../apps/api/resources/decision_batches.py)
is registered as `decision-batches` under `/api/staff/decision-batches/`. It supports list,
retrieve, create (propose), and two actions, `approve` and `reject`.

- **Visibility.** `get_queryset` returns only the kinds the caller's roles may decide, so a
  reviewer does not see intake-label, supersede, or release batches. For `state=proposed`,
  a release the caller asked for is hidden, because nobody answers their own request; a
  caller who may not approve releases sees no release requests in that queue. The `state`
  filter accepts `proposed`, `approved`, or `rejected`, and `request` filters by case number.
- **Token callers.** `approve` and `reject` return `human_only_handoff` for a token caller
  instead of acting: a 403 with the code `human_approval_required` and the capability id.
  The capability rows in [`apps/api/capabilities.py`](../../apps/api/capabilities.py)
  are `decision_batches.list`, `decision_batches.retrieve`, `decision_batches.propose`
  (risk `low`, with `accountable_human_actor`, and described as covering a prepared release
  package too), `decision_batches.approve` (`human_only`, risk `high`), and
  `decision_batches.reject` (`human_only`, risk `moderate`).
- **Errors.** `DjangoValidationError` maps to 400 and `PermissionDenied` to 403.

## MCP tools (hosted endpoint only)

The hosted [MCP server](../integrations/mcp.md) exposes five gated draft or proposal tools.
`psd_prr_decision_batch_propose` is one of them; the others draft or propose other work. The
two tools for this surface are `psd_prr_decision_batch_get`, which reads one batch by id or
lists batches by `request_number` and `state`, and `psd_prr_decision_batch_propose`, which
stores a proposal with a payload for the chosen kind. Its `kind` parameter accepts only
`review`, `supersede`, `scope_and_collect`, `redaction_group`, and `intake_label`, so a
release is proposed only through the staff API. Proposing requires an attributed personal
token. The propose tool's result says the proposal is not applied and that a person must
decide it. No MCP tool approves or rejects a batch. The propose tool's docstring repeats the
payload shape that `apps/records/decision_batches.py` validates, so the two must change together.

## Staff UI

`frontend/src/pages/Decisions.tsx` is the Decisions queue at `/decisions`. `frontend/src/nav.ts`
lists `/decisions` among the linked routes, not the menu, limited to `records_officer` and
`reviewer`, so it is reached from Today (which counts the decisions waiting) or from a release
approval screen. Each batch shows its evidence, its records by filename, and the approve and
reject actions. Approve takes no reason; Reject requires a reason of at least 10 characters.
For a release the reject action reads "Send back", and the card names the release and the
person who asked. A `KIND_TABS` map links each kind to the case tab that holds its evidence.
See [staff frontend](../architecture/staff-frontend.md).

A batch is the bulk action that staff UI rule 6 requires for repeated work: the person decides
the whole set with one Approve (or one Reject with a reason), and the queue does not ask for a
draft step per record. Approval of a batch is therefore one decision over its records, made by
the person, not a proposer's step.

## Invariants

- **Proposals are append-only.** `DecisionBatch` and `DecisionBatchDecision` use the
  append-only model mixin, and the decision is a one-to-one row, so a batch has at most one decision.
- **A batch is decided once.** `_undecided` and the locked `_decide` both refuse a second decision.
- **Approval is the approver's act.** The executor runs as the approving person, so that
  service's own rules still apply: role checks, the redaction batch rules for
  `redaction_group` (the sampled check decided by a reviewer), required reasons, and the
  unchanged-package check for a release.
- **Role gates apply at both steps.** The proposer and the approver each need the kind's role.
  A token caller may propose, but it cannot approve.
- **Nobody answers their own release.** The officer who asked cannot approve it, and an
  approver must be a named release approver when names are configured.
- **The approval guard is at the API boundary.** The approve and reject routes return the
  human-only handoff for any token-authenticated caller, and the capability catalog marks
  both actions `human_only`. The service accepts any actor holding the kind's role (and the
  release rules), so a change to those routes must keep the handoff in place.
- **Only state-changing intake labels.** `duplicate_of` and `non_request` are the only labels
  that can be proposed. Other labels are recorded as intake feedback instead.
- **No requester mail from a batch.** The intake-label executors send no requester correspondence (rule 6).
  A release approval sends nothing; the requester's notice goes out only when the officer who
  asked releases the approved package.

Each kind is a thin proposal over a service owned by another page. The owning rules stay
there: bulk review in [record review](record-review-and-handling.md), collection, scope,
and supersession in [collection and Vault](collection-and-vault.md), merge and closure in
[requests](requests.md), and the package and its release in
[installments and release](installments-and-release.md). A batch adds the proposal, the
approver's role check, and the audit trail around them.

## Where to start and what to test

- Change a kind's payload or gate: `_KIND_ROLES`, the `_validate_*` function for that kind,
  and its branch in `_execute`. Then update the MCP propose docstring and `Literal`, and the
  capability row. A release change also belongs in `apps/records/release_approvals.py`.
- Change the approval mechanics: `approve_decision_batch`, `_decide`, `_undecided`, and
  `reject_decision_batch`.
- Focused tests in `apps/records/tests/test_decision_batches.py`:
  `test_a_proposal_records_kind_items_proposer_and_evidence`,
  `test_proposals_and_decisions_are_append_only`,
  `test_a_batch_is_decided_once`, `test_a_refused_service_records_no_decision`,
  `test_the_approver_must_hold_the_kind_role`, `test_approving_a_scope_and_collect_batch_starts_the_collection`,
  `test_approving_a_duplicate_label_merges_the_cases`,
  `test_an_intake_label_without_a_state_change_is_refused`,
  `test_approving_a_redaction_group_opens_its_sampled_qa_batch`,
  `test_a_token_caller_proposes_and_reads_but_cannot_decide`.
- Release tests in `apps/records/tests/test_release_approvals.py`, including
  `test_asking_emails_the_other_officers_and_holds_the_package` and
  `test_approval_lets_the_asker_release_and_releases_nothing_itself`.
- MCP tests in `apps/api/tests/test_mcp_decision_batch_tools.py`:
  `test_proposing_needs_a_personal_token`, `test_a_proposal_posts_and_says_a_person_decides`,
  `test_a_proposal_result_drops_record_filenames`, `test_a_batch_read_drops_record_filenames`.
- Minimal validation: `PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_decision_batches --settings=config.test_settings`.
  For MCP changes add `apps.api.tests.test_mcp_decision_batch_tools`; for release changes add
  `apps.records.tests.test_release_approvals`.

Adding a new kind crosses several layers: the model choice, a validator, an executor branch,
a role entry, the Decisions UI labels and tabs, the MCP propose `Literal`, and the capability
wording. Treat that as a design change and read the service page the new kind would call first.
