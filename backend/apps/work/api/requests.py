import django_filters
from django.db.models import Case, IntegerField, Value, When
from django.utils.translation import gettext_lazy
from drf_spectacular.utils import extend_schema, extend_schema_field
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response

from apps.assets.api.assets import MachineRefSerializer
from apps.assets.models import Asset
from apps.core.api.base import HasSitePermission, SiteScopedViewSet
from apps.core.models import LookupValue
from apps.locations.models import Location
from apps.people.models import Employee, Team
from apps.work.api.orders import QUERYSET as WORK_ORDERS
from apps.work.api.orders import WorkOrderSerializer
from apps.work.models import AlertMode, Urgency, WorkRequest
from apps.work.selectors import (
    can_cancel,
    can_read_requests,
    can_triage,
    machine_of,
    visible_requests,
)
from apps.work.services import requests as services

READ_ACTIONS = {"list", "retrieve", "similar", "history", "cancel"}

QUERYSET = WorkRequest.objects.select_related(
    "alert_employee",
    "site",
    "asset",
    "location",
    "requested_by",
    "triaged_by",
    "merged_into",
    "work_order",
)


class CanReadRequests(BasePermission):
    message = gettext_lazy("Vous n'avez pas les droits nécessaires pour cette action.")

    def has_permission(self, request, view) -> bool:
        return can_read_requests(request.user)


def _org_queryset(serializer, model):
    request = serializer.context.get("request")
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:  # génération du schéma
        return model.objects.none()
    if user.is_superuser and user.organisation_id is None:
        return model.objects.all()
    return model.objects.filter(site__organisation_id=user.organisation_id)


def _symptoms(serializer):
    """Symptômes de l'organisation (bloc 1) : les listes de valeurs n'ont pas de site."""
    request = serializer.context.get("request")
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:  # génération du schéma
        return LookupValue.objects.none()
    rows = LookupValue.objects.filter(domain="symptom")
    if user.is_superuser and user.organisation_id is None:
        return rows
    return rows.filter(organisation_id=user.organisation_id)


class OnCallNoticeSerializer(serializers.Serializer):
    mode = serializers.ChoiceField(choices=AlertMode.choices)
    name = serializers.CharField(allow_blank=True)
    phone = serializers.CharField(allow_blank=True)


class WorkRequestSerializer(serializers.ModelSerializer):
    site_code = serializers.CharField(source="site.code", read_only=True)
    asset_code = serializers.CharField(source="asset.code", read_only=True, allow_null=True)
    asset_name = serializers.CharField(source="asset.name", read_only=True, allow_null=True)
    machine = serializers.SerializerMethodField()
    location_name = serializers.CharField(source="location.name", read_only=True, allow_null=True)
    requested_by_name = serializers.CharField(source="requested_by.full_name", read_only=True)
    triaged_by_name = serializers.CharField(
        source="triaged_by.full_name", read_only=True, allow_null=True
    )
    merged_into_code = serializers.CharField(
        source="merged_into.code", read_only=True, allow_null=True
    )
    work_order_code = serializers.CharField(
        source="work_order.code", read_only=True, allow_null=True
    )
    work_order_state = serializers.CharField(
        source="work_order.base_state", read_only=True, allow_null=True
    )
    can_cancel = serializers.SerializerMethodField()
    on_call_notice = serializers.SerializerMethodField()
    symptom_label = serializers.CharField(
        source="symptom.label_fr", read_only=True, allow_null=True
    )

    class Meta:
        model = WorkRequest
        fields = [
            "id",
            "site",
            "site_code",
            "code",
            "asset",
            "asset_code",
            "asset_name",
            "machine",
            "location",
            "location_name",
            "title",
            "description",
            "urgency",
            "production_stopped",
            "symptom",
            "symptom_label",
            "status",
            "source",
            "requested_by",
            "requested_by_name",
            "requested_at",
            "triaged_by_name",
            "triaged_at",
            "rejection_reason",
            "merged_into",
            "merged_into_code",
            "work_order",
            "work_order_code",
            "work_order_state",
            "can_cancel",
            "on_call_notice",
        ]
        read_only_fields = [
            "id",
            "site",
            "code",
            "status",
            "requested_by",
            "requested_at",
            "triaged_at",
            "rejection_reason",
            "merged_into",
            "work_order",
        ]

    def get_fields(self):
        fields = super().get_fields()
        fields["asset"].queryset = _org_queryset(self, Asset)
        fields["location"].queryset = _org_queryset(self, Location)
        fields["symptom"].queryset = _symptoms(self)
        return fields

    @extend_schema_field(OnCallNoticeSerializer(allow_null=True))
    def get_on_call_notice(self, request: WorkRequest) -> dict | None:
        """Règle 16 (lot 13.2) : qui la DI urgente a prévenu."""
        if not request.alert_mode:
            return None
        person = request.alert_employee
        return {
            "mode": request.alert_mode,
            "name": person.full_name if person is not None else "",
            "phone": request.alert_phone,
        }

    @extend_schema_field(MachineRefSerializer(allow_null=True))
    def get_machine(self, request: WorkRequest) -> dict | None:
        machine = machine_of(request.asset)
        if machine is None or machine.pk == request.asset_id:
            return None
        return {"id": machine.pk, "code": machine.code, "name": machine.name}

    def get_can_cancel(self, request: WorkRequest) -> bool:
        user = getattr(self.context.get("request"), "user", None)
        return user is not None and can_cancel(user, request)


class RejectSerializer(serializers.Serializer):
    reason = serializers.CharField(allow_blank=True)


class MergeSerializer(serializers.Serializer):
    into = serializers.UUIDField()


class ConvertSerializer(serializers.Serializer):
    """Valeurs de l'OT qui remplacent celles déduites de la DI (toutes facultatives)."""

    title = serializers.CharField(max_length=200, required=False)
    description = serializers.CharField(required=False, allow_blank=True)
    priority = serializers.IntegerField(min_value=1, max_value=5, required=False)
    wo_type = serializers.PrimaryKeyRelatedField(
        queryset=LookupValue.objects.filter(domain="wo_type"), required=False
    )
    team = serializers.PrimaryKeyRelatedField(queryset=Team.objects.all(), required=False)
    lead_employee = serializers.PrimaryKeyRelatedField(
        queryset=Employee.objects.all(), required=False
    )
    due_date = serializers.DateTimeField(required=False, allow_null=True)

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        user = getattr(request, "user", None)
        organisation_id = getattr(user, "organisation_id", None)
        if organisation_id is not None:
            fields["wo_type"].queryset = LookupValue.objects.filter(
                domain="wo_type", organisation_id=organisation_id
            )
            fields["team"].queryset = Team.objects.filter(site__organisation_id=organisation_id)
            fields["lead_employee"].queryset = Employee.objects.filter(
                organisation_id=organisation_id
            )
        return fields


class WorkRequestFilter(django_filters.FilterSet):
    asset = django_filters.UUIDFilter(method="filter_asset", label="Machine (et ses composants)")
    mine = django_filters.BooleanFilter(method="filter_mine", label="Mes demandes")
    open = django_filters.BooleanFilter(method="filter_open", label="Ouvertes (à trier)")

    class Meta:
        model = WorkRequest
        fields = ["site", "status", "urgency", "location"]

    def filter_asset(self, queryset, name, value):
        asset = Asset.all_objects.filter(pk=value).first()
        if asset is None:
            return queryset.none()
        return queryset.filter(asset__path__startswith=asset.path)

    def filter_mine(self, queryset, name, value):
        user = self.request.user
        return queryset.filter(requested_by=user) if value else queryset.exclude(requested_by=user)

    def filter_open(self, queryset, name, value):
        submitted = queryset.filter(status="SUBMITTED")
        return submitted if value else queryset.exclude(status="SUBMITTED")


URGENCY_RANK = Case(
    When(urgency=Urgency.URGENT, then=Value(0)),
    When(urgency=Urgency.NORMAL, then=Value(1)),
    default=Value(2),
    output_field=IntegerField(),
)


class WorkRequestViewSet(SiteScopedViewSet):
    """Demandes d'intervention : le demandeur voit les siennes, les sites voient les leurs."""

    queryset = QUERYSET
    serializer_class = WorkRequestSerializer
    permission_map = {
        "create": "work.add_workrequest",
        "update": "work.change_workrequest",
        "partial_update": "work.change_workrequest",
        "reject": "work.triage_workrequest",
        "merge": "work.triage_workrequest",
        "convert": "work.triage_workrequest",
    }
    http_method_names = ["get", "post", "patch", "head", "options"]
    filterset_class = WorkRequestFilter
    condition_schema = "work_requests"
    search_fields = ["code", "title"]
    ordering_fields = ["requested_at", "urgency_rank", "code"]
    ordering = ["urgency_rank", "requested_at"]

    def get_permissions(self):
        if self.action in READ_ACTIONS:
            return [IsAuthenticated(), CanReadRequests()]
        return [IsAuthenticated(), HasSitePermission()]

    def get_required_permission(self) -> str | None:
        return self.permission_map.get(self.action)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return WorkRequest.objects.none()
        if self.action in READ_ACTIONS:
            rows = QUERYSET.filter(pk__in=visible_requests(self.request.user))
        else:
            rows = super().get_queryset()
        return rows.annotate(urgency_rank=URGENCY_RANK)

    def _respond(self, work_request, status=200):
        instance = QUERYSET.get(pk=work_request.pk)
        return Response(self.get_serializer(instance).data, status=status)

    def perform_create(self, serializer):
        serializer.instance = services.create_request(
            user=self.request.user, **serializer.validated_data
        )

    def perform_update(self, serializer):
        changes = {
            key: value
            for key, value in serializer.validated_data.items()
            if key in services.EDITABLE_FIELDS
        }
        serializer.instance = services.update_request(
            serializer.instance, user=self.request.user, **changes
        )

    @extend_schema(request=RejectSerializer, responses=WorkRequestSerializer)
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        payload = RejectSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        wr = services.reject_request(
            self.get_object(), user=request.user, reason=payload.validated_data["reason"]
        )
        return self._respond(wr)

    @extend_schema(request=MergeSerializer, responses=WorkRequestSerializer)
    @action(detail=True, methods=["post"])
    def merge(self, request, pk=None):
        payload = MergeSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        into = visible_requests(request.user).filter(pk=payload.validated_data["into"]).first()
        wr = services.merge_request(self.get_object(), into=into, user=request.user)
        return self._respond(wr)

    @extend_schema(request=ConvertSerializer, responses={201: WorkOrderSerializer})
    @action(detail=True, methods=["post"])
    def convert(self, request, pk=None):
        payload = ConvertSerializer(data=request.data, context={"request": request})
        payload.is_valid(raise_exception=True)
        work_order = services.convert_request(
            self.get_object(), user=request.user, **payload.validated_data
        )
        data = WorkOrderSerializer(
            WORK_ORDERS.get(pk=work_order.pk), context={"request": request}
        ).data
        return Response(data, status=201)

    @extend_schema(request=None, responses=WorkRequestSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        wr = self.get_object()
        if not (wr.requested_by_id == request.user.pk or can_triage(request.user, wr)):
            raise PermissionDenied
        return self._respond(services.cancel_request(wr, user=request.user))

    @extend_schema(responses=WorkRequestSerializer(many=True))
    @action(detail=True, methods=["get"], pagination_class=None)
    def similar(self, request, pk=None):
        similar = services.similar_requests(self.get_object())
        rows = QUERYSET.filter(pk__in=similar.values("pk")).filter(
            pk__in=visible_requests(request.user)
        )
        return Response(self.get_serializer(rows.order_by("-requested_at"), many=True).data)
