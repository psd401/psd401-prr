# ABOUTME: Staff endpoints for finding district people by name, deciding suggested
# ABOUTME: collection tasks, and asking staff to upload records by email link.
from typing import NoReturn

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.api.identity import WORKFLOW_STAFF_ROLES, StaffRole
from apps.records import collection_suggestions, directory, upload_invites
from apps.records.models import (
    CollectionSuggestion,
    CollectionTask,
    DistrictPerson,
    PublicRecordsRequest,
    RecordUploadInvite,
)


def _raise(exc) -> NoReturn:
    if isinstance(exc, DjangoPermissionDenied):
        # Fixed words: every refusal here is a missing Records Officer role.
        raise PermissionDenied("Only a Records Officer can do this.") from exc
    detail = getattr(exc, "message_dict", None) or exc.messages
    raise serializers.ValidationError(detail) from exc


class DistrictPersonSerializer(serializers.ModelSerializer):
    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        model = DistrictPerson
        fields = ["email", "name", "title", "department"]


class DistrictDirectoryViewSet(viewsets.ViewSet):
    """Find a district account by name, address, title, or department."""

    role_permissions = {
        "list": WORKFLOW_STAFF_ROLES,
        "sync": {StaffRole.RECORDS_OFFICER},
    }

    @extend_schema(
        description="Search the district staff directory by name, address, title, or department.",
        responses=inline_serializer(
            "DistrictDirectorySearch",
            {
                "results": DistrictPersonSerializer(many=True),
                "google_connected": serializers.BooleanField(),
                "known_people": serializers.IntegerField(),
            },
        ),
    )
    def list(self, request):
        people = directory.search(request.query_params.get("q", ""))
        return Response(
            {
                "results": DistrictPersonSerializer(people, many=True).data,
                "google_connected": directory.google_directory_configured(),
                "known_people": DistrictPerson.objects.filter(active=True).count(),
            }
        )

    @extend_schema(
        request=None,
        description="Reload the district staff directory from Google now.",
        responses=inline_serializer(
            "DistrictDirectorySync",
            {
                "google": serializers.IntegerField(allow_null=True),
                "known": serializers.IntegerField(),
                "error": serializers.CharField(allow_blank=True),
            },
        ),
    )
    @action(detail=False, methods=["post"], url_path="sync")
    def sync(self, request):
        result = directory.sync_directory(actor=request.user)
        return Response(result)


class CollectionSuggestionSerializer(serializers.ModelSerializer):
    system_name = serializers.CharField(source="system.name", read_only=True)
    system_slug = serializers.CharField(source="system.slug", read_only=True)
    custodian_title = serializers.CharField(source="system.custodian_title", read_only=True)
    custodian_email = serializers.CharField(source="system.custodian_email", read_only=True)
    default_assignee_id = serializers.IntegerField(source="system.default_assignee_id", read_only=True)
    source_label = serializers.CharField(source="get_source_display", read_only=True)
    decided_by_name = serializers.SerializerMethodField()

    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        model = CollectionSuggestion
        fields = [
            "id", "system_name", "system_slug", "custodian_title", "custodian_email",
            "default_assignee_id", "source", "source_label", "reason", "matched_keywords",
            "state", "decided_by_name", "decided_at", "dismiss_reason", "task", "created_at",
        ]

    def get_decided_by_name(self, obj) -> str:
        user = obj.decided_by
        return (user.get_full_name() or user.username) if user else ""


class ApproveSuggestionSerializer(serializers.Serializer):
    assigned_to = serializers.PrimaryKeyRelatedField(
        queryset=get_user_model().objects.filter(is_active=True, is_staff=True),
        required=False,
        allow_null=True,
    )
    due_date = serializers.DateField(required=False, allow_null=True)
    instructions = serializers.CharField(required=False, allow_blank=True, max_length=5000)


class DismissSuggestionSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=2000)


class CollectionSuggestionViewSet(viewsets.GenericViewSet):
    queryset = CollectionSuggestion.objects.select_related("system", "request", "decided_by")
    serializer_class = CollectionSuggestionSerializer
    role_permissions = {
        "list": WORKFLOW_STAFF_ROLES,
        "approve": {StaffRole.RECORDS_OFFICER},
        "dismiss": {StaffRole.RECORDS_OFFICER},
    }

    def list(self, request):
        number = request.query_params.get("request", "")
        prr = get_object_or_404(PublicRecordsRequest, number=number)
        rows = self.get_queryset().filter(request=prr)
        return Response({"results": self.get_serializer(rows, many=True).data})

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        data = ApproveSuggestionSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            task = collection_suggestions.approve(
                pk,
                actor=request.user,
                assigned_to=data.validated_data.get("assigned_to"),
                due_date=data.validated_data.get("due_date"),
                instructions=data.validated_data.get("instructions", ""),
            )
        except (DjangoValidationError, DjangoPermissionDenied) as exc:
            _raise(exc)
        return Response({"task_id": task.pk}, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def dismiss(self, request, pk=None):
        data = DismissSuggestionSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            suggestion = collection_suggestions.dismiss(
                pk, actor=request.user, reason=data.validated_data["reason"]
            )
        except (DjangoValidationError, DjangoPermissionDenied) as exc:
            _raise(exc)
        return Response(self.get_serializer(suggestion).data)


class UploadInviteSerializer(serializers.ModelSerializer):
    state_label = serializers.CharField(source="get_state_display", read_only=True)
    created_by_name = serializers.SerializerMethodField()
    system_name = serializers.SerializerMethodField()
    expired = serializers.SerializerMethodField()

    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        model = RecordUploadInvite
        fields = [
            "id", "email", "name", "instructions", "state", "state_label", "due_date",
            "expires_at", "expired", "created_by_name", "created_at", "last_sent_at", "send_count",
            "upload_count", "last_upload_at", "responded_at", "response_note",
            "certification_text", "certified_name", "certified_email",
            "collection_task", "system_name",
        ]

    def get_created_by_name(self, obj) -> str:
        user = obj.created_by
        return (user.get_full_name() or user.username) if user else ""

    def get_system_name(self, obj) -> str:
        task = obj.collection_task
        return task.system.name if task and task.system else ""

    def get_expired(self, obj) -> bool:
        from django.utils import timezone

        return obj.state == RecordUploadInvite.State.OPEN and obj.expires_at <= timezone.now()


class CreateUploadInviteSerializer(serializers.Serializer):
    request = serializers.CharField()
    email = serializers.EmailField()
    name = serializers.CharField(required=False, allow_blank=True, max_length=200)
    instructions = serializers.CharField(max_length=5000)
    due_date = serializers.DateField(required=False, allow_null=True)
    collection_task = serializers.IntegerField(required=False, allow_null=True)


class CancelUploadInviteSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, max_length=2000)


class UploadInviteViewSet(viewsets.GenericViewSet):
    queryset = RecordUploadInvite.objects.select_related(
        "request", "created_by", "collection_task__system"
    )
    serializer_class = UploadInviteSerializer
    role_permissions = {
        "list": WORKFLOW_STAFF_ROLES,
        "create": {StaffRole.RECORDS_OFFICER},
        "remind": {StaffRole.RECORDS_OFFICER},
        "cancel": {StaffRole.RECORDS_OFFICER},
    }

    def list(self, request):
        number = request.query_params.get("request", "")
        prr = get_object_or_404(PublicRecordsRequest, number=number)
        rows = self.get_queryset().filter(request=prr)
        return Response({"results": self.get_serializer(rows, many=True).data})

    def create(self, request):
        data = CreateUploadInviteSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        values = data.validated_data
        prr = get_object_or_404(PublicRecordsRequest, number=values["request"])
        task = None
        if values.get("collection_task"):
            task = get_object_or_404(CollectionTask, pk=values["collection_task"], request=prr)
        try:
            invite = upload_invites.create_invite(
                prr,
                actor=request.user,
                email=values["email"],
                name=values.get("name", ""),
                instructions=values["instructions"],
                due_date=values.get("due_date"),
                collection_task=task,
            )
        except (DjangoValidationError, DjangoPermissionDenied) as exc:
            _raise(exc)
        return Response(self.get_serializer(invite).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def remind(self, request, pk=None):
        try:
            invite = upload_invites.remind(pk, actor=request.user)
        except (DjangoValidationError, DjangoPermissionDenied) as exc:
            _raise(exc)
        return Response(self.get_serializer(invite).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        data = CancelUploadInviteSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            invite = upload_invites.cancel(
                pk, actor=request.user, reason=data.validated_data.get("reason", "")
            )
        except (DjangoValidationError, DjangoPermissionDenied) as exc:
            _raise(exc)
        return Response(self.get_serializer(invite).data)


def register(router):
    router.register("district-directory", DistrictDirectoryViewSet, basename="district-directory")
    router.register("collection-suggestions", CollectionSuggestionViewSet, basename="collection-suggestion")
    router.register("upload-invites", UploadInviteViewSet, basename="upload-invite")
