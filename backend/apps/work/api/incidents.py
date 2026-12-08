"""API des incidents et presque-accidents (SPEC 9.7, lot 23.2, E78)."""

import django_filters
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.assets.models import Asset
from apps.core.api.base import SiteScopedViewSet
from apps.core.models import Site
from apps.core.rbac import has_site_perm
from apps.people.models import Employee
from apps.work.models import SafetyIncident, WorkOrder
from apps.work.services import incidents as services

VIEW = "work.view_safetyincident"
ADD = "work.add_safetyincident"
CHANGE = "work.change_safetyincident"


class SafetyIncidentSerializer(serializers.ModelSerializer):
    site_code = serializers.CharField(source="site.code", read_only=True)
    work_order_code = serializers.CharField(
        source="work_order.code", read_only=True, allow_null=True
    )
    asset_code = serializers.CharField(source="asset.code", read_only=True, allow_null=True)
    asset_name = serializers.CharField(source="asset.name", read_only=True, allow_null=True)
    declared_by_name = serializers.CharField(source="declared_by.full_name", read_only=True)
    analysed_by_name = serializers.CharField(
        source="analysed_by.full_name", read_only=True, allow_null=True
    )
    closed_by_name = serializers.CharField(
        source="closed_by.full_name", read_only=True, allow_null=True
    )
    involved_names = serializers.SerializerMethodField()

    class Meta:
        model = SafetyIncident
        fields = [
            "id",
            "code",
            "site",
            "site_code",
            "work_order",
            "work_order_code",
            "asset",
            "asset_code",
            "asset_name",
            "incident_type",
            "severity",
            "occurred_at",
            "declared_by_name",
            "involved",
            "involved_names",
            "description",
            "immediate_actions",
            "status",
            "causes",
            "corrective_actions",
            "analysed_at",
            "analysed_by_name",
            "closed_at",
            "closed_by_name",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "code",
            "site",
            "work_order",
            "asset",
            "occurred_at",
            "status",
            "causes",
            "corrective_actions",
            "analysed_at",
            "closed_at",
            "created_at",
        ]

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            fields["involved"].child_relation.queryset = Employee.objects.filter(
                organisation_id=user.organisation_id
            )
        return fields

    def get_involved_names(self, incident) -> list[str]:
        return [person.full_name for person in incident.involved.all()]


class IncidentCreateSerializer(serializers.Serializer):
    work_order = serializers.UUIDField(required=False, allow_null=True)
    site = serializers.UUIDField(required=False, allow_null=True)
    asset = serializers.UUIDField(required=False, allow_null=True)
    incident_type = serializers.ChoiceField(
        choices=SafetyIncident._meta.get_field("incident_type").choices
    )
    severity = serializers.ChoiceField(choices=SafetyIncident._meta.get_field("severity").choices)
    occurred_at = serializers.DateTimeField()
    description = serializers.CharField()
    immediate_actions = serializers.CharField(required=False, allow_blank=True)
    involved = serializers.ListField(child=serializers.UUIDField(), required=False)


class AnalysisSerializer(serializers.Serializer):
    causes = serializers.CharField(allow_blank=True)
    corrective_actions = serializers.CharField(allow_blank=True)


class SafetyIncidentFilter(django_filters.FilterSet):
    employee = django_filters.UUIDFilter(field_name="involved")

    class Meta:
        model = SafetyIncident
        fields = ["status", "work_order", "incident_type", "severity", "site", "asset"]


class SafetyIncidentViewSet(SiteScopedViewSet):
    """Incidents des sites lisibles ; déclarer : `add` ; analyser et clore : `change`."""

    queryset = SafetyIncident.objects.select_related(
        "site", "work_order", "asset", "declared_by", "analysed_by", "closed_by"
    ).prefetch_related("involved")
    serializer_class = SafetyIncidentSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]
    permission_map = {
        "list": VIEW,
        "retrieve": VIEW,
        "create": ADD,
        "partial_update": ADD,
        "analyse": CHANGE,
        "close": CHANGE,
        "reopen": CHANGE,
    }
    filterset_class = SafetyIncidentFilter
    search_fields = ["code", "description", "asset__code", "work_order__code"]
    ordering = ["-occurred_at"]

    def _respond(self, incident, status=200):
        incident = SafetyIncident.objects.prefetch_related("involved").get(pk=incident.pk)
        return Response(self.get_serializer(incident).data, status=status)

    @extend_schema(request=IncidentCreateSerializer, responses={201: SafetyIncidentSerializer})
    def create(self, request, *args, **kwargs):
        payload = IncidentCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        organisation_id = request.user.organisation_id
        work_order = site = asset = None
        if data.get("work_order"):
            work_order = WorkOrder.objects.filter(
                pk=data["work_order"], organisation_id=organisation_id
            ).first()
            if work_order is None:
                raise serializers.ValidationError({"work_order": ["OT inconnu."]})
            site = work_order.site
        elif data.get("site"):
            site = Site.objects.filter(pk=data["site"], organisation_id=organisation_id).first()
        if data.get("asset"):
            asset = Asset.objects.filter(
                pk=data["asset"], site__organisation_id=organisation_id
            ).first()
        if site is not None and not has_site_perm(request.user, ADD, site.pk):
            raise PermissionDenied
        involved = list(
            Employee.objects.filter(
                pk__in=data.get("involved") or [], organisation_id=organisation_id
            )
        )
        incident = services.declare(
            user=request.user,
            work_order=work_order,
            site=site,
            asset=asset,
            incident_type=data["incident_type"],
            severity=data["severity"],
            occurred_at=data["occurred_at"],
            description=data["description"],
            immediate_actions=data.get("immediate_actions", ""),
            involved=involved,
        )
        return self._respond(incident, status=201)

    def perform_update(self, serializer):
        serializer.instance = services.update(
            serializer.instance, user=self.request.user, **serializer.validated_data
        )

    @extend_schema(request=AnalysisSerializer, responses=SafetyIncidentSerializer)
    @action(detail=True, methods=["post"])
    def analyse(self, request, pk=None):
        payload = AnalysisSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        incident = services.analyse(self.get_object(), user=request.user, **payload.validated_data)
        return self._respond(incident)

    @extend_schema(request=None, responses=SafetyIncidentSerializer)
    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):
        return self._respond(services.close(self.get_object(), user=request.user))

    @extend_schema(request=None, responses=SafetyIncidentSerializer)
    @action(detail=True, methods=["post"])
    def reopen(self, request, pk=None):
        return self._respond(services.reopen(self.get_object(), user=request.user))
