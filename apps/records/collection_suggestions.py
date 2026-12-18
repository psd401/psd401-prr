# ABOUTME: Suggested collection tasks: registry keywords and the AI request reading
# ABOUTME: propose systems to search; a Records Officer approves or dismisses each.
"""Collection suggestions.

How the system decides where records might be:

1. **Registry keywords.** Every active system on the Record systems page has
   trigger words ("bus", "iep", "schoology"...). When a request's words match,
   that system is suggested, and the suggestion says which words matched.
2. **The AI request reading.** The request-intent proposal names the systems
   it thinks hold the records (``record_system_slugs``). Each one it names
   that is not a Google system (those are searched through the Vault scope)
   is suggested too, with the proposal's own summary as the reason.

Neither opens a collection task on its own any more. A Records Officer
approves a suggestion -- optionally choosing who does the search, or asking
someone by email -- which opens the ``CollectionTask``, or dismisses it with
a reason. The one exception is an ``urgent_hold`` system (bus video and the
like, rule 8): its retention can run out before anyone reads a suggestion,
so triage still opens that task and sends the preservation notice at once.
"""
from __future__ import annotations

import logging

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.audit.models import audit

from .models import (
    CollectionSuggestion,
    CollectionTask,
    PublicRecordsRequest,
    RecordSystem,
    StatusEvent,
)

logger = logging.getLogger(__name__)
MIN_DISMISS_REASON = 10


def matched_keywords(system: RecordSystem, description: str) -> list[str]:
    import re

    text = (description or "").lower()
    found = []
    for keyword in system.triage_keywords or ():
        word = str(keyword).lower()
        if " " in word:
            hit = word in text
        else:
            hit = bool(re.search(rf"\b{re.escape(word)}(?:s|es)?\b", text))
        if hit:
            found.append(word)
    return found


def _suggest(request, system, *, source, reason, keywords=()) -> CollectionSuggestion | None:
    """One suggestion per request and system; an existing one is left alone."""
    if CollectionTask.objects.filter(request=request, system=system).exists():
        return None
    try:
        with transaction.atomic():
            suggestion, created = CollectionSuggestion.objects.get_or_create(
                request=request,
                system=system,
                defaults={
                    "source": source,
                    "reason": reason[:2000],
                    "matched_keywords": list(keywords),
                },
            )
    except IntegrityError:
        return None
    if not created:
        return None
    audit(
        "collection.suggested",
        target=request.number,
        system=system.slug,
        source=source,
        keywords=list(keywords),
    )
    return suggestion


def suggest_from_keywords(request: PublicRecordsRequest, system: RecordSystem):
    keywords = matched_keywords(system, request.description)
    words = ", ".join(f"“{k}”" for k in keywords) or "its trigger words"
    return _suggest(
        request,
        system,
        source=CollectionSuggestion.Source.KEYWORDS,
        reason=(
            f"The request mentions {words}, which the System registry lists "
            f"as trigger words for {system.name}."
        ),
        keywords=keywords,
    )


def suggest_from_intent(request_id, proposal) -> list[CollectionSuggestion]:
    """Suggest each non-Google system the AI reading named."""
    if not isinstance(proposal, dict) or proposal.get("asks_for_records") is False:
        return []
    slugs = [s for s in proposal.get("record_system_slugs") or () if isinstance(s, str)]
    if not slugs:
        return []
    request = PublicRecordsRequest.objects.get(pk=request_id)
    summary = str(proposal.get("summary") or "").strip()
    created = []
    for system in RecordSystem.objects.filter(active=True, slug__in=slugs).exclude(
        integration=RecordSystem.Integration.VAULT
    ):
        suggestion = _suggest(
            request,
            system,
            source=CollectionSuggestion.Source.INTENT,
            reason=(
                f"The AI reading of the request thinks {system.name} may hold "
                "responsive records."
                + (f" Its reading: {summary}" if summary else "")
            ),
        )
        if suggestion:
            created.append(suggestion)
    return created


def defer_suggestions_from_intent(request_id, proposal) -> None:
    def after_commit():
        try:
            suggest_from_intent(request_id, proposal)
        except Exception:
            logger.exception(
                "Collection suggestions could not be made from the request reading",
                extra={"request": str(request_id)},
            )

    transaction.on_commit(after_commit)


def _require_officer(actor):
    from .services import _require_current_records_officer

    _require_current_records_officer(
        actor=actor, message="Only a Records Officer can decide a suggested collection task."
    )


def approve(suggestion_id, *, actor, assigned_to=None, due_date=None, instructions="") -> CollectionTask:
    """Open the collection task a suggestion proposed."""
    from .deadlines import add_business_days
    from .notifications import notify_collection_task

    with transaction.atomic():
        _require_officer(actor)
        suggestion = (
            CollectionSuggestion.objects.select_for_update()
            .select_related("request", "system")
            .get(pk=suggestion_id)
        )
        if suggestion.state != CollectionSuggestion.State.SUGGESTED:
            raise ValidationError("This suggestion was already decided.")
        system = suggestion.system
        task, _created = CollectionTask.objects.get_or_create(
            request=suggestion.request,
            system=system,
            kind=CollectionTask.Kind.MANUAL,
            defaults={
                "instructions": (instructions.strip() or default_instructions(system)),
                "due_date": due_date or add_business_days(timezone.localdate(), 5),
                "assigned_to": assigned_to or system.default_assignee,
            },
        )
        suggestion.state = CollectionSuggestion.State.APPROVED
        suggestion.decided_by = actor
        suggestion.decided_at = timezone.now()
        suggestion.task = task
        suggestion.save(update_fields=["state", "decided_by", "decided_at", "task"])
        StatusEvent.objects.create(
            request=suggestion.request,
            actor=actor,
            note=f"Collection task opened for {system.name} (suggested by "
            f"{CollectionSuggestion.Source(suggestion.source).label.lower()}).",
        )
        audit(
            "collection.suggestion_approved",
            target=suggestion.request.number,
            actor=actor,
            system=system.slug,
            task_id=task.pk,
            assigned_to=getattr(task.assigned_to, "pk", None),
        )
        from apps.work_queue.integration import schedule_source_work_item_reconciliation

        schedule_source_work_item_reconciliation("collections", task.pk)
    notify_collection_task(task)
    return task


def dismiss(suggestion_id, *, actor, reason: str) -> CollectionSuggestion:
    reason = str(reason or "").strip()
    if len(reason) < MIN_DISMISS_REASON:
        raise ValidationError(
            f"Say why this system does not need searching (at least {MIN_DISMISS_REASON} characters)."
        )
    with transaction.atomic():
        _require_officer(actor)
        suggestion = CollectionSuggestion.objects.select_for_update().select_related(
            "request", "system"
        ).get(pk=suggestion_id)
        if suggestion.state != CollectionSuggestion.State.SUGGESTED:
            raise ValidationError("This suggestion was already decided.")
        suggestion.state = CollectionSuggestion.State.DISMISSED
        suggestion.decided_by = actor
        suggestion.decided_at = timezone.now()
        suggestion.dismiss_reason = reason[:2000]
        suggestion.save(update_fields=["state", "decided_by", "decided_at", "dismiss_reason"])
        audit(
            "collection.suggestion_dismissed",
            target=suggestion.request.number,
            actor=actor,
            system=suggestion.system.slug,
            reason=reason[:500],
        )
    return suggestion


def default_instructions(system: RecordSystem) -> str:
    return (
        f"[{system.name}] Custodian: {system.custodian_title or 'UNASSIGNED'}"
        f"{' <' + system.custodian_email + '>' if system.custodian_email else ''}\n"
        f"Retention: {system.retention_note or 'n/a'}\n\n"
        f"Checklist:\n{system.search_checklist}"
    )
