---
type: domain-concept
title: Public Intake and Upload Invitations
description: How public records requests enter the system through the anonymous write-only public form and the intake mailbox, how the canonical intake pipeline opens one legal request per submission, the trust and abuse controls that fail closed, and how staff upload invitations collect records from district staff members.
tags: [public-intake, records-requests, idempotency, abuse-prevention, email-intake, upload-invitations, malware-scanning, pii-minimization]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-28T08:16:23.949Z
sources:
  - id: openwiki-source-8037e2358a2c4f9b2c722a11
    resource: repo://AGENTS.md
  - id: openwiki-source-00ca77f306aacfaea18f724e
    resource: repo://apps/api/spa.py
  - id: openwiki-source-c24b50bee04f64ef88160586
    resource: repo://apps/api/tests/test_email_intake_redirect.py
  - id: openwiki-source-be72b5a8c365c726d9de0f0e
    resource: repo://apps/correspondence/gmail_sync.py
  - id: openwiki-source-f2ca2797d034fe8291f38ae7
    resource: repo://apps/records/attachments.py
  - id: openwiki-source-3a3d10ce8b2d2034059d53a6
    resource: repo://apps/records/email_intake.py
  - id: openwiki-source-980a5b2bd9e31a9ef9cb2584
    resource: repo://apps/records/intake_trust.py
  - id: openwiki-source-be3aaba2b7c353a5d67e3660
    resource: repo://apps/records/intake.py
  - id: openwiki-source-852c95854b1a353a4176cbe4
    resource: repo://apps/records/models.py
  - id: openwiki-source-140a7b3ae7a768547ff82649
    resource: repo://apps/records/public_serializers.py
  - id: openwiki-source-7716873e88a2e82da0a2d09f
    resource: repo://apps/records/public_tokens.py
  - id: openwiki-source-eda905ba524a1e5eb0c689a6
    resource: repo://apps/records/public_urls.py
  - id: openwiki-source-1d7dc8aea2105047a2b3f09c
    resource: repo://apps/records/public_views.py
  - id: openwiki-source-7c2bffbb4d4a6449f68c3b53
    resource: repo://apps/records/record_uploads.py
  - id: openwiki-source-fe6c5afe26a9289aec9f536b
    resource: repo://apps/records/tasks.py
  - id: openwiki-source-c819f754c6992857ed053017
    resource: repo://apps/records/tests/test_intake_trust.py
  - id: openwiki-source-0e01b138a9407a30a5648a20
    resource: repo://apps/records/tests/test_public_intake.py
  - id: openwiki-source-91f2e3389206a3ad6c4cacc3
    resource: repo://apps/records/throttles.py
  - id: openwiki-source-d4a6899bc4f42e486512e06e
    resource: repo://apps/records/upload_invite_views.py
  - id: openwiki-source-8503c991e44a667814449a41
    resource: repo://apps/records/upload_invites.py
generated: { by: "openwiki/0.9.0", at: "2026-12-28T08:16:23.949Z" }
---

# Public Intake and Upload Invitations

Public intake is the set of channels that turn a requester's message into a
public records request (PRR). It has two requester-originated channels, the
public request form and the intake mailbox, and one staff-originated channel,
the upload invitation, which asks a district staff member for records directly.
All requester-originated channels converge on one function,
`submit_intake`, so every legal request gets the same creation evidence, the
same statutory handling, and the same scan-gated attachment rules.

The controls on this page exist to protect four things: the statutory intake
channel from spam and flooding, requesters from having their personal
information collected or echoed beyond what the Public Records Act needs, the
district's legal record from duplicate or unattributed requests, and the
district's files from unscanned bytes. Where a control refuses something, it
refuses with a fixed, generic response and keeps the detail in logs or audit
rows. Nothing here is documented as a way around a control.

The rules this page depends on are in `AGENTS.md`: rule 5 (requester PII is
minimized, so no intake field may be required beyond what the Act needs), rule
6 (the submission receipt is the only automated requester-facing message on
intake), rule 11 (every integration fails closed and uses least privilege,
and the public endpoint is the sole anonymous operation), and rule 13 (a
case's matter kind decides which law it answers to, so intake and upload
invitations are public records requests only).

## Channels at a glance

| Channel | Entry point | Who starts it | Matter kind | Intake channel value |
|---|---|---|---|---|
| Public request form | `PublicIntakeView` at the public request API path | Anonymous requester | Public records request | `portal` |
| Intake mailbox | Gmail sync, then `email_intake` | Requester, or a forwarder on their behalf | Public records request | `email` |
| Officer-opened request from an email | `open_request_from_email` | A Records Officer, after reading the email | Public records request | `email` |
| Upload invitation | `upload_invites.create_invite` | A Records Officer, for one staff member | Attaches to an existing public records request | Not an intake channel |

`submit_intake` rejects any requester-originated channel whose matter kind is
not `public_records`. Only a named staff member can open a litigation pull or
a FERPA parent request, and neither the form nor the mailbox can declare one
(ADR 0004, enforced in `apps/records/intake.py`).

## The public request form

### Issuing the form

The public request page is served by the same SPA shell view as the staff
app. When the path is the request page, `apps/api/spa.py` attaches two cookies
and marks the response `no-store`. The CSRF cookie comes from the standard
Django decorator. The second cookie, `prr_public_intake`, is a signed token
(`apps/records/public_tokens.py`) that records when the form was issued and a
random nonce. It is `HttpOnly`, `SameSite=Strict`, scoped to the public
requests path, and lives for a configured maximum age.

### What the endpoint accepts

`PublicIntakeView` is the only anonymous write in the API. It has no read
method, so a `GET` on the endpoint returns 405 (test
`test_public_endpoint_exposes_no_read_method`). Its serializer requires only
two fields, `email` and `description`. Name, phone, mailing address, city,
state, postal code, and company are optional, and the serializer has no field
for purpose, reason, identity, or identity documents (test
`test_serializer_requires_only_email_and_description`). That shape is the
rule 5 control: the form cannot demand more identity than a response needs.

### Gates, in order

Each gate runs before the next, and a refusal creates no requester, request,
or receipt:

1. **Multipart size.** For multipart bodies, an upload handler inserted at the
   front of the handler list counts bytes as they arrive and stops oversized
   uploads before they are buffered. The response is 413.
2. **Honeypot.** A non-empty `website` field is a hidden decoy field. A request
   that fills it is rejected with the generic 400 body.
3. **Signed form token.** The cookie must be present, unexpired, correctly
   signed, and old enough. Missing, expired, invalid, and too-fast tokens are
   all rejected with the same 400 body. The reason is written only to the
   warning log.
4. **Field validation.** The serializer runs and raises a validation error on
   bad input.
5. **Attachment validation.** Every attachment is checked before legal intake
   begins (see [Attachments](#attachments-and-scan-gating)). A failure returns
   400 with the attachment message.
6. **Throttles.** The three rate controls below run as part of the view's
   throttle list. A refused requester sees a message that names the intake
   mailbox, so the refusal still leaves a lawful way in.

The three refusals with an identical body are a deliberate design point: a
probing client cannot tell which gate it failed, while operators still see
the reason in the log.

### Rate and abuse controls

The public view applies three atomic fixed-window throttles, each backed by
the shared cache:

- **Per address.** Counts each client address (the rightmost forwarded
  address when a proxy supplies one).
- **Per network.** Groups addresses into an IPv4 /24 or IPv6 /48, so that a
  sender with many neighbouring addresses shares one ceiling.
- **Overall.** A ceiling across all public intake. It never refuses a
  requester. When it trips, it sends one alert per window to the records team
  (`intake.surge` through the inbound-mailbox notification). This is a
  deliberate change: an earlier hard global ceiling let a small set of
  addresses close the statutory channel for everyone (security audit H3,
  2026-12-18).

The limits come from `PRR_PUBLIC_INTAKE_PER_IP_RATE`,
`PRR_PUBLIC_INTAKE_PER_NETWORK_RATE`, and `PRR_PUBLIC_INTAKE_GLOBAL_RATE`.

### Idempotent submission

A signed form is one submission. The view derives two digests:

- `token_sha256`, the SHA-256 of the form nonce, which identifies the form.
- `payload_sha256`, the SHA-256 of a canonical JSON form of the validated
  fields plus the attachment digest descriptors, sorted.

A `PublicIntakeSubmission` receipt is created under the form digest in its own
transaction, before any intake work. The receipt stores no requester data,
only the digests, the IP address, a state, and the request link.

| Situation for the same form | Response |
|---|---|
| First submission | 201 with the request number |
| Replay, same payload, receipt completed | 200 with the same request number, no new request |
| Same form, different payload | 409, "already submitted with different data" |
| Same form, receipt still processing | 409 with `Retry-After` |
| Receipt failed | 503, with the request number when one was linked |

A replay therefore cannot create a second legal request, and a changed
payload on a used form cannot silently replace the first one.

## Canonical intake pipeline

Both the form and the mailbox call `submit_intake` in
`apps/records/intake.py`. It creates the legal request and then runs every
side effect the request needs.

Inside one database transaction it:

- Creates a new `Requester` row for this request. Requester rows are never
  reused or edited, so an older request keeps the contact details it was
  submitted with.
- Creates the `PublicRecordsRequest`, using the supplied receipt time when the
  mailbox provides one. Naive timestamps are refused.
- For a FERPA parent matter, computes the access due date at creation. That
  calendar arithmetic does not use the business-day task.
- Runs the caller's `on_created` hook, which links the idempotency receipt to
  the new request, so the request, requester, and receipt link commit
  together.
- Writes the `request.created` audit row, with the integration source and the
  idempotency key, and schedules work-queue reconciliation for the request.

After the transaction commits, it:

- Starts the statutory response clock for public records requests only.
- Runs footage preservation triage and system routing.
- Persists the validated attachments into quarantine.
- Queues automatic title and intake-classification advisories. For channels
  that attach files afterwards, the request-intent proposal waits until the
  files exist.
- For the form and the mailbox, queues the non-statutory submission receipt.
  If outbound transport is disabled, that receipt is skipped and the intake
  still succeeds.

The submission receipt is the only automated message to the requester on the
intake path (rule 6). Everything else the requester sees is written by staff.

```mermaid
sequenceDiagram
    participant R as Requester browser
    participant W as Public intake view
    participant D as Records database
    participant P as Intake pipeline
    participant Q as Quarantine store
    participant S as Scan worker
    R->>W: GET request page
    W-->>R: CSRF cookie and signed form cookie, no-store
    R->>W: POST submission with CSRF header and form cookie
    W->>W: Honeypot, token age, field and file checks
    W->>D: Create processing receipt keyed by form digest
    W->>P: submit_intake with validated fields
    P->>D: Create requester and request, audit request.created
    P->>D: Link receipt to the new request
    P->>Q: Store attachments in quarantine and queue scan
    P->>P: Footage triage, system routing, statutory clock
    P-->>W: Request number
    W->>D: Mark receipt completed
    W-->>R: 201 with request number
    S->>Q: Scan each quarantined file
    S->>D: Promote clean file or delete infected file, record verdict
```

Caption: the public submission path from the form through the idempotency
receipt and intake pipeline to request creation, with attachments held in
quarantine until the scan worker records a verdict.

### Failure and recovery

If `submit_intake` raises after the receipt exists, the view marks the receipt
`failed` with the fixed error `intake_processing_failed`, and returns 503 with
the request number if the link was already made. The requester is not told
the internal cause. Staff recover a stale receipt with the
`recover_stale_intake` management command. The command takes an operator
identity and a reason, refuses a receipt that is not yet stale, requires an
extra confirmation when no request was linked, and writes a
`public.intake_recovered` audit row. The stale threshold comes from
`PRR_PUBLIC_INTAKE_PROCESSING_STALE_MINUTES`.

## Attachments and scan gating

Requester attachments are untrusted context, not records. `validate_attachments`
in `apps/records/attachments.py` checks, for each file:

- The file count is within `PRR_INTAKE_ATTACHMENT_MAX_COUNT`.
- The filename is a safe base name, without control characters, at most 255
  characters.
- The file is not empty and is within the per-file and combined limits
  (`PRR_INTAKE_ATTACHMENT_MAX_BYTES` and `PRR_INTAKE_ATTACHMENT_TOTAL_MAX_BYTES`).
- The declared type is on the allowed list, and the content matches that type
  (for example, the Office package structure and entry limits, or the text
  encoding checks).

The SHA-256 of each file is computed during validation. Limits are read once
per submission, so every file in a request is judged by the same numbers.

Persisting an attachment creates an `IntakeAttachment` row, not a
`RecordItem`, and that is deliberate: intake files describe what the requester
asked for, not records the district gathered in response (rule 11). The row
gets a storage key of the form `quarantine/intake/<request>/<attachment>`. The
requester's filename is never used in the key. The bytes are uploaded to the
private quarantine prefix and `scan_intake_attachment` is queued.

The scan worker streams each file through ClamAV and records one verdict:

- **Clean.** The bytes are promoted from quarantine to the private intake
  prefix, the status becomes `clean`, and an audit row is written.
- **Infected.** The bytes are deleted. The filename, digest, size, and verdict
  remain as an evidentiary record, and an audit row is written.
- **Scanner or storage outage.** The status becomes `error` with a generic
  detail, and the task retries with bounded exponential backoff. An outage
  never marks a file clean.

Until the verdict is clean, no staff download of the attachment is allowed,
and the requester-facing download path is not reachable. The storage side of
this model is described in
[Object Storage and Scanning](../architecture/object-storage-and-scanning.md).

## Intake trust labels

An automatic intake classification is advisory. `apps/records/intake_trust.py`
decides when a label may be applied without a person, and only two labels can
be:

- `spam`, governed by `PRR_TRUST_INTAKE_SPAM_MODE`.
- `non_request`, governed by `PRR_TRUST_INTAKE_NON_REQUEST_MODE`.

Each label has its own mode, and it applies automatically only when the mode
is `auto`. Both share the confidence floor `PRR_TRUST_INTAKE_AUTO_MIN_CONFIDENCE`.
Decided (the CIO, 2026-11-05). Every other label, including a merge, a
follow-up, or a new request, stays with an officer or an approved decision
batch.

`auto_apply_intake_label` applies a label only when all of these hold: the
run is an automatic, complete intake classification; it is the case's latest
such run; the case is still in the received state; no officer feedback or
earlier automatic application exists for the run; and the confidence is at or
above the floor. When those hold, it closes the case as non-request through
`services.auto_close_non_request` with no human actor. The closure note says
nothing was sent to the requester and that reopening the case undoes it. The
Records Officers receive a notice, and the intake card offers a one-click
reopen.

Any refusal inside the closure, such as a web-form case, an unresolved
delivery, or a case that has already moved on, writes nothing and returns
`None`. The advisory worker never fails because of this path, and the case
stays with a person.

## Email intake

Gmail sync in `apps/correspondence/gmail_sync.py` stores every inbound message
as an `InboundCorrespondenceReceipt`. When the mailbox has open cases,
the sync also calls `create_request_from_unmatched_email` in
`apps/records/email_intake.py`, which turns an eligible unmatched message into
a request. The automatic path is conservative, and a message is eligible only
when all of these hold:

- Parsing succeeded, the receipt is not quarantined, and the receipt is
  unmatched.
- The message is not a delivery status notification.
- The intake mailbox is the only envelope recipient.
- The body is not blank.
- The sender is exactly one valid address.
- The message is not automated: `Auto-Submitted` is absent or `no`,
  `Precedence` is not bulk, list, or junk, and there is no `List-Id` header.

The request opens under the sender, using `submit_intake` with channel
`email`, the receipt's idempotency key, and `prepare_intent=False`, because the
files are attached afterwards. The receipt is claimed by
`inbound.match_email_intake_receipt` inside the creation hook. If a concurrent
worker claimed it first, the function returns the request that worker created
and reattaches its files. It never creates a second one.

A forwarded message opens under the original sender and the original sent
date, but never later than the mailbox arrival time. The forwarder is recorded
in a `request.email_forward_attributed` audit row. Email attachments are
represented as `IntakeAttachment` rows linked to the correspondence attachment,
and their scan verdicts are mirrored from the correspondence side. The bytes
are not rescanned.

Two officer actions sit beside the automatic path:

- **Open a request from an email.** A Records Officer may open a request from
  an unfiled email, which skips the automatic gates. It requires a reason of
  at least ten characters and a matching receipt version, and it writes a
  `request.opened_from_email` audit row.
- **Move a message to an existing case.** When a follow-up arrived on a fresh
  thread and opened a new case automatically, a Records Officer can move the
  message onto the case it belongs to. This is one atomic operation. It locks
  both request rows in primary-key order, closes the leftover auto-created case
  as non-request with a note naming the destination, and rematches the receipt.
  It refuses a destination that is already closed. Nothing is deleted.

Reconciliation of stored receipts (`reconcile_stored_unmatched_email_intake`)
is bounded: it accepts at most 10,000 conversions per run and stops if it scans
more than 100,000 receipts.

## Staff upload invitations

Some records live where no connector reaches, such as a paper file, a phone, or
a spreadsheet on a laptop. A Records Officer invites a district staff member to
upload them. `apps/records/upload_invites.py` owns the invitation, and
`apps/records/upload_invite_views.py` exposes the invitee's side.

### Creating and sending

`create_invite` requires:

- A current Records Officer, checked under a row lock on the request.
- A district address, validated by the directory's district-domain check.
- Instructions of at least twenty characters, since these are the only words
  the invitee sees about the request.
- A public records request (rule 13). The email cites the Act's search duty.
- An open request, and no other open invitation to the same address on the
  same request. A reminder is the way to chase an existing invitation.

The invitation row stores only the SHA-256 digest of a 32-byte random link
secret. The link itself exists in the outgoing email and its queued
notification payload. Links expire after `PRR_UPLOAD_INVITE_DAYS`, and
`PORTAL_BASE_URL` supplies the link's host.

A reminder sends a fresh link, so the previous link stops working, and it
resets the expiry. A due date that has already passed moves forward. The daily
`due_reminders` pass sends one automatic reminder per invitation after its due
date, at most twice in total, and it skips any invitation that has expired or
whose request is closed. An expired link stays expired until an officer sends a
new one.

### What the invitee can do

The link admits a caller only to the status endpoint until the invitee signs
in. `InviteLinkHolder` checks that the token digest matches a live invitation,
and the status response shows only whether the link is open and a masked
address to sign in as.

The sign-in step records the pending invitation in the session and redirects to
the staff Google sign-in. The sign-in callback calls `mark_verified` with the
verified account. It verifies the invitation only when the account is exactly
the invited address. A different account is refused and audited as a sign-in
mismatch. Nobody needs a staff role, and the sign-in proves only identity.

Once that verification exists, and the invitation is still open and unexpired
on an open request, the invitee sees the officer's instructions, the due date,
the upload count, and the certification state. The invitee never sees the
request text, the requester, or any record.

Uploads go through `upload_records` with the invitation attached. They use the
same quarantine and malware-scan path as any record, and each file gets its own
outcome. The endpoint is limited by a per-address rate control of 120 requests
per hour and enforces CSRF on every write.

### Certification

The invitee closes the invitation by choosing one of two fixed statements,
both of which say that the person searched every place they keep records:

- All responsive records were uploaded. This requires at least one upload.
- No responsive records exist. This is allowed with zero uploads.

The signed name must be at least three characters. The closure stores the exact
statement, the name, and the verified account, writes a `StatusEvent` on the
request, and writes an `upload_invite.certified` audit row. The invitation
moves to `done` or `nothing_found`.

Refusals use fixed wording and never echo the exception text. The three
refusal messages are that the link is not valid, that the person must sign in
with the account the link was sent to, and that the link is no longer open.

```mermaid
stateDiagram-v2
    [*] --> Waiting: officer creates invitation
    Waiting --> Waiting: reminder sends new link
    Waiting --> Uploaded: certifies all records after upload
    Waiting --> HasNothing: certifies no records
    Waiting --> Cancelled: officer cancels
    Waiting --> Expired: link lifetime passes
    Expired --> Waiting: officer reminder extends lifetime
```

Caption: the upload invitation lifecycle as the stored states plus the
expiry and reminder transitions. "Expired" is a time condition on an open
invitation rather than a stored state, so the diagram marks it as such.

## Configuration

| Setting | Controls |
|---|---|
| `PRR_PUBLIC_INTAKE_PER_IP_RATE` | Per-address throttle on the public form |
| `PRR_PUBLIC_INTAKE_PER_NETWORK_RATE` | Per /24 or /48 network throttle |
| `PRR_PUBLIC_INTAKE_GLOBAL_RATE` | Overall surge alert threshold, which never refuses |
| `PRR_PUBLIC_INTAKE_TOKEN_MAX_AGE_SECONDS` | Lifetime of the signed form cookie |
| `PRR_PUBLIC_INTAKE_MIN_FILL_SECONDS` | Minimum age of a signed form before it may be submitted |
| `PRR_PUBLIC_INTAKE_PROCESSING_STALE_MINUTES` | When a processing receipt counts as stale for recovery |
| `PRR_INTAKE_ATTACHMENT_MAX_COUNT`, `..._MAX_BYTES`, `..._TOTAL_MAX_BYTES` | Attachment count and size limits |
| `PRR_GMAIL_MAILBOX` | The intake mailbox address, used in refusal messages and recipient checks |
| `PRR_TRUST_INTAKE_SPAM_MODE`, `PRR_TRUST_INTAKE_NON_REQUEST_MODE` | `suggest` or `auto` for each automatic label |
| `PRR_TRUST_INTAKE_AUTO_MIN_CONFIDENCE` | Confidence floor for automatic closure |
| `PRR_UPLOAD_INVITE_DAYS` | Lifetime of an upload invitation link |
| `PORTAL_BASE_URL` | Base for upload links in invitation emails |
| `PRR_AUTH_MODE` | Whether the invitee sees the Google sign-in path |

Fail-closed defaults apply throughout: a missing or unexpected trust mode means
no automatic label, and a failed scan means no clean verdict.

## Tests that matter

- `apps/records/tests/test_public_intake.py` covers the form cookie, CSRF,
  the uniform rejections, the three throttles, replay idempotency, attachment
  quarantine and download refusal, multipart limits, the capability
  registration, and receipt recovery.
- `apps/api/tests/test_email_intake_redirect.py` covers the atomic move of an
  auto-created email case onto an existing case.
- `apps/records/tests/test_intake_trust.py` covers the trust ladder's refusals.
- `apps/records/tests/test_intake_attachments.py` covers attachment validation
  and scan behavior.

## Related pages

- [Requests](requests.md) for the request lifecycle that intake opens.
- [Correspondence](correspondence.md) for the inbound receipts and submission
  receipt delivery that email intake depends on.
- [Initial Response](initial-response.md) for the statutory clock that starts
  after intake.
- [Object Storage and Scanning](../architecture/object-storage-and-scanning.md)
  for quarantine storage and ClamAV promotion.
- [Architecture Overview](../architecture/overview.md) for where intake sits in
  the system.
- [Quickstart](../quickstart.md) for running the public form locally.
