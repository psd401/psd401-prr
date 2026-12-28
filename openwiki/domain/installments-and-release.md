---
type: Domain Concept
title: Installments and Release
description: How a PRR case's responsive records are grouped into requester installments, packaged with an exemption log, optionally held for another Records Officer's approval, fee-gated, released behind an expiring requester link, and announced by notice. Covers membership rules, the one-step "Build package" action, the release approval gate and reopening a package, the release-and-send action, revocation, optional access codes, the requester download pages, and the staff Installments screen.
tags: [domain, public-records, release, installments, release-approval, requester-delivery, staff-ui]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-28T08:16:23.949Z
sources:
  - id: openwiki-source-7186cedf8dd9a024723fe541
    resource: repo://apps/api/capabilities.py
  - id: openwiki-source-7efdb9e2f96e6e99985ca1d1
    resource: repo://apps/api/resources/records_misc.py
  - id: openwiki-source-e73f4e4fd07287b2307be245
    resource: repo://apps/api/resources/requests.py
  - id: openwiki-source-e64a6fa5c900a6dc9bacea2b
    resource: repo://apps/configuration/registry.py
  - id: openwiki-source-763e3df6e5bc8102980d976a
    resource: repo://apps/records/decision_batches.py
  - id: openwiki-source-6f43a274fe7cc9d633a5e738
    resource: repo://apps/records/exemption_logs.py
  - id: openwiki-source-3e39676975e3cadac586b48c
    resource: repo://apps/records/installments.py
  - id: openwiki-source-852c95854b1a353a4176cbe4
    resource: repo://apps/records/models.py
  - id: openwiki-source-9b93360d133b764caeadad6b
    resource: repo://apps/records/production.py
  - id: openwiki-source-89566623646e0bb8da9d09d6
    resource: repo://apps/records/release_approvals.py
  - id: openwiki-source-6b8c3ba108225314f8e7be98
    resource: repo://apps/records/release_package.py
  - id: openwiki-source-1eb289ef94aee5ab87d552bc
    resource: repo://apps/records/requester_downloads.py
  - id: openwiki-source-6e5cc5c998d16614ca557fc4
    resource: repo://apps/records/scanned_records.py
  - id: openwiki-source-1b26ba8605363c5ec7a56d81
    resource: repo://apps/records/tests/test_release_approvals.py
  - id: openwiki-source-1612a5a12c539fd5aa06ef6e
    resource: repo://frontend/src/case/CaseWorkspace.tsx
  - id: openwiki-source-0f2dfae581c26ad8b6a7d48b
    resource: repo://frontend/src/case/releaseApproval.ts
  - id: openwiki-source-76d5e1dcdc47b8ea31906933
    resource: repo://frontend/src/case/ReleaseApproval.tsx
  - id: openwiki-source-e0df8dd4fc7201a0d5ac735f
    resource: repo://frontend/src/pages/Installments.test.tsx
  - id: openwiki-source-baa78f487919eaae389b7149
    resource: repo://frontend/src/pages/Installments.tsx
  - id: openwiki-source-d3ae241ab76865241ce851d9
    resource: repo://frontend/src/pages/ReleaseApproval.test.tsx
generated: { by: "openwiki/0.9.0", at: "2026-12-28T08:16:23.949Z" }
---

# Installments and Release

An **installment** is the unit in which a Public Records Act request is delivered to a
requester. It is a numbered batch of release-ready record items from one request, packaged
into one ZIP, released behind a scoped and expiring link, and announced by a notice. Before
the first release, an officer may ask another Records Officer to approve the exact package
(see [release approval](#release-approval)). The legal rules are not stored in this page: the
deadline, exemption, and notice-content rules live in [compliance](compliance.md), and the
requester notice contract lives in [correspondence](correspondence.md). This page explains how
the installment lifecycle enforces them. The installment production rule rests on RCW 42.56.080,
and the exemption and withholding log that accompanies a package is generated under
RCW 42.56.210(3).

## Lifecycle

Each stage is a separate action with its own guard. Membership moves only while no package is
prepared; packaging freezes the contents until the package is reopened; release is the only
step that makes bytes reachable by the requester.

```mermaid
stateDiagram-v2
    [*] --> Open: create_installment (Records Officer)
    Open --> Open: set_installment_items (no package yet)
    Open --> Packaged: prepare_installment (deposit gate clear, exemption log if withheld)
    Packaged --> Open: reopen_package (never released, no fee assessed)
    Packaged --> Packaged: release approval asked, approved, or sent back
    Packaged --> Released: release_installment (approval given if asked, fee paid, package verified)
    Released --> Released: release_installment again (renews an expired link)
    Released --> Revoked: revoke_installment (reason recorded)
    Revoked --> [*]
```

Caption: the installment lifecycle; membership changes stop at packaging and resume only if a
prepared, unreleased package is reopened. A revoked installment never returns to Released.

- **Create** (`create_installment`, `apps/records/installments.py`) takes selected record
  items. Each must be release-ready, belong to the same request, and not already sit in a
  live installment. A closed request cannot open an installment. The size cap is read once
  from the `PRR_INSTALLMENT_MAX_ITEMS` setting.
- **Membership** (`set_installment_items`) replaces the full set in one action, and only
  while no package has been prepared and the installment is unreleased. Revoking an
  installment frees its records so they can be packaged into a replacement.
- **What may be selected.** Only release-ready items qualify. An item must be reviewed by a
  named reviewer and be in a responsive or withheld state, and any active redaction must
  have a rendered redacted artifact. No second review is required: the second-review
  requirement was retired on 2026-12-15 and nothing gates on it any longer. The SQL filter in
  `release_ready_record_items` mirrors the packaging rules in `production.py`. Those rules
  are the authority. Only scanned, reviewed items are releasable: record bytes reach that set only through the scanned path, where a file is
  written to quarantine, ClamAV gives a verdict on the exact bytes, and only a clean file is
  copied to an immutable `records/` key before its row exists (`apps/records/scanned_records.py`;
  see [object storage and scanning](../architecture/object-storage-and-scanning.md)).
  A `RecordItem` therefore never points at unscanned bytes.
- **Exemption log** (`apps/records/exemption_logs.py`, `generate_exemption_log`) is required
  before packaging when an installment holds withheld or redacted items. It is a generated,
  immutable PDF keyed to the installment's manifest. If the manifest changes afterward, the
  installment must be recreated.
- **Prepare** (`apps/records/production.py`, `prepare_installment`) builds the ZIP. It uses
  each record's approved artifact (the original, or the redacted copy when one exists), a
  manifest, and the exemption log. It records the package SHA-256, size, manifest hash,
  preparer, and time. A repeat on an unchanged installment returns the existing package;
  a changed one is refused.
- **Reopen** (`reopen_package`, `apps/records/release_approvals.py`) undoes a prepared package
  that was never released, so its records can be corrected. It clears the package and
  exemption-log fields on the installment, leaves the stored objects in place under their
  recorded digests, and is audited with the digests it dropped. The refusal rules are in
  [release approval](#release-approval) and [the invariants](#invariants).
- **Release** (`release_installment`, `apps/records/production.py`) requires a verified
  package, a paid fee when one is assessed, an open request, and, on a first release, any
  approval that was asked for on this package. The one exception to the open-request rule is
  renewing an expired link on a case closed as fulfilled, which re-offers records already
  released (the CIO, 2026-12-07). It re-checks the package against the current legal evidence
  before it activates anything. The deposit gate is checked only on the first release. It sets
  a fresh `download_token` and a `download_expires_at`. Releasing an already-released
  installment does not re-deliver records. While the link is still live, a repeat returns the
  same link. Once it has expired, a renewal issues a new token and a new expiry, and only the
  notice-release path (`release_installment_with_notice`) may do that. A direct call on an
  expired link is refused.
- **Notice** (`release_installment_with_notice`) drafts an `installment_notice` correspondence
  in the same transaction as the release. An existing notice with a different release
  snapshot blocks the call.
- **Revoke** (`revoke_installment`) withdraws requester access with a recorded reason. The
  artifact and audit trail stay in place, and a revoked installment can never be released
  again.

## The one-step package build

`build_release_package(request_number, *, actor)` in `apps/records/release_package.py` is the
Release stage's "1. Build package" step. The staff endpoint is
`POST /api/staff/requests/{number}/release-package/` (`RequestsViewSet.release_package` in
`apps/api/resources/requests.py`). It runs the create, exemption-log, and prepare stages above in
the order an officer used to click through them. It never releases or sends.

```mermaid
flowchart TD
    A["build_release_package"] --> B{"Closed request, open production deposit, or no ready records?"}
    B -->|"yes"| X["ReleasePackageBlocked: code and case tab that fixes it"]
    B -->|"no"| C{"Open unreleased installment?"}
    C -->|"no"| D["create_installment from ready records"]
    C -->|"yes"| E["finish it as the officer chose it"]
    D --> F{"Withheld or redacted items and no ready log?"}
    E --> F
    F -->|"yes"| G["generate_exemption_log"]
    F -->|"no"| H{"Package already prepared?"}
    G --> H
    H -->|"no"| I["prepare_installment"]
    H -->|"yes"| J["Return the installment"]
    I --> J
```

Caption: blockers are checked before any row is created. Each later stage is skipped when its
output already exists, which is why a repeated build does not duplicate the installment.

- **Blockers come first.** A closed request, a production deposit gate
  (`open_deposit_gate` with the production scope), or no release-ready record raises
  `ReleasePackageBlocked`. Each blocker carries a `code` and the case `tab` that fixes it:
  `overview`, `releases`, or `review`. The API returns HTTP 400 with `blocker: {code, tab}`.
- **An open installment is finished, not replaced.** The newest open installment is completed
  as chosen and gains no records. Ready records outside it stay unclaimed for the next package.
- **Exemption log.** Generated only when the installment has withheld or redacted items and no
  ready log exists (`generate_exemption_log`).
- **Preparation.** `prepare_installment` runs only when the package is not yet prepared.

The matching capability is `installments.build_package` in `apps/api/capabilities.py`. It is
`human_confirmation` and high risk, so an agent must not treat it as a release. Release and send
stay separate actions, described below.

## Release approval

Asking for approval is optional. A package nobody asked about releases as it always has. Once a
Records Officer asks for approval of a built package, that package cannot be released until
another Records Officer approves the exact package they were shown. The request and the answer
are a `DecisionBatch` of kind `release` and its append-only decision
([decision batches](decision-batches.md)). This module, `apps/records/release_approvals.py`,
owns what is specific to a release: who may answer, whether a package may go out, and reopening
a package that was sent back.

```mermaid
stateDiagram-v2
    [*] --> Waiting: officer asks for approval of a built package
    Waiting --> Approved: another Records Officer approves the package shown
    Waiting --> SentBack: another Records Officer sends it back with a reason
    Approved --> Outdated: the package or a record changes after approval
    Approved --> Released: first release (is_final matches the approval)
    SentBack --> Open: officer reopens, corrects, rebuilds, and asks again
    Outdated --> Waiting: officer asks again
```

Caption: approval states as `approval_state` reports them. Only `Approved` lets the first release
proceed; `Waiting`, `SentBack`, and `Outdated` each refuse it with a message that tells the
officer what to do next.

- **Who decides.** The answer belongs to a Records Officer other than the one who asked. The
  approvers are the addresses in `PRR_RELEASE_APPROVERS`, or every other Records Officer when
  that setting is empty. Asking is refused when nobody else could answer, so a package is never
  held with no one able to decide it.
- **What is decided.** Asking freezes the installment, its sequence, the `is_final` flag, the
  package manifest SHA-256, and the record item identifiers. The approver is shown that package.
  Approval fails if the package no longer matches the prepared manifest, or if a record in it
  changed after the request; the approver must then send it back. Approval releases and sends
  nothing. The officer who asked still presses the release action.
- **Final flag.** The approved `is_final` value binds the release. Releasing with the other value
  is refused, so the notice cannot announce a different installment than the one approved.
- **One open request at a time.** A package has at most one waiting or approved request. A
  request may not be made for a released or revoked package, or for one that is not built yet.
  The latest decision is the one that counts.
- **Sent back.** A package that was sent back cannot be released. The officer corrects it by
  reopening it (`reopen_package`), changing its contents, rebuilding it, and asking again.
- **Changed after approval.** An approved package whose manifest no longer matches is reported as
  outdated and needs a fresh approval before release.
- **Reopening.** `reopen_package` is refused while the package is waiting for approval, after it
  is released, or when a fee has been assessed at more than $0.00 or a payment recorded. A
  package with a $0.00 assessment may be reopened. The call clears the prepared package and
  exemption-log fields and writes an `installment.package_reopened` audit entry.
- **Notices.** Approvers are emailed when a request is made, and the officer who asked is told
  when it is decided.

On the staff screen, the approval appears under the package in the Release card. An officer who
may ask sees "Ask for approval first" (or "Ask for approval again" after a decision) and writes a
note and whether this is the final installment. While the request is waiting, the card shows who
it is waiting on and no release button; the row's action reads "Waiting for approval" or "Needs
approval" instead of "Release and send". An approver sees an "Approve or send back" link to the
decisions queue. Changing a package is not offered while its approval is waiting.

## The one-action release

`release_installment_and_send_notice` (`apps/records/installments.py`) is the Releases-tab
action, labelled "Release and send". The staff endpoint is `release-and-send` on
`InstallmentViewSet`; it returns HTTP 409 with `code: installment_notice_unsent` when the
release committed but the notice did not send. It runs release and notice drafting in one transaction, then approves and sends the
notice after that commits. If sending fails, the release stands. The code writes an
`installment.release_notice_unsent` audit entry and raises `InstallmentNoticeUnsent`, so the
caller can tell a release that happened with an unsent notice from one that never happened.
Pressing the action again once the cause is fixed sends the notice without re-releasing.

```mermaid
sequenceDiagram
    participant Officer as Records Officer
    participant API as InstallmentViewSet
    participant Inst as installments.py
    participant Prod as production.py
    participant Appr as release_approvals.py
    participant Corr as correspondence services
    Officer->>API: POST release-and-send action
    API->>Inst: release_installment_and_send_notice
    Inst->>Prod: release_installment_with_notice (one transaction)
    Prod->>Appr: require_release_approval (first release only)
    Prod->>Prod: release_installment (token, expiry, audit)
    Prod->>Corr: create_installment_notice_draft
    Inst->>Corr: approve_and_send (after commit)
    alt notice sent
        Inst-->>API: installment.released_and_sent audit
    else transport refused
        Inst-->>API: installment.release_notice_unsent, release stands
    end
```

Caption: the release-and-send path; the approval check runs before the release commits, and the
release commits before the notice is sent, so a transport failure leaves a released installment
with an unsent notice.

## Staff Installments screen

The staff screen is the Release tab of the case workspace: `frontend/src/case/CaseWorkspace.tsx`
mounts `Installments` for that tab, and `frontend/src/pages/Installments.tsx` implements it.
Its behavior is specified by `frontend/src/pages/Installments.test.tsx`, which is the source
for the description below. The approval card is `frontend/src/case/ReleaseApproval.tsx`, and its
state helper is `frontend/src/case/releaseApproval.ts`. For the shell around it, see
[staff frontend](../architecture/staff-frontend.md).

- **Ready list.** For one case, the screen reads the records that are release-ready and not
  yet in a live installment (the `release_ready` and `unreleased` filters), follows every
  page, and lets the officer select them into a new installment. The test selects 60 records
  across two pages and checks that all 60 identifiers are posted.
- **Role gating.** The "Release package" card, with its build, preview, approval, and release
  steps, and every installment dialog (preparation, exemption log, release, revocation, contents
  edits, and access codes) render only for a `records_officer` (`canPrepare` in `Installments.tsx`). A
  reviewer sees no preparation control.
- **Build package.** Step 1 posts to the request-level release-package endpoint. Afterward the
  screen previews the package: the records it contains, whether an exemption log is included,
  the package size, and any fee due. A server blocker is shown as an alert with a link
  "Go to <tab> to fix this" to the case tab that fixes it. When an open partial installment
  leaves ready records out, the screen says how many, and that a later build packages them.
- **Approval.** Once a package is built, an officer who may ask can request approval as
  described in [release approval](#release-approval). The release button is not offered while
  a requested approval is waiting, sent back, or outdated.
- **Change this package.** For a built package that is not waiting for approval, the officer can
  undo the preparation so the contents can be corrected (`reopen-package`).
- **Release and send.** The release dialog states that the link will expire and asks for
  confirmation. On success the screen shows the download link and that the notice has been
  sent. A 409 response with `installment_notice_unsent` is shown as a release that stands
  with its notice not sent, and the row is refreshed so that it offers "Revoke download" and
  no longer offers "Release and send".
- **Expired links.** An expired released installment offers "Reopen download" instead of
  "Revoke download". The reopen dialog pre-checks the final-installment box from the
  installment's recorded final flag and sends that flag with the new notice. While the
  download is still open, no reopen is offered.
- **Deposit hold.** An open production deposit gate replaces "Prepare package" with the
  deposit amount, and the officer records the deposit receipt from the same screen. Lifting a
  gate requires a reason of substantive length before its submit button enables.
- **Revocation and access codes.** The "Revoke download" button stays disabled until a
  reason is typed. The access-code dialog says the code must go to the requester in a
  separate message, and the screen never shows a stored code back. Edit contents disappears
  once a package is prepared.

## Fees and deposit gates

Installment fees are computed by `apps/records/fees.py`, not by this module.
`assess_installment_fee` and `record_fee_payment` write append-only `FeeAssessment` and
`FeePayment` rows that point at the installment. Two gates connect fees to delivery:

- `prepare_installment` calls `assert_deposit_gate_clear`, and so does the first release of an
  installment (not a renewal). An open production deposit gate therefore blocks production work
  and the first delivery.
- `release_installment` requires `fee_paid_at` when the installment carries a nonzero
  `fee_amount`. The requester download is also gated on that payment (`_is_released`).

The fee schedule, the waiver floor, the ten-percent deposit cap, and the unpaid-fee
watchdog are covered in [fees and deposits](fees-and-deposits.md).

## Requester download pages

Requesters reach a released installment through a token URL. Two routes in `config/urls.py`
serve it:

- `requests/<request_number>/installments/<sequence>/download/<token>/`
  (`InstallmentDownloadPageView`, `apps/records/requester_downloads.py`) explains the contents,
  expiry, and contact, and asks for an access code when one is set.
- `.../download/<token>/package/` (`InstallmentPackageView`) streams the ZIP.

The download page is a plain HTML document rendered by Django's template engine, not by
DRF. `InstallmentDownloadPageView` renders `templates/requester/installment_download.html`
for a usable installment. It renders `templates/requester/installment_unavailable.html` with
HTTP 404 and reason `missing` when the token, request number, or sequence does not resolve to
a released, paid installment (`_resolve`). It renders the same template with HTTP 410 for a
revoked or expired installment (`_unavailable_reason`). Both templates extend
`templates/requester/installment_base.html`.

A token that is malformed, unknown, unreleased, or unpaid is treated as missing and gets the
same response. A revoked or expired installment gets an explicit unavailable page. Before the
package is streamed, the bytes are read back and checked against the stored size and SHA-256.
A failed check is audited as `installment.download_blocked` and nothing is served.
Delivery is also bounded. Each link has a small number of concurrent download slots, and a request over that limit
gets HTTP 429 with a retry hint and no audit entry. A download is refused with HTTP 503 when the scratch disk lacks
room for the verified copy or when the stored object cannot be read; those refusals are audited as
`installment.download_blocked`.

When an access code is set, the package view reads it from a POST only. A plain GET gets the
form with HTTP 403 and records no rejection. A wrong code is audited as
`installment.download_code_rejected` and answered with the same form and HTTP 403, without
saying whether the code was wrong or never set. Codes are stored as hashes. Officers set
codes with a minimum length from `PRR_INSTALLMENT_ACCESS_CODE_MIN_LENGTH`, a 128-character
maximum, and a rejection for a single repeated or straight sequential run of characters.
Requester downloads are limited by three throttles defined in `apps/records/throttles.py`: a
per-address download throttle, and for code guesses a per-address and a per-installment
throttle. Those limits protect the guess surface and are not an authorization mechanism.

Possession of the token is the only authority on these pages. Staff authorization is not
involved, and the pages disclose nothing the token holder could not already infer.

## Data model

```mermaid
erDiagram
    PublicRecordsRequest ||--o{ Installment : "has, sequence per request"
    Installment }o--o{ RecordItem : "contains while open or released"
    Installment ||--o{ FeeAssessment : "revised append-only"
    Installment ||--o{ FeePayment : "recorded append-only"
    Installment ||--o{ DecisionBatch : "release approval request (payload installment_id)"
```

Caption: the installment data model; the release notice and the release approval refer to their
installment by draft or payload metadata rather than a foreign key.

The release notice is not a foreign key. It refers to the installment through its draft
metadata (`installment_id`), which the correspondence layer validates against the release
snapshot. A release approval request is a `DecisionBatch` whose payload carries the installment
identifier and the frozen package manifest digest.

`Installment` (`apps/records/models.py`) carries package fields (`package_storage_key`,
`package_sha256`, `package_size`, `package_manifest_sha256`, `package_prepared_at`),
exemption-log fields, release fields (`released_at`, `download_token`,
`download_expires_at`, `download_count`), fee fields (`fee_amount`, `fee_paid_at`), access-code
fields, and revocation fields. Database check constraints require each group to be complete
together: a package, a revocation, or an access code cannot be half set. Object keys follow
`productions/<request>/<installment>/` and `exemption-logs/<request>/<installment>/`
(`apps/records/storage.py`).

## Staff API and capabilities

`InstallmentViewSet` in `apps/api/resources/records_misc.py` exposes list, retrieve, create,
`set-items`, `assess-fee`, `record-payment`, `prepare`, `reopen-package`,
`generate-exemption-log`, `release`, `release-and-send`, `revoke`, `set-access-code`, and
`clear-access-code`. Each write action maps to an `installments.*` entry in the capability catalog
(`apps/api/capabilities.py`). Within that catalog, `installments.prepare`,
`installments.reopen_package` (moderate risk), `installments.build_package`,
`installments.generate_exemption_log`, `installments.release`, `installments.set_access_code`,
and `installments.clear_access_code` are `human_confirmation`, and
`installments.release_and_send` and `installments.revoke` are `human_only` and high risk. The
one-step build is the request-level `release-package` action described above. Asking for and
answering a release approval go through the decision-batch endpoints; answering is a human
decision in the staff application. The parity contract is in
[agent parity](../architecture/agent-parity.md).

## Invariants

- Only a current Records Officer may create, prepare, reopen, release, revoke, or set access
  codes. The one-step build uses the same authority check. A release approval is answered only
  by a Records Officer other than the one who asked.
- Membership changes only while no package is prepared. A prepared, unreleased package returns to
  that state only through a deliberate reopen, which is refused while an approval is waiting, after
  release, or once a fee has been assessed above $0.00 or paid. A record cannot sit in two live
  installments.
- When an approval was asked for, the first release happens only if that approval was given for
  the exact package now prepared, with the same final flag.
- The one-step build checks its blockers before it creates anything, and it never releases or
  sends a package.
- A package is verified before release and before any byte reaches a requester.
- A released installment cannot be re-released after revocation, and revocation never deletes
  the artifact or audit trail.
- The notice is drafted in the same transaction as the release. Delivery failure does not
  undo the release.
- Every release, revocation, access-code change, and download attempt on a resolved installment
  is audited. An unknown token and a plain GET on a code-protected page are not.
- Nothing here reads the FERPA identity verification row. See the open item under
  [current status and verification gaps](../quickstart.md#current-status-and-verification-gaps) in the quickstart.

## Change guidance

Start with `apps/records/installments.py` for membership, revocation, and access codes, with
`apps/records/production.py` for packaging and release, and with `apps/records/release_approvals.py`
for the approval gate and reopening. Change the requester side in
`apps/records/requester_downloads.py` and its URLs in `config/urls.py`. Change the staff screen
in `frontend/src/pages/Installments.tsx` and the approval card in `frontend/src/case/ReleaseApproval.tsx`,
and keep their behavior in step with `frontend/src/pages/Installments.test.tsx` and
`frontend/src/pages/ReleaseApproval.test.tsx`. Keep each new state-changing action audited, guarded
by `_require_current_records_officer`, and matched by a capability entry.

Focused tests:

- `apps/records/tests/test_installment_lifecycle.py`: create, membership, revoke, access codes,
  and the release-and-send path. Its `ReleasePathEndToEndTests` class runs the full flow, and
  `ReleaseAndSendEdgeTests` covers the unsent-notice case.
- `apps/records/tests/test_installment_production.py`: package contents and manifest, retries,
  and release renewal.
- `apps/records/tests/test_installment_downloads.py`: requester page and package delivery,
  including the integrity check.
- `apps/records/tests/test_release_package.py`: the one-step build. `BuildReleasePackageTests`
  covers the blockers and their tabs, reuse of an open package, and a withheld record getting
  its exemption log first. `BuildReleasePackageApiTests` covers the HTTP 400 blocker shape.
- `apps/records/tests/test_release_approvals.py`: asking and answering, named approvers, sent-back
  and outdated packages, reopening refusals, and the approval state the release tab reads.
- `apps/records/tests/test_fees.py` and `apps/records/tests/test_exemption_logs.py`: fee
  assessment and the exemption log.
- `apps/api/tests/test_records_misc.py` (`InstallmentApiTests`) and
  `apps/api/tests/test_agent_capabilities.py`: the API and capability contract.
- `frontend/src/pages/Installments.test.tsx`: the staff screen, including role gating, the
  build preview and blockers, the unsent-notice refresh, deposit holds, and expired-link reopen.
- `frontend/src/pages/ReleaseApproval.test.tsx`: the approval card, from asking through sent-back
  correction to the release that follows an approval.

Minimal validation:

```bash
PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_installment_lifecycle apps.records.tests.test_installment_production apps.records.tests.test_installment_downloads apps.records.tests.test_release_package apps.records.tests.test_release_approvals --settings=config.test_settings
```

The full `apps` suite is needed only when a change touches a shared symbol such as
`services.transition()` or the capability registry. See the
[quickstart](../quickstart.md#task-routing) for that rule.
