"""
Intake triage — the auto-hold / never-auto-deny engine.

Decision table for footage requests. Scope is every camera at each site the
request names (footage_sites), or every camera district-wide when it names
none. Retention is per camera: Aware's oldest retained footage (pruned_to).

  Situation                  Machine does                       Human does
  ─────────────────────      ────────────────────────────────   ──────────────────────
  Footage retained       →   Aware bookmark per camera, no      Exclude irrelevant
                             expiry, from the later of window   cameras (reason req'd)
                             start and oldest footage; GAP
                             when coverage is under 95%
  Request closed         →   Release (delete the bookmarks):    Nothing; reopening
                             at closing, or a year after a      before release keeps
                             denial / no-records / abandoned    the hold
  Named site(s)          →   Hold those sites only; URGENT      Widen to district-wide
                             scope notice says so               if any place is missed
  Span > the cap         →   Hold CAMERA_HOLD_MAX_SPAN_DAYS:    Refine the window, hold
                             the oldest retained days, or the   the rest by hand
                             most recent when every retained
                             day fits; URGENT scope notice
  Named site, 0 cameras  →   NO_CAMERAS: nothing bookmarked,    Adequate search: other
                             review + URGENT notice, never      recorders, SRO/office
                             "held"
  Gap/failed/unverified  →   PARTIAL: URGENT notice naming      Bookmark the named
                             each short camera                  cameras by hand
  No camera retains it   →   EXPIRED: review + adequate-search  Work checklist, decide,
                             checklist. NEVER auto-send.        draft, approve, send
  API down / all failed  →   MANUAL: urgent email to            Bookmark by hand in
                             facilities, whatever the window's  Aware ("Manually
                             age                                deleted")
  Task crashed / stalled →   MANUAL: finally-block, then the    Same as MANUAL
                             5-minute sweeper (PENDING > 15m)
  No parseable date      →   Hold the FULL current retention    Refine the window
                             window (preservation-first)
  Release delete fails   →   Camera RELEASE_FAILED, logged,     Nothing
                             retried every release run

Rationale: a late hold destroys evidence (RCW 42.56.100 — records responsive
to a pending request must be preserved); an auto-denial performs no search
and fails the Neighborhood Alliance adequacy standard. So holds are automatic
and denials never are.
"""
from __future__ import annotations

import datetime as dt
import logging
import re
from typing import cast

from celery import Task
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.audit.models import audit
from apps.configuration import runtime

from . import footage_sites, notifications
from .models import (
    FootagePreservation,
    PublicRecordsRequest,
    RequestStatus,
    StatusEvent,
)
from .services import _require_current_records_officer

logger = logging.getLogger(__name__)


class PreservationRefused(ValueError):
    """A hold action refused for a reason staff can act on. ``message`` is
    written for them, so the API shows it; any other error stays server-side."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


# Aware refuses a bookmark name over 40 characters with HTTP 400 (the longest
# of the tenant's 166 names on 2026-12-03 was exactly 40).
BOOKMARK_NAME_MAX_LENGTH = 40
BOOKMARK_DESCRIPTION = (
    "Public Records Act preservation hold. Do not delete. "
    "Managed by the PRR system."
)
OUTSIDE_RETENTION_CHECKLIST = (
    "HUMAN REVIEW REQUIRED — no requester response has been drafted "
    "or queued. HUMAN MUST COMPLETE the adequate-search checklist "
    "before deciding and drafting any response: "
    "(1) incident-hold clips for the window? (2) previously exported "
    "footage (Aware bookmarks / downloads), including other users' bookmarks "
    "on each device, which may still hold older footage? (3) email & Drive search "
    "for shared copies? (4) SRO / front office copies? "
    "Cite the retention schedule in the response."
)

FOOTAGE_KEYWORDS = re.compile(
    r"\b(footage|video|camera|cctv|surveillance|recording|recorded)\b", re.IGNORECASE
)

_DATE_PATTERNS = [
    (re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b"), "ymd"),
    (re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b"), "mdy"),
    (re.compile(
        r"\b(january|february|march|april|may|june|july|august|september|"
        r"october|november|december)\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b", re.IGNORECASE), "mon"),
]
_MONTHS = {m: i + 1 for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july",
     "august", "september", "october", "november", "december"])}


def extract_dates(text: str) -> list[dt.date]:
    found = []
    for pattern, kind in _DATE_PATTERNS:
        for m in pattern.finditer(text):
            try:
                if kind == "ymd":
                    found.append(dt.date(int(m[1]), int(m[2]), int(m[3])))
                elif kind == "mdy":
                    found.append(dt.date(int(m[3]), int(m[1]), int(m[2])))
                else:
                    found.append(dt.date(int(m[3]), _MONTHS[m[1].lower()], int(m[2])))
            except ValueError:
                continue
    return sorted(set(found))


def is_footage_request(description: str) -> bool:
    return bool(FOOTAGE_KEYWORDS.search(description))


def calendar_day_window(dates: list[dt.date]) -> tuple[dt.datetime, dt.datetime]:
    """[first date 00:00, day after the last date 00:00) in district time,
    returned in UTC. A DST day is 23 or 25 hours; zoneinfo resolves the
    offsets, and UTC results keep later arithmetic in elapsed time."""
    tz = timezone.get_current_timezone()
    start = dt.datetime.combine(min(dates), dt.time.min, tzinfo=tz)
    end = dt.datetime.combine(max(dates) + dt.timedelta(days=1), dt.time.min, tzinfo=tz)
    return start.astimezone(dt.UTC), end.astimezone(dt.UTC)


def describe_sites(codes) -> str:
    return ", ".join(f"{footage_sites.site_name(code)} ({code})" for code in codes)


def bookmark_name(prr: PublicRecordsRequest, camera_name: str) -> str:
    prefix = f"{prr.number} PRA hold — "
    name = prefix + (camera_name or "").strip()
    if len(name) <= BOOKMARK_NAME_MAX_LENGTH:
        return name
    return name[: BOOKMARK_NAME_MAX_LENGTH - 1].rstrip() + "…"


def _cameras(count: int) -> str:
    return f"{count} camera" if count == 1 else f"{count} cameras"


def preservation_confirmation_text(fp: FootagePreservation) -> str | None:
    """One sentence a Records Officer may copy into correspondence, e.g. "12
    cameras at Peninsula High School held from 2026-09-22 00:00 to 2026-09-23
    00:00 Pacific time (Aware bookmarks, no expiry); 1 camera has a footage
    gap; 0 failed." Built from the hold rows, so it says only what Aware
    confirmed. None unless the preservation is HELD or PARTIAL. Never sent
    automatically: a human chooses whether and where to use it."""
    from .models import CameraHold

    if fp.state not in (
        FootagePreservation.State.HELD,
        FootagePreservation.State.PARTIAL,
    ):
        return None
    rows = [hold for hold in fp.camera_holds.all() if hold.excluded_at is None]
    bookmarked = [hold for hold in rows if hold.state in CameraHold.BOOKMARKED_STATES]
    if not bookmarked:   # every bookmarked camera was excluded
        return None
    gaps = sum(hold.state == CameraHold.State.GAP for hold in rows)
    not_retained = sum(hold.state == CameraHold.State.NOT_RETAINED for hold in rows)
    no_video = sum(hold.state == CameraHold.State.NO_VIDEO for hold in rows)
    pending = sum(hold.state == CameraHold.State.PENDING for hold in rows)
    failed = sum(hold.state == CameraHold.State.FAILED for hold in rows)

    if fp.site_codes:
        held_sites = {(hold.site or "").strip().upper() for hold in bookmarked}
        held_codes = [code for code in fp.site_codes if code.upper() in held_sites]
        unheld_codes = [code for code in fp.site_codes if code not in held_codes]
        where = "at " + " and ".join(
            footage_sites.site_name(code) for code in held_codes
        )
    else:
        unheld_codes = []
        where = "across the district"

    start = timezone.localtime(fp.window_start)
    end = timezone.localtime(fp.window_end)
    parts = [
        (
            f"{_cameras(len(bookmarked))} {where} held from "
            f"{start:%Y-%m-%d %H:%M} to {end:%Y-%m-%d %H:%M} Pacific time "
            "(Aware bookmarks, no expiry)"
        ),
        f"{_cameras(gaps)} has a footage gap"
        if gaps == 1
        else f"{_cameras(gaps)} have footage gaps",
    ]
    if not_retained:
        parts.append(f"{not_retained} with no retained footage for the window")
    if no_video:
        parts.append(f"{no_video} recording no video")
    if pending:   # not yet attempted, which is not the same as failed
        parts.append(f"{pending} pending")
    parts.append(f"{failed} failed")
    if unheld_codes:
        parts.append(
            "none held at "
            + " and ".join(footage_sites.site_name(code) for code in unheld_codes)
        )
    # The bookmark spans the whole window, but whether Aware keeps footage
    # recorded after the bookmark was made from pruning is not yet verified.
    placed = max(
        (hold.hold_claimed_at for hold in bookmarked if hold.hold_claimed_at),
        default=None,
    )
    if placed is not None and placed < fp.window_end:
        parts.append(
            "footage recorded after the hold was placed "
            f"({timezone.localtime(placed):%Y-%m-%d %H:%M}) is not yet "
            "confirmed preserved"
        )
    return "; ".join(parts) + "."


def _date_range(start: dt.datetime, end: dt.datetime) -> str:
    """Local calendar days of the half-open window [start, end)."""
    first = timezone.localtime(start).date()
    last = timezone.localtime(end - dt.timedelta(microseconds=1)).date()
    return f"{first:%Y-%m-%d}..{last:%Y-%m-%d}"


def _local_dates(fp: FootagePreservation) -> str:
    return _date_range(fp.window_start, fp.window_end)


def record_scope_narrowed(fp: FootagePreservation, *, reasons) -> None:
    """The automatic hold covers less than the request asked for. Say so on
    the timeline and send an URGENT notice: only a human can widen it."""
    reasons = list(reasons)
    StatusEvent.objects.create(
        request=fp.request,
        note=(
            "HOLD SCOPE: the automatic hold is narrower than the request. "
            + " ".join(reasons)
        )[:2000],
    )
    audit("footage.hold_scope_narrowed", target=fp.request.number,
          window=_local_dates(fp), sites=fp.site_codes)
    notifications.notify_footage_scope_narrowed(fp, reasons=reasons)


def record_outside_retention_review(fp: FootagePreservation, *, reason: str) -> FootagePreservation:
    """EXPIRED: nothing is held for the window. Queue the human review and the
    adequate-search checklist. NEVER auto-deny; no requester response. Every
    path comes through here so the checklist never drifts. The hold task sets
    the EXPIRED state itself, conditionally, before calling this."""
    StatusEvent.objects.create(
        request=fp.request,
        note=f"TRIAGE: {reason} {OUTSIDE_RETENTION_CHECKLIST}",
    )
    audit("footage.expired_window", target=fp.request.number, window=_local_dates(fp))
    notifications.notify_adequate_search_review(fp, note=reason)
    return fp


NOT_RETAINED_NOTE = (
    "Check other users' bookmarks on these devices in Aware: they may still "
    "hold older footage, so do not conclude that none exists until you have."
)


def record_not_retained_review(fp: FootagePreservation, *, cameras) -> None:
    """Part of a hold went ahead, but some cameras no longer retain the
    window. Queue the adequate-search checklist for those cameras; the
    preservation keeps its state, and no requester response is drafted."""
    cameras = list(cameras)
    StatusEvent.objects.create(
        request=fp.request,
        note=(
            f"TRIAGE: Aware retains no footage for the window on {len(cameras)} "
            f"camera(s): {'; '.join(cameras)[:1000]}. {NOT_RETAINED_NOTE} "
            f"{OUTSIDE_RETENTION_CHECKLIST}"
        ),
    )
    audit("footage.cameras_not_retained", target=fp.request.number, cameras=len(cameras))
    notifications.notify_adequate_search_review(
        fp, not_retained_cameras=cameras, note=NOT_RETAINED_NOTE,
    )


def record_no_cameras_review(fp: FootagePreservation, *, site_codes) -> None:
    """A named site has no cameras in Aware: nothing to bookmark there, but
    footage may sit on another recorder. Queue the adequate-search review;
    never describe this as preserved, and never answer the requester."""
    site_codes = list(site_codes)
    StatusEvent.objects.create(
        request=fp.request,
        note=(
            f"Footage preservation: Aware has no cameras at "
            f"{describe_sites(site_codes)}, so nothing was bookmarked there. "
            "HUMAN REVIEW REQUIRED — no requester response has been drafted "
            "or queued. Complete the adequate-search review before deciding "
            "any response: (1) another recorder at the site (standalone "
            "DVR/NVR, doorbell or intercom camera)? (2) front-office or SRO "
            "copies? (3) email & Drive search for shared copies? "
            "(4) facilities confirmation of what, if anything, records the "
            "location?"
        ),
    )
    audit("footage.no_cameras_at_site", target=fp.request.number, sites=site_codes)
    notifications.notify_adequate_search_review(fp, no_camera_sites=site_codes)


def triage_footage(prr: PublicRecordsRequest) -> FootagePreservation | None:
    """Called at intake. Returns the preservation record, or None if this
    isn't a footage request."""
    if not is_footage_request(prr.description):
        return None

    # Migration activation and operator recovery may safely retry triage.
    # The one-to-one preservation row is the durable idempotency boundary;
    # never enqueue a second broad hold for the same legal request.
    existing = FootagePreservation.objects.filter(request=prr).first()
    if existing is not None:
        return existing

    from .tasks import execute_footage_hold  # avoid circular import

    now = timezone.now()
    retention_floor = now - dt.timedelta(days=runtime.get("CAMERA_RETENTION_DAYS"))
    dates = extract_dates(prr.description)

    narrowed = []
    if dates:
        window_start, window_end = calendar_day_window(dates)
        note = f"Dates parsed from request: {', '.join(map(str, dates))}"
        # Count calendar days, not elapsed time: a DST day is 23 or 25 hours.
        cap = runtime.get("CAMERA_HOLD_MAX_SPAN_DAYS")
        first, last = dates[0], dates[-1]
        if (last - first).days + 1 > cap:
            requested = _date_range(window_start, window_end)
            # The oldest retained days are pruned first, so hold them when the
            # retained part alone exceeds the cap. Otherwise every retained
            # day fits, and the rest of the cap reaches back past the flat
            # retention setting, where some cameras still keep footage.
            oldest_retained = max(first, timezone.localtime(retention_floor).date())
            if (last - oldest_retained).days + 1 >= cap:
                kept = [oldest_retained, oldest_retained + dt.timedelta(days=cap - 1)]
                which = "oldest retained"
            else:
                kept = [last - dt.timedelta(days=cap - 1), last]
                which = "most recent"
            window_start, window_end = calendar_day_window(kept)
            held = _date_range(window_start, window_end)
            note = f"{note}. Span clipped to the {which} {cap} days: {held}."
            narrowed.append(
                f"The request's dates span {requested}, longer than the "
                f"{cap}-day automatic hold limit, so only {held} is held "
                f"(the {which} days). A human must refine the window and hold "
                "any other footage the request covers."
            )
    else:
        # Preservation-first: no parseable date -> hold everything that exists.
        window_start, window_end = retention_floor, now
        note = "No dates parseable — holding full retention window pending human refinement."

    # rule 9: the description is the immutable legal record, so the scope
    # decision can always be reproduced from it.
    sites = footage_sites.resolve_sites(prr.description)
    if sites:
        resolution = (
            f"Sites named in the request: {describe_sites(s.code for s in sites)}. "
            "Holding every camera in those Aware groups."
        )
        narrowed.append(
            f"The hold covers only {describe_sites(s.code for s in sites)}. "
            "If the request names any other place, a human must widen the "
            "hold to every camera district-wide."
        )
    else:
        resolution = (
            "No district site named in the request: holding every camera "
            "district-wide. A Records Officer narrows the hold by excluding "
            "cameras with a reason."
        )

    # The REQUESTED window is stored unclamped. Retention is per camera
    # (Aware pruned_to), so even a window older than the flat setting goes to
    # the hold task: some cameras keep footage far longer.
    fp = FootagePreservation.objects.create(
        request=prr, window_start=window_start, window_end=window_end,
        detected_dates_note=note[:500],
        site_codes=[site.code for site in sites],
        site_resolution=resolution[:500],
        # The run is in progress from now: a task that never starts goes stale.
        hold_run_started_at=now, hold_heartbeat_at=now,
    )
    audit("footage.hold_initiated", target=prr.number,
          sites=fp.site_codes, window=_local_dates(fp))
    if narrowed:
        record_scope_narrowed(fp, reasons=narrowed)
    # A worker must not read a preservation row the caller has not committed.
    preservation_id = fp.id
    transaction.on_commit(
        lambda: cast(Task, execute_footage_hold).delay(preservation_id)
    )
    fp.refresh_from_db()
    return fp


@transaction.atomic
def exclude_camera(camera_hold, reason: object, *, actor=None):
    """Narrow a hold: release one camera. Human + substantive reason required
    — same gate pattern as estimate revisions."""
    from apps.integrations.avigilon import client as alta

    from .models import CameraHold

    actor = _require_current_records_officer(
        actor=actor,
        message=(
            "Current Records Officer authority is required to exclude a camera."
        ),
    )
    reason = _reason_text(reason)
    if len(reason) < 10:
        raise PreservationRefused(
            "Excluding a camera from a preservation hold requires a substantive "
            "reason (e.g. 'camera faces staff parking lot; request concerns the "
            "gym entrance'). The exclusion record is part of the adequate-search "
            "documentation."
        )
    reason_max_length = CameraHold._meta.get_field(
        "exclusion_reason",
    ).max_length
    if reason_max_length is not None and len(reason) > reason_max_length:
        raise PreservationRefused(
            "A camera-exclusion reason must contain at most "
            f"{reason_max_length} characters."
        )
    preservation = FootagePreservation.objects.select_for_update().get(
        pk=camera_hold.preservation_id,
    )
    if preservation.state == FootagePreservation.State.RELEASED:
        raise PreservationRefused(
            "This preservation is already released; there is no hold left to "
            "narrow."
        )
    bookmark_id = camera_hold.clip_id

    # Like a release: not yet confirmed deleted until Aware says so, so a
    # failed or interrupted delete is retried by the release.
    camera_hold.state = (
        CameraHold.State.RELEASE_FAILED if bookmark_id else CameraHold.State.RELEASED
    )
    camera_hold.excluded_at = timezone.now()
    camera_hold.excluded_by = actor
    camera_hold.exclusion_reason = reason
    camera_hold.save()

    prr = camera_hold.preservation.request
    audit("footage.camera_excluded", target=prr.number, actor=actor,
          camera=camera_hold.camera_name or camera_hold.camera_id, reason=reason)
    if bookmark_id:
        def delete_bookmark_after_evidence_commits():
            from .tasks import _safe_alta_error

            try:
                alta.delete_bookmark(bookmark_id)  # NOT_FOUND counts as deleted
            # The exclusion is committed: record the failure, don't raise. The
            # camera stays release_failed, so the release deletes it later.
            except Exception as exc:  # noqa: BLE001
                audit(
                    "footage.camera_release_failed",
                    target=prr.number,
                    actor=actor,
                    camera=camera_hold.camera_name or camera_hold.camera_id,
                    error=_safe_alta_error(exc, action="bookmark delete"),
                )
            else:
                CameraHold.objects.filter(
                    pk=camera_hold.pk, state=CameraHold.State.RELEASE_FAILED,
                ).update(state=CameraHold.State.RELEASED)

        transaction.on_commit(delete_bookmark_after_evidence_commits)
    return camera_hold


#: The reason goes into the camera's 500-character coverage note with the
#: officer's name and the measured span, so it is capped below that.
BOOKMARK_REASON_MAX_LENGTH = 300

RECORDABLE_PRESERVATION_STATES = (
    FootagePreservation.State.PARTIAL,
    FootagePreservation.State.MANUAL,
)


def record_bookmark(camera_hold, bookmark_id: object, reason: object, *, actor=None):
    """Record a bookmark someone made by hand in Aware as one camera's hold,
    after reading it back from Aware. Human + substantive reason required.
    Only a camera with no bookmark of its own, on a hold that finished
    PARTIAL or MANUAL, can take one. A MANUAL hold becomes PARTIAL, so the
    automatic release deletes the hand-made bookmark with the rest."""
    from django.db.models import CharField

    from apps.integrations.avigilon import client as alta

    from .models import CameraHold
    from .tasks import FOOTAGE_HOLD_STALL_MINUTES, FULL_COVERAGE, _safe_alta_error

    authority = "Current Records Officer authority is required to record a bookmark."
    # The authority check locks the user row, so it needs a transaction; this
    # one ends before Aware is read, and the write below checks again.
    with transaction.atomic():
        actor = _require_current_records_officer(actor=actor, message=authority)
    reason = _reason_text(reason)
    if len(reason) < 10:
        raise PreservationRefused(
            "Recording a hand-made bookmark requires a substantive reason (e.g. "
            "'facilities bookmarked this camera in Aware after the automatic "
            "hold failed'). It is part of the adequate-search documentation."
        )
    if not isinstance(bookmark_id, str) or not bookmark_id.strip():
        raise PreservationRefused("Enter the Aware bookmark id.")
    bookmark_id = bookmark_id.strip()
    clip_max = cast(CharField, CameraHold._meta.get_field("clip_id")).max_length or 100
    if len(bookmark_id) > clip_max:
        raise PreservationRefused(
            f"An Aware bookmark id must contain at most {clip_max} characters."
        )
    if len(reason) > BOOKMARK_REASON_MAX_LENGTH:
        raise PreservationRefused(
            "A bookmark reason must contain at most "
            f"{BOOKMARK_REASON_MAX_LENGTH} characters."
        )

    def refusal(hold, preservation) -> str | None:
        if preservation.state not in RECORDABLE_PRESERVATION_STATES:
            return (
                "A hand-made bookmark can be recorded only on a hold that "
                "finished partly held or needing a manual hold."
            )
        if hold.excluded_at is not None:
            return "This camera is excluded from the hold."
        if hold.clip_id or hold.state not in (
            CameraHold.State.FAILED, CameraHold.State.PENDING,
        ):
            return "This camera already has a bookmark or needs none."
        # A run claims a camera before its Aware create; a claim older than
        # the stall limit belongs to a run that stopped.
        live_claim = timezone.now() - dt.timedelta(minutes=FOOTAGE_HOLD_STALL_MINUTES)
        if hold.hold_claimed_at is not None and hold.hold_claimed_at > live_claim:
            return (
                "The automatic hold may still be bookmarking this camera. Try "
                f"again in {FOOTAGE_HOLD_STALL_MINUTES} minutes."
            )
        # Any request's: releasing that hold would delete this one's footage.
        if CameraHold.objects.filter(clip_id=bookmark_id).exclude(
            state=CameraHold.State.RELEASED,
        ).exists():
            return (
                "That bookmark is already recorded as a camera's hold. Make one "
                "bookmark per camera and request, so releasing or excluding one "
                "keeps the others."
            )
        return None

    message = refusal(camera_hold, camera_hold.preservation)
    if message:
        raise PreservationRefused(message)

    fp = camera_hold.preservation
    try:
        fraction = alta.hand_bookmark_coverage(
            bookmark_id, camera_hold.camera_id, fp.window_start, fp.window_end,
        )
    except alta.BookmarkNotAHold as exc:
        raise PreservationRefused(str(exc)) from exc
    except alta.AltaNotFound as exc:
        raise PreservationRefused(
            f"Aware has no bookmark with id {bookmark_id}. Check the id in Aware."
        ) from exc
    except Exception as exc:  # shown without addresses
        raise PreservationRefused(
            _safe_alta_error(exc, action="bookmark read-back") + " Try again."
        ) from exc

    # Aware was read outside the lock; recheck under it before writing.
    with transaction.atomic():
        actor = _require_current_records_officer(actor=actor, message=authority)
        fp = FootagePreservation.objects.select_for_update().get(pk=fp.pk)
        hold = CameraHold.objects.select_for_update().get(pk=camera_hold.pk)
        message = refusal(hold, fp)
        if message:
            raise PreservationRefused(message)
        hold.clip_id = bookmark_id
        hold.state = (
            CameraHold.State.HELD if fraction >= FULL_COVERAGE else CameraHold.State.GAP
        )
        hold.coverage_fraction = fraction
        hold.error = ""
        hold.hold_claimed_at = None
        hold.coverage_note = (
            f"Bookmark made by hand in Aware, recorded by "
            f"{actor.get_username()}: {reason} The bookmark spans "
            f"{fraction:.0%} of the window; footage under it was not measured."
        )[:500]
        hold.save()
        if fp.state == FootagePreservation.State.MANUAL:
            fp.state = FootagePreservation.State.PARTIAL
            fp.save(update_fields=["state"])
        audit("footage.bookmark_recorded", target=fp.request.number, actor=actor,
              camera=hold.camera_name or hold.camera_id, bookmark=bookmark_id,
              reason=reason)
    camera_hold.refresh_from_db()
    return camera_hold


def _reason_text(reason: object) -> str:
    """A reason must be text. Anything else (a list, a number, a JSON object
    from an API body) is refused like an empty one, never coerced."""
    if reason is None:
        return ""
    if not isinstance(reason, str):
        raise PreservationRefused("A reason must be text.")
    return reason.strip()


WIDEN_REASON_MAX_LENGTH = 500


@transaction.atomic
def widen_preservation(
    preservation: FootagePreservation, *, actor, reason: object,
) -> FootagePreservation:
    """Widen a site-narrowed hold to every camera district-wide. Widening
    only preserves more, so it needs a current Records Officer and a reason
    but no handoff. The hold task then bookmarks only cameras that have no
    hold row yet: a camera already tried keeps its outcome, and a failed
    create that may have landed is never repeated."""
    from .tasks import execute_footage_hold  # avoid circular import

    actor = _require_current_records_officer(
        actor=actor,
        message="Current Records Officer authority is required to widen a hold.",
    )
    reason = _reason_text(reason)
    if len(reason) < 10:
        raise PreservationRefused(
            "Widening a preservation hold requires a substantive reason (e.g. "
            "'request also names the bus loop beside the gym')."
        )
    if len(reason) > WIDEN_REASON_MAX_LENGTH:
        raise PreservationRefused(
            "A widen reason must contain at most "
            f"{WIDEN_REASON_MAX_LENGTH} characters."
        )
    fp = FootagePreservation.objects.select_for_update().select_related(
        "request",
    ).get(pk=preservation.pk)
    if fp.state == FootagePreservation.State.RELEASED:
        raise PreservationRefused("A released preservation cannot be widened.")
    if fp.state == FootagePreservation.State.PENDING:
        raise PreservationRefused(
            "The automatic hold is still running; widen it once it finishes."
        )
    if not fp.site_codes:
        raise PreservationRefused("This hold already covers every camera district-wide.")

    previous = list(fp.site_codes)
    fp.site_codes = []
    fp.site_resolution = (
        f"Widened district-wide from {describe_sites(previous)} by "
        f"{actor.get_username()}: {reason}"
    )[:500]
    fp.hold_run_started_at = fp.hold_heartbeat_at = timezone.now()
    fp.save(update_fields=[
        "site_codes", "site_resolution", "hold_run_started_at", "hold_heartbeat_at",
    ])
    audit("footage.hold_widened", target=fp.request.number, actor=actor,
          previous_sites=previous, reason=reason)
    StatusEvent.objects.create(
        request=fp.request,
        actor=actor,
        note=(
            f"Footage hold widened from {describe_sites(previous)} to every "
            f"camera district-wide. Reason: {reason}"
        ),
    )
    transaction.on_commit(
        lambda: cast(Task, execute_footage_hold).delay(
            fp.id, only_new=True, widened_from=previous,
        )
    )
    return fp


RELEASABLE_PRESERVATION_STATES = (
    FootagePreservation.State.HELD,
    FootagePreservation.State.PARTIAL,
)


#: Closures with nothing left to contest: the hold is released at closing.
RELEASE_AT_CLOSING_STATUSES = frozenset({
    RequestStatus.FULFILLED,
    RequestStatus.CLOSED_WITHDRAWN,
    RequestStatus.CLOSED_DUPLICATE,
    RequestStatus.CLOSED_NON_REQUEST,
})
#: Closures a requester is most likely to sue over: the hold waits
#: PRA_SUIT_WINDOW after closing. Any closed status not in either set waits
#: too, so a new one fails safe.
RELEASE_AFTER_SUIT_WINDOW_STATUSES = frozenset({
    RequestStatus.DENIED,
    RequestStatus.CLOSED_NO_RECORDS,
    RequestStatus.CLOSED_ABANDONED,
})
PRA_SUIT_WINDOW = dt.timedelta(days=365)
"""RCW 42.56.550(6): a requester has one year from the agency's claim of
exemption or last production to sue. Footage on a denial, a no-records
closure, or an abandonment stays held that long after closing."""


def _closure_release_at(prr: PublicRecordsRequest) -> dt.datetime | None:
    """When one closed case stops needing the footage, or None while it is
    open or its closing time is unknown (never released on a guess)."""
    from .services import CLOSED_STATUSES

    if prr.status not in CLOSED_STATUSES:
        return None
    if prr.closed_at is None:
        logger.warning(
            "%s is closed (%s) with no closing time; its footage hold is kept.",
            prr.number, prr.status,
        )
        return None
    if prr.status in RELEASE_AT_CLOSING_STATUSES:
        return prr.closed_at
    return prr.closed_at + PRA_SUIT_WINDOW


def _deciding_case(
    fp: FootagePreservation,
) -> tuple[PublicRecordsRequest, dt.datetime] | tuple[None, None]:
    """The case whose closure sets the release time, and that time: the
    request, or its case of record when that releases later. A duplicate's
    hold still holds footage for its case of record. (None, None) while
    either is open or has no closing time."""
    case, due_at = fp.request, _closure_release_at(fp.request)
    if due_at is None:
        return None, None
    target = fp.request.merged_into
    if target is not None:
        target_at = _closure_release_at(target)
        if target_at is None:
            return None, None
        if target_at > due_at:
            case, due_at = target, target_at
    return case, due_at


def release_eligible_at(fp: FootagePreservation) -> dt.datetime | None:
    """When the automatic release deletes this preservation's bookmarks, or
    None when it will not (yet): the request or its case of record is open,
    a hold run is still bookmarking, or there is nothing left to delete.
    A released preservation with a delete Aware never confirmed is eligible
    again from its release time, whatever the request's status since: the
    hold already ended, and stopping would strand the bookmark in Aware."""
    from .models import CameraHold

    if fp.hold_run_started_at is not None:
        return None
    if fp.state == FootagePreservation.State.RELEASED:
        # all() so a prefetched list is read, not queried again.
        if any(
            hold.state == CameraHold.State.RELEASE_FAILED
            for hold in fp.camera_holds.all()
        ):
            return fp.released_at or timezone.now()
        return None
    if fp.state not in RELEASABLE_PRESERVATION_STATES:
        return None
    return _deciding_case(fp)[1]


def is_releasable(fp: FootagePreservation) -> bool:
    """Whether the automatic release would release this preservation now."""
    at = release_eligible_at(fp)
    return at is not None and at <= timezone.now()


def _release_reason(fp: FootagePreservation) -> str:
    case, _ = _deciding_case(fp)
    assert case is not None and case.closed_at is not None
    closed = (
        f"closed ({case.get_status_display()}) on "
        f"{timezone.localdate(case.closed_at).isoformat()}"
    )
    text = (
        f"Released automatically: {case.number} {closed}"
        if case.pk == fp.request.pk else
        f"Released automatically: {fp.request.number} was merged into "
        f"{case.number}, which {closed}"
    )
    if case.status not in RELEASE_AT_CLOSING_STATUSES:
        text += "; released one year after closing, RCW 42.56.550(6)"
    return text + "."


@transaction.atomic
def release_preservation(preservation: FootagePreservation) -> FootagePreservation | None:
    """End a preservation hold for good once it is due (release_eligible_at):
    Aware deletes every bookmark and the footage then ages out. Automatic,
    called only by tasks.release_due_footage_preservations. Returns None,
    changing nothing, when the hold is not due, a hold run is still
    bookmarking, or another run has the row locked; the next run retries.
    A released preservation whose deletes Aware never confirmed is retried:
    only those bookmarks are deleted again."""
    from apps.integrations.avigilon import client as alta

    from .models import CameraHold

    # Lock the request too: transition() locks it, so a reopen cannot commit
    # between the status check below and the bookmark deletes. Not the
    # merged case: Postgres refuses FOR UPDATE on an outer join's null side.
    fp = (
        FootagePreservation.objects.select_for_update(
            skip_locked=True, of=("self", "request"),
        )
        .select_related("request__merged_into")
        .filter(pk=preservation.pk)
        .first()
    )
    if fp is None:
        return None
    due_at = release_eligible_at(fp)
    if due_at is None or due_at > timezone.now():
        return None
    retry = fp.state == FootagePreservation.State.RELEASED
    prr = fp.request
    reason = fp.release_reason if retry else _release_reason(fp)

    rows = fp.camera_holds.select_for_update()
    # Bookmarks whose delete Aware has not confirmed, from an earlier release
    # or an exclusion: always deleted, excluded cameras included.
    unconfirmed = Q(state=CameraHold.State.RELEASE_FAILED)
    if retry:
        holds = list(rows.filter(unconfirmed))
    else:
        # A FAILED hold with an id crashed after Aware made the bookmark.
        holds = list(rows.filter(
            unconfirmed
            | Q(excluded_at__isnull=True) & (
                Q(state__in=CameraHold.BOOKMARKED_STATES)
                | (Q(state=CameraHold.State.FAILED) & ~Q(clip_id=""))
            )
        ))
    bookmarks = [
        (hold.pk, hold.camera_name or hold.camera_id, hold.clip_id)
        for hold in holds
        if hold.clip_id
    ]
    # A create Aware never confirmed left no id to delete by, but the
    # bookmark may exist: name it so a human can find and delete it.
    from .tasks import BOOKMARK_MAY_EXIST

    unconfirmed_creates = [] if retry else [
        bookmark_name(prr, hold.camera_name or hold.camera_id)
        for hold in rows.filter(
            excluded_at__isnull=True, state=CameraHold.State.FAILED, clip_id="",
            error__contains=BOOKMARK_MAY_EXIST,
        ).order_by("pk")
    ]
    audit(
        "footage.preservation_release_retried" if retry
        else "footage.preservation_released",
        target=prr.number,
        reason=reason,
        bookmarks=len(bookmarks),
    )
    if not retry:
        fp.state = FootagePreservation.State.RELEASED
        fp.released_at = timezone.now()
        fp.released_by = None
        fp.release_reason = reason
        fp.save(update_fields=["state", "released_at", "released_by", "release_reason"])
    # A bookmark is RELEASED only once Aware confirms the delete: until then
    # it is not yet confirmed deleted, so a crash after commit stays
    # retryable instead of orphaning it.
    CameraHold.objects.filter(pk__in=[pk for pk, _, _ in bookmarks]).update(
        state=CameraHold.State.RELEASE_FAILED,
    )
    CameraHold.objects.filter(pk__in=[hold.pk for hold in holds]).exclude(
        pk__in=[pk for pk, _, _ in bookmarks],
    ).update(state=CameraHold.State.RELEASED)
    # A retry runs on every beat until Aware confirms: the audit log records
    # each one, the timeline only the release itself.
    if not retry:
        StatusEvent.objects.create(
            request=prr,
            note=(
                f"Footage preservation released: {len(bookmarks)} Aware "
                f"bookmark(s) queued for deletion. {reason}"
                + (
                    f" {len(unconfirmed_creates)} camera(s) may still have a PRR "
                    "bookmark from a create Aware never confirmed; find and delete "
                    "it in Aware: " + "; ".join(unconfirmed_creates)[:1000] + "."
                    if unconfirmed_creates else ""
                )
            ),
        )

    if bookmarks:
        def delete_bookmarks_after_release_commits():
            from .tasks import _safe_alta_error

            failed = []
            for hold_pk, camera, bookmark_id in bookmarks:
                try:
                    alta.delete_bookmark(bookmark_id)  # NOT_FOUND counts as deleted
                # Any failure, not only AltaError: the rest still get deleted.
                except Exception as exc:  # noqa: BLE001
                    failed.append(camera)
                    audit(
                        "footage.bookmark_release_failed",
                        target=prr.number,
                        camera=camera,
                        bookmark=bookmark_id,
                        error=_safe_alta_error(exc, action="bookmark delete"),
                    )
                else:
                    CameraHold.objects.filter(
                        pk=hold_pk, state=CameraHold.State.RELEASE_FAILED,
                    ).update(state=CameraHold.State.RELEASED)
            if failed and not retry:
                StatusEvent.objects.create(
                    request=prr,
                    note=(
                        f"Footage preservation release: {len(failed)} Aware "
                        "bookmark(s) could not be deleted and may still exist: "
                        f"{'; '.join(failed)[:1000]}. They are retried "
                        "automatically until Aware confirms the delete."
                    ),
                )

        transaction.on_commit(delete_bookmarks_after_release_commits)
    return fp


def route_to_systems(prr: PublicRecordsRequest) -> list:
    """Match the request against the RecordSystem registry.

    An urgent_hold system (retention races, e.g. bus DVRs) gets its manual
    CollectionTask at once, pre-loaded with the adequate-search checklist and
    custodian, and fires an immediate preservation email -- same principle
    as the Avigilon hold: preserve first, scope later. Every other matching
    system becomes a ``CollectionSuggestion`` that a Records Officer approves
    or dismisses. Returns the tasks opened."""
    from .collection_suggestions import suggest_from_keywords
    from .deadlines import add_business_days
    from .models import CollectionTask, RecordSystem

    created = []
    for system in RecordSystem.objects.filter(active=True):
        if not system.triage_keywords or not system.matches(prr.description):
            continue
        if not system.urgent_hold:
            # Everything but a retention race is a suggestion a Records
            # Officer approves (apps/records/collection_suggestions.py).
            suggest_from_keywords(prr, system)
            continue

        task, task_created = CollectionTask.objects.get_or_create(
            request=prr,
            system=system,
            kind=CollectionTask.Kind.MANUAL,
            defaults={
                "instructions": (
                    f"[{system.name}] Custodian: "
                    f"{system.custodian_title or 'UNASSIGNED'}"
                    f"{' <' + system.custodian_email + '>' if system.custodian_email else ''}\n"
                    f"Retention: {system.retention_note or 'n/a'}\n\n"
                    f"Checklist:\n{system.search_checklist}"
                ),
                "due_date": add_business_days(
                    timezone.localdate(), 1 if system.urgent_hold else 5
                ),
                "assigned_to": system.default_assignee,
            },
        )
        if not task_created:
            continue
        created.append(task)

        from apps.work_queue.integration import (
            schedule_source_work_item_reconciliation,
        )

        schedule_source_work_item_reconciliation("collections", task.pk)

        StatusEvent.objects.create(
            request=prr,
            note=f"TRIAGE: routed to {system.name} "
                 f"(custodian: {system.custodian_title or 'UNASSIGNED'})"
                 + (" — URGENT preservation required." if system.urgent_hold else "."),
        )
        audit("triage.system_matched", target=prr.number, system=system.slug,
              urgent=system.urgent_hold)
        notifications.notify_collection_task(task)
    return created
