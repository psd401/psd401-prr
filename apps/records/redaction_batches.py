# ABOUTME: Redaction proposals a group at a time: decide the selected ones together, or
# ABOUTME: accept a group after a sampled check (#40); and build every ready redacted PDF.
"""Redaction proposals, a group at a time.

A group is the pending proposals on one case with one exemption and one
pattern (``RedactionProposal.Pattern``). With ``PRR_TRUST_REDACTION_MODE`` set
to ``batch`` (an in-app setting: admin-only, with a reason; there is no
automatic mode), a reviewer may accept a group after a random sample of
``PRR_TRUST_BATCH_SAMPLE_SIZE`` proposals: they accept or reject each sampled
proposal, a rejection carrying its reason. Only if every sampled proposal is
accepted are the rest accepted. Every acceptance goes through
``redaction_ai.accept_redaction_proposal`` and therefore ``create_redaction``
with the proposal's own box and exemption citation (rule 3). One
rejection blocks the group: the sample decisions stand (and are counted), the
rest stay pending, and no new batch may cover them; they are decided one at a
time. A proposal that became undecidable since
the batch opened (decided, record no longer responsive, source changed) is
skipped and counted, never forced.

A reviewer may also open a group, see every pending proposal in it on its own
page, and accept or dismiss the ones they select in one action
(``decide_selected_proposals``). That is not acceptance by sample: each
proposal decided was listed to the person and chosen by them, so it needs no
trust setting, and a group a sampled check blocked can be finished this way.

``build_ready_redacted_records`` renders the redacted PDF for every responsive
record on the case whose active redactions are not yet rendered. A record with
no redactions is not part of it.
"""

import random
from collections import defaultdict
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Exists, OuterRef
from django.utils import timezone

from apps.audit.models import audit
from apps.configuration import runtime

from .models import (
    AdvisoryRun,
    PublicRecordsRequest,
    RecordItem,
    Redaction,
    RedactionBatch,
    RedactionProposal,
    RedactionProposalDecision,
)
from .redaction_ai import accept_redaction_proposal, reject_redaction_proposal
from .review import _require_reviewer, render_redacted_record

MAX_GROUP_PROPOSALS = 2000
#: Each acceptance opens the retained PDF, so one call stays well inside the
#: web request timeout; the staff screen sends a larger selection in parts.
MAX_SELECTED_PROPOSALS = 50
_random = random.SystemRandom()


def pending_proposals():
    """Proposals on responsive records that no person has decided yet, on
    any case. The stage rail counts these per case from the same rule.

    A completed newer analysis of the same record replaces the older one's
    undecided proposals, as it does in the record's own workspace: accepting
    both would redact the same line twice."""
    return RedactionProposal.objects.filter(
        record_item__review_state=RecordItem.ReviewState.RESPONSIVE,
    ).exclude(
        Exists(RedactionProposalDecision.objects.filter(proposal=OuterRef("pk")))
    ).exclude(
        Exists(AdvisoryRun.objects.filter(
            record_item=OuterRef("record_item"),
            kind=AdvisoryRun.Kind.RECORD_REDACTIONS,
            state=AdvisoryRun.State.COMPLETE,
            created_at__gt=OuterRef("advisory_run__created_at"),
        ))
    )


def _pending(request: PublicRecordsRequest):
    return pending_proposals().filter(record_item__request=request).select_related("exemption")


def pending_proposal_count(request: PublicRecordsRequest) -> int:
    """Proposals on this case still waiting for a person's decision."""
    return _pending(request).count()


def proposal_groups(request: PublicRecordsRequest) -> list[dict[str, Any]]:
    """Pending proposals by exemption and pattern, largest group first."""
    groups: dict[tuple[int, str], dict[str, Any]] = {}
    records: dict[tuple[int, str], set] = defaultdict(set)
    for proposal in _pending(request).order_by("pk"):
        key = (proposal.exemption_id, proposal.pattern)
        group = groups.setdefault(key, {
            "exemption_id": proposal.exemption_id,
            "exemption_citation": proposal.exemption.citation,
            "exemption_name": proposal.exemption.short_name,
            "pattern": proposal.pattern,
            "pattern_label": RedactionProposal.Pattern(proposal.pattern).label,
            "pending": 0,
            "records": 0,
        })
        group["pending"] += 1
        records[key].add(proposal.record_item_id)
    for key, group in groups.items():
        group["records"] = len(records[key])
    return sorted(groups.values(), key=lambda g: (-g["pending"], g["exemption_citation"], g["pattern"]))


def group_proposals(
    request, *, exemption_id, pattern, limit,
) -> tuple[list[RedactionProposal], int]:
    """The first ``limit`` pending proposals in one group, in reading order
    record by record, and how many the group holds."""
    rows = (
        _pending(request)
        .filter(exemption_id=exemption_id, pattern=pattern)
        .select_related("record_item")
        .order_by(
            "record_item__original_filename", "record_item_id", "page_number", "y0", "x0", "pk",
        )
    )
    return list(rows[:limit]), rows.count()


@transaction.atomic
def create_redaction_batch(request, *, exemption_id, pattern, actor) -> RedactionBatch:
    """Open a group batch and draw its sample. Opening decides nothing."""
    _require_reviewer(actor)
    if runtime.get("PRR_TRUST_REDACTION_MODE") != "batch":
        raise ValidationError("The trust policy does not allow accepting proposals as a group.")
    # Lock the case row (the result is not needed, only the lock).
    PublicRecordsRequest.objects.select_for_update().filter(pk=request.pk).first()
    ids = [
        str(pk)
        for pk in _pending(request)
        .filter(exemption_id=exemption_id, pattern=pattern)
        .order_by("pk")
        .values_list("pk", flat=True)
    ]
    if not ids:
        raise ValidationError("No pending proposal is left in this group.")
    if len(ids) > MAX_GROUP_PROPOSALS:
        raise ValidationError(
            f"One group covers at most {MAX_GROUP_PROPOSALS} proposals."
        )
    # A blocked group goes back to one-at-a-time review for good: a fresh
    # sample over the same proposals would undo the rejection.
    wanted = set(ids)
    if any(
        wanted.intersection(blocked.proposal_ids)
        for blocked in RedactionBatch.objects.filter(
            request=request, outcome=RedactionBatch.Outcome.BLOCKED,
        )
    ):
        raise ValidationError(
            "A batch over some of these proposals was blocked by a rejection; "
            "decide them one at a time."
        )
    for open_batch in RedactionBatch.objects.filter(
        request=request, exemption_id=exemption_id, pattern=pattern,
        outcome=RedactionBatch.Outcome.OPEN,
    ):
        if open_batch.proposal_ids == ids:
            return open_batch
    size = runtime.get("PRR_TRUST_BATCH_SAMPLE_SIZE")
    batch = RedactionBatch.objects.create(
        request=request,
        exemption_id=exemption_id,
        pattern=pattern,
        proposal_ids=ids,
        sample_ids=sorted(_random.sample(ids, min(size, len(ids)))),
        created_by=actor,
    )
    audit(
        "redaction.batch_created",
        target=request.number,
        actor=actor,
        batch_id=batch.pk,
        exemption_id=exemption_id,
        pattern=pattern,
        proposal_count=len(ids),
        sample_size=len(batch.sample_ids),
    )
    return batch


def _accept_as_proposed(proposal, actor, explanation="") -> None:
    accept_redaction_proposal(
        proposal.pk,
        actor=actor,
        page_number=proposal.page_number,
        x0=proposal.x0,
        y0=proposal.y0,
        x1=proposal.x1,
        y1=proposal.y1,
        exemption_id=proposal.exemption_id,
        explanation=explanation,
    )


def _accept(proposal_id, actor) -> bool:
    """Accept one proposal as proposed; False if it is no longer decidable."""
    proposal = RedactionProposal.objects.get(pk=proposal_id)
    try:
        with transaction.atomic():
            _accept_as_proposed(proposal, actor)
    except ValidationError:
        return False
    return True


def decide_selected_proposals(
    request, *, proposal_ids, accept: bool, actor, reason="", explanation="",
) -> dict[str, Any]:
    """Accept, or dismiss with one reason, the proposals a reviewer selected.

    Each is its own decision through the one-at-a-time service, so one that can
    no longer be decided is named with why and does not stop the others.
    ``explanation`` prints on the requester's exemption log, so it is only ever
    what the reviewer typed, never the model's rationale.
    """
    _require_reviewer(actor)
    ids = list(dict.fromkeys(str(pk) for pk in proposal_ids))
    if not ids:
        raise ValidationError("Select at least one proposal.")
    if len(proposal_ids) > MAX_SELECTED_PROPOSALS:
        raise ValidationError(f"Decide at most {MAX_SELECTED_PROPOSALS} proposals at a time.")
    reason = str(reason or "").strip()
    if not accept and len(reason) < 10:
        raise ValidationError("A substantive reason is required to dismiss proposals.")
    on_case = {
        str(proposal.pk): proposal
        for proposal in RedactionProposal.objects.filter(
            pk__in=ids, record_item__request=request,
        )
    }
    if len(on_case) != len(ids):
        raise ValidationError("A selected proposal is not on this case.")
    pending = {str(pk) for pk in _pending(request).filter(pk__in=ids).values_list("pk", flat=True)}

    decided: list[str] = []
    not_decided: list[dict[str, str]] = []
    try:
        for pk in ids:
            if pk not in pending:
                not_decided.append({
                    "id": pk,
                    "detail": "This proposal was already decided or replaced by a newer analysis.",
                })
                continue
            try:
                with transaction.atomic():
                    if accept:
                        _accept_as_proposed(on_case[pk], actor, explanation)
                    else:
                        reject_redaction_proposal(pk, actor=actor, reason=reason)
            except ValidationError as exc:
                not_decided.append({"id": pk, "detail": " ".join(exc.messages)})
                continue
            decided.append(pk)
    finally:
        # Written even if a storage error ends the run early: what was decided
        # before it stands.
        audit(
            "redaction.selection_decided",
            target=request.number,
            actor=actor,
            outcome="accepted" if accept else "rejected",
            selected=len(ids),
            decided=len(decided),
            proposal_ids=decided,
        )
    return {"decided": len(decided), "not_decided": not_decided}


@transaction.atomic
def decide_redaction_batch(batch_id, *, actor, judgments: dict) -> RedactionBatch:
    """Record the sampled decisions, then accept the group or block it."""
    _require_reviewer(actor)
    batch = (
        RedactionBatch.objects.select_for_update()
        .select_related("request", "exemption")
        .get(pk=batch_id)
    )
    if batch.outcome != RedactionBatch.Outcome.OPEN:
        raise ValidationError("This batch has already been decided.")
    judgments = {str(pk): value for pk, value in (judgments or {}).items()}
    if set(judgments) != set(batch.sample_ids):
        raise ValidationError("Decide every sampled proposal, and only those.")
    for value in judgments.values():
        if not isinstance(value, dict) or not isinstance(value.get("accept"), bool):
            raise ValidationError("Each sampled proposal is accepted or rejected.")
        if not value["accept"] and len(str(value.get("reason") or "").strip()) < 10:
            raise ValidationError("A substantive reason is required to reject a proposal.")

    for pk in batch.sample_ids:
        if judgments[pk]["accept"]:
            if not _accept(pk, actor):
                raise ValidationError(
                    "A sampled proposal can no longer be accepted; reopen the group."
                )
        else:
            reject_redaction_proposal(pk, actor=actor, reason=judgments[pk]["reason"])

    agreed = all(value["accept"] for value in judgments.values())
    accepted = sum(1 for value in judgments.values() if value["accept"])
    skipped = 0
    if agreed:
        for pk in batch.proposal_ids:
            if pk in judgments:
                continue
            if _accept(pk, actor):
                accepted += 1
            else:
                skipped += 1

    batch.judgments = judgments
    batch.outcome = RedactionBatch.Outcome.APPLIED if agreed else RedactionBatch.Outcome.BLOCKED
    # Every acceptance this batch made is counted, including a blocked
    # batch's sampled acceptances: each is a real redaction.
    batch.accepted_count = accepted
    batch.skipped_count = skipped
    batch.decided_by = actor
    batch.decided_at = timezone.now()
    batch.save(update_fields=[
        "judgments", "outcome", "accepted_count", "skipped_count", "decided_by", "decided_at",
    ])
    audit(
        "redaction.batch_decided",
        target=batch.request.number,
        actor=actor,
        batch_id=batch.pk,
        outcome=batch.outcome,
        exemption_id=batch.exemption.pk,
        pattern=batch.pattern,
        sample_size=len(batch.sample_ids),
        rejected_in_sample=sum(1 for value in judgments.values() if not value["accept"]),
        accepted_count=batch.accepted_count,
        skipped_count=skipped,
    )
    return batch


def records_with_redactions(request: PublicRecordsRequest):
    """Responsive records on this case with at least one active redaction.

    Asked of the redactions themselves: filtering records on
    ``redactions__voided_at__isnull=True`` also matches every record that has
    no redaction at all. Those need no redacted PDF and ship as they are.
    """
    return RecordItem.objects.filter(
        Exists(Redaction.objects.filter(record_item=OuterRef("pk"), voided_at__isnull=True)),
        request=request,
        review_state=RecordItem.ReviewState.RESPONSIVE,
    )


def build_ready_redacted_records(request, *, actor) -> dict[str, Any]:
    """Render the redacted PDF for every record on the case with redactions,
    naming each one that could not be rendered and why."""
    _require_reviewer(actor)
    built = current = 0
    not_built: list[dict[str, str]] = []
    try:
        for item in records_with_redactions(request).order_by("pk"):
            before = item.redacted_manifest_sha256
            try:
                with transaction.atomic():
                    rendered = render_redacted_record(item.pk, actor=actor)
            except ValidationError as exc:
                # One record that cannot be rendered (no reviewable PDF, a
                # page limit) does not stop the others; it is named.
                not_built.append({
                    "id": str(item.pk),
                    "original_filename": item.original_filename,
                    "detail": " ".join(exc.messages),
                })
                continue
            if rendered.redacted_manifest_sha256 == before and before:
                current += 1
            else:
                built += 1
    finally:
        # Written even if a storage error ends the run early, so a partial
        # build is in the trail.
        audit(
            "redaction.ready_records_built",
            target=request.number,
            actor=actor,
            built=built,
            already_current=current,
            failed=len(not_built),
        )
    return {
        "built": built,
        "already_current": current,
        "failed": len(not_built),
        "not_built": not_built,
    }
