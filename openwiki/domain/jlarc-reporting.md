---
type: Domain
title: JLARC Annual Reporting
description: How the PSD401 PRR system builds the RCW 40.14.026 annual public-records metrics worksheet - the per-request classification, the annual Finance and Risk supplement, the fifteen metrics, the request log, the matter-kind scope, and the human-only transfer to JLARC. Read before changing any JLARC metric, classification, supplement, scope query, or worksheet export.
tags: [domain, jlarc, reporting, rcw-40-14-026, compliance, human-only]
openwiki:
  roles: [domain, integration]
  change_kinds: [reporting-metric, statutory-rule, human-only-action]
  source_paths: [apps/records/jlarc.py, apps/api/resources/jlarc.py, apps/api/resources/requests.py, apps/api/capabilities.py, apps/records/models.py]
  symbols: [build_jlarc_report, record_jlarc_annual_supplement, classify_request_for_jlarc, current_jlarc_supplement, JlarcReportViewSet, JlarcRequestMetrics, JlarcAnnualSupplement]
  test_paths: [apps/records/tests/test_jlarc.py, apps/api/tests/test_jlarc.py, apps/records/tests/test_matter_kinds.py]
  invariants:
    - "Request-level counts include only public_records matters; classifying any other matter kind is refused."
    - "Cost metrics fail closed: no worksheet is generated until a Records Officer has recorded the annual supplement for that year."
    - "Classifications and supplements are append-only revisions; the current row is the one with no superseded_by."
    - "Nothing is submitted to JLARC. The worksheet is a transfer aid for a human."
    - "Classification collects no new requester identity; the worksheet carries a SHA-256 digest of its core content."
    - "Staff minutes and in-app fee receipts are summed by date and are not filtered by matter kind."
  validation_commands: ["PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_jlarc apps.api.tests.test_jlarc --settings=config.test_settings"]
verified:
  - by: openwiki/0.9.0
    at: 2026-12-07T08:18:29.136Z
sources:
  - id: openwiki-source-7186cedf8dd9a024723fe541
    resource: repo://apps/api/capabilities.py
  - id: openwiki-source-421baa93faf4cd93e74b8128
    resource: repo://apps/api/resources/jlarc.py
  - id: openwiki-source-e73f4e4fd07287b2307be245
    resource: repo://apps/api/resources/requests.py
  - id: openwiki-source-2d469a6994845f26fea9b7f3
    resource: repo://apps/records/jlarc.py
  - id: openwiki-source-25cecb85276a5f584faf13aa
    resource: repo://apps/records/migrations/0025_jlarcannualsupplement_jlarcrequestmetrics.py
  - id: openwiki-source-852c95854b1a353a4176cbe4
    resource: repo://apps/records/models.py
  - id: openwiki-source-83bff70eb2defa7cb0abc818
    resource: repo://apps/records/tests/test_jlarc.py
  - id: openwiki-source-abe776ca3fffa9655734e5c1
    resource: repo://apps/records/tests/test_matter_kinds.py
  - id: openwiki-source-dcaf88e74f4edde4b525f0b9
    resource: repo://docs/compliance-rules.md
  - id: openwiki-source-2de1487258186702b47b5302
    resource: repo://docs/decisions/0004-matter-kinds.md
generated: { by: "openwiki/0.9.0", at: "2026-12-07T08:18:29.136Z" }
---

# JLARC Annual Reporting

PSD401 PRR produces the annual public-records worksheet that the district reports to the
Joint Legislative Audit and Review Committee under **RCW 40.14.026**. The module
[`apps/records/jlarc.py`](../../apps/records/jlarc.py) says what it is for in its
docstring: reproducible annual metrics and public-request log data. The worksheet is
an input to a person who transfers it into JLARC's online system. The application never
submits it.

The reporting year's numbers come from two sources. Request-level facts come from the
case records the system already keeps. Facts that no case record holds, such as Finance,
Risk, and HR costs and the district's own claim counts, come from a Records Officer's
annual supplement. Both sources are append-only, so the worksheet can be regenerated and
its digest checked.

## Applicability by matter kind

JLARC reporting applies to **`public_records` matters only**. Under
[Rule 13 of the compliance rules](../../docs/compliance-rules.md), the JLARC report belongs to
the RCW 42.56 public-records kind alone. The other two kinds, `litigation_discovery` and
`ferpa_parent`, are not requests under RCW 42.56 and are not part of the District's RCW
40.14.026 numbers ([decision 0004](../../docs/decisions/0004-matter-kinds.md)). The
[matter kinds](matter-kinds.md) page defines those kinds.

Two enforcement points exist:

- **Report scope.** `build_jlarc_report` reads `PublicRecordsRequest.objects.public_records()`,
  so request-level counts, the request log, and the per-request metrics never see the other
  kinds.
- **Classification guard.** `classify_request_for_jlarc` refuses any non-public-records
  matter with a validation error, instead of storing a value that a later report would have
  to skip.

Known gap: two inputs are not filtered by matter kind. Metric 10 (staff time) sums every
`TimeEntry` dated in the period, and the in-app part of metric 15 sums every `FeePayment`
received in the period. Both regardless of which request they belong to. Time and payments
on litigation or FERPA matters therefore flow into those two figures. Treat this as an open
scope question to resolve before the next submission, not as the documented behavior.

## Why it is shaped this way

- **Statutory scope.** The statute counts public-records requests under RCW 42.56. The
  request-level queries are scoped as described above, and the classification guard refuses
  other kinds outright.
- **No guessing.** A cost metric with no supplement stops the whole worksheet with a
  validation error instead of reporting zero. Where a number cannot be derived, the report
  says so in `quality_warnings` rather than inventing a value.
- **Human judgment and minimal data.** Classification records the requester's type only
  when it is voluntarily known (the default is `unknown`), and it stores no new requester
  identity. The request log, however, copies the requester's name and email from the
  existing case record. Treat the worksheet and its CSV as sensitive; the CSV response is
  `no-store, private`, as the view sets it.
- **Human-only action.** Both writes are capabilities marked `human_confirmation` with
  `risk=high` in the capability catalog ([agent parity](../architecture/agent-parity.md)).
  The worksheet export is marked `human_external_transfer`.

## Inputs to a report

`build_jlarc_report(reporting_year)` builds one deterministic dictionary from:

| Source | What it contributes |
|---|---|
| `PublicRecordsRequest` (public records only, `CLOSED_DUPLICATE` excluded) | Received, open-at-start, and closed counts; the request log |
| `StatusEvent` (`CLARIFICATION`) | Requests where clarification was sought |
| `EstimateRevision` | Estimates whose new date falls after the statutory response due date |
| `RecordItem` withholding and `Redaction` rows | Denials in full or part and the most common citations |
| `JlarcRequestMetrics` (current revision) | Requester type, fulfillment format, scanning fact, and the produced and withheld descriptions |
| `TimeEntry` and the supplement's unallocated minutes | Estimated staff time (not filtered by matter kind; see above) |
| `FeePayment` and `customized_service_cost` on assessments | Expenses recovered in the application (not filtered by matter kind; see above), and customized-service recovery |
| `JlarcAnnualSupplement` (current revision) | Cost, claim, litigation, retention, and recovered-expense inputs |

### Period logic

The reporting period is the calendar year in the current Django timezone: `start` is January 1
and `end` is the following January 1, exclusive. A request is in scope if it was received
before `end` and either is still open or closed on or after `start`. From that set:

- **Received** means `received_at` falls inside the period.
- **Open at start** means received before the period and not closed before `start`.
- **Closed** means `closed_at` falls inside the period. Carryover requests closed in the period
  are counted there as well.

Disposition days are calendar days from the local received date to the local closed date, with
a minimum of one day per closed request. Median and average are reported as two-decimal strings,
and `0.00` when nothing closed.

### Baseline and metrics

The report has a `baseline` block (open at start, received, closed, and carryover counts),
then `metrics` keyed `"1"` through `"15"`, each with a `label`. The metrics cover:

1. Requests closed within five business days (a count, not a share). Abandoned, non-request, and
   duplicate closures are excluded from the eligible set.
2. Requests given an estimate whose new date falls after the statutory due date. The label says
   "beyond five business days", but the code compares against the statutory due date.
3. Days to final disposition: count, total, median, and average.
4. Requests where clarification was sought.
5. Denials: `denied_in_full` counts only `DENIED` status. `partially_denied_or_redacted` counts
   closed requests with withheld items or live redactions. The ten most common citations are
   listed.
6. Abandoned requests (withdrawn or abandoned closures).
7. Requester type, counted over every received request. Requests without a current classification
   fall into `unknown`.
8. Fulfillment format of closed requests, with percentages.
9. Requests involving physical scanning.
10. Estimated staff time: time entries plus unallocated minutes, with hours and an average per
    request workload.
11. Estimated fulfillment costs: staff compensation, legal review, and supplies and services, with
    an average per request workload.
12. Claims filed, with breakdowns by type and by exemption.
13. Public-records litigation costs.
14. Records management and retention costs.
15. Expenses recovered from requesters: in-app receipts, other recovered expenses, and customized-
    service charges recovered.

The `guidance` block names `RCW 40.14.026(4)-(6)`, the metric-guidance version, and the
submission rule. `data_sha256` is the digest of the core content, and `generated_at` is stamped
outside it.

A closed request is placed in a format bucket only from evidence: its recorded
classification, its closure status (denied, withdrawn, abandoned, non-request, duplicate, or
no-records closures count as no-fulfillment), or a released installment (counted as
electronic). Anything else is listed as `unclassified` and named in a quality warning. A
`CLOSED_NO_RECORDS` closure is not counted as a denial.

### Quality warnings and the request log

`quality_warnings` names three conditions: closed requests with unclassified fulfillment format,
partial customized-service payments that need manual allocation, and closed requests missing a
production or withholding description for the request log. The request log has one row per
in-scope request, with the request number, requester identity, received date, original request
text, produced and withheld descriptions, withholding citations, and final disposition date.

## Revisions and the current row

Each write appends a new row. `revision` increments, `supersedes` links the new row to the
previous one, and the old row gets `superseded_by`. The current row is the one with no
`superseded_by`. Both models use `AppendOnlyManager`. The supplement also uses
`AppendOnlyModelMixin`. Database triggers from migration
`0025_jlarcannualsupplement_jlarcrequestmetrics` reject mutation of both tables. Both carry
a unique `(request, revision)` or `(reporting_year, revision)` constraint. The supplement adds
check constraints for a reporting year of 2017 or later and for nonnegative costs.

Supplement input rules:

- `claims_by_type`, when present, must total exactly the number of claims filed.
- `claims_by_exemption` may not total more than the number of claims filed.
- Every money field is rounded to cents and must be nonnegative and finite.
- `methodology_notes` must be substantive (at least ten characters).

Every write also appends an audit row: `jlarc.request_classified` or
`jlarc.supplement_recorded`. The supplement's audit row records the fulfillment-cost total and
the claim count, and carries the methodology note as its reason.

<!-- openwiki: mermaid parse failed and this diagram was converted to a text fence so it does not break rendering. Fix the diagram source and restore the mermaid fence. Parser error: Heuristic: a semicolon inside a label breaks rendering; rephrase the label. -->
```text
flowchart TD
    A[Records Officer classifies a request] -->|public_records only; others refused| B[Append JlarcRequestMetrics revision]
    C[Records Officer records annual supplement] --> D[Append JlarcAnnualSupplement revision]
    B --> E[build_jlarc_report year]
    D --> E
    E -->|no current supplement| F[Validation error; no worksheet is produced]
    E -->|supplement present| G[Baseline, fifteen metrics, request log, warnings]
    G --> H[SHA-256 over core content]
    H --> I[Staff reviewer downloads CSV worksheet]
    I --> J[Human transfers worksheet into JLARC's online system]
```

Caption: classification and the supplement are the only writes. Report generation reads
current revisions and never writes. Nothing leaves the application except a human-downloaded
CSV.

## Access

| Endpoint | Action | Roles |
|---|---|---|
| `GET /api/staff/jlarc-reports/{year}/` | `JlarcReportViewSet.retrieve` | records officer, reviewer, admin |
| `GET /api/staff/jlarc-reports/{year}/export-csv/` | `export_csv` | records officer, reviewer, admin |
| `POST /api/staff/jlarc-reports/{year}/supplement/` | `supplement` | records officer |
| `POST /api/staff/requests/{number}/jlarc-classification/` | `RequestsViewSet.jlarc_classification` | records officer |

The `{year}` lookup is four digits, and the supplement must fall between 2017 and the current
year. The CSV is a flat `metric, field, value` table that carries the baseline, every metric
field, the digest, and the quality warnings; it does not include the request log. The request
serializer exposes `jlarc_metrics` on a case, and only the current snapshot appears there. The
capability IDs are `jlarc_reports.retrieve`, `jlarc_reports.export_csv`,
`jlarc_reports.record_supplement`, and `requests.classify_jlarc` in
`apps/api/capabilities.py`.

## Change guidance

- **Changing a metric** means changing `build_jlarc_report` and its test together. Update
  the `metric_guidance_version` string only when the statutory guidance itself changes. It
  is a claim about which guidance the figures follow, not a build number.
- **Changing scope.** Any change to which matter kinds feed a figure must name the kinds it
  applies to, as [Rule 13](../../docs/compliance-rules.md) requires. Resolve the staff-time and
  fee-receipt gap above before relying on metrics 10 and 15 for a submission.
- **Adding a supplement field** needs a model field and a check constraint if it is a
  cost, a migration, the `SUPPLEMENT_MONEY_FIELDS` or the input serializer, and a line in the
  capability's description. Do not make the field derivable from requests if an officer must
  supply it.
- **Adding a classification value** means changing the model `TextChoices`, the migration,
  and the report's tallies. An unclassified closed request must still surface as a warning.
- **Scope boundary.** Do not add submission, scheduling, or an automatic classification path.
  Those would cross the human-only rule in [compliance](compliance.md) and the capability
  constraints above.
- **Focused tests.** `apps/records/tests/test_jlarc.py` covers append-only classification,
  supplement revisions and officer authority, the fifteen-metric baseline with the request
  log and quality warnings, the fail-closed cost path, and the rule that a no-records closure
  is not a denial. `apps/records/tests/test_matter_kinds.py` covers the public-records-only
  count (with the matter-kind invariant test) and the classification refusal. The test
  fixtures in that file include no time entries or fee payments on non-public-records matters, so
  the gap above is not exercised. `apps/api/tests/test_jlarc.py` covers the HTTP roles and the
  CSV export.
- **Minimal validation.** `PYTHON_DOTENV_DISABLED=1 python manage.py test apps.records.tests.test_jlarc apps.api.tests.test_jlarc --settings=config.test_settings`.
  Add `apps.records.tests.test_matter_kinds` when the scope or the kind guard changes. The
  full `apps` suite is needed only when a shared capability or permission change crosses modules.

Related: [Matter kinds](matter-kinds.md) (which cases count), [Requests](requests.md)
(the lifecycle and the statuses the report reads), [Fees and deposits](fees-and-deposits.md)
(the payments behind recovered expenses), [Compliance](compliance.md) (the human-only rule),
and [Agent parity](../architecture/agent-parity.md) (the capability catalog).
