# ABOUTME: The district people directory: find a staff mailbox by name, and turn
# ABOUTME: names the request-intent AI read into district accounts to search.
"""District people directory.

Staff know people by name; Google Vault wants an address. This module keeps a
small table of district accounts (:class:`~apps.records.models.DistrictPerson`)
and answers two questions:

* ``search(text)`` -- the people whose name, address, title, or department
  match, for the lookup on the Vault scope and the upload-invitation form.
* ``resolve_names(names)`` -- which district account each name the
  request-intent AI read means, when exactly one account fits.

Where the rows come from:

* **Google**, when ``PRR_DIRECTORY_IMPERSONATION_TARGET`` names the dedicated
  directory-reader service account. The runtime's own keyless credentials
  impersonate it with the read-only ``admin.directory.user.readonly`` scope;
  in Google Admin that account holds a custom admin role with *Users > Read*
  and nothing else. No private key, no domain-wide delegation, and no reuse of
  the Vault or group-reader identities (rule 12 keeps those narrow).
* **This system**: staff users, record-system custodians, and knowledge-pack
  role accounts, so lookup works before Google is connected.

Only addresses in ``PRR_GOOGLE_HOSTED_DOMAIN`` are ever kept. A failure to
reach Google is logged and leaves the table as it was; it never empties it.
"""
from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.audit.models import audit
from apps.configuration import runtime

from .models import DistrictPerson, KnowledgeRoleAccount, RecordSystem

logger = logging.getLogger(__name__)

DIRECTORY_SCOPE = "https://www.googleapis.com/auth/admin.directory.user.readonly"
IAM_SCOPE = "https://www.googleapis.com/auth/cloud-platform"
SEARCH_LIMIT = 15
#: A title such as "Mrs." says nothing about which account is meant.
_HONORIFICS = {"mr", "mrs", "ms", "miss", "dr", "mx", "coach", "principal", "superintendent"}


class DirectoryUnavailable(RuntimeError):
    """Google's directory could not be read with the configured identity.

    ``reason`` is one of the fixed sentences below, safe to show staff: it
    never carries Google's own error text.
    """

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


NOT_CONFIGURED = "The directory reader identity is not configured."
NO_CREDENTIALS = "Google directory credentials could not be resolved."
NO_DOMAIN = "The district domain setting is empty, so Google was not asked."
SIGN_IN_REFUSED = (
    "Google would not issue the directory reader's sign-in. Check that the app's "
    "runtime may act as the directory reader account."
)
UNREACHABLE = "Google could not be reached."


def _refused(status: int) -> str:
    if status == 403:
        return (
            f"Google refused the staff list (HTTP {status}). The directory reader's "
            "admin role is missing or not yet in effect."
        )
    return f"Google refused the staff list (HTTP {int(status)})."


def _reason_for(exc: Exception) -> str:
    from google.auth.exceptions import RefreshError
    from googleapiclient.errors import HttpError

    if isinstance(exc, HttpError):
        try:
            status = int(getattr(exc.resp, "status", 0) or 0)
        except (TypeError, ValueError):
            status = 0
        return _refused(status) if status else UNREACHABLE
    if isinstance(exc, RefreshError):
        return SIGN_IN_REFUSED
    return UNREACHABLE


def _district_domain() -> str:
    return str(runtime.get("PRR_GOOGLE_HOSTED_DOMAIN") or "").strip().lower()


def is_district_address(email: str) -> bool:
    domain = _district_domain()
    return bool(domain) and str(email or "").strip().lower().endswith(f"@{domain}")


def google_directory_configured() -> bool:
    return bool(runtime.get("PRR_DIRECTORY_IMPERSONATION_TARGET"))


def _directory_service():
    import google.auth
    from google.auth import impersonated_credentials
    from google.auth.exceptions import GoogleAuthError
    from googleapiclient.discovery import build

    target = runtime.get("PRR_DIRECTORY_IMPERSONATION_TARGET")
    if not target:
        raise DirectoryUnavailable(NOT_CONFIGURED)
    try:
        source, _ = google.auth.default(scopes=[IAM_SCOPE])
        credentials = impersonated_credentials.Credentials(
            source_credentials=source,
            target_principal=target,
            target_scopes=[DIRECTORY_SCOPE],
            lifetime=3600,
        )
        return build("admin", "directory_v1", credentials=credentials, cache_discovery=False)
    except (GoogleAuthError, OSError, ValueError) as exc:
        raise DirectoryUnavailable(NO_CREDENTIALS) from exc


def _google_people(service=None):
    """Yield (email, name, title, department) for every active district user."""
    domain = _district_domain()
    if not domain:
        raise DirectoryUnavailable(NO_DOMAIN)
    service = service or _directory_service()
    token = None
    while True:
        try:
            page = (
                service.users()
                .list(
                    # The staff domain only: never another domain in the
                    # Workspace account (a student domain, for one). Google
                    # matches each account's primary address. No viewType: a
                    # service account is not a domain member, so
                    # "domain_public" is refused (403) before its admin role
                    # is checked; the default admin view is what that role
                    # grants.
                    domain=domain,
                    maxResults=500,
                    pageToken=token,
                    orderBy="email",
                    projection="basic",
                )
                .execute()
            )
        except Exception as exc:  # googleapiclient raises HttpError and transport errors
            raise DirectoryUnavailable(_reason_for(exc)) from exc
        for user in page.get("users", []):
            if user.get("suspended") or user.get("archived"):
                continue
            email = str(user.get("primaryEmail") or "").lower()
            name = str((user.get("name") or {}).get("fullName") or "")
            organizations = user.get("organizations") or [{}]
            primary = next((o for o in organizations if o.get("primary")), organizations[0])
            yield email, name, str(primary.get("title") or ""), str(primary.get("department") or "")
        token = page.get("nextPageToken")
        if not token:
            return


def _known_people():
    """People this system already has a name or role for."""
    users = get_user_model().objects.filter(is_active=True).exclude(email="")
    for email, first, last in users.values_list("email", "first_name", "last_name"):
        yield email, f"{first} {last}".strip(), "", ""
    for system in RecordSystem.objects.filter(active=True).exclude(custodian_email=""):
        yield system.custodian_email, "", system.custodian_title, system.name
    for account in KnowledgeRoleAccount.objects.all():
        yield account.account_email, "", account.role, ""


def _upsert(rows, *, source, now) -> int:
    count = 0
    for email, name, title, department in rows:
        email = str(email or "").strip().lower()
        if not is_district_address(email):
            continue
        person = DistrictPerson.objects.filter(email=email).first()
        if person is None:
            person = DistrictPerson(email=email, source=source)
        if person.source == DistrictPerson.Source.GOOGLE and source == DistrictPerson.Source.KNOWN:
            # Google is the better source; known facts only fill its gaps.
            if person.name and person.title and person.department:
                continue
            name, title, department = (
                person.name or name, person.title or title, person.department or department
            )
        person.name = (name or person.name)[:200]
        person.title = (title or person.title)[:200]
        person.department = (department or person.department)[:200]
        if source == DistrictPerson.Source.GOOGLE:
            person.source = source
        person.active = True
        person.synced_at = now
        person.save()
        count += 1
    return count


def sync_directory(*, actor=None, _service=None) -> dict:
    """Refresh the directory. Google first when configured, then known people."""
    now = timezone.now()
    result = {"google": None, "known": 0, "error": ""}
    if google_directory_configured() or _service is not None:
        try:
            people = list(_google_people(_service))
        except DirectoryUnavailable as exc:
            logger.warning("District directory sync could not read Google", exc_info=True)
            result["error"] = exc.reason
        else:
            with transaction.atomic():
                result["google"] = _upsert(people, source=DistrictPerson.Source.GOOGLE, now=now)
                seen = {email for email, *_ in people}
                # An account Google no longer lists (left the district) stops
                # being offered; its row stays so old scopes still read.
                DistrictPerson.objects.filter(source=DistrictPerson.Source.GOOGLE).exclude(
                    email__in=seen
                ).update(active=False)
    with transaction.atomic():
        result["known"] = _upsert(_known_people(), source=DistrictPerson.Source.KNOWN, now=now)
    audit(
        "directory.synced",
        target="district-directory",
        actor=actor,
        google=result["google"],
        known=result["known"],
        error=result["error"],
    )
    return result


def search(text: str, *, limit: int = SEARCH_LIMIT) -> list[DistrictPerson]:
    """People matching every word of ``text`` (name, address, title, department)."""
    words = [w for w in re.split(r"\s+", _fold(text)) if w]
    if not words:
        return []
    query = Q(active=True)
    for word in words[:6]:
        query &= Q(search_text__icontains=word)
    return list(DistrictPerson.objects.filter(query).order_by("name", "email")[:limit])


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text or ""))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^\w@.\s'-]", " ", text.lower()).strip()


@dataclass(frozen=True)
class NameResolution:
    name: str
    email: str = ""
    candidates: tuple[str, ...] = ()

    @property
    def resolved(self) -> bool:
        return bool(self.email)

    def as_dict(self) -> dict:
        return {"name": self.name, "email": self.email, "candidates": list(self.candidates)}


def resolve_name(name: str) -> NameResolution:
    """The one district account ``name`` means, or the candidates when unsure."""
    cleaned = str(name or "").strip()
    if not cleaned:
        return NameResolution(name=cleaned)
    if "@" in cleaned:
        email = cleaned.lower()
        return NameResolution(name=cleaned, email=email if is_district_address(email) else "")
    words = [w for w in _fold(cleaned).replace(".", " ").split() if w not in _HONORIFICS]
    if not words:
        return NameResolution(name=cleaned)
    query = Q(active=True)
    for word in words:
        query &= Q(search_text__icontains=word)
    matches = list(DistrictPerson.objects.filter(query).order_by("name", "email")[:6])
    # A match must carry every word in the person's name, not just the
    # address or title: a surname alone may match many people, a full name must match one.
    named = [p for p in matches if all(w in _fold(p.name) for w in words)] or matches
    if len(named) == 1:
        return NameResolution(name=cleaned, email=named[0].email)
    return NameResolution(name=cleaned, candidates=tuple(p.email for p in named[:5]))


def resolve_names(names) -> list[NameResolution]:
    seen = []
    for name in names or ():
        text = str(name or "").strip()
        if text and text.lower() not in {s.lower() for s in seen}:
            seen.append(text)
    return [resolve_name(name) for name in seen[:20]]
