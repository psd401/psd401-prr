# ABOUTME: Ask any district staff member for records: a branded email with a personal
# ABOUTME: link, Google sign-in as that person, scanned uploads, and a signed certification.
"""Upload invitations.

Some records live where no connector reaches: a principal's paper file, a
coach's phone, a spreadsheet on someone's laptop. A Records Officer names the
person (any district address, found with the directory lookup) and says what
is needed. The person gets a branded email with a personal link.

What the link can do, and nothing more:

* It opens one page, ``/upload/<token>``. Before it shows anything but a
  sign-in button, the person signs in with Google, and the account must be the
  exact district address invited (``mark_verified`` during the staff sign-in
  callback). Nobody needs a records role; the sign-in proves identity only.
* After sign-in it shows the officer's own instructions -- never the request
  text, the requester, or any record -- and accepts files into this one case,
  through the same quarantine and malware scan as every record
  (:func:`apps.records.record_uploads.upload_records`).
* The person finishes by certifying, under their own name, either that the
  files they uploaded are all the responsive records they have, or that they
  searched and have none. The exact words, name, account, and time are kept.

The invitation row keeps only the SHA-256 of the link's secret; the link
itself exists only in the email (and its queued notification payload). A
reminder sends a fresh link (the old one stops working) with the same expiry.
Links expire after ``PRR_UPLOAD_INVITE_DAYS``; only an officer's reminder
gives an expired invitation a new lifetime. Public records requests only
(rule 13): the email cites the Act's search duty.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import secrets

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.audit.models import audit
from apps.configuration import runtime

from . import notifications
from .directory import is_district_address
from .models import (
    CollectionTask,
    MatterKind,
    PublicRecordsRequest,
    RecordUploadInvite,
    StatusEvent,
)
from .services import CLOSED_STATUSES, _require_current_records_officer

SESSION_PENDING = "upload_invite_pending"
SESSION_RETURN = "upload_invite_return"
SESSION_LAST_ACCOUNT = "upload_invite_last_account"
SESSION_VERIFIED = "upload_invites_verified"

CERTIFY_ALL = "all_records"
CERTIFY_NONE = "no_records"
CERTIFICATIONS = {
    CERTIFY_ALL: (
        "I searched every place I keep records, including email, files, paper, "
        "and devices, for records matching this request. The files I uploaded "
        "are all of the responsive records I have."
    ),
    CERTIFY_NONE: (
        "I searched every place I keep records, including email, files, paper, "
        "and devices, for records matching this request. I have no responsive records."
    ),
}
MIN_INSTRUCTIONS = 20


class LinkNotValid(PermissionDenied):
    """No invitation has this link."""


class WrongAccount(PermissionDenied):
    """The Google sign-in in this browser is not the invited account."""


class LinkClosed(PermissionDenied):
    """The invitation is finished, cancelled, expired, or its case is closed."""


#: The only words a refused invitation caller is shown, by refusal.
REFUSALS = {
    LinkNotValid: "This link is not valid.",
    WrongAccount: "Sign in with the district account this link was sent to.",
    LinkClosed: "This link is no longer open.",
}


def digest(token: str) -> str:
    return hashlib.sha256(str(token or "").encode()).hexdigest()


def _new_token() -> tuple[str, str]:
    token = secrets.token_urlsafe(32)
    return token, digest(token)


def upload_url(token: str) -> str:
    return f"{str(runtime.get('PORTAL_BASE_URL') or '').rstrip('/')}/upload/{token}"


def masked_email(email: str) -> str:
    local, _, domain = str(email).partition("@")
    return f"{local[:1]}{'•' * max(2, len(local) - 1)}@{domain}"


def _lifetime():
    return dt.timedelta(days=runtime.get("PRR_UPLOAD_INVITE_DAYS"))


def default_due_date():
    from .deadlines import add_business_days

    return add_business_days(timezone.localdate(), 3)


def create_invite(
    request: PublicRecordsRequest,
    *,
    actor,
    email: str,
    instructions: str,
    name: str = "",
    due_date=None,
    collection_task: CollectionTask | None = None,
) -> RecordUploadInvite:
    email = str(email or "").strip().lower()
    instructions = str(instructions or "").strip()
    if not is_district_address(email):
        raise ValidationError("Invite a district account (an address in the district's Google domain).")
    if len(instructions) < MIN_INSTRUCTIONS:
        raise ValidationError(
            f"Say what records you need (at least {MIN_INSTRUCTIONS} characters); this is all the person sees."
        )
    if request.matter_kind != MatterKind.PUBLIC_RECORDS:
        # Rule 13: the email cites the Public Records Act's search duty.
        raise ValidationError("Upload requests are for public records requests only.")
    if collection_task is not None and collection_task.request_id != request.pk:
        raise ValidationError("That collection task belongs to another request.")
    token, token_digest = _new_token()
    with transaction.atomic():
        _require_current_records_officer(
            actor=actor, message="Only a Records Officer can ask staff for records."
        )
        locked = PublicRecordsRequest.objects.select_for_update().get(pk=request.pk)
        if locked.status in CLOSED_STATUSES:
            raise ValidationError("This request is closed; reopen it before asking for records.")
        if RecordUploadInvite.objects.filter(
            request=locked, email=email, state=RecordUploadInvite.State.OPEN
        ).exists():
            raise ValidationError(f"{email} already has an open invitation on this request; send a reminder instead.")
        invite = RecordUploadInvite.objects.create(
            request=locked,
            collection_task=collection_task,
            email=email,
            name=str(name or "").strip()[:200],
            instructions=instructions[:5000],
            token_digest=token_digest,
            due_date=due_date or default_due_date(),
            expires_at=timezone.now() + _lifetime(),
            created_by=actor,
        )
        StatusEvent.objects.create(
            request=locked,
            actor=actor,
            note=f"Asked {invite.name or email} to upload records (due {invite.due_date:%b} {invite.due_date.day}).",
        )
        audit(
            "upload_invite.created",
            target=locked.number,
            actor=actor,
            invite_id=str(invite.pk),
            email=email,
            collection_task_id=getattr(collection_task, "pk", None),
        )
    _send(invite, token, actor=actor, reminder=False)
    return invite


def _send(invite: RecordUploadInvite, token: str, *, actor, reminder: bool) -> bool | None:
    asker = actor or invite.created_by
    asked_by = (asker.get_full_name() or asker.email) if asker is not None else "the Public Records team"
    url = upload_url(token)
    subject = (
        f"{'Reminder: ' if reminder else ''}Records needed for public records request {invite.request.number}"
    )
    context = {
        "name": invite.name.split(" ")[0] if invite.name else "",
        "instructions": invite.instructions,
        "due_date": f"{invite.due_date:%A, %B} {invite.due_date.day}",
        "upload_url": url,
        "email": invite.email,
        "asked_by": asked_by,
        "reminder": reminder,
    }
    sent = notifications.enqueue_staff_notification(
        signal_type="collection.upload_invite",
        request=invite.request,
        recipients=[invite.email],
        subject=subject,
        template_name="notifications/upload_invite.txt",
        context=context,
        condition_key=f"{invite.pk}:{invite.send_count + 1}",
        immediate=True,
        html_body=_invite_html(invite, context),
        eyebrow="Public Records · Records needed",
    )
    RecordUploadInvite.objects.filter(pk=invite.pk).update(
        last_sent_at=timezone.now(), send_count=invite.send_count + 1
    )
    audit(
        "upload_invite.sent",
        target=invite.request.number,
        actor=actor,
        invite_id=str(invite.pk),
        reminder=reminder,
        delivered=bool(sent),
    )
    return sent


def _invite_html(invite, context) -> str:
    from apps.correspondence.branded_email import MUTED, button, esc, shell

    paragraphs = "".join(
        f'<p style="margin:0 0 12px;">{esc(line)}</p>'
        for line in invite.instructions.split("\n")
        if line.strip()
    )
    greeting = f"Hello {esc(context['name'])}," if context["name"] else "Hello,"
    reminder = (
        '<div style="background:#FFF4E5;border:1px solid #E8C48A;border-radius:6px;padding:12px 16px;'
        'margin:0 0 20px;font-size:14px;color:#8A5A00;"><strong>Reminder</strong> &mdash; these records are still needed.</div>'
        if context["reminder"]
        else ""
    )
    body = (
        f"{reminder}<p style=\"margin:0 0 16px;\">{greeting}</p>"
        "<p style=\"margin:0 0 16px;\">The district's public records team needs your help with request "
        f"<strong>{esc(invite.request.number)}</strong>. You may have records that the district's "
        "systems can't reach, and the law requires us to search everywhere responsive records might be.</p>"
        '<div style="background:#f3f7f5;border-left:4px solid #6CA18A;border-radius:4px;padding:14px 18px;margin:0 0 18px;">'
        '<div style="font-size:12px;text-transform:uppercase;letter-spacing:1px;color:#6CA18A;font-weight:700;margin-bottom:6px;">What we need</div>'
        f"{paragraphs}</div>"
        f'<p style="margin:0 0 8px;">Please upload what you find by <strong>{esc(context["due_date"])}</strong>. '
        "If you have nothing, say so on the same page; that answer matters too.</p>"
        + button("Upload your records", context["upload_url"])
        + f'<p style="margin:18px 0 0;font-size:13px;color:{MUTED};">This link works only for '
        f"{esc(invite.email)}. You'll sign in with your district Google account. It can add files to "
        "this request and nothing else. Please don't delete, edit, or forward the records you were asked for. "
        f"Questions? Reply to this email. Asked by {esc(context['asked_by'])}.</p>"
    )
    return shell(title="Records needed for a public records request", body_html=body,
                 eyebrow="Public Records · Records needed")


def _locked_open(invite_id, *, actor) -> RecordUploadInvite:
    _require_current_records_officer(actor=actor, message="Only a Records Officer can change an invitation.")
    invite = RecordUploadInvite.objects.select_for_update().select_related("request").get(pk=invite_id)
    if invite.state != RecordUploadInvite.State.OPEN:
        raise ValidationError("This invitation is already closed.")
    return invite


def remind(invite_id, *, actor) -> RecordUploadInvite:
    """Send a fresh link (the old one stops working) and push the expiry out."""
    token, token_digest = _new_token()
    with transaction.atomic():
        invite = _locked_open(invite_id, actor=actor)
        invite.token_digest = token_digest
        invite.expires_at = timezone.now() + _lifetime()
        if invite.due_date < timezone.localdate():
            invite.due_date = default_due_date()
        invite.save(update_fields=["token_digest", "expires_at", "due_date"])
    _send(invite, token, actor=actor, reminder=True)
    invite.refresh_from_db()
    return invite


def cancel(invite_id, *, actor, reason: str = "") -> RecordUploadInvite:
    with transaction.atomic():
        invite = _locked_open(invite_id, actor=actor)
        invite.state = RecordUploadInvite.State.CANCELLED
        invite.responded_at = timezone.now()
        invite.response_note = str(reason or "").strip()[:2000]
        invite.save(update_fields=["state", "responded_at", "response_note"])
        audit("upload_invite.cancelled", target=invite.request.number, actor=actor,
              invite_id=str(invite.pk), reason=invite.response_note)
    return invite


# --- The invited person's side -------------------------------------------------


def find_by_token(token: str) -> RecordUploadInvite | None:
    if not token or len(token) > 200:
        return None
    return RecordUploadInvite.objects.select_related("request").filter(token_digest=digest(token)).first()


def is_usable(invite: RecordUploadInvite) -> bool:
    return (
        invite.state == RecordUploadInvite.State.OPEN
        and invite.expires_at > timezone.now()
        and invite.request.status not in CLOSED_STATUSES
    )


def begin_sign_in(session, token: str) -> None:
    """Remember which invitation the coming Google sign-in is for."""
    session[SESSION_PENDING] = digest(token)
    session[SESSION_RETURN] = f"/upload/{token}"


def finish_sign_in(session) -> str:
    """Forget the pending sign-in; return the upload page to go back to."""
    session.pop(SESSION_PENDING, None)
    return str(session.pop(SESSION_RETURN, "") or "")


def mark_verified(session, email: str) -> bool:
    """Called from the Google sign-in callback with the verified account.

    Records the invitation as opened by its own invitee in this browser
    session. Returns whether the account matched; a different account
    verifies nothing.
    """
    pending = session.get(SESSION_PENDING)
    if not pending:
        return False
    invite = RecordUploadInvite.objects.filter(token_digest=pending).first()
    email = str(email or "").strip().lower()
    session[SESSION_LAST_ACCOUNT] = email
    if invite is None or invite.email != email:
        audit("upload_invite.sign_in_mismatch", target="upload-invite",
              invite_id=str(invite.pk) if invite else None, email=email)
        return False
    verified = dict(session.get(SESSION_VERIFIED) or {})
    verified[pending] = email
    session[SESSION_VERIFIED] = verified
    audit("upload_invite.signed_in", target=invite.request.number, invite_id=str(invite.pk), email=email)
    return True


def has_pending_sign_in(session) -> bool:
    return bool(session.get(SESSION_PENDING))


def verified_email(session, token: str) -> str:
    return str((session.get(SESSION_VERIFIED) or {}).get(digest(token)) or "")


def require_verified(session, token: str) -> RecordUploadInvite:
    invite = find_by_token(token)
    if invite is None:
        raise LinkNotValid(REFUSALS[LinkNotValid])
    if verified_email(session, token) != invite.email:
        raise WrongAccount(REFUSALS[WrongAccount])
    if not is_usable(invite):
        raise LinkClosed(REFUSALS[LinkClosed])
    return invite


def upload(session, token: str, files) -> list:
    from .record_uploads import OUTCOME_ADDED, upload_records

    invite = require_verified(session, token)
    results = upload_records(invite.request, files, actor=None, invite=invite)
    added = sum(1 for r in results if r.outcome == OUTCOME_ADDED)
    if added:
        RecordUploadInvite.objects.filter(pk=invite.pk).update(
            upload_count=F("upload_count") + added, last_upload_at=timezone.now()
        )
    return results


def certify(session, token: str, *, choice: str, signed_name: str, note: str = "") -> RecordUploadInvite:
    if choice not in CERTIFICATIONS:
        raise ValidationError("Choose one of the two statements.")
    signed_name = str(signed_name or "").strip()
    if len(signed_name) < 3:
        raise ValidationError("Type your full name to sign.")
    with transaction.atomic():
        invite = require_verified(session, token)
        invite = RecordUploadInvite.objects.select_for_update().select_related("request").get(pk=invite.pk)
        if choice == CERTIFY_ALL and invite.upload_count == 0:
            raise ValidationError("Upload your records first, or certify that you have none.")
        invite.state = (
            RecordUploadInvite.State.DONE if choice == CERTIFY_ALL else RecordUploadInvite.State.NOTHING_FOUND
        )
        invite.responded_at = timezone.now()
        invite.response_note = str(note or "").strip()[:2000]
        invite.certification_text = CERTIFICATIONS[choice]
        invite.certified_name = signed_name[:200]
        invite.certified_email = invite.email
        invite.save(update_fields=[
            "state", "responded_at", "response_note", "certification_text",
            "certified_name", "certified_email",
        ])
        StatusEvent.objects.create(
            request=invite.request,
            note=(
                f"{signed_name} ({invite.email}) certified: {CERTIFICATIONS[choice]}"
                + (f" Note: {invite.response_note}" if invite.response_note else "")
            ),
        )
        audit(
            "upload_invite.certified",
            target=invite.request.number,
            invite_id=str(invite.pk),
            email=invite.email,
            certified_name=signed_name[:200],
            choice=choice,
            upload_count=invite.upload_count,
        )
    return invite


def due_reminders(*, today=None) -> int:
    """Remind each open invitation once, the morning after its due date."""
    today = today or timezone.localdate()
    count = 0
    for invite in RecordUploadInvite.objects.filter(
        state=RecordUploadInvite.State.OPEN,
        due_date__lt=today,
        send_count__lt=2,
        # An expired link stays expired: only an officer sends a new one.
        expires_at__gt=timezone.now(),
        request__matter_kind=MatterKind.PUBLIC_RECORDS,
    ).select_related("request", "created_by"):
        if invite.request.status in CLOSED_STATUSES:
            continue
        # The secret is never stored, so a reminder carries a new link; it
        # keeps the old link's expiry rather than extending it.
        token, token_digest = _new_token()
        RecordUploadInvite.objects.filter(pk=invite.pk).update(token_digest=token_digest)
        invite.refresh_from_db()
        _send(invite, token, actor=None, reminder=True)
        count += 1
    return count
