---
type: Domain
title: Record Facts and Tags
description: The record-level facts PSD401 PRR stores for retained email records (parsed headers, body digest, custodian mailboxes), the six deterministic review tags derived from them, and the administrator-managed counsel-domain list that feeds the privilege queue. Explains why facts and tags are descriptive metadata that never decide responsiveness, exemption, or privilege by themselves.
tags: [domain, record-facts, email-metadata, custodians, review-tags, counsel-domains, privilege-queue]
openwiki:
  roles: [domain, integration]
  change_kinds: [email-metadata, review-tags, custodians, counsel-domains]
  source_paths: [apps/api/resources/counsel_domains.py, apps/records/models.py, apps/records/email_metadata.py, apps/records/record_tags.py, apps/records/vault_metadata.py, apps/records/vault_ingest.py, apps/records/clusters.py, apps/records/readable.py, apps/records/management/commands/backfill_record_email_metadata.py, apps/records/management/commands/backfill_vault_custodians.py, apps/records/management/commands/fold_duplicate_record_copies.py, apps/records/management/commands/seed_systems.py, apps/configuration/registry.py, apps/records/tests/test_review_throughput.py, frontend/src/pages/CounselDomains.tsx, docs/custodian-gap-analysis.md]
  symbols: [parse_email_metadata, EmailMetadata, as_record_item_fields, parse_delivered_to, single_address, parse_metadata_csv, custodian_accounts, tag_queries, annotate_tags, filter_by_tag, tags_for_item, attach_custodians, attach_csv_sets_to_sole_records, RecordItemCustodian, CounselDomain, CounselDomainViewSet, CounselDomains, cluster_records, readable_text]
  test_paths: [apps/records/tests/test_review_throughput.py, apps/records/tests/test_vault_custodian_metadata.py, apps/records/tests/test_vault_ingest.py, apps/api/tests/test_review_throughput_api.py]
  invariants:
    - Email facts describe the message only; no fact is a responsiveness, exemption, or privilege decision.
    - A tag and the filter for that tag are the same predicate, so a row and a filter cannot disagree.
    - Tags that route to the privilege queue never withhold a record by themselves.
  validation_commands: ["PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_review_throughput apps.records.tests.test_vault_custodian_metadata --settings=config.test_settings"]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-21T08:16:58.523Z
sources:
  - id: openwiki-source-6b4b0852f85f90cdc4c82ada
    resource: repo://apps/api/resources/counsel_domains.py
  - id: openwiki-source-e64a6fa5c900a6dc9bacea2b
    resource: repo://apps/configuration/registry.py
  - id: openwiki-source-a2e373d701488b1fa4055bc9
    resource: repo://apps/records/clusters.py
  - id: openwiki-source-989215ede87e0901939d4296
    resource: repo://apps/records/email_metadata.py
  - id: openwiki-source-c40614c7207f0a91ddf7364e
    resource: repo://apps/records/management/commands/backfill_record_email_metadata.py
  - id: openwiki-source-2c65c4dd680f66c05b8f60e2
    resource: repo://apps/records/management/commands/backfill_vault_custodians.py
  - id: openwiki-source-57258422ea5b01aa9bd7db22
    resource: repo://apps/records/management/commands/fold_duplicate_record_copies.py
  - id: openwiki-source-c2d34ba9b3539cc104171bf0
    resource: repo://apps/records/management/commands/seed_systems.py
  - id: openwiki-source-852c95854b1a353a4176cbe4
    resource: repo://apps/records/models.py
  - id: openwiki-source-814e47c433db7181a3c82ca3
    resource: repo://apps/records/readable.py
  - id: openwiki-source-8eab77d2fcd096dc4dac1950
    resource: repo://apps/records/record_tags.py
  - id: openwiki-source-34ff3bd274d0c5df693ca38f
    resource: repo://apps/records/tests/test_review_throughput.py
  - id: openwiki-source-7fe962edc3ab90fa500251fc
    resource: repo://apps/records/vault_ingest.py
  - id: openwiki-source-0765842614566d11a45aa42f
    resource: repo://apps/records/vault_metadata.py
  - id: openwiki-source-a1a0bba855f0eb10f58fa4ed
    resource: repo://docs/custodian-gap-analysis.md
generated: { by: "openwiki/0.9.0", at: "2026-12-21T08:16:58.523Z" }
---

# Record Facts and Tags

Retained records carry two kinds of descriptive metadata. **Facts** are values read from a
message or export and stored on the record: parsed headers, a body digest, and the mailboxes
where a copy was found. **Tags** are labels derived deterministically from those facts so a
reviewer can sort and filter. Both are descriptive metadata. Neither decides whether a record is
responsive, exempt, or privileged. The module docstrings in `apps/records/email_metadata.py` and
`apps/records/record_tags.py` state this boundary, and every legal decision stays with a named
human. A tag can route a record into the privilege queue for a person to read. Withholding still
requires a named reviewer and an exemption citation, as described in
[record review and handling](record-review-and-handling.md).

The same extraction runs in two places, so a record created today and a record migrated from a
retained raw message describe themselves the same way. Vault ingest calls it when a message is
processed, and the backfill commands call it for records created earlier.

```mermaid
flowchart LR
    raw[Retained raw message] --> parse[parse_email_metadata]
    parse --> facts[RecordItem email columns]
    parse --> dedup{Message-ID plus body digest seen?}
    dedup -- yes --> attach[attach_custodians on surviving record]
    dedup -- no --> convert[Convert and store new record]
    facts --> tags[tag_queries: tags and filters]
    attach --> custodians[RecordItemCustodian rows]
    tags --> queue[Review lists, clusters, privilege queue]
```

## Email facts

`parse_email_metadata(raw_message)` returns an `EmailMetadata` value with:

- `message_id` and `in_reply_to`, bounded to the RFC 5322 width
- sender, recipients, and CC lists, plus `sender_domain` (the domain of the first From address)
- `sent_at`, parsed from the Date header; a missing, malformed, or zone-less Date yields no value
  rather than a guessed one
- `auto_submitted`, `list_id`, and `precedence`, which carry the machine-generated and bulk signals.
  When `List-Id` is absent, the `List-Unsubscribe` header is recorded in its place
- `has_calendar_part`, set when a `text/calendar` part or an `.ics` attachment is present
- `body_sha256`, a digest of the normalized text of the plain and HTML body parts. Attachments are
  excluded. A message with no text returns an empty digest rather than the digest of nothing

`body_sha256` is what makes duplicates detectable. Two copies of one message delivered to
different mailboxes share it. Two different messages that happen to carry the same Message-ID
do not, because a Message-ID is sender-supplied and a mail merge can reuse one across different
bodies. An empty digest means the message cannot corroborate its own Message-ID, so deduplication
falls back to the byte and rendered-content hashes.

`EmailMetadata.as_record_item_fields()` maps the value onto the `RecordItem` columns added by
migration `0042_record_email_metadata_and_custodians`. `RECORD_ITEM_METADATA_FIELDS` is derived
from that method so a metadata-only save cannot drift from it.

Header values are cleaned of control characters and truncated to fixed widths, so a hostile
header cannot overflow a column. Undecodable or invented charsets fall back to UTF-8 with
replacement characters instead of raising, because one bad message must not fail a whole Vault
export object.

## Custodians

A custodian is a mailbox or system a record was actually found in. `RecordItemCustodian` stores
one row per location for a record, with a uniqueness constraint on record and custodian. A single
message sent to several district accounts is one public record, and review sees it once, while
this table keeps the full custodial record of where it lives.

Custodian sources:

- **Collection task.** `task_custodians` returns the mailboxes a collection task searched.
- **Vault metadata CSV.** `apps/records/vault_metadata.py` parses the export's
  `<export>-metadata.csv`, which lists one `Account` per copy of each `Rfc822MessageId`.
  `parse_metadata_csv` is pure and tolerant: unexpected columns produce an empty result instead of
  an error. Parsing is descriptive only and never changes review state.
- **Delivered-To header.** `parse_delivered_to` names the single mailbox one raw copy was delivered
  to. A message with several `Delivered-To` headers, or none, names nothing, because the last hop
  of a forwarded chain is not reliably the keeping mailbox.

Every candidate passes `custodian_accounts`, which is the enforcement boundary. An address is
kept only if it is one unambiguous address and its domain exactly matches
`PRR_CUSTODIAN_ACCOUNT_DOMAINS`, which defaults to the district mail domain. Everything else is
counted in the run's report and never listed by address. Student mailboxes are the case this
guards against. `PRR_CUSTODIAN_ACCOUNT_DOMAINS` is deliberately separate from the
`PRR_DISTRICT_EMAIL_DOMAINS` list used for the `external_sender` tag, so widening a review aid
cannot widen what is written as custody evidence.

`attach_custodians(item, task, extra_custodians)` in `vault_ingest.py` writes the rows. It runs on
creation and on every deduplication, so a surviving record still names every mailbox that held a
copy. The primary `custodian` field is filled only when it is empty. The task's own list is kept
and is never second-guessed by the CSV.

`attach_csv_sets_to_sole_records` gives the CSV's account set to a record only after the whole
export has been read and the record is the sole live copy of its Message-ID in its request. The
decision is made once, under the request's row lock. A Message-ID shared by several live copies
is resolved per copy from each copy's own `Delivered-To` header, because the CSV describes every
copy at once and would otherwise name a hundred mailboxes on a hundred records.

Backfill and fold commands:

- `backfill_vault_custodians` applies the same custody rules to records ingested before the CSV was
  read. It is a human operation with a dry run by default, `--commit` to write, and `--run-by` to
  attribute the audit row. A record marked duplicate is skipped rather than revived, and each write
  re-reads its record under a lock.
- `backfill_record_email_metadata` fills the email columns for records created before extraction
  existed. Migration `0042` split earlier joined custodian strings into rows.
- `fold_duplicate_record_copies` uses the Message-ID and body digest to find copies that may be
  folded. `_ineligible` rejects any copy that cannot be folded safely. Where a command offers a
  dry-run option, use it before committing a change.

### Scope of the custodian record

The custodian rows record mailboxes that a Vault export or a collection task named. They do not
describe the whole universe of places a responsive record could live. The design-review record
`docs/custodian-gap-analysis.md` separates three tiers: automated connectors (Google Vault and
Avigilon Alta), registry-routed manual tasks for other vendor systems, and procedure-based sources
that no system holds, such as personal devices, board members' personal accounts, and athletics
messaging. The analysis treats the last tier as the highest-risk gap and covers it with
procedures, not connectors. Custodian rows therefore cannot show that a search was adequate on
their own. The `RecordSystem` registry, pre-seeded by `seed_systems`, carries the custodian job titles and
checklists for those other locations. The two custodian-related settings are declared in
`apps/configuration/registry.py`. Its custodian fields name a role, not a person,
and the analysis lists assigning mailboxes to each registry role as open work.

## Review tags

`apps/records/record_tags.py` defines six tags. Each tag is a `Q` predicate, defined once:

| Tag | Meaning |
|---|---|
| `auto_reply` | Machine-generated: a non-empty or non-`no` `Auto-Submitted`, a `Precedence` of `auto_reply`, or an out-of-office phrase in the record's original filename |
| `calendar` | A calendar part or `.ics` attachment (`email_has_calendar_part`) |
| `bulk_list` | A `List-Id` (or list unsubscribe), or a `Precedence` of `bulk`, `list`, or `junk` |
| `external_sender` | Sending domain is not one of the `PRR_DISTRICT_EMAIL_DOMAINS` mail domains |
| `counsel_domain` | A domain on the active administrator-managed counsel list appears as the sender domain, or as a full address in From, To, or CC |
| `privilege_marker` | An attorney-client or work-product phrase appears in the original filename or the extracted text |

`tag_queries(counsel=...)` returns the predicate for each tag. `annotate_tags` attaches them to a
queryset as `tag_<name>` boolean annotations, and `filter_by_tag` filters on the same predicate.
Display and filtering cannot disagree. `tags_for_item` returns the tags for one record in display
order. It reads the annotations when present and otherwise runs one bounded query, so a tag is
not silently dropped.

Two configuration-driven tags have an explicit empty state:

- `external_sender` is always false when `PRR_DISTRICT_EMAIL_DOMAINS` is empty. Tagging every
  record external on an unset setting would be a confident claim with no basis.
- `counsel_domain` matches nothing until an administrator enters a domain. Inactive entries stop
  tagging.

`PRIVILEGE_TAGS` (`counsel_domain` and `privilege_marker`) define the privilege queue. Asking
`filter_by_tag` for `privilege` returns their union, and an unknown tag name returns no records.
A tag never withholds anything, and the tag set is advisory: a tag tells a reviewer where to look,
not what the law requires.

## How facts and tags feed review and exemptions

Facts and tags flow one way into review:

1. Facts are stored on the `RecordItem` at ingest or by backfill.
2. Tags are computed from those facts and the current counsel list, never stored as a judgment.
3. The privilege queue (`counsel_domain` or `privilege_marker`) and other tag filters only order
   and group what a human reads. Clusters in `apps/records/clusters.py` are a way to look at
   records and decide nothing.
4. A withheld outcome still needs a named reviewer and an `ExemptionCitation` linked through
   `RecordItemWithholdingExemption`, which is unchanged by any tag. The withholding and
   exemption model is described in [record review and handling](record-review-and-handling.md).

Because of this, a fact that is wrong or a tag that is missing can cause a record to be read late
or grouped incorrectly, but it cannot on its own release or withhold a record. Changes that would
make a tag gate an outcome belong in the human-review path.

### Counsel-domain list

The counsel list is the `CounselDomain` model in `apps/records/models.py`, seeded empty. It holds
only the district's own counsel, since privilege attaches to communications with those lawyers. An
outside firm needs no entry, because the `external_sender` tag already separates it. The model
stores `domain` (unique, up to 253 characters), an optional `note`, an `active` flag, and
timestamps, and it is ordered by domain. An entry has one effect: records that touch the domain
carry `counsel_domain` and appear in the privilege queue.

Application Admins maintain it through `CounselDomainViewSet` in
[`apps/api/resources/counsel_domains.py`](../../apps/api/resources/counsel_domains.py), served at
`/api/staff/counsel-domains/`. The viewset allows only the admin role and sets
`allow_readonly_agent = False`, so read-only agents cannot use it. The serializer validates each
entry as one exact email domain: it trims whitespace, lowercases, strips a leading `@`, and rejects
anything that does not match the exact-domain pattern, so one mistyped entry cannot widen the tag.
Each create, update, and delete writes a `records.counsel_domain_*` audit event (created, updated,
or deleted), and an update records the prior domain, note, and active state.

The staff screen `frontend/src/pages/CounselDomains.tsx` ("District counsel domains") lists entries
with domain, note, and Active or Inactive status. It creates and edits entries through the same
endpoint, and it removes them by DELETE after confirmation. Its subtitle and empty state say that
an entry only tags records into the privilege queue and withholds nothing. When the list is empty,
nothing is tagged as district counsel. Changes to the list are a configuration decision, not a
code change.

Focused tests: the counsel-domain cases in `apps/records/tests/test_review_throughput.py` cover
tagging nothing until an entry exists, matching a counsel address in From, To, or CC (including a
second address in a multi-address From), rejecting a lookalike domain, and inactive entries no
longer tagging. `apps/records/tests/test_review_throughput.py` also checks that displayed and
filtered tags agree and that the privilege queue is the union of the two privilege tags. The
endpoint is covered by `apps/api/tests/test_review_throughput_api.py`.

## Clusters and reading copies

Two read-only views sit on top of these facts:

- `cluster_records` in `apps/records/clusters.py` groups a case's records by email thread
  (`In-Reply-To` to `Message-ID`), sender (the list ID, otherwise the sending domain), tag, or AI
  suggestion band. A cluster is a way to look at records. It decides nothing.
- `readable_text` in `apps/records/readable.py` returns a reading copy of `ocr_text` with email
  markup removed. Real HTML elements and Office-namespaced tags are stripped, while ordinary text
  such as `<REDACTED>` or an address in angle brackets is kept. `ocr_text` itself is never changed.
  `record_reading_text` audits each view as `record.text_viewed` and serves at most
  `READABLE_TEXT_LIMIT` characters.

## Change guidance

- Add a new header fact in `email_metadata.py` and extend `EmailMetadata` and
  `as_record_item_fields()` together. Backfill commands must reach the new field, and the
  migration must not invent values for old rows.
- Add a tag by adding one `Q` in `tag_queries`, a name in `TAG_NAMES`, and a label in
  `TAG_LABELS`. Do not add a second filter path. Test that the tag and its filter agree.
- Keep tags advisory. A new tag that could cause a record to be withheld or released needs the
  privilege or human-review path, not a shortcut.
- Widen `PRR_CUSTODIAN_ACCOUNT_DOMAINS` only by an exact staff domain, and never with a student
  domain. Changing it changes what is written as custody evidence, so treat it as a records
  decision.
- Use `apps.records.tests.test_review_throughput` for tag and header behavior, and
  `apps.records.tests.test_vault_custodian_metadata` for custodians. Ingest idempotency is in
  `apps.records.tests.test_vault_ingest`.
