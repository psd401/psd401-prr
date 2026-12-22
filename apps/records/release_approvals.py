# ABOUTME: On-request release approval: one Records Officer asks another to
# ABOUTME: approve a prepared package before it is released to the requester.
"""Release approval, asked for one package at a time.

Asking is optional: a package nobody asked about releases as it always has.
Once an officer asks, that package cannot be released until an approver
approves the exact package they were shown. Approving releases and sends
nothing; the officer who asked still presses Release and send, so rule 6's
human act is unchanged.

The request and its answer are a ``DecisionBatch`` of kind ``release`` and its
append-only decision (``decision_batches``). This module owns what is specific
to a release: who may approve, whether a package may go out, and undoing a
prepared package so one that was sent back can be corrected.

Approvers are the Records Officers named in ``PRR_RELEASE_APPROVERS``, or every
Records Officer when it is empty, and never the person who asked.
"""

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction

from apps.api.identity import has_staff_role
from apps.api.models import StaffRole
from apps.audit.models import audit
from apps.configuration import runtime

from .models import DecisionBatch, DecisionBatchDecision, FeePayment, Installment
from .services import CLOSED_STATUSES, _require_current_records_officer

WAITING = "waiting"
APPROVED = "approved"
SENT_BACK = "sent_back"
#: Approved, but the package is no longer the one the approver saw.
OUTDATED = "outdated"

_REFUSALS = {
    WAITING: "This package is waiting for approval and cannot be released until it is approved.",
    SENT_BACK: (
        "This package was sent back, so it cannot be released. Correct it if "
        "needed, then ask for approval again."
    ),
    OUTDATED: "This package changed after it was approved. Ask for approval again before releasing it.",
}


def _named_approvers() -> set[str]:
    return {str(email).strip().lower() for email in runtime.get("PRR_RELEASE_APPROVERS")}


def may_approve_releases(user) -> bool:
    """Whether ``user`` answers release approvals at all (never their own)."""
    if not has_staff_role(user, StaffRole.RECORDS_OFFICER):
        return False
    named = _named_approvers()
    return not named or str(user.email).strip().lower() in named


def approvers_for(proposer) -> list:
    """Everyone who can answer a request made by ``proposer``."""
    staff = (
        get_user_model()
        .objects.filter(is_active=True, is_staff=True)
        .exclude(pk=proposer.pk)
        .exclude(email="")
    )
    return [user for user in staff.order_by("pk") if may_approve_releases(user)]


def latest_request(installment) -> DecisionBatch | None:
    return (
        DecisionBatch.objects.filter(
            kind=DecisionBatch.Kind.RELEASE,
            request_id=installment.request_id,
            payload__installment_id=installment.pk,
        )
        .select_related("proposed_by")
        .order_by("-created_at")
        .first()
    )


def decision_for(batch) -> DecisionBatchDecision | None:
    return DecisionBatchDecision.objects.filter(batch=batch).select_related("decided_by").first()


def approval_state(installment, batch, decision) -> str:
    if decision is None:
        return WAITING
    if decision.outcome == DecisionBatchDecision.Outcome.REJECTED:
        return SENT_BACK
    if batch.payload["package_manifest_sha256"] != installment.package_manifest_sha256:
        return OUTDATED
    return APPROVED


def require_release_approval(installment) -> DecisionBatch | None:
    """Refuse a first release whose requested approval was not given.

    Returns the approved request, or ``None`` when nobody asked for one.
    """
    batch = latest_request(installment)
    if batch is None:
        return None
    state = approval_state(installment, batch, decision_for(batch))
    if state != APPROVED:
        raise ValidationError(_REFUSALS[state])
    return batch


def validate_release_request(payload, *, actor):
    """Check a new approval request and freeze what the approver is shown."""
    installment = (
        Installment.objects.select_for_update(of=("self",))
        .select_related("request")
        .filter(pk=payload.get("installment_id"))
        .first()
    )
    if installment is None:
        raise ValidationError("No installment has that id.")
    is_final = payload.get("is_final")
    if not isinstance(is_final, bool):
        raise ValidationError("Say whether this is the final installment.")
    if installment.request.status in CLOSED_STATUSES:
        raise ValidationError("This request is closed; reopen it before releasing records.")
    if installment.released_at is not None or installment.revoked_at is not None:
        raise ValidationError("This package was already released.")
    if installment.package_prepared_at is None:
        raise ValidationError("Build the package before asking for approval.")
    previous = latest_request(installment)
    if previous is not None and approval_state(
        installment, previous, decision_for(previous)
    ) in {WAITING, APPROVED}:
        raise ValidationError("Approval was already requested for this package.")
    if not approvers_for(actor):
        raise ValidationError(
            "Nobody else can approve releases. An administrator can name release "
            "approvers in District settings; each must be a Records Officer."
        )
    _require_unchanged(installment)
    return installment.request, {
        "installment_id": installment.pk,
        "sequence": installment.sequence,
        "is_final": is_final,
        "package_manifest_sha256": installment.package_manifest_sha256,
        "record_item_ids": sorted(str(pk) for pk in installment.items.values_list("pk", flat=True)),
    }


def _require_unchanged(installment) -> None:
    from .production import validate_prepared_installment_snapshot

    validate_prepared_installment_snapshot(installment)


def confirm_release_approval(batch) -> dict:
    """The approval itself: the package must still be the one that was shown."""
    installment = Installment.objects.select_for_update().get(pk=batch.payload["installment_id"])
    if installment.released_at is not None:
        raise ValidationError("This package was already released.")
    if batch.payload["package_manifest_sha256"] != installment.package_manifest_sha256:
        raise ValidationError("This package changed after approval was requested. Send it back.")
    try:
        _require_unchanged(installment)
    except ValidationError as exc:
        raise ValidationError(
            "A record in this package changed after approval was requested. Send it back."
        ) from exc
    return {"installment_id": installment.pk}


@transaction.atomic
def reopen_package(installment_id, *, actor) -> Installment:
    """Undo a prepared package that was never released, so it can be corrected.

    The stored package and exemption log stay in the object store under their
    recorded digests; only this installment stops pointing at them. Building
    again makes new ones.
    """
    current_actor = _require_current_records_officer(
        actor=actor,
        message="Records Officer authority is required to change a package.",
    )
    installment = Installment.objects.select_for_update().select_related("request").get(pk=installment_id)
    if installment.request.status in CLOSED_STATUSES:
        raise ValidationError("This request is closed; reopen it before changing a package.")
    if installment.released_at is not None:
        raise ValidationError("A released package cannot be changed.")
    if installment.package_prepared_at is None:
        raise ValidationError("This package is not built yet, so it can already be changed.")
    batch = latest_request(installment)
    if batch is not None and decision_for(batch) is None:
        raise ValidationError("This package is waiting for approval, so it cannot be changed.")
    # An assessment cannot be revised once paid, so different records would go
    # out under the fee the requester paid for these.
    if FeePayment.objects.filter(installment=installment).exists():
        raise ValidationError(
            "A fee payment is recorded for this package, so its records cannot be changed."
        )
    if installment.fee_amount > 0:
        raise ValidationError(
            f"A ${installment.fee_amount:.2f} fee was assessed for these records. Use Assess "
            "fee to set it to $0.00 first, then assess it again once the package is rebuilt."
        )
    previous = {
        "package_sha256": installment.package_sha256,
        "package_storage_key": installment.package_storage_key,
        "manifest_sha256": installment.package_manifest_sha256,
        "exemption_log_sha256": installment.exemption_log_sha256,
        "exemption_log_storage_key": installment.exemption_log_storage_key,
    }
    installment.package_storage_key = ""
    installment.package_sha256 = ""
    installment.package_size = None
    installment.package_manifest_sha256 = ""
    installment.package_prepared_at = None
    installment.package_prepared_by = None
    installment.exemption_log_storage_key = ""
    installment.exemption_log_sha256 = ""
    installment.exemption_log_size = None
    installment.exemption_log_manifest_sha256 = ""
    installment.exemption_log_prepared_at = None
    installment.exemption_log_prepared_by = None
    installment.save()
    audit(
        "installment.package_reopened",
        target=installment.request.number,
        actor=current_actor,
        installment_id=installment.pk,
        sequence=installment.sequence,
        **previous,
    )
    return installment
