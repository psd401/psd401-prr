---
type: Domain
title: Message Templates
description: Governed, district-editable wording for requester-facing correspondence - the two template families, the built-in file versions and managed draft-to-active versions, token and required-content rules, overridable guardrails, activation and rendering checks, counsel-review markers, the drift check, and the staff API and UI that manage them. Also covers the internal staff notification templates under templates/notifications/, which are operational rather than requester-facing.
tags: [domain, correspondence, templates, guardrails, configuration, versioning, notifications]
openwiki:
  roles: [domain, workflow]
  change_kinds: [lifecycle, template-wording, guardrail, public-api]
  source_paths: [apps/correspondence/automatic_templates.py, apps/correspondence/models.py, apps/correspondence/services.py, apps/correspondence/guardrails.py, apps/correspondence/rendering.py, apps/correspondence/management/commands/check_message_templates.py, apps/correspondence/branded_email.py, apps/records/notifications.py, apps/records/digest.py, apps/records/upload_invites.py, apps/records/throttles.py, apps/api/throttles.py, apps/api/resources/automatic_message_templates.py, apps/api/capabilities.py, templates/correspondence/, templates/notifications/, frontend/src/pages/MessageTemplates.tsx]
  symbols: [TEMPLATE_SPECS, MANAGED_TEMPLATE_KINDS, FREE_FORM_TEMPLATE_KINDS, NAMED_TEMPLATE_KINDS, TEMPLATES, AutomaticMessageTemplate, create_automatic_message_template_draft, activate_automatic_message_template, render_active, render_prefill, GuardrailOverrideRequired, AutomaticMessageTemplateViewSet, check_message_templates]
  test_paths: [apps/correspondence/tests/test_automatic_message_templates.py, apps/correspondence/tests/test_editable_templates.py, apps/correspondence/tests/test_acknowledgment_wording.py, apps/correspondence/tests/test_template_guardrails.py, apps/api/tests/test_automatic_message_templates.py, apps/records/tests/test_staff_notifications.py, apps/records/tests/test_collection_help.py]
  invariants: [An activated template version is immutable and is the only source for future managed drafts of its kind and name., Only the Records Officer may create, edit, or activate a template; a guardrail can be overridden only by a Records Officer or Application Admin with a reason of at least 15 characters., A template may not set request state and may not remove required tokens or phrases.]
  validation_commands: ["PYTHON_DOTENV_DISABLED=1 python manage.py test apps.correspondence.tests.test_automatic_message_templates apps.correspondence.tests.test_editable_templates --settings=config.test_settings"]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-28T08:16:23.949Z
sources:
  - id: openwiki-source-7186cedf8dd9a024723fe541
    resource: repo://apps/api/capabilities.py
  - id: openwiki-source-8ef220876f3ec8cf55cee065
    resource: repo://apps/api/identity.py
  - id: openwiki-source-b4758e66a0615fbedac73fe4
    resource: repo://apps/api/resources/automatic_message_templates.py
  - id: openwiki-source-ba3c81a46e6c8fd90f3636c8
    resource: repo://apps/api/resources/correspondence.py
  - id: openwiki-source-76d4c681484d9de90ef06d84
    resource: repo://apps/api/throttles.py
  - id: openwiki-source-b7e1cdd78dea32cba23fbcfb
    resource: repo://apps/correspondence/authorization.py
  - id: openwiki-source-2c43a2c439aa6e33f0390164
    resource: repo://apps/correspondence/automatic_templates.py
  - id: openwiki-source-9bb67768a44574e4b26408df
    resource: repo://apps/correspondence/branded_email.py
  - id: openwiki-source-be72b5a8c365c726d9de0f0e
    resource: repo://apps/correspondence/gmail_sync.py
  - id: openwiki-source-508373cfe1565dfe9216d856
    resource: repo://apps/correspondence/guardrails.py
  - id: openwiki-source-1edce3bb1a62243bc4287239
    resource: repo://apps/correspondence/management/commands/check_message_templates.py
  - id: openwiki-source-f3679b94c2c351a593899db1
    resource: repo://apps/correspondence/models.py
  - id: openwiki-source-59aafb1f6510e7e17ea2c224
    resource: repo://apps/correspondence/rendering.py
  - id: openwiki-source-682f11d617421566e93c2aa0
    resource: repo://apps/correspondence/services.py
  - id: openwiki-source-24293ef58c422e9d5e1148ec
    resource: repo://apps/correspondence/tests/test_acknowledgment_wording.py
  - id: openwiki-source-db52a0de85d4519cf9cdd290
    resource: repo://apps/correspondence/tests/test_inbound_mailbox_hardening.py
  - id: openwiki-source-7917d9cfae75a4e95c2b3375
    resource: repo://apps/correspondence/transport.py
  - id: openwiki-source-04f6d7a3e80b65fc7e991f0f
    resource: repo://apps/records/burned_redactions.py
  - id: openwiki-source-763e3df6e5bc8102980d976a
    resource: repo://apps/records/decision_batches.py
  - id: openwiki-source-e600c0c80189915494f64f7a
    resource: repo://apps/records/digest.py
  - id: openwiki-source-991c3302a730642b75f8f610
    resource: repo://apps/records/notifications.py
  - id: openwiki-source-5570dfd2796f7526cf7f7d54
    resource: repo://apps/records/tests/test_staff_notifications.py
  - id: openwiki-source-91f2e3389206a3ad6c4cacc3
    resource: repo://apps/records/throttles.py
  - id: openwiki-source-8503c991e44a667814449a41
    resource: repo://apps/records/upload_invites.py
  - id: openwiki-source-19b6737fb3f66d69df1214da
    resource: repo://apps/work_queue/triage_alerts.py
  - id: openwiki-source-115b2dad781e2a2c5b5a980d
    resource: repo://docs/architecture.md
  - id: openwiki-source-20e4cc183fa2cf5cc1d16302
    resource: repo://docs/correspondence.md
  - id: openwiki-source-af9b29dc5ddd891ba830c90e
    resource: repo://docs/roadmap-usability.md
  - id: openwiki-source-e1022ea555bcb34e45f817c7
    resource: repo://templates/correspondence/acknowledgment/v1.txt
  - id: openwiki-source-438d23ce881253fbdde31ebd
    resource: repo://templates/correspondence/acknowledgment/v2.txt
  - id: openwiki-source-8cb31cb8e3a4c17ac9890747
    resource: repo://templates/correspondence/installment_notice/v3.txt
  - id: openwiki-source-037f6728a47aab9110e6ee94
    resource: repo://templates/correspondence/scope_clarification/v1.txt
  - id: openwiki-source-62da197dc42375c52d2b31c9
    resource: repo://templates/notifications/api_credential_ceiling.txt
  - id: openwiki-source-079d2e133de867f9749c35ef
    resource: repo://templates/notifications/daily_digest.txt
  - id: openwiki-source-7150db348d28ed130261cf95
    resource: repo://templates/notifications/deadline.txt
  - id: openwiki-source-a41adfeb701f17f07c84769a
    resource: repo://templates/notifications/intake_surge.txt
  - id: openwiki-source-65a01238aeb98b55c48cc55c
    resource: repo://templates/notifications/release_approval_decided.txt
  - id: openwiki-source-d87f0767ef8c32bf40bae93a
    resource: repo://templates/notifications/release_approval_requested.txt
  - id: openwiki-source-73f2ed3f0a5297d7edf05e81
    resource: repo://templates/notifications/upload_invite.txt
generated: { by: "openwiki/0.9.0", at: "2026-12-28T08:16:23.949Z" }
---

# Message Templates

Message templates are the governed source text for requester-facing
correspondence. The district owns the wording it sends, and counsel reviews it. This
page covers how that wording is versioned, authored, activated, and checked. Delivery,
approval, and the send path are in [requester correspondence](correspondence.md).

A second, separate set of plain-text templates lives in `templates/notifications/`. They
are the bodies of internal staff alerts and a few mailbox-facing messages. They are not
requester correspondence, carry no statutory effect, and are not versioned or
activated through the managed-template lifecycle. They are described in
[Internal staff notification templates](#internal-staff-notification-templates) below.

## Two families

`apps/correspondence/automatic_templates.py` defines one `TemplateSpec` per editable
kind, and every kind falls into one of two families:

- **Structured kinds** (`MANAGED_TEMPLATE_KINDS`, every kind whose spec has a
  `builtin_version`) have a source-controlled built-in version. The built-in is the
  fallback. An activated managed version replaces it for future drafts of that kind.
  Managed text is rendered token-only, so structural parts such as search-step lists and
  conditional paragraphs arrive as pre-rendered tokens, not template logic. The built-in
  fallback file is the one exception: it is rendered through Django's template engine (see
  Versioning), while the token-only default derived from that file is what validation and the
  editor use.
- **Free-form kinds** (`FREE_FORM_TEMPLATE_KINDS`: general, responsive-records notice,
  closure, and denial) stay human-authored. Their template is a drafting starting point
  through `render_prefill`. It never becomes the legal snapshot.

The module docstring states the rule that governs both: editability never relaxes a legal
guarantee. `required_tokens` keeps mandatory content (request number, revised date, download
link, search evidence) from being edited away, `required_phrases` keeps mandatory
statutory language present, and no template may set request state.

## Versioning

There are two kinds of version, and each records itself differently in a correspondence
snapshot.

**Built-in versions are source files.** Each structured kind's default lives at
`templates/correspondence/<identifier>/v<n>.txt`. `apps/correspondence/rendering.py` keeps
an allowlist, `TEMPLATES`, of `(identifier, version)` pairs that map to those files, and
`render_versioned_template` renders only pairs in that allowlist. Changing legal language
means adding a new `v<n+1>.txt` and registering it, not rewriting the text an existing
approved snapshot already used. Superseded versions stay allowlisted so historical content
can be reproduced explicitly. A snapshot built from a built-in records the identifier and
the numeric version.

The registry currently holds 17 version files across 12 identifiers, one file for each
allowlisted pair. The built-in fallback for a structured kind is rendered from its file by
`render_versioned_template` through Django's template engine, so the file may keep template
logic such as conditionals and filters; the token-only default that `TEMPLATE_SPECS` derives
from the same file is a separate copy used for validation and editing. The
[requester correspondence](correspondence.md) registry table is out of date: it lists six
identifiers, omits `fee_estimate`, `interpretation_estimate`, `scope_clarification`,
`completion_closure`, `nonpayment_closure`, and `third_party_notice`, and shows
`no_records_closure` at version 1 although version 2 is registered. Treat `rendering.py` and
the `templates/correspondence/` directory as the authority.

The built-in `TemplateSpec` default is not retyped. `_builtin_default` derives the subject
and body from the version file at import time, after renaming each Django expression to its
safe token through `_TOKEN_RENAMES`. It fails closed if any template logic or any unmapped
field is left in the file, so a new field added to a source template cannot slip past until
send time.

**Managed versions are database rows.** `AutomaticMessageTemplate` stores each district
version with an integer `template_version` that counts per kind and name. The draft service
assigns it as one more than the current maximum, under a row lock. A snapshot built from an
activated row records `managed:<uuid>`, which pins the exact row that produced it.

Both are immutable once used. A built-in file is never edited in place to change wording
that a snapshot already depends on, and an activated managed row cannot change content (see
below).

## From template to draft

```mermaid
flowchart TD
    K["Structured kind and its identifier"] --> Q{"Active managed row for kind?"}
    Q -- "yes" --> M["render_source token-only with managed uuid"]
    Q -- "no" --> B["render_versioned_template from built-in file"]
    M --> R["RenderedMessage subject and body"]
    B --> R
    R --> D["Draft preview and approval freeze the snapshot"]
```

`render_active` chooses the source for a structured kind's draft: the activated managed row when
one exists, otherwise the built-in version file. Both paths return the same rendered message, and
the snapshot records `managed:<uuid>` or the built-in identifier and version.

## Storage and lifecycle

`AutomaticMessageTemplate` (`apps/correspondence/models.py`) stores each version with a kind,
an optional name, a `template_version`, and a `state` of `draft`, `active`, or `retired`.
Only `NAMED_TEMPLATE_KINDS` (currently `general` and `denial`) may hold several named starting
points. Every other kind is a single slot. A database check constraint
(`automatic_template_name_only_for_named_kinds`) rejects a name on any other kind, and names
compare without case, so "Fee reminder" and "FEE REMINDER" are one template.

```mermaid
stateDiagram-v2
    [*] --> draft: create_automatic_message_template_draft
    draft --> draft: edit_automatic_message_template_draft (revision check)
    draft --> active: activate_automatic_message_template
    active --> retired: a newer version of the same kind and name is activated
```

The diagram shows the lifecycle of one template row: drafts stay editable, and activating a
version retires the previous active row for the same kind and name.

Editing is allowed only while the row is a draft, and it requires the caller's
`expected_version` to match the row's `revision`. `activate_automatic_message_template`
requires an explicit confirmation, a current `expected_version`, and a reason of at least
ten characters. Within one transaction it retires the previous active row for the same kind
and name, then sets `activated_by` and `activated_at`. It writes the
`automatic_template.activated` audit event with the replaced template's id. A partial unique
index (`automatic_template_one_active_per_kind`) backs the rule, so two first-time activations
cannot both win; the loser receives the same reload message a stale revision gets.

The fields listed in `AutomaticMessageTemplate.IMMUTABLE_AFTER_ACTIVATION` (kind, name,
version, subject and body, change reason, creator, and guardrail overrides) cannot change after
activation. The overrides are part of the record of why this wording was allowed, so they are
frozen with it. The queryset's `update` and `bulk_update` enforce this too, because they bypass
`save()`, and `delete` is refused outright since versions are retained as legal evidence.
Old managed drafts keep their snapshot; new drafts use the active version.

## Token rules and syntax

`TemplateSpec` declares the allowed tokens (written `{{ name }}` in source), the required tokens,
the required values (tokens that must render non-empty), and the required phrases. Conditional
paragraphs are required in source but may legitimately render empty. `validate_template_syntax`
rejects unknown tokens and Django template syntax, since the renderer substitutes only plain
`{{ token }}` placeholders. Every subject must contain `{{ request_number }}`. `render_source`
and `render_active` produce the text used for a draft. A template can change wording but
cannot change request state. Status changes stay in [requests](requests.md).

## Guardrails warn, they do not silently refuse

`apps/correspondence/guardrails.py` turns a rule that a template trips into a
`GuardrailWarning` with a code, a message, and a stated consequence for the requester. The
checks in `template_guardrail_warnings` cover missing required tokens, a subject without the
request number, and missing required phrases. The design choice is in the module docstring:
an error that names a token is a puzzle, while a consequence ("requesters will not receive a
download link") is actionable.

- A template that trips a guardrail is refused with `GuardrailOverrideRequired` until an
  authorized actor confirms with a reason of at least `MINIMUM_OVERRIDE_REASON` (15)
  characters. The API returns this as HTTP 409 with `code` `guardrail_override_required` and
  `may_override` true, and the warnings are included so the screen can show them. The frontend
  `MessageTemplates.tsx` shows the prompt.
- `OVERRIDE_ROLES` (Records Officer and Application Admin) may override. Any other actor that
  reaches the guardrail policy gets `GuardrailNotOverridable`, code `guardrail_not_overridable`,
  and `may_override` false. In practice the template write services first require a current
  Records Officer identity (see the next section), and an Application Admin without the
  Records Officer role does not pass that check, so an override is made by a Records Officer.
- The acknowledged codes are stored on the version (`guardrail_overrides`) and the reason on
  the row (`guardrail_override_reason`). Both are written to the audit entry.
- A template that cannot render at all is not a guardrail. An unknown token or unbalanced
  syntax fails outright, and no reason makes it publishable.

## Who may write, and what activation rechecks

Creating, editing, and activating a template all call a current-human Records Officer check
(`_require_records_officer`) before anything else, and the check locks the identity and its
role memberships. Activation checks syntax only. Content guardrails were resolved when the
draft was written, by the same role, and the answer is stored on the row. Activation does not
ask again, so an officer does not re-justify a decision, and the stored override answer stays
the answer for that version.

Rendering has a separate, narrower check. `render_source` re-validates the stored source's
syntax and confirms every `required_values` token is non-empty, for both managed and built-in
text. It does not re-apply content guardrails. A version activated under an older spec that
now uses a token the spec no longer allows fails to render, and `_render_managed` re-raises
that as a message saying the active template no longer meets the current requirements and a
Records Officer must publish a corrected version. The message says nothing the officer typed
caused it.

## Drift check after a rule change

Activated rows are district data, validated once against the rules in force when they were
published. A later code change to a `TemplateSpec` can leave a stored row out of step with the
spec, and nothing in drafting notices until someone tries that letter. The
`check_message_templates` command (`apps/correspondence/management/commands/check_message_templates.py`)
reviews every non-draft template against the current spec. It reports a row as broken when the
current syntax rules reject it, or when a current guardrail warning is not among the codes the
row acknowledged. It prints a line per template, or `--json` output, and raises `CommandError`
when anything is broken. Delivery is not blocked, because a published template always renders.
The command is therefore a review queue. Run it after any edit to a `TemplateSpec`, and against
production after a deploy that touches one. A guardrail an officer knowingly published past is
not reported as drift. The behavior is pinned by
`test_the_check_command_surfaces_the_drift_for_review` and
`test_an_acknowledged_guardrail_is_not_reported_as_drift` in
`apps/correspondence/tests/test_acknowledgment_wording.py`.

## Counsel review markers

The district's counsel reviews the wording. The repository records that review requirement in
two places:

- `docs/architecture.md` lists `templates/correspondence/` as carrying COUNSEL REVIEW REQUIRED
  markers, and `docs/roadmap-usability.md` says that every new template in its correspondence-kinds
  phase carries the marker. In the built-in files the marker is a sentence in the file's leading
  `{# ... #}` comment saying counsel review is required before production use. The exact wording
  varies slightly between files. Fifteen of the seventeen version files carry it.
  `installment_notice` v2 and v3 do not, so the marker is a convention for the template files, not
  a guarantee the code enforces.
- Activation does not record a counsel review. `AutomaticMessageTemplate` has no counsel-review
  field, and the activation path asks for a Records Officer confirmation and a reason. Nothing in
  the application confirms that review happened. [Estimates](estimates.md) records the same
  precondition for the interpretation and scope letters.

Read the marker as a gate that a person must clear before the wording is sent to a requester. A
marked template's wording is not cleared for sending until counsel has reviewed it, and that
clearance happens outside the application. Keep any COUNSEL REVIEW REQUIRED marker when you edit
or add a template. Do not treat an activated district version as counsel-approved on the strength
of the application alone.

## Internal staff notification templates

The files in `templates/notifications/` back the internal alerts that `apps/records/notifications.py`
sends to the records team, facilities, and supervisors. They are operational messages on a
separate path from requester `Correspondence`. They never change request state, and they share
only the Gmail transport with requester mail. Background scheduling and retry are described in
[background jobs](../architecture/background-jobs.md).

Unlike the correspondence templates, these files have no `TEMPLATES` registry entry, no allowed or
required token list, no version or activation lifecycle, and no counsel-review marker. Each one is a
Django template rendered with `render_to_string` in `build_notification` against a context that the
calling notify function assembles. Editing a file changes the next message of that kind. Values
such as `request_description` are rendered with Django's default autoescaping, because most of these
files do not wrap their body in `{% autoescape off %}`. The plain-text part can therefore show
escaped characters such as `&#x27;`. Four files disable autoescaping with `{% autoescape off %}`: `daily_digest.txt`, `upload_invite.txt`, `release_approval_requested.txt`, and `release_approval_decided.txt`. The other files keep Django's default autoescaping.

| Signal type or caller | Template | When it is sent |
|---|---|---|
| `deadline.warning`, `deadline.critical` | `deadline.txt` | Statutory response deadline watchdog, by alert level |
| `estimate.approaching`, `estimate.overdue` | `estimate.txt` | Estimate due-date watchdog |
| `request.stalled` | `stalled.txt` | Request with no substantive activity for the stall threshold |
| `footage.manual_hold_required` | `footage_manual_hold.txt` | Immediate, urgent: footage must be bookmarked by hand |
| `footage.hold_scope_narrowed` | `footage_scope_narrowed.txt` | Immediate, urgent: automatic hold is narrower than the request |
| `footage.hold_complete` | `footage_hold_complete.txt` | Footage hold finished, complete or partial |
| `footage.adequate_search_review_queued` | `footage_adequate_search.txt` | Human adequate-search review required |
| `intake.auto_applied` | `intake_auto_applied.txt` | The system closed a case as spam or not a request |
| `correspondence.delivery_effects_failed` | `delivery_effects_failed.txt` | Immediate, urgent: a delivered letter's legal effect was not applied |
| `collection.task_created` | `collection_task.txt` | A collection task was created for a custodian or the records team |
| `collection.upload_invite` | `upload_invite.txt` | Upload invitation sent to an outside invitee; see below |
| `staff.daily_digest` | `daily_digest.txt` | Weekday morning summary; its `digest_text` is built by `apps/records/digest.py` |
| `intake.surge` | `intake_surge.txt` | Public intake global throttle, once per window |
| `api.credential_ceiling` | `api_credential_ceiling.txt` | Staff API per-account throttle, once per window |
| `record.redaction_not_black` | `redaction_not_black.txt` | Mailbox-level, immediate: a redacted file is not fully black and needs a person to check it (`apps/records/burned_redactions.py`) |
| `release.approval_requested` | `release_approval_requested.txt` | A release package was proposed; sent to its approvers on commit |
| `release.approval_decided` | `release_approval_decided.txt` | The officer who proposed a release package is told it was approved or sent back |
| Inbound mailbox alerts | `inbound_message_quarantined.txt`, `inbound_message_failed.txt`, `inbound_messages_recovered.txt`, `inbound_triage_waiting.txt` | Mailbox-level alerts from the Gmail sync and triage code, not one case. The quarantine notice is not deliverable as the code stands; see below |

Mailbox-level alerts (surge, credential ceiling, inbound, redaction) use `MAILBOX_ALERT_TARGET` in place of a
request number, and their context adds an `inbox_url`. Case-bound alerts add the request number,
received date, description, and a staff `status_url` built from `PORTAL_BASE_URL`.

Each payload carries a fingerprint: a SHA-256 over the signal type, request id, recipients, and a
caller-supplied `condition_key`. `enqueue_staff_notification` claims that fingerprint in the cache
for `PRR_STAFF_NOTIFICATION_SUPPRESSION_SECONDS`. An unchanged alert for the same condition is
suppressed, so a repeating watchdog does not resend it. A caller that changes what the alert says
must also change its `condition_key`, or the new alert is deduplicated away. The manual-hold
condition key includes a hash of the instructions for this reason.

When `PRR_STAFF_DAILY_DIGEST_ENABLED` is on, the routine signals in `DIGEST_SIGNALS` (deadline
warning and critical, estimate overdue and approaching, stalled request, and inbound triage waiting)
are not sent one by one. Each is audited as `staff_notification.digested` and returned without sending,
and the same facts go into the morning summary. Footage, collection, and failure alerts are never
digested and still send immediately.

Assembly and delivery. `build_notification` renders the plain-text body. The Gmail message then adds
an HTML alternative. A caller may pass a finished `html_body`, as `upload_invite` and the digest do.
Otherwise `apps/correspondence/branded_email.py` derives the HTML from the text, using the same
district shell that requester correspondence transport uses. The text remains the message of record,
and the HTML cannot say more than the text. Before Gmail is called, the notification is blocked
when `PRR_STAFF_NOTIFICATIONS_ENABLED` or `PRR_GMAIL_ENABLED` is off, and in a non-production
environment it is blocked unless every recipient is in `PRR_CORRESPONDENCE_DEV_RECIPIENT_ALLOWLIST`.
Blocking is audited. When the block is found at delivery time, the dedupe marker is released too, so a later
attempt is not suppressed.

Delivery is either immediate or queued. A caller that passes `immediate=True` (for example the footage hold alerts, delivery-effect
failures, urgent collection tasks, upload invitations, and the mailbox surge and credential alerts) sends inside the
calling request.
If Gmail is unavailable there, the payload is queued for `deliver_staff_notification`, a Celery task that retries
Gmail failures up to five times with a countdown of 60 seconds doubled per attempt, capped at 900 seconds. After the
last retry it records `staff_notification.failed`. A non-Gmail internal fault is recorded as a failure instead of
being raised.

One signal does not reach staff as the code stands. `apps/correspondence/gmail_sync.py` raises
`inbound.message_quarantined` through `notify_inbound_mailbox`, but that name is missing from `SIGNAL_TYPES`.
`build_notification` therefore raises, `enqueue_staff_notification` logs a warning and returns false, and no
quarantine notice is sent, so `inbound_message_quarantined.txt` is unused until the signal is registered. The
inbound hardening tests patch the notify call and do not exercise this path.

The upload invitation is the one kind addressed to someone outside the staff. `apps/records/upload_invites.py`
sends it to the invitee's own address through this staff path, immediately, and with a custom HTML
body. Its text is therefore requester-facing wording, even though it has no counsel marker and sits
outside the correspondence template registry. The text tells the invitee the link works only for the
invited address and asks them not to delete, edit, or forward the records they were asked for.

## Staff API and UI

`AutomaticMessageTemplateViewSet` (`apps/api/resources/automatic_message_templates.py`) mounts at
`/api/staff/automatic-message-templates/`. Workflow staff roles may list, retrieve, and preview.
Only the Records Officer may create, update, or activate. The list response gives, for each
kind, its label, group, authoring mode, allowed and required tokens, the active version or the
built-in default, named starting points, drafts, and retired history. Preview renders the
stored source against a PII-free sample context through `render_source`, and it does not apply
guardrails. The capabilities in `apps/api/capabilities.py`
(`automatic_message_templates.list`, `.create`, `.update`, `.preview`, `.activate`) mark create,
update, and activate as `human_confirmation` actions, so an agent cannot publish wording on its
own (see [agent parity](../architecture/agent-parity.md)).

Compose offers a free-form starting point through
`GET /api/staff/correspondence/template-prefill/`, which calls `render_prefill` with an optional
template name. The result is a suggestion. The officer remains the author of record, and the
snapshot is built from what the officer submits. Structured kinds cannot be prefilled this way.

The staff screen is `frontend/src/pages/MessageTemplates.tsx`, served at
`/configuration/message-templates`. Request detail links to it.

## Change navigation

- Start at `apps/correspondence/automatic_templates.py` for a token, phrase, or kind rule
  (`TEMPLATE_SPECS`, `template_spec`, `validate_template_syntax`, `template_guardrail_warnings`,
  `render_active`, `render_prefill`).
- Start at `apps/correspondence/services.py` for lifecycle behavior
  (`create_automatic_message_template_draft`, `edit_automatic_message_template_draft`,
  `activate_automatic_message_template`).
- Start at `apps/correspondence/guardrails.py` for override policy. Do not add a bypass to
  `resolve`.
- Start at `templates/notifications/` for internal staff alert wording. Build the context in
  `apps/records/notifications.py` (`enqueue_staff_notification`, `build_notification`), and
  check the signal type's caller before changing a `condition_key`. Focused tests are in
  `apps/records/tests/test_staff_notifications.py`.
- Start at `templates/correspondence/<identifier>/` for built-in wording. Add a new version
  file and register it in `TEMPLATES` rather than editing a version that snapshots depend on.
- Focused tests: `test_active_version_renders_new_acknowledgments_and_old_drafts_stay_stable`,
  `test_activated_template_content_cannot_be_edited`, and `test_several_named_general_templates_stay_active_together`
  in `apps/correspondence/tests/test_automatic_message_templates.py`; `test_removing_a_required_token_warns_with_its_consequence`
  and `test_unknown_token_is_rejected_per_kind` in `apps/correspondence/tests/test_editable_templates.py`;
  override policy in `apps/correspondence/tests/test_template_guardrails.py`; API behavior in
  `apps/api/tests/test_automatic_message_templates.py`.
- Minimal validation: the `PYTHON_DOTENV_DISABLED=1 python manage.py test ... --settings=config.test_settings`
  command in this page's front matter. Add `apps.correspondence.tests.test_acknowledgment_wording` when
  a `TemplateSpec` changes, and run `check_message_templates` against the environment's data.
- Out of scope for routine template edits: `templates/correspondence/<identifier>/v<n>.txt` files are
  the built-in defaults, read into `TEMPLATE_SPECS` at import and rendered for drafts with no active
  managed version. Changing an existing file changes future built-in drafts and the derived spec, but
  it does not change an activated district version, which is stored in the database. The registry is
  described in [requester correspondence](correspondence.md), whose registry table is out of
  date, so check `apps/correspondence/rendering.py` for the current entries.
