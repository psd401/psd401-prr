---
type: Domain
title: Record Review and Handling
description: How PSD401 PRR decides what a reviewer can do with each record - handling classification by media type, reading-copy derivatives, human review, redaction rendering and burn-in, redaction proposal groups, opaque-record dispositions, and audio or video review. Start here before changing record review, redaction, or rendition code.
tags: [domain, record-review, redaction, derivatives, handling, media, opaque-records, redaction-batches]
openwiki:
  roles: [domain, workflow]
  change_kinds: [review-workflow, rendering, handling-paths]
  source_paths: [apps/records/handling.py, apps/records/derivatives.py, apps/records/outlook_msg.py, apps/records/converter_sandbox.py, apps/records/preview.py, apps/records/readable.py, apps/records/review.py, apps/records/redaction_batches.py, apps/records/burned_redactions.py, apps/records/opaque_review.py, apps/records/media_review.py, apps/records/clusters.py, apps/records/review_batches.py, apps/records/exemption_logs.py, apps/records/tasks.py, apps/records/scanned_records.py, apps/records/pdf_engine.py, apps/records/pdf_tool.py, apps/api/resources/records_misc.py, apps/api/resources/redaction_batches.py, frontend/src/case/RecordClusters.tsx, frontend/src/case/BatchReview.tsx, frontend/src/case/ReviewFlight.tsx, frontend/src/case/RedactWorkspace.tsx, frontend/src/case/redactionCanvas.ts, frontend/src/case/RedactionProposals.tsx]
  symbols: [handling_for, handling_for_item, build_derivative, readable_text, record_reading_text, review_record, bulk_review_records, bulk_review_selection, bulk_review_confirmed_selection, undo_review, render_redacted_record, record_opaque_disposition, create_media_redaction, render_media_redactions, generate_exemption_log, cluster_records, RecordItemViewSet, create_redaction, void_redaction, create_redaction_batch, decide_redaction_batch, build_ready_redacted_records, RedactWorkspace, RedactStage]
  test_paths: [apps/records/tests/test_handling.py, apps/records/tests/test_derivatives.py, apps/records/tests/test_readable_text.py, apps/records/tests/test_record_review.py, apps/records/tests/test_media_and_opaque_review.py, apps/records/tests/test_review_agreement.py, apps/records/tests/test_undo_review.py, apps/records/tests/test_redaction_batches.py, apps/api/tests/test_records_misc.py, apps/api/tests/test_bulk_review_by_filter.py, apps/api/tests/test_record_review.py, apps/api/tests/test_redaction_ai.py, frontend/src/case/ReviewFlight.test.tsx, frontend/src/case/RedactWorkspace.test.tsx]
  invariants:
    - A record's original bytes are never replaced; a reading copy or redacted copy is always a new derived object.
    - A record that cannot be rendered is never marked reviewed by default; a named human records a basis and reasoning.
    - Every redaction and media redaction cites an exemption citation, enforced by a non-null foreign key with PROTECT.
    - A filter-driven bulk decision writes only the exact set the reviewer confirmed (same count and digest), or it writes nothing.
    - A reading copy of extracted text is derived for display only; `ocr_text` is never rewritten, and each read is audited.
    - A redaction group is accepted as a sampled batch only in batch mode, and one sampled rejection blocks that group. A reviewer may instead accept or dismiss selected proposals one at a time, each a separate decision.
    - Creating or voiding a redaction, and every review decision, clears the redacted artifact, so a stale burn-in is never released.
  validation_commands: ["PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_handling apps.records.tests.test_derivatives --settings=config.test_settings", "PYTHON_DOTENV_DISABLED=1 python manage.py test apps.api.tests.test_bulk_review_by_filter --settings=config.test_settings"]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-28T08:16:23.949Z
sources:
  - id: openwiki-source-8037e2358a2c4f9b2c722a11
    resource: repo://AGENTS.md
  - id: openwiki-source-7efdb9e2f96e6e99985ca1d1
    resource: repo://apps/api/resources/records_misc.py
  - id: openwiki-source-f2c1a99982982d01ded992db
    resource: repo://apps/api/tests/test_record_review.py
  - id: openwiki-source-04f6d7a3e80b65fc7e991f0f
    resource: repo://apps/records/burned_redactions.py
  - id: openwiki-source-a2e373d701488b1fa4055bc9
    resource: repo://apps/records/clusters.py
  - id: openwiki-source-daa242373ff9d0130c3f1c36
    resource: repo://apps/records/converter_sandbox.py
  - id: openwiki-source-b4eea50638e72c8fd4530d7d
    resource: repo://apps/records/derivatives.py
  - id: openwiki-source-6f43a274fe7cc9d633a5e738
    resource: repo://apps/records/exemption_logs.py
  - id: openwiki-source-9c47e3e5f7a4cd8eac36b813
    resource: repo://apps/records/handling.py
  - id: openwiki-source-12ffc2f1b76f6d21d35ba0a2
    resource: repo://apps/records/media_review.py
  - id: openwiki-source-4ded9ed8531d074befdd39ca
    resource: repo://apps/records/migrations/0011_recorditem_withholding_exemption_and_more.py
  - id: openwiki-source-6fee38d65456e57a251bbf56
    resource: repo://apps/records/migrations/0046_matter_kinds.py
  - id: openwiki-source-087858bbb647f8bbe1db47f3
    resource: repo://apps/records/migrations/0069_remove_second_review.py
  - id: openwiki-source-852c95854b1a353a4176cbe4
    resource: repo://apps/records/models.py
  - id: openwiki-source-116438e9efd21c02460569a1
    resource: repo://apps/records/opaque_review.py
  - id: openwiki-source-d4c5aa8c61bc4a59100cabbc
    resource: repo://apps/records/outlook_msg.py
  - id: openwiki-source-44f5da89f2cc00c859f4bd9f
    resource: repo://apps/records/pdf_engine.py
  - id: openwiki-source-a561f25d7da5404232827c6d
    resource: repo://apps/records/pdf_tool.py
  - id: openwiki-source-b067b460d1bcf9790c6b4ac9
    resource: repo://apps/records/preview.py
  - id: openwiki-source-814e47c433db7181a3c82ca3
    resource: repo://apps/records/readable.py
  - id: openwiki-source-681b66eadfaeccdbbe8c820e
    resource: repo://apps/records/redaction_batches.py
  - id: openwiki-source-98b0e8f9032016477ac08945
    resource: repo://apps/records/review.py
  - id: openwiki-source-6e5cc5c998d16614ca557fc4
    resource: repo://apps/records/scanned_records.py
  - id: openwiki-source-fe6c5afe26a9289aec9f536b
    resource: repo://apps/records/tasks.py
  - id: openwiki-source-7fe962edc3ab90fa500251fc
    resource: repo://apps/records/vault_ingest.py
  - id: openwiki-source-e199e2170ae23cac761c9ee6
    resource: repo://config/celery.py
  - id: openwiki-source-4e0aae95aff9f6a8a57595dc
    resource: repo://docker/converter/server.py
  - id: openwiki-source-e72803ba27db9dc4a25b83c3
    resource: repo://frontend/src/case/RedactWorkspace.test.tsx
generated: { by: "openwiki/0.9.0", at: "2026-12-28T08:16:23.949Z" }
---

# Record Review and Handling

A public records collection is not a pile of PDFs. A single request can contain Office
documents, email, phone photos, spreadsheets, camera footage, call recordings, and dead
formats. The review workspace must say what is possible for each record instead of
failing on a click. This page covers the path from a stored record to the reviewer, the
redactions a reviewer applies, and the copy the requester eventually receives.

Requester-facing release of reviewed records is covered in
[installments and release](installments-and-release.md). Advisory proposals that suggest
responsiveness or redactions are covered in [advisory AI](advisory-ai.md); they never
change review state. Email and tag facts that help a reviewer sort the queue are in
[record facts and tags](record-facts-and-tags.md).

## Handling paths

`apps/records/handling.py` is the single place that says which review path a record is on.
It reports what is possible, never what is convenient. The per-format rationale and the
reviewer-facing wording for each path are in
[`docs/record-formats.md`](../../docs/record-formats.md).

| Path | Constant | Meaning |
|---|---|---|
| Ready to review | `PREVIEW` | PDFs. Opens in the reviewer and supports redaction. |
| Needs conversion | `CONVERT` | Office, images, text, and email. A paginated rendition must exist first. |
| Audio or video | `MEDIA` | Time-based. Needs a player and timeline, not page rasters. |
| No renderer available | `OPAQUE` | No renderer can open it. A human decides from other evidence. |

`handling_for(content_type, filename)` classifies by media type first. The normalized media
type is checked against the PDF set, the convertible set (Office, text, email, and any
`image/` type), and the `video/` and `audio/` prefixes. Only when the media type matches none
of these, which includes the generic `application/octet-stream` that files from other systems
routinely carry, does the filename extension decide, through `_EXTENSION_HANDLING`. Unknown
types and unknown extensions are `OPAQUE`, never assumed reviewable. `handling_for_item(item)`
applies the same rule to a `RecordItem`. Handling is derived, not stored: the record-item
serializer in [`apps/api/resources/records_misc.py`](../../apps/api/resources/records_misc.py)
returns `handling`, `handling_label`, and `handling_detail` computed from it on every read.

```mermaid
flowchart TD
    A["Stored record"] --> B{"Media type or extension"}
    B -->|"PDF"| P["PREVIEW: review and redact"]
    B -->|"Office, image, text, email"| C["CONVERT: build reading-copy PDF"]
    B -->|"Audio or video"| M["MEDIA: player and timeline"]
    B -->|"Unknown or dead format"| O["OPAQUE: recorded disposition"]
    C --> D{"Derivative ready?"}
    D -->|"yes"| P
    D -->|"failed"| X["Stays unreviewable with a recorded reason"]
```

Caption: the four handling paths and how a converted record joins the PDF review path.

## Derivatives (reading copies)

`apps/records/derivatives.py` builds a PDF reading copy for `CONVERT` records.
`build_derivative(record_item_id, ...)` is the only entry point. It returns immediately when the
record already has a `READY` derivative, so a retry cannot create a second reading copy. For any
other record it branches on the handling path:

- `PREVIEW` records need no rendition and are recorded with state `NONE`.
- `MEDIA` and `OPAQUE` records are recorded as `UNSUPPORTED` with a stated reason. Time-based
  media is reviewed with a player, and nothing can render an opaque format.
- A `CONVERT` record larger than `PRR_DERIVATIVE_MAX_SOURCE_BYTES` is `UNSUPPORTED` before any
  conversion starts.
- A `CONVERT` record whose suffix or media type has no registered renderer is `UNSUPPORTED`.
- Otherwise the renderer for the file runs: an image-to-PDF wrap (PyMuPDF), a text or
  HTML-to-text PDF, the email converter shared with Vault ingest, or headless LibreOffice for
  Office formats. Outlook `.msg` is handled separately (see below).

Three rules hold:

- **The original is never replaced.** The rendition is stored as a new immutable object under
  its own key and digest, with its own state fields on the record. The original keeps its key,
  digest, and length, and it is what a record released unredacted delivers.
- **Failure is recorded, not swallowed.** A `DerivativeError` carries a `permanent` flag.
  A permanent error (an unopenable file, an unsupported format, an Outlook message that cannot be
  read) sets `UNSUPPORTED`, and a transient one (a missing converter binary, a converter timeout,
  an unavailable converter sandbox) sets `FAILED`. A renderer exception or an empty render also
  sets `FAILED`. A failed record stays visibly unreviewable, because an empty document reads to a
  reviewer as "nothing to withhold".
- **Conversion is bounded.** The input size ceiling is `PRR_DERIVATIVE_MAX_SOURCE_BYTES`. LibreOffice
  runs under `PRR_OFFICE_CONVERTER_TIMEOUT_SECONDS` through `converter_sandbox.run_tool`, which gives
  each job its own workspace, with `HOME` and a LibreOffice user profile inside that workspace, so
  concurrent conversions do not share state. The LibreOffice input set is an explicit suffix list,
  and anything outside it is refused rather than passed to the converter.

Outlook `.msg` files are read by `apps/records/outlook_msg.py` and rendered the way an `.eml` is:
the Date, From, To, Cc, and Subject headers, the body, and one line per attachment with its name
and size. Attachments are listed, not rendered. A message the reader cannot open, or one whose body
exists only as rich text, is declined with instructions instead, because a reading copy without
its body would read as "nothing to withhold".

Conversion is queued, not run inline. `queue_record_derivative` in
[`apps/records/scanned_records.py`](../../apps/records/scanned_records.py) sets a `CONVERT`
record to `PENDING` and enqueues `build_record_derivative`; a record that is not `CONVERT` is not
queued. Vault ingest schedules the same call on transaction commit. The safety net is
`build_pending_record_derivatives` in [`apps/records/tasks.py`](../../apps/records/tasks.py), which
the Celery beat schedule in [`config/celery.py`](../../config/celery.py) runs every ten minutes with
a limit of 25 records. It picks only `CONVERT` records in states `NONE`, `PENDING`, or `FAILED`
that have no derivative storage key. It stops starting new conversions once a 120-second batch
budget has passed, and each run resumes after the last record the previous run started, wrapping
to the oldest, so one slow failing record cannot hold back the rest. `UNSUPPORTED` records are not
retried, so a permanent refusal is not re-attempted every ten minutes. The `build_record_derivative`
task retries only when the call raises an exception; conversion outcomes are stored on the record.

Converters that parse untrusted files run through `converter_sandbox`. In production they run in a
separate container with no credentials and no route to the internet, and the application sends the
job's inputs and receives the named outputs back. The converter sandbox runs one job at a time in
production, because jobs share one uid and a concurrent job could read another job's workspace.
MuPDF (`pdf_tool`, which draws preview pages, performs burn-in, and checks burned-in files) runs in
a second sandbox at `PRR_RENDERER_SANDBOX_URL`, also one job at a time, so a reviewer turning a
page does not wait behind a long conversion. Development and tests run the tool locally. See
[object storage and scanning](../architecture/object-storage-and-scanning.md) for the surrounding
file-handling boundary.

Video is reported as unsupported rather than rendered, and dead formats get a stated
reason. `preview.py` (`is_previewable`, `has_ready_derivative`, `preview_pdf_metadata`) gives the
reviewer a verified PDF for the converted or original copy. A record is previewable when it has a
`READY` derivative, or when it is already a PDF within `PRR_RECORD_PREVIEW_MAX_BYTES`. Preview
rendering is raster-only: `render_pdf_preview_page` returns PNG pages, each verified against its
stored digest, drawn at a resolution that rises with the requested zoom up to a cap, and each page
render is audited.

## Reading text without email markup

Reviewers who read extracted text, rather than a PDF page, use a cleaned reading copy from
`apps/records/readable.py`. `RecordItem.ocr_text` stays exactly as extracted, because search
reads it. Email bodies arrive with Outlook conditional comments, style blocks, HTML tags, and
markdown image and link syntax. `readable_text(raw)` removes that markup, collapses blank lines,
and never writes back. It removes only real HTML element names and Office-namespaced tags, so
text a person wrote in angle brackets, such as a redaction marker or an address, stays.

`record_reading_text(item, actor=...)` serves the copy at
`GET /api/staff/record-items/{id}/text/` (the `text` action on `RecordItemViewSet`, registered as
capability `record_items.read_text`). The response is `{text, truncated}`, capped at
`READABLE_TEXT_LIMIT` (200,000 characters). Each read writes a `record.text_viewed` audit entry,
with the same audience as a page preview. `ReviewFlight` fetches this endpoint on the keyboard
review screen ([keyboard review](#keyboard-review-in-the-case-review-tab)).

Focused tests: `apps/records/tests/test_readable_text.py` for the cleaning rules, and
`apps/api/tests/test_record_review.py` for the audited read and the role denial. Minimal
validation: `PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_readable_text --settings=config.test_settings`.

## Human review and redaction

The review pipeline runs from the case queue to the copy that leaves the district. Only a
reviewer's decision changes review state. Advisory suggestions, clusters, and tags never do
([advisory AI](advisory-ai.md)).

```mermaid
flowchart TD
    Q["Record in the case queue"] --> H{"Handling path"}
    H -->|"PREVIEW or CONVERT ready"| D["Reviewer decision"]
    H -->|"MEDIA"| MR["Interval marks with citations"]
    H -->|"OPAQUE"| OD["Recorded opaque disposition"]
    D -->|"responsive"| R["Responsive"]
    D -->|"withheld with citation"| W["Withheld in full"]
    D -->|"non-responsive or duplicate"| N["Other outcome"]
    R --> RD["Redactions, each with an ExemptionCitation"]
    RD --> BI["Burn-in render of a new PDF"]
    BI --> RL["Redacted copy goes to release"]
    MR --> RL
    OD --> RL
```

Caption: the review pipeline from the queue through the reviewer decision, redaction or
disposition, and burn-in to the copy released to the requester.

`apps/records/review.py` owns the reviewer's decisions:

- `review_record` and `bulk_review_records` set a `RecordItem` review state. `_require_reviewer`
  gates the actor to a reviewer or records officer. A plain review accepts the outcomes
  `responsive`, `non_responsive`, `duplicate`, and `withheld`. Withholding requires at least one
  active `ExemptionCitation`, and exemptions may be attached only to a withheld record.
  Choosing any outcome other than `responsive` requires that no active redaction remains on the
  record.
- `bulk_review_records` takes an explicit list of record IDs, capped at `BULK_REVIEW_MAX_ITEMS`
  (200), and it is all-or-nothing. It covers only `responsive` and `non_responsive`. It refuses
  the whole action, naming the records, when any selected record is `withheld`, `duplicate`, or
  `superseded`, because each carries a per-record judgement that one confirmation must not
  overturn. A `superseded` record left review when a Records Officer re-scoped its collection,
  and it is decided one at a time through `review_record`. See
  [collection and Vault](collection-and-vault.md#superseding-an-over-broad-collection).
  Filter-driven decisions over larger sets use the preview-then-confirm flow below.
- Every human decision also writes a `ReviewDecision` row that stores the AI suggestion standing
  at decision time, so the agreement report can compare human and suggested outcomes. Each
  decision writes one `record.reviewed` audit row with the record's prior state as `before`.
- `create_redaction` and `void_redaction` add or void a `Redaction`. A voided redaction keeps its
  row, its `void_reason`, and its voider. `void_redaction` requires a reason of at least ten
  characters. Both clear the record's redacted artifact (see the invariants below).
- `render_redacted_record` burns the redactions into a new copy of the PDF. The burned-in
  copy is what the requester receives. Releasing the original `.docx` would ship tracked
  changes and metadata that no box covers, so the reading copy is the thing redacted.

### The second-review gate has been removed

Earlier versions of this workflow required a distinct second reviewer before burn-in for
exemptions flagged for second review. That gate no longer exists. Migration
`0069_remove_second_review` (a CIO decision recorded on 2026-12-15) dropped the second-review
columns from `RecordItem`. Consequently:

- `approve_second_review`, the `second-review` action, and `RecordItem.second_review_required` are
  gone. The second-review route now returns 404.
- `ExemptionCitation.requires_second_review` remains as stored data for the exemption and for
  correspondence snapshots, but nothing gates on it.
- Who second-reviewed what, and when, is kept in the append-only `record.second_review.approved`
  audit rows written before the migration.

Do not reintroduce a second-review check into review, redaction, or burn-in code without a new
decision. The distinct-person guard is a historical behavior, not a current invariant.

### Redaction guard: exemption citation required

Every redaction cites an `ExemptionCitation`; this is AGENTS.md rule 3. The guard is structural:
`Redaction.exemption` and `MediaRedaction.exemption` (`apps/records/models.py`) are non-nullable
foreign keys with `on_delete=PROTECT`. A redaction row cannot exist without a citation, and a
citation in use cannot be deleted. `create_redaction` also requires an active citation before it
saves. The RCW 42.56.210(3) exemption and withholding log is generated from these rows and the
withheld-record bases by `apps/records/exemption_logs.py`, so a redaction without a citation has
no row for the log to record.

Burn-in is a rasterization, not a text overlay. `render_redacted_record` calls
`pdf_engine.burn_in`, which runs the MuPDF `burn_in` operation in the renderer sandbox. Each active
redaction is applied as a fill-black annotation on its page after the page is turned upright, the
redactions are applied, and each page is rendered to an image that is inserted into a new PDF. The
burned-in output is non-recoverable by design: it is a picture of each page, and it carries no text
layer from the original page, so nothing under a box is carried into the copy the requester
receives. The burn-in refuses to return a copy unless the renderer reports every box applied, so a
lost redaction never looks like a finished one. Each box is also proved black in the rendered picture
before it counts as applied.

### Checking burned-in files

`check_burned_redactions` in [`apps/records/burned_redactions.py`](../../apps/records/burned_redactions.py)
runs every ten minutes from the Celery beat schedule (`check-burned-redactions`, at minutes 5 through 55
in steps of ten, in [`config/celery.py`](../../config/celery.py)). It is read-only with respect to records.
It checks each redacted PDF on record once, using an audit row per file, and asks the renderer whether
every active box is solid black on its page. A file that fails is named in one email to staff, with
the request, the record, and a link. A file that could not be checked for an outage is tried again in
up to three runs before the email gives the reason instead of a verdict. An officer renders an
unreleased file again; a released file is a person's decision. The run spends a 120-second budget, and an
outage ends the run early so one unreachable service does not consume every file's tries.

Request descriptions are never edited after intake (AGENTS.md rule 9). Review, redaction, and
bulk decisions write only review, redaction, and derived-artifact fields on `RecordItem`, and
never `PublicRecordsRequest.description`. The model refuses a description change in `save()`
and in bulk updates, and a database trigger (created in migration `0011`, re-armed in `0046`)
enforces it as well.

Invariants that tests enforce:

- A redacted record never falls back to original bytes at packaging time.
- Creating or voiding a redaction, and every review decision (plain, bulk, or undo), clears the
  record's redacted artifact, so a stale burn-in can never be released.
- Burn-in is keyed by the redaction manifest digest, so a changed set of active redactions always
  produces a new render.

### Exemption log

`generate_exemption_log` in `apps/records/exemption_logs.py` produces the RCW 42.56.210(3) log for
one installment. It requires current Records Officer authority. The manifest lists every reviewed
item in the installment that is withheld in full, with its citations, and every active redaction
with its page, coordinates, citation, and explanation. An installment with no withheld or redacted
records is refused. Once the log is stored, a later change to the installment's exemption evidence
is refused rather than silently regenerated, so the district must create a new installment.

### Undoing your own decision

`undo_review(record_item_id, actor=...)` in `apps/records/review.py` reverts the actor's
own latest decision on one record. The staff endpoint is
`POST /api/staff/record-items/{id}/undo-review/` (`RecordItemViewSet.undo_review` in
[`apps/api/resources/records_misc.py`](../../apps/api/resources/records_misc.py)), and its
capability is `record_items.undo_review`. The record returns to the state the decision's
`record.reviewed` audit row recorded as `before`:

- The state is `unreviewed`, or the actor's own earlier responsive, non-responsive, or
  duplicate decision, which is re-recorded in the actor's name.
- Only the reviewer who made the latest decision may undo it. An earlier decision by
  another reviewer is never re-attributed; the record must be reviewed again.
- A decision that involves `withheld`, on either side, is never undone. A record with
  active redactions must have them voided first. A superseded prior state is not restored.
- The undo writes a `record.review_undone` audit row and schedules work reconciliation. An undo to
  `unreviewed` also clears the derived artifacts and stores a new "none" decision, so the agreement
  report stops counting the undone decision (see
  [advisory AI](advisory-ai.md#ai-human-agreement)).

Focused tests are in `apps/records/tests/test_undo_review.py`. Its names describe each
rule: `test_undo_returns_a_first_decision_to_unreviewed`,
`test_undo_restores_your_own_previous_decision`,
`test_another_reviewers_earlier_decision_is_not_restored_in_your_name`,
`test_a_withheld_record_is_never_restored_by_undo`, and
`test_a_record_with_active_redactions_is_not_undone`. The API status mapping is
`test_the_api_reports_a_refused_undo_as_a_400`.

Minimal validation: `PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_undo_review --settings=config.test_settings`.

## The Redact stage

The case's Redact stage (`RedactStage` in `frontend/src/case/CaseWorkspace.tsx`) has two parts.
Group decisions on pending AI proposals come first, in `RedactionProposals.tsx`
([trust ladder](trust-ladder.md#redaction-proposal-groups)). Below them,
`RedactWorkspace` (`frontend/src/case/RedactWorkspace.tsx`) is the per-record drawing surface
described here. Both use the same redaction endpoints. The Records tab has its own redaction
panel in `frontend/src/pages/RecordItems.tsx` that calls those endpoints too, so the two
surfaces must keep the same rules.

```mermaid
sequenceDiagram
    participant R as Reviewer in RedactWorkspace
    participant API as Staff API
    participant S as apps/records/review.py
    R->>API: POST "/api/staff/redactions/" (box, page, exemption, explanation)
    API->>S: create_redaction
    S-->>R: Redaction row (citation attached)
    R->>API: POST "record-items/:id/render-redactions/"
    API->>S: render_redacted_record (manifest digest, new PDF object)
    S-->>R: redacted_artifact_ready
```

Caption: the per-record sequence from drawing a box to the built redacted PDF. Each step is
enforced on the server, not only in the screen.

What the screen does:

- **Lists responsive records.** It loads `GET /api/staff/record-items/?request=<number>&review_state=responsive`.
  The page image comes from `GET /api/staff/record-items/{id}/preview-page/?page=N`, and the
  page count from the preview metadata. A record that cannot be drawn on shows
  `RecordHandlingPanel` instead ([handling paths](#handling-paths)).
- **Adds a redaction.** A pointer drag creates a normalized box (`normalizedBox`, `tooSmall` in
  `frontend/src/case/redactionCanvas.ts`). Boxes under 0.5% of the page width or height are
  treated as stray clicks. Add stays disabled until there is a box and an active exemption.
  The server (`create_redaction`) owns the rules. The screen only mirrors them.
- **Uses an AI candidate.** "Use suggestion" copies a `RedactionProposal` box, page, citation,
  and rationale into the draft. Saving then calls
  `POST /api/staff/redaction-proposals/{id}/accept/`, and dismissing posts a reason to
  `.../reject/`. Drawing over a suggestion clears it, so the saved box is the reviewer's own
  redaction. Candidate rules are in [advisory AI](advisory-ai.md#boundary).
- **Removes a redaction.** `POST /api/staff/redactions/{id}/void/` needs a reason. The row is
  kept, and the list shows only active redactions.
- **Builds the redacted PDF.** The button appears when at least one active redaction exists.
  `render_redacted_record` burns the active boxes into a new copy, and the list shows "PDF built".
  No second-review step precedes it.
- **Remembers the exemption choice.** The last chosen basis is kept in browser storage under
  `prr.redact.basis`. A remembered basis that is no longer active shows as unchosen and cannot
  be saved.
- **Keyboard.** `j` and `k` move between records, the arrow keys turn pages, Enter saves the
  draft when Add is enabled, and Esc clears it. Typing in a field is excluded.

Invariants:

- A redaction is never saved without an active exemption citation. The server enforces it, and
  the screen's disabled state is only a mirror.
- Burn-in is keyed by a manifest digest of the active redactions (`_redaction_manifest`). An
  unchanged set returns the existing render, and a changed set produces a new immutable object.
- A redacted record never falls back to the original bytes. The original stays as collected
  ([human review and redaction](#human-review-and-redaction)).
- Build refuses when the record is not responsive or has no active redaction. Those are the two
  `ValidationError`s in `render_redacted_record`.

Focused tests:

- `frontend/src/case/RedactWorkspace.test.tsx` covers the rendered flow. Its test names include
  `builds a student-information redaction with no second review step`,
  `builds the redacted PDF when the only redaction is on page 2`, and
  `dismisses a suggestion only with a reason`.
- `apps/api/tests/test_record_review.py` covers create through the domain service, void that keeps
  the row (`test_redaction_void_retains_row_and_reason`), the render action, and the retired
  second-review route (`test_second_review_endpoint_is_gone`).
- `apps/api/tests/test_redaction_ai.py` covers the accept and reject endpoints.

Minimal validation: `cd frontend && bun run test -- src/case/RedactWorkspace.test.tsx`, and
`PYTHON_DOTENV_DISABLED=1 python manage.py test apps.api.tests.test_record_review apps.api.tests.test_redaction_ai --settings=config.test_settings`.

Change recipe: a new per-redaction field must pass through `create_redaction` and the
`redactions.create` capability in `apps/api/capabilities.py`, use the TypeScript shapes in
`redactionCanvas.ts`, and be added to `_redaction_manifest` when it changes the burned-in
output. Scope: a change to this screen alone does not touch the domain rules, so the backend tests
above are the ones to run with it. Escalate to the full suite only when a shared service changes.

### Redaction proposal groups

`apps/records/redaction_batches.py` accepts AI-proposed redactions a group at a time, after a
sampled check. A group is the pending proposals on one case that share one exemption and one
pattern. It is available only when the in-app setting `PRR_TRUST_REDACTION_MODE` is `batch`, and
`create_redaction_batch` refuses otherwise. The module has no automatic mode.

- Opening a batch locks the case, draws a random sample of `PRR_TRUST_BATCH_SAMPLE_SIZE`
  proposals, and decides nothing. A group larger than `MAX_GROUP_PROPOSALS` (2,000) is refused.
  Opening the same group again returns the open batch. A proposal that already sits in a blocked
  batch cannot be resampled, so a rejection is never undone by drawing a fresh sample.
- `decide_redaction_batch` requires a judgment for every sampled proposal and no others. A
  rejection needs a reason of at least ten characters. Each accepted proposal goes through
  `accept_redaction_proposal`, and therefore through `create_redaction`, with the proposal's own
  box and exemption citation.
- If every sampled proposal is accepted, the batch is `APPLIED` and the remaining proposals are
  accepted the same way. A proposal that can no longer be accepted is skipped and counted, not
  forced. If any sampled proposal is rejected, the batch is `BLOCKED`, the sample decisions stand,
  and the rest stay pending for one-at-a-time review.
- `build_ready_redacted_records` renders the redacted PDF for every responsive record on a case
  that has active redactions. It counts a record that cannot be rendered (for example, one with no
  reviewable PDF or over the page limit) without stopping the others, and it writes one
  `redaction.ready_records_built` audit row even if the run ends early.

- `decide_selected_proposals` is a separate path that does not use the trust setting. A reviewer opens
  a group, sees its pending proposals, and accepts or dismisses up to 50 of them in one action. Each
  selected proposal is its own decision through the same one-at-a-time service, so a proposal that can
  no longer be decided is named with its reason and does not stop the others. A dismissal needs a reason
  of at least ten characters. The explanation printed on the requester's exemption log is only what the
  reviewer typed, never the model's rationale. A group a sampled check blocked can be finished this way.

The staff API exposes these as the `groups`, `decide`, and `build` actions of
`apps/api/resources/redaction_batches.py`. `decide` and `build` are human-only handoffs for token
callers. Focused tests are in `apps/records/tests/test_redaction_batches.py`, which covers the
sample, the single-rejection block, building without a second review, and token handoff.

## Keyboard review in the case Review tab

`ReviewFlight` (`frontend/src/case/ReviewFlight.tsx`) is the case workspace's Review stage:
`CaseWorkspace.tsx` mounts it through `ReviewStage` when the segment is `review`.
`CASE_TAB_ROLES.review` in `frontend/src/nav.ts` limits the stage to records officers and
reviewers ([case stage rail](case-workspace.md#the-stage-rail)). The screen lists one
request's records beside their preview, and each key sends one decision:

- `r` responsive, `n` non-responsive, `d` duplicate, `u` undo, `x` select, and `j` or `k` to move.
  `⌘K` (or Ctrl+K) opens a command palette with the same actions. Plain keys are ignored while
  the user is typing, while the palette is open, or with a modifier key.
- A single decision posts to `POST /api/staff/record-items/{id}/review/`. With a selection, the
  screen sends one `POST /api/staff/record-items/bulk-review/` with explicit `record_item_ids`.
  That is the explicit-ID path, not the filter preview above. The client refuses a bulk duplicate,
  because duplicates are decided one record at a time.
- Undo keeps one stack entry per decision action, so a bulk decision is undone as a whole. Each
  entry calls `POST .../undo-review/` for every record (see
  [undoing your own decision](#undoing-your-own-decision)). A refused undo is reported and removed
  from the stack, so the next `u` reaches the decision before it.
- No decision is sent while the list is loading the next page, so the highlighted record is never
  one that was already decided. The AI responsiveness suggestion comes from
  `GET .../advisory-responsiveness/` and is shown inline. It is read only, and the reviewer still
  presses a key ([advisory AI](advisory-ai.md)).
- Clusters can be toggled beside the list ([record clusters](#record-clusters)).

Focused tests are in `frontend/src/case/ReviewFlight.test.tsx`, for example "shows the AI label
inline and decides, undoes, and moves by key", "decides a selection together and refuses a bulk
duplicate", "undoes a bulk decision as a whole and drops a refused undo from the stack", and
"takes no decision while the next page is still loading". The server rules are in
`apps/records/tests/test_undo_review.py` and `apps/api/tests/test_bulk_review_by_filter.py`. Run
the client check with `cd frontend && bun run test -- src/case/ReviewFlight.test.tsx`.

## Bulk decisions over a filter

A reviewer can record one responsiveness outcome (`responsive` or `non_responsive`) for every
record a filter matches, not only for an explicit ID list. Filter mode is a two-step
preview-then-confirm flow, because the decision is written to every matching record at once.
The staff record-items screen (`frontend/src/pages/RecordItems.tsx`) fetches the preview and sends the confirmation.

- `GET /api/staff/record-items/bulk-selection/` (`RecordItemViewSet.bulk_selection`) runs
  `bulk_review_selection`. It returns the matching count, the `eligible_count` a decision
  would change, the `excluded` breakdown, and a `selection_sha256` digest of the eligible IDs.
  Its `max_items` field reports `BULK_REVIEW_FILTER_MAX_ITEMS` (10,000).
- `POST /api/staff/record-items/bulk-review/` with a `filter`, `state`, `expected_count`, and
  `selection_sha256` runs `bulk_review_confirmed_selection`. It locks the matched rows with
  `select_for_update`, re-splits them, and refuses the write with HTTP 409 and code
  `selection_changed` unless the count and digest still match what the reviewer saw.
- A request body sends either `record_item_ids` or `filter`, never both. A filter must name
  exactly one request (`request`), and only the keys in `BULK_FILTER_KEYS` are accepted.

Skipped records are counted, never overturned. A decision never changes a record that is
`withheld`, `duplicate`, or `superseded`, and a record already in the requested state is
counted as `already`. A non-responsive decision also skips a record with an active redaction
(`redacted`), because that redaction must be voided on purpose. Each changed record gets its
own `record.reviewed` audit row, and one `record.bulk_reviewed` row records the filter. Search
text is stored only as `search_sha256`.

The capability catalog marks `record_items.bulk_review` as `human_confirmation`, so a
token caller gets a human handoff rather than a write. The check runs before any selection
is computed (see [agent parity](../architecture/agent-parity.md)). The audit row is described
in [compliance](compliance.md).

```mermaid
sequenceDiagram
    participant R as Reviewer in staff app
    participant API as RecordItemViewSet
    participant S as review service
    R->>API: GET bulk-selection with filter and state
    API->>S: bulk_review_selection over matching IDs
    S-->>API: matching, eligible_count, excluded, selection_sha256
    API-->>R: counts and digest
    R->>API: POST bulk-review with filter, expected_count, selection_sha256
    API->>API: human_only_handoff refuses token callers
    API->>S: bulk_review_confirmed_selection
    S->>S: lock rows and re-split
    alt count or digest changed
        S-->>API: BulkSelectionChanged
        API-->>R: 409 selection_changed, nothing written
    else confirmed set matches
        S-->>API: reviewed count, one audit row per record and one bulk row
        API-->>R: reviewed_count and review_state
    end
```

Caption: the preview-then-confirm flow for a filter decision; the write happens only when the
confirmed count and digest still match.

Focused tests in `apps/api/tests/test_bulk_review_by_filter.py`, including
`test_every_matching_record_is_decided_beyond_the_explicit_cap`,
`test_a_changed_set_is_refused_and_nothing_is_written`,
`test_records_needing_their_own_judgement_are_skipped_and_counted`,
`test_a_token_caller_is_handed_off_for_a_filter_decision`, and
`test_too_many_matching_records_are_refused_before_any_lock`.

## Record clusters

The Records tab's **Group by cluster** view helps a reviewer look at related records
together. Grouping is a way to read the queue, not a decision. The cluster's **Approve cluster as ...**
action opens a sampled batch, which applies an outcome only after the reviewer judges a random
sample. See [trust ladder](trust-ladder.md). `cluster_records(records,
grouping)` in [`apps/records/clusters.py`](../../apps/records/clusters.py) takes the
filtered set and one of four groupings:

- `thread`: messages linked by `In-Reply-To` to `Message-ID` within the set. Records with
  neither header share one "Not email" cluster.
- `sender`: the mailing list (`List-Id`) when present, otherwise the sending domain.
- `tag`: one cluster per review tag. A record with two tags appears in both. Tags come from
  [record facts and tags](record-facts-and-tags.md).
- `ai_label`: the latest suggested state and its confidence band, read from the standing
  responsiveness suggestion described in [advisory AI](advisory-ai.md#ai-human-agreement).

The staff endpoint is `GET /api/staff/record-items/clusters/` (`RecordItemViewSet.clusters`
in [`apps/api/resources/records_misc.py`](../../apps/api/resources/records_misc.py)). It reads
every record the current filters match, not only the page on screen, because a cluster's
size and majority label are only true over the full set. The response reports `cluster_count`
and returns at most the largest clusters. Each cluster carries its size, up to three samples,
the majority AI suggestion, and the record IDs. An unknown `group_by` is a 400 response.
`frontend/src/case/RecordClusters.tsx` renders the view and says when the list was cut short.

Invariants:

- Clustering reads stored facts only and never changes review state, tags, or a suggestion.
- The thread grouping uses a union-find over the in-set `In-Reply-To` links, so a reply chain
  is one cluster regardless of the order records load in.
- A mailing list outranks the sender domain as the sender key.

Focused tests are in `apps/records/tests/test_review_agreement.py`:
`test_a_reply_chain_is_one_thread`, `test_a_mailing_list_outranks_the_sender_domain`,
`test_tags_and_ai_label_clusters_report_the_majority_label`,
`test_samples_are_capped_and_unknown_groupings_refused`, `test_a_reviewer_groups_a_case_by_cluster`,
and `test_an_unknown_grouping_is_a_400`.

## Opaque record dispositions

For a record that `handling_for_item` reports as `OPAQUE`, `apps/records/opaque_review.py`
offers one decision path: `record_opaque_disposition`. It exists because the two obvious
alternatives are both bad. Leaving the record unreviewed forever is one failure. Marking it
reviewed with no trace is worse, because the file then looks reviewed while nobody saw it.

The decision is allowed but expensive:

- It refuses a record that *can* be displayed. If a renderer exists, the reviewer must look
  at the contents, not describe them.
- It needs a named, authenticated actor and one `OpaqueRecordDisposition.Basis` value. The three
  bases are `opened_elsewhere`, `described_by_custodian`, and `not_inspectable`.
- The reasoning must be at least `MIN_OPAQUE_REASONING` characters (80). It is the whole
  evidentiary basis for deciding a record nobody could open.
- The outcome is `RESPONSIVE`, `NON_RESPONSIVE`, or `WITHHELD`. Withholding requires an
  exemption citation, as it does for a readable record.
- One disposition per record. The row is append-only (`OpaqueRecordDisposition` uses
  `AppendOnlyModelMixin`).

The staff API exposes this as the `opaque-disposition` action on record items (see
`records_misc.py`). `test_media_and_opaque_review.py` covers the refusals and the
disposition rules.

## Audio and video review

Time-based media cannot be reduced to pages, so `apps/records/media_review.py` has its own
path. The rules mirror paper review:

- Every redaction cites an exemption, and the released copy is a new derived object.
- Redaction is applied by re-encoding. A reviewer marks each interval with one treatment:
  cut the interval, mute its audio, obscure the whole frame, or obscure a normalized region.
  Obscuring a region or muting audio is applied only to intervals a human marked.
  `create_media_redaction` validates the interval and, for an obscured region, the normalized box.
  It requires an exemption citation (the non-null `MediaRedaction.exemption` foreign key) and
  refuses records that are not audio or video. `void_media_redaction` voids a mark with a reason
  of at least ten characters.
- **Face detection is deliberately absent.** An automated blur that misses one frame would
  disclose a person, and no reviewer can verify a negative across thousands of frames.
- `render_media_redactions` refuses a record that is not media, refuses before a responsive
  verdict, refuses when nothing is marked, and refuses a redaction past the end of the media.
  It re-encodes with `libx264` and `aac` rather than copying streams, because a stream copy would
  keep the frames the redaction was meant to remove. Cut intervals are removed from both the
  video and audio streams. The rendered copy is stored under its own digest, and
  `_media_redaction_manifest` records the source digest and each applied redaction.
- `probe_media` uses external media tools through the converter sandbox. A missing tool raises
  `MediaToolUnavailable`, so nothing can be claimed about a file that was never inspected.

The API exposes `render-media-redactions` as an action, and a `media-redactions` viewset
with basename `media-redaction`.

## Change guidance

- Start in `handling.py` when a new media type or extension is added. Its tests
  (`test_handling.py`) pin the rules: the media type wins, unknown is opaque, and every path
  has a label and an actionable detail.
- Do not make a derivative replace the original, and do not let a failed render look empty.
  Keep `test_derivatives.py` passing for both.
- Keep the citation requirement and the reviewer-side checks on the reviewer side. Do not move
  them into an advisory path. A redaction group may be accepted only through the sampled batch
  path or by a reviewer selecting proposals, never by an advisory run.
- Do not reintroduce a second-review gate without a new decision; the gate was removed in
  migration `0069`.
- An opaque disposition should not become a convenience for "cannot open". Keep the reasoning
  floor and the refusal for renderable records.
- Scope: a change to redaction rendering may touch installment packaging. Run
  `test_installment_production.py` as well (see [installments and release](installments-and-release.md)).

## Focused validation

```bash
PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_handling apps.records.tests.test_derivatives apps.records.tests.test_record_review apps.records.tests.test_media_and_opaque_review --settings=config.test_settings
```

The Django runner prints complete failure output, so no output filter is needed.
