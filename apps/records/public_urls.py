from django.urls import path

from .public_views import PublicIntakeView
from .upload_invite_views import (
    UploadInviteCertifyView,
    UploadInviteFilesView,
    UploadInviteSignInView,
    UploadInviteStatusView,
)

urlpatterns = [
    path("requests/", PublicIntakeView.as_view()),
    # Upload invitations: link holder only, and the invited Google account
    # for anything past the sign-in button (apps/records/upload_invites.py).
    path("upload-invites/<str:token>/", UploadInviteStatusView.as_view()),
    path("upload-invites/<str:token>/sign-in/", UploadInviteSignInView.as_view()),
    path("upload-invites/<str:token>/files/", UploadInviteFilesView.as_view()),
    path("upload-invites/<str:token>/certify/", UploadInviteCertifyView.as_view()),
]
