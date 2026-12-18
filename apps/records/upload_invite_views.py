# ABOUTME: The invited staff member's side of an upload invitation: status, Google
# ABOUTME: sign-in hand-off, scanned file upload, and the signed certification.
"""Upload-invitation endpoints under ``/api/public/upload-invites/<token>/``.

None of these is anonymous in effect. ``InviteLinkHolder`` admits only a
caller holding a live invitation link, and everything past the sign-in button
also needs the Google sign-in that verified the invited account in this
browser session (``upload_invites.require_verified``). Before that, the page
learns only that the link is valid and a masked address to sign in as.
CSRF is enforced on every write, and every route is rate limited per IP.
"""
from __future__ import annotations

from django.core.exceptions import PermissionDenied, ValidationError
from django.http import HttpResponseRedirect
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.authentication import SessionAuthentication
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.configuration import runtime

from . import upload_invites
from .record_uploads import (
    OUTCOME_ADDED,
    RecordUploadClosedCase,
    RecordUploadLimitExceeded,
)
from .throttles import _AtomicFixedWindowThrottle
from .upload_handlers import RecordUploadLimitUploadHandler

GOOGLE_SIGN_IN_URL = "/api/staff/auth/oidc/authenticate/"


class InviteLinkHolder(BasePermission):
    """Only a caller holding a real invitation link gets past the door."""

    message = "This link is not valid."

    def has_permission(self, request, view):
        return upload_invites.find_by_token(view.kwargs.get("token", "")) is not None


class UploadInvitePerIpThrottle(_AtomicFixedWindowThrottle):
    scope = "upload_invite_per_ip"
    rejection_reason = "upload_invite_rate_limit"

    def get_rate(self):
        return "120/hour"

    def get_cache_key(self, request, view):
        return f"upload-invite:{self.get_ident(request)}"


class _CsrfSession(SessionAuthentication):
    """Enforce CSRF on writes; never authenticate a staff user here."""

    def authenticate(self, request):
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            self.enforce_csrf(request)
        return


def _refused(exc) -> Response:
    """Answer a refusal with fixed words only, never the exception's text."""
    detail = upload_invites.REFUSALS.get(type(exc), upload_invites.REFUSALS[upload_invites.LinkClosed])
    return Response({"detail": detail}, status=status.HTTP_403_FORBIDDEN)


class _InviteView(APIView):
    authentication_classes = [_CsrfSession]
    permission_classes = [InviteLinkHolder]
    throttle_classes = [UploadInvitePerIpThrottle]


@method_decorator(ensure_csrf_cookie, name="dispatch")
class UploadInviteStatusView(_InviteView):
    @extend_schema(
        auth=[],
        description=(
            "Whether an upload link is open, and a masked address to sign in "
            "as. The request details come back only after the invited Google "
            "account has signed in."
        ),
        responses={200: OpenApiTypes.OBJECT, 403: OpenApiTypes.OBJECT},
    )
    def get(self, request, token):
        invite = upload_invites.find_by_token(token)
        if invite is None:
            return Response({"detail": InviteLinkHolder.message}, status=status.HTTP_403_FORBIDDEN)
        signed_in = upload_invites.verified_email(request.session, token)
        body = {
            "open": upload_invites.is_usable(invite),
            "state": invite.state,
            "email_hint": upload_invites.masked_email(invite.email),
            "signed_in": signed_in == invite.email,
            "sign_in_mismatch": (
                signed_in != invite.email
                and bool(request.session.get(upload_invites.SESSION_LAST_ACCOUNT))
            ),
            "google_sign_in": str(runtime.get("PRR_AUTH_MODE")).lower() == "google",
        }
        if body["signed_in"]:
            body.update(
                {
                    "email": invite.email,
                    "request_number": invite.request.number,
                    "instructions": invite.instructions,
                    "due_date": invite.due_date,
                    "upload_count": invite.upload_count,
                    "certifications": upload_invites.CERTIFICATIONS,
                    "certified_name": invite.certified_name,
                    "certification_text": invite.certification_text,
                    "responded_at": invite.responded_at,
                }
            )
        return Response(body)


class UploadInviteSignInView(_InviteView):
    @extend_schema(
        auth=[],
        description="Start Google sign-in for the invited account.",
        responses={302: None},
    )
    def get(self, request, token):
        upload_invites.begin_sign_in(request.session, token)
        return HttpResponseRedirect(GOOGLE_SIGN_IN_URL)


class UploadInviteFilesView(_InviteView):
    parser_classes = [MultiPartParser]

    def initialize_request(self, request, *args, **kwargs):
        content_type = request.META.get("CONTENT_TYPE", "")
        if content_type.partition(";")[0].strip().lower() == "multipart/form-data":
            request.upload_handlers.insert(0, RecordUploadLimitUploadHandler(request))
        return super().initialize_request(request, *args, **kwargs)

    @extend_schema(
        auth=[],
        description="Upload records as the signed-in invited staff member.",
        request={
            "multipart/form-data": inline_serializer(
                "UploadInviteFiles",
                {"files": serializers.ListField(child=serializers.FileField())},
            )
        },
        responses={200: OpenApiTypes.OBJECT, 403: OpenApiTypes.OBJECT, 413: OpenApiTypes.OBJECT},
    )
    def post(self, request, token):
        files = request.FILES.getlist("files")
        limit_error = getattr(request._request, "_prr_record_upload_limit_error", "")
        if limit_error:
            return Response({"detail": limit_error}, status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
        try:
            results = upload_invites.upload(request.session, token, files)
        except PermissionDenied as exc:
            return _refused(exc)
        except RecordUploadClosedCase:
            return Response({"detail": "This request is closed."}, status=status.HTTP_409_CONFLICT)
        except RecordUploadLimitExceeded as exc:
            return Response({"detail": exc.messages[0]}, status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
        except ValidationError as exc:
            return Response({"detail": exc.messages[0]}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            {
                "added_count": sum(1 for r in results if r.outcome == OUTCOME_ADDED),
                # Filenames and outcomes only: the person's own files, no ids.
                "results": [
                    {"filename": r.filename, "outcome": r.outcome, "detail": r.detail}
                    for r in results
                ],
            }
        )


class UploadInviteCertifyView(_InviteView):
    parser_classes = [JSONParser]

    @extend_schema(
        auth=[],
        description=(
            "Sign that the uploads are all the person's responsive records, "
            "or that they have none."
        ),
        request=inline_serializer(
            "UploadInviteCertification",
            {
                "choice": serializers.ChoiceField(choices=sorted(upload_invites.CERTIFICATIONS)),
                "signed_name": serializers.CharField(),
                "note": serializers.CharField(required=False, allow_blank=True),
            },
        ),
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 403: OpenApiTypes.OBJECT},
    )
    def post(self, request, token):
        try:
            invite = upload_invites.certify(
                request.session,
                token,
                choice=str(request.data.get("choice", "")),
                signed_name=str(request.data.get("signed_name", "")),
                note=str(request.data.get("note", "")),
            )
        except PermissionDenied as exc:
            return _refused(exc)
        except ValidationError as exc:
            return Response({"detail": exc.messages[0]}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"state": invite.state, "responded_at": invite.responded_at})
