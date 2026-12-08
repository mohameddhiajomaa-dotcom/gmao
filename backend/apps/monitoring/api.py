"""API de la surveillance (lot 27.1, E82 ; conception 03 § 21).

- `/measurement-points/` : points de mesure (cloisonnés par site) ; `{id}/measurements/`
  (relevés, saisie), `{id}/series/` (courbe agrégée avec les seuils) ;
- `POST /measurements/round/` (tournée), `POST /measurements/import/` (CSV) ;
- `/measurement-alerts/` : alertes, `{id}/acknowledge/`, `{id}/close/`."""

from datetime import timedelta
from uuid import UUID

from django.db.models import Prefetch
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiParameter,
    extend_schema,
    extend_schema_field,
    extend_schema_view,
)
from rest_framework import generics, mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.assets.api.templates import TemplateNodeViewSet
from apps.assets.models import Asset
from apps.core.api.base import SiteScopedViewSet, scope_queryset
from apps.core.integration_auth import HasIntegrationScope, IntegrationKeyAuthentication
from apps.core.models import IntegrationScope, LookupValue, Site, UnitOfMeasure
from apps.core.rbac import has_site_perm
from apps.monitoring.models import (
    AlertStatus,
    Measurement,
    MeasurementAlert,
    MeasurementPoint,
    TemplateMeasurementPoint,
)
from apps.monitoring.services import alerts, measurements, points
from apps.monitoring.services import templates as point_templates

VIEW = "monitoring.view_measurementpoint"
ADD = "monitoring.add_measurementpoint"
CHANGE = "monitoring.change_measurementpoint"
DELETE = "monitoring.delete_measurementpoint"
RECORD = "monitoring.add_measurement"
VIEW_ALERT = "monitoring.view_measurementalert"
MANAGE_ALERT = "monitoring.change_measurementalert"
VALUE = {"max_digits": 14, "decimal_places": 4}


def _organisation_rows(serializer, model, **filters):
    request = serializer.context.get("request")
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return model.objects.none()
    rows = model.objects.filter(**filters)
    if user.is_superuser and user.organisation_id is None:
        return rows
    if model is Asset:
        return rows.filter(site__organisation_id=user.organisation_id)
    return rows.filter(organisation_id=user.organisation_id)


def _require(user, perm: str, site_id) -> None:
    if not has_site_perm(user, perm, site_id):
        raise PermissionDenied


class MeasurementOpenAlertSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    level = serializers.CharField()
    status = serializers.CharField()


class MeasurementPointSerializer(serializers.ModelSerializer):
    asset_code = serializers.CharField(source="asset.code", read_only=True)
    asset_name = serializers.CharField(source="asset.name", read_only=True)
    measure_type_label = serializers.CharField(source="measure_type.label_fr", read_only=True)
    unit_code = serializers.CharField(source="unit.code", read_only=True, allow_null=True)
    open_alert = serializers.SerializerMethodField()

    class Meta:
        model = MeasurementPoint
        fields = [
            "id",
            "asset",
            "asset_code",
            "asset_name",
            "site",
            "code",
            "name",
            "measure_type",
            "measure_type_label",
            "unit",
            "unit_code",
            "alarm_low",
            "warning_low",
            "warning_high",
            "alarm_high",
            "alarm_action",
            "external_tag",
            "is_active",
            "last_value",
            "last_status",
            "last_measured_at",
            "open_alert",
        ]
        read_only_fields = ["site", "last_value", "last_status", "last_measured_at"]

    def get_fields(self):
        fields = super().get_fields()
        fields["asset"].queryset = _organisation_rows(self, Asset)
        fields["measure_type"].queryset = _organisation_rows(
            self, LookupValue, domain="measure_type"
        )
        fields["unit"].queryset = _organisation_rows(self, UnitOfMeasure)
        return fields

    def validate_asset(self, asset):
        if self.instance is not None and asset.pk != self.instance.asset_id:
            raise serializers.ValidationError(_("Un point ne change pas d'équipement."))
        return asset

    @extend_schema_field(MeasurementOpenAlertSerializer(allow_null=True))
    def get_open_alert(self, point) -> dict | None:
        alert = next((row for row in point.alerts.all() if row.status != AlertStatus.CLOSED), None)
        return (
            None
            if alert is None
            else {"id": alert.pk, "level": alert.level, "status": alert.status}
        )


class MeasurementSerializer(serializers.ModelSerializer):
    recorded_by_name = serializers.CharField(
        source="recorded_by.full_name", read_only=True, allow_null=True
    )

    class Meta:
        model = Measurement
        fields = ["id", "value", "measured_at", "source", "status", "recorded_by_name"]
        read_only_fields = ["id", "source", "status", "recorded_by_name"]
        extra_kwargs = {"measured_at": {"required": False}}


class MeasurementSeriesPointSerializer(serializers.Serializer):
    at = serializers.DateTimeField()
    avg = serializers.DecimalField(**VALUE)
    min = serializers.DecimalField(**VALUE)
    max = serializers.DecimalField(**VALUE)
    status = serializers.CharField()


class MeasurementThresholdsSerializer(serializers.Serializer):
    alarm_low = serializers.DecimalField(allow_null=True, **VALUE)
    warning_low = serializers.DecimalField(allow_null=True, **VALUE)
    warning_high = serializers.DecimalField(allow_null=True, **VALUE)
    alarm_high = serializers.DecimalField(allow_null=True, **VALUE)


class MeasurementSeriesSerializer(serializers.Serializer):
    bucket = serializers.ChoiceField(choices=["hour", "day", "week"])
    unit = serializers.CharField(allow_blank=True)
    thresholds = MeasurementThresholdsSerializer()
    points = MeasurementSeriesPointSerializer(many=True)


SERIES_PARAMETERS = [
    OpenApiParameter("from", OpenApiTypes.DATETIME, OpenApiParameter.QUERY),
    OpenApiParameter("to", OpenApiTypes.DATETIME, OpenApiParameter.QUERY),
]


@extend_schema_view(
    list=extend_schema(
        parameters=[OpenApiParameter("location", OpenApiTypes.UUID, OpenApiParameter.QUERY)]
    )
)
class MeasurementPointViewSet(SiteScopedViewSet):
    queryset = MeasurementPoint.objects.select_related(
        "asset", "measure_type", "unit", "site"
    ).prefetch_related(
        Prefetch("alerts", queryset=MeasurementAlert.objects.exclude(status=AlertStatus.CLOSED))
    )
    serializer_class = MeasurementPointSerializer
    permission_map = {
        "list": VIEW,
        "retrieve": VIEW,
        "create": ADD,
        "update": CHANGE,
        "partial_update": CHANGE,
        "destroy": DELETE,
        "history": VIEW,
        "measurements": VIEW,
        "series": VIEW,
    }
    site_id_lookup = "site_id"
    organisation_lookup = "organisation"
    filterset_fields = ["asset", "site", "last_status", "is_active"]
    search_fields = ["code", "name", "asset__code", "external_tag"]
    ordering = ["asset__code", "code"]

    def get_queryset(self):
        rows = super().get_queryset()
        location = self.request.query_params.get("location")
        if location and not getattr(self, "swagger_fake_view", False):
            rows = rows.filter(asset__location__path__contains=location.replace("-", ""))
        return rows

    def perform_create(self, serializer):
        asset = serializer.validated_data["asset"]
        _require(self.request.user, ADD, asset.site_id)
        serializer.instance = points.save_point(
            MeasurementPoint(**serializer.validated_data), user=self.request.user
        )

    def perform_update(self, serializer):
        point = serializer.instance
        for field, value in serializer.validated_data.items():
            setattr(point, field, value)
        serializer.instance = points.save_point(point, user=self.request.user)

    def perform_destroy(self, instance):
        points.delete_point(instance, user=self.request.user)

    @extend_schema(
        methods=["get"], responses=MeasurementSerializer(many=True), parameters=SERIES_PARAMETERS
    )
    @extend_schema(
        methods=["post"], request=MeasurementSerializer, responses={201: MeasurementSerializer}
    )
    @action(detail=True, methods=["get", "post"])
    def measurements(self, request, pk=None):
        point = self.get_object()
        if request.method == "POST":
            _require(request.user, RECORD, point.site_id)
            payload = MeasurementSerializer(data=request.data)
            payload.is_valid(raise_exception=True)
            measurement = measurements.record(
                point,
                payload.validated_data["value"],
                user=request.user,
                measured_at=payload.validated_data.get("measured_at"),
            )
            return Response(MeasurementSerializer(measurement).data, status=status.HTTP_201_CREATED)
        rows = point.measurements.select_related("recorded_by").order_by("-measured_at")
        start = request.query_params.get("from")
        end = request.query_params.get("to")
        if start:
            rows = rows.filter(measured_at__gte=start)
        if end:
            rows = rows.filter(measured_at__lte=end)
        page = self.paginate_queryset(rows)
        return self.get_paginated_response(MeasurementSerializer(page, many=True).data)

    @extend_schema(responses=MeasurementSeriesSerializer, parameters=SERIES_PARAMETERS)
    @action(detail=True, methods=["get"], pagination_class=None)
    def series(self, request, pk=None):
        point = self.get_object()
        field = serializers.DateTimeField()
        end = (
            field.to_internal_value(request.query_params["to"])
            if "to" in request.query_params
            else timezone.now()
        )
        start = (
            field.to_internal_value(request.query_params["from"])
            if "from" in request.query_params
            else end - timedelta(days=30)
        )
        data = measurements.series(point, start, end)
        data["unit"] = point.unit.code if point.unit_id else ""
        data["thresholds"] = {name: getattr(point, name) for name in points.ORDER}
        return Response(MeasurementSeriesSerializer(data).data)


class MeasurementRoundRowSerializer(serializers.Serializer):
    point = serializers.UUIDField()
    value = serializers.CharField()


class MeasurementRoundSerializer(serializers.Serializer):
    site = serializers.UUIDField()
    rows = MeasurementRoundRowSerializer(many=True, allow_empty=False)


class MeasurementRoundResultSerializer(serializers.Serializer):
    created = serializers.IntegerField()


class MeasurementImportErrorSerializer(serializers.Serializer):
    line = serializers.IntegerField()
    message = serializers.CharField()


class MeasurementImportReportSerializer(serializers.Serializer):
    created = serializers.IntegerField()
    skipped = serializers.IntegerField()
    errors = MeasurementImportErrorSerializer(many=True)


class MeasurementImportSerializer(serializers.Serializer):
    site = serializers.UUIDField()
    file = serializers.FileField()


def _site(request, site_id) -> Site:
    user = request.user
    site = get_object_or_404(Site, pk=site_id)
    if (user.organisation_id and site.organisation_id != user.organisation_id) or not has_site_perm(
        user, RECORD, site.pk
    ):
        raise PermissionDenied
    return site


class RoundView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=MeasurementRoundSerializer, responses={201: MeasurementRoundResultSerializer}
    )
    def post(self, request):
        payload = MeasurementRoundSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        site = _site(request, payload.validated_data["site"])
        ids = [row["point"] for row in payload.validated_data["rows"]]
        found = {
            row.pk: row
            for row in MeasurementPoint.objects.filter(pk__in=ids, site=site).select_related(
                "asset", "unit", "organisation"
            )
        }
        missing = [str(pk) for pk in ids if pk not in found]
        if missing:
            raise serializers.ValidationError({"rows": [_("Point inconnu sur ce site.")]})
        created = measurements.record_round(
            request.user,
            site,
            [
                {"point": found[row["point"]], "value": row["value"]}
                for row in payload.validated_data["rows"]
            ],
        )
        return Response({"created": len(created)}, status=status.HTTP_201_CREATED)


class ImportView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    @extend_schema(
        request={"multipart/form-data": MeasurementImportSerializer},
        responses=MeasurementImportReportSerializer,
    )
    def post(self, request):
        payload = MeasurementImportSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        site = _site(request, payload.validated_data["site"])
        raw = payload.validated_data["file"].read()
        try:
            content = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            content = raw.decode("latin-1")
        report = measurements.import_csv(site, content, user=request.user)
        return Response(MeasurementImportReportSerializer(report).data)


class MeasurementAlertSerializer(serializers.ModelSerializer):
    point_code = serializers.CharField(source="point.code", read_only=True)
    point_name = serializers.CharField(source="point.name", read_only=True)
    asset = serializers.UUIDField(source="point.asset_id", read_only=True)
    asset_code = serializers.CharField(source="point.asset.code", read_only=True)
    asset_name = serializers.CharField(source="point.asset.name", read_only=True)
    unit_code = serializers.CharField(source="point.unit.code", read_only=True, allow_null=True)
    work_request_code = serializers.CharField(
        source="work_request.code", read_only=True, allow_null=True
    )
    acknowledged_by_name = serializers.CharField(
        source="acknowledged_by.full_name", read_only=True, allow_null=True
    )
    closed_by_name = serializers.CharField(
        source="closed_by.full_name", read_only=True, allow_null=True
    )

    class Meta:
        model = MeasurementAlert
        fields = [
            "id",
            "site",
            "point",
            "point_code",
            "point_name",
            "asset",
            "asset_code",
            "asset_name",
            "unit_code",
            "level",
            "status",
            "raised_at",
            "raised_value",
            "peak_value",
            "last_value",
            "escalated_at",
            "cleared_at",
            "work_request",
            "work_request_code",
            "request_note",
            "acknowledged_by_name",
            "acknowledged_at",
            "closed_by_name",
            "closed_at",
            "close_comment",
        ]
        read_only_fields = fields


class MeasurementAlertCloseSerializer(serializers.Serializer):
    comment = serializers.CharField(allow_blank=True)


@extend_schema_view(
    list=extend_schema(
        parameters=[
            OpenApiParameter("asset", OpenApiTypes.UUID, OpenApiParameter.QUERY),
            OpenApiParameter(
                "open", OpenApiTypes.BOOL, OpenApiParameter.QUERY, description="Non closes"
            ),
        ]
    )
)
class MeasurementAlertViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet
):
    serializer_class = MeasurementAlertSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["status", "level", "site", "point"]
    ordering = ["-raised_at"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return MeasurementAlert.objects.none()
        rows = MeasurementAlert.objects.select_related(
            "point__asset", "point__unit", "work_request", "acknowledged_by", "closed_by"
        )
        rows = scope_queryset(
            rows,
            self.request.user,
            VIEW_ALERT,
            site_id_lookup="site_id",
            organisation_lookup="organisation",
        )
        asset = self.request.query_params.get("asset")
        if asset:
            rows = rows.filter(point__asset_id=asset)
        if self.request.query_params.get("open") == "true":
            rows = rows.exclude(status=AlertStatus.CLOSED)
        return rows.order_by("-raised_at")

    def _manage(self, request):
        alert = self.get_object()
        _require(request.user, MANAGE_ALERT, alert.site_id)
        return alert

    @extend_schema(request=None, responses=MeasurementAlertSerializer)
    @action(detail=True, methods=["post"])
    def acknowledge(self, request, pk=None):
        alert = alerts.acknowledge(self._manage(request), user=request.user)
        return Response(self.get_serializer(alert).data)

    @extend_schema(request=MeasurementAlertCloseSerializer, responses=MeasurementAlertSerializer)
    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):
        alert = self._manage(request)
        payload = MeasurementAlertCloseSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        alert = alerts.close(alert, user=request.user, comment=payload.validated_data["comment"])
        return Response(self.get_serializer(alert).data)


# --- Capteurs (lot 27.2) ------------------------------------------------------------------


class IotRowSerializer(serializers.Serializer):
    tag = serializers.CharField(max_length=100)
    value = serializers.CharField(max_length=40)
    measured_at = serializers.DateTimeField()


class IotBatchSerializer(serializers.Serializer):
    measurements = serializers.ListField(
        child=IotRowSerializer(), max_length=measurements.IOT_BATCH
    )


class IotRowResultSerializer(serializers.Serializer):
    index = serializers.IntegerField()
    tag = serializers.CharField()
    status = serializers.ChoiceField(choices=["created", "duplicate", "unknown", "invalid"])
    message = serializers.CharField(allow_blank=True)


class IotResultSerializer(serializers.Serializer):
    results = IotRowResultSerializer(many=True)


class IotMeasurementsView(APIView):
    """Relevés des capteurs (`Authorization: Api-Key …`, portée « Relevés des capteurs ») :
    500 relevés au plus par envoi, un résultat par relevé."""

    authentication_classes = [IntegrationKeyAuthentication]
    permission_classes = [HasIntegrationScope]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "integration"
    required_scope = IntegrationScope.IOT_MEASUREMENTS

    @extend_schema(request=IotBatchSerializer, responses=IotResultSerializer)
    def post(self, request):
        payload = IotBatchSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        results = measurements.ingest(request.auth, payload.validated_data["measurements"])
        return Response(IotResultSerializer({"results": results}).data)


# --- Points de mesure des modèles de machine (lot 27.2) ------------------------------------


class TemplateMeasurementPointSerializer(serializers.ModelSerializer):
    measure_type_label = serializers.CharField(source="measure_type.label_fr", read_only=True)
    unit_code = serializers.CharField(source="unit.code", read_only=True, allow_null=True)

    class Meta:
        model = TemplateMeasurementPoint
        fields = [
            "id",
            "code",
            "name",
            "measure_type",
            "measure_type_label",
            "unit",
            "unit_code",
            "alarm_low",
            "warning_low",
            "warning_high",
            "alarm_high",
            "alarm_action",
        ]

    def get_fields(self):
        fields = super().get_fields()
        fields["measure_type"].queryset = _organisation_rows(
            self, LookupValue, domain="measure_type"
        )
        fields["unit"].queryset = _organisation_rows(self, UnitOfMeasure)
        return fields


class TemplateMeasurementPointViewSet(TemplateNodeViewSet):
    """Points de mesure d'un modèle ; mêmes droits que le modèle, brouillon seul."""

    serializer_class = TemplateMeasurementPointSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return TemplateMeasurementPoint.objects.none()
        return TemplateMeasurementPoint.objects.filter(template=self.get_template()).select_related(
            "measure_type", "unit"
        )

    def list(self, request, *args, **kwargs):
        return Response(self.get_serializer(self.get_queryset(), many=True).data)

    def perform_create(self, serializer):
        serializer.instance = point_templates.add_template_point(
            self.get_template(), user=self.request.user, **serializer.validated_data
        )

    def perform_update(self, serializer):
        serializer.instance = point_templates.update_template_point(
            serializer.instance, user=self.request.user, **serializer.validated_data
        )

    def perform_destroy(self, instance):
        point_templates.delete_template_point(instance)


# --- Santé des machines (lot 28, E83) -------------------------------------------------------

BANDS = ("CRITICAL", "WATCH", "GOOD")
CRITICALITIES = ("A", "B", "C")
PRIORITY = {("A", "CRITICAL"), ("A", "WATCH"), ("B", "CRITICAL")}


class HealthHistorySerializer(serializers.Serializer):
    day = serializers.DateField()
    score = serializers.IntegerField()


class HealthMachineSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    name = serializers.CharField()
    site_code = serializers.CharField()
    criticality = serializers.CharField(allow_blank=True)
    score = serializers.IntegerField()
    band = serializers.ChoiceField(choices=BANDS)
    previous_score = serializers.IntegerField(allow_null=True)


class AssetHealthSerializer(serializers.Serializer):
    asset = HealthMachineSerializer()
    score = serializers.IntegerField()
    band = serializers.ChoiceField(choices=BANDS)
    weights = serializers.DictField(child=serializers.IntegerField())
    components = serializers.JSONField()
    method_version = serializers.CharField()
    history = HealthHistorySerializer(many=True)


class HealthCellSerializer(serializers.Serializer):
    criticality = serializers.CharField()
    band = serializers.ChoiceField(choices=BANDS)
    count = serializers.IntegerField()
    priority = serializers.BooleanField()


class HealthMatrixSerializer(serializers.Serializer):
    cells = HealthCellSerializer(many=True)
    machines = HealthMachineSerializer(many=True)


def _previous(machine_ids, days: int = 30) -> dict:
    """Score de l'instantané le plus proche d'il y a `days` jours (tendance)."""
    from apps.monitoring.models import AssetHealthSnapshot

    target = timezone.localdate() - timedelta(days=days)
    rows = AssetHealthSnapshot.objects.filter(asset_id__in=machine_ids, day__lte=target).order_by(
        "asset_id", "-day"
    )
    previous: dict = {}
    for row in rows.values("asset_id", "score"):
        previous.setdefault(row["asset_id"], row["score"])
    return previous


def _machine_row(machine, result, previous) -> dict:
    return {
        "id": machine.pk,
        "code": machine.code,
        "name": machine.name,
        "site_code": machine.site.code,
        "criticality": machine.criticality or "",
        "score": result.score,
        "band": result.band,
        "previous_score": previous.get(machine.pk),
    }


class AssetHealthView(APIView):
    """`GET /assets/{id}/health/` : santé de la machine (ou de la machine d'un composant),
    composantes et tendance des 6 derniers mois."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses=AssetHealthSerializer)
    def get(self, request, pk):
        from apps.monitoring.models import AssetHealthSnapshot
        from apps.monitoring.services import health
        from apps.work.selectors import machine_of

        asset = Asset.objects.select_related("site").filter(pk=pk).first()
        if asset is None or (
            request.user.organisation_id
            and asset.site.organisation_id != request.user.organisation_id
        ):
            raise Http404
        if not has_site_perm(request.user, VIEW, asset.site_id):
            raise Http404
        machine = machine_of(asset)
        result = health.compute(machine)
        since = timezone.localdate() - timedelta(days=183)
        history = AssetHealthSnapshot.objects.filter(asset=machine, day__gte=since).order_by("day")
        body = {
            "asset": _machine_row(machine, result, _previous([machine.pk])),
            "score": result.score,
            "band": result.band,
            "weights": result.weights,
            "components": result.components,
            "method_version": health.METHOD_VERSION,
            "history": [{"day": row.day, "score": row.score} for row in history],
        }
        return Response(AssetHealthSerializer(body).data)


class HealthMatrixView(APIView):
    """`GET /health/matrix/?site=` : machines lisibles, santé × criticité (9 cases)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses=HealthMatrixSerializer,
        parameters=[OpenApiParameter("site", OpenApiTypes.UUID, OpenApiParameter.QUERY)],
    )
    def get(self, request):
        from apps.core.rbac import has_perm_somewhere
        from apps.monitoring.services import health

        if not has_perm_somewhere(request.user, VIEW):
            raise PermissionDenied
        machines = list(
            health.readable_machines(request.user, site=request.query_params.get("site") or None)
        )
        results = health.compute_many(machines)
        previous = _previous([machine.pk for machine in machines])
        rows = sorted(
            (_machine_row(machine, results[machine.pk], previous) for machine in machines),
            key=lambda row: (row["score"], row["code"]),
        )
        cells = [
            {
                "criticality": criticality,
                "band": band,
                "count": sum(
                    1
                    for row in rows
                    if (row["criticality"] or "C") == criticality and row["band"] == band
                ),
                "priority": (criticality, band) in PRIORITY,
            }
            for criticality in CRITICALITIES
            for band in BANDS
        ]
        return Response(HealthMatrixSerializer({"cells": cells, "machines": rows}).data)


# Prédictif (lot 29.1, E85) : anomalies et durée de vie résiduelle par point de mesure.

ANOMALY_STATES = ("NORMAL", "ANOMALY", "INSUFFICIENT_DATA", "NOT_COMPUTED")
RUL_STATES = ("ESTIMATED", "REACHED", "STABLE", "NO_THRESHOLD", "INSUFFICIENT_DATA", "NOT_COMPUTED")


class PredictionPointSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    name = serializers.CharField()
    unit = serializers.CharField()
    asset_code = serializers.CharField()
    alarm_low = serializers.DecimalField(allow_null=True, **VALUE)
    alarm_high = serializers.DecimalField(allow_null=True, **VALUE)


class AnomalySerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=ANOMALY_STATES)
    since = serializers.DateField(allow_null=True)
    recent = serializers.IntegerField()
    score = serializers.FloatField(allow_null=True)
    threshold = serializers.FloatField(allow_null=True)
    train_from = serializers.DateField(allow_null=True)
    train_to = serializers.DateField(allow_null=True)
    train_days = serializers.IntegerField()


class RulSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=RUL_STATES)
    day = serializers.DateField(allow_null=True)
    days = serializers.FloatField(allow_null=True)
    low = serializers.FloatField(allow_null=True)
    high = serializers.FloatField(allow_null=True)
    threshold = serializers.FloatField(allow_null=True)
    model = serializers.ChoiceField(choices=("LINEAR", "EXPONENTIAL"), allow_null=True)
    r2 = serializers.FloatField(allow_null=True)


class PredictionDaySerializer(serializers.Serializer):
    day = serializers.DateField()
    mean = serializers.FloatField(allow_null=True)
    score = serializers.FloatField(allow_null=True)
    is_anomaly = serializers.BooleanField(allow_null=True)


class ProjectionSerializer(serializers.Serializer):
    day = serializers.DateField()
    value = serializers.FloatField()


class PointPredictionSerializer(serializers.Serializer):
    point = PredictionPointSerializer()
    anomaly = AnomalySerializer()
    rul = RulSerializer()
    series = PredictionDaySerializer(many=True)
    projection = ProjectionSerializer(many=True)


class ShortestRulSerializer(serializers.Serializer):
    point = serializers.UUIDField()
    code = serializers.CharField()
    status = serializers.ChoiceField(choices=("ESTIMATED", "REACHED"))
    days = serializers.FloatField()
    low = serializers.FloatField(allow_null=True)
    high = serializers.FloatField(allow_null=True)


class PredictionSummarySerializer(serializers.Serializer):
    points = serializers.IntegerField()
    anomalous_points = serializers.IntegerField()
    shortest_rul = ShortestRulSerializer(allow_null=True)


class AssetPredictionsSerializer(serializers.Serializer):
    computed_at = serializers.DateTimeField(allow_null=True)
    summary = PredictionSummarySerializer()
    points = PointPredictionSerializer(many=True)


def _readable_machine(request, pk):
    """Machine (racine) d'un actif lisible avec la lecture des points de mesure, sinon 404."""
    from apps.work.selectors import machine_of

    asset = Asset.objects.select_related("site").filter(pk=pk).first()
    if asset is None or (
        request.user.organisation_id and asset.site.organisation_id != request.user.organisation_id
    ):
        raise Http404
    if not has_site_perm(request.user, VIEW, asset.site_id):
        raise Http404
    return machine_of(asset)


class AssetPredictionsView(APIView):
    """`GET /assets/{id}/predictions/` : prédictions enregistrées des points de la machine (ou de
    la machine d'un composant), composants compris."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses=AssetPredictionsSerializer)
    def get(self, request, pk):
        from apps.monitoring.services import predictive

        machine = _readable_machine(request, pk)
        return Response(AssetPredictionsSerializer(predictive.machine_predictions(machine)).data)


class RefreshPredictionsView(APIView):
    """`POST /assets/{id}/predictions/refresh/` : recalcule tout de suite les points de la
    machine (droit de modifier les points de mesure)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses=AssetPredictionsSerializer)
    def post(self, request, pk):
        from apps.monitoring.services import predictive

        machine = _readable_machine(request, pk)
        if not has_site_perm(request.user, CHANGE, machine.site_id):
            raise PermissionDenied(_("Vous n'avez pas les droits nécessaires pour cette action."))
        predictive.run_machines([machine])
        return Response(AssetPredictionsSerializer(predictive.machine_predictions(machine)).data)


class MlModelSerializer(serializers.ModelSerializer):
    point_code = serializers.CharField(source="point.code", read_only=True)
    asset_code = serializers.CharField(source="asset.code", read_only=True)

    class Meta:
        from apps.monitoring.models import MlModel

        model = MlModel
        fields = [
            "id",
            "point",
            "point_code",
            "asset",
            "asset_code",
            "model_type",
            "version",
            "features",
            "params",
            "metrics",
            "artifact_path",
            "trained_at",
            "is_active",
        ]
        read_only_fields = fields


@extend_schema_view(
    get=extend_schema(
        parameters=[
            OpenApiParameter(
                "asset", OpenApiTypes.UUID, description="Machine (composants compris)"
            ),
            OpenApiParameter("site", OpenApiTypes.UUID),
        ]
    )
)
class MlModelListView(generics.ListAPIView):
    """`GET /ml/models/?asset=&site=` : modèles prédictifs des points lisibles."""

    permission_classes = [IsAuthenticated]
    serializer_class = MlModelSerializer

    def get_queryset(self):
        from apps.monitoring.models import MlModel

        if getattr(self, "swagger_fake_view", False):
            return MlModel.objects.none()
        rows = scope_queryset(
            MlModel.objects.select_related("point", "asset"),
            self.request.user,
            VIEW,
            site_id_lookup="point__site_id",
            organisation_lookup="organisation",
        ).filter(point__deleted_at__isnull=True)
        asset = self.request.query_params.get("asset")
        if asset:
            try:
                machine = Asset.objects.filter(pk=UUID(asset)).first()
            except ValueError:
                return rows.none()
            if machine is None:
                return rows.none()
            rows = rows.filter(point__asset__path__startswith=machine.path)
        site = self.request.query_params.get("site")
        if site:
            try:
                rows = rows.filter(point__site_id=UUID(site))
            except ValueError:
                return rows.none()
        return rows.order_by("point__code", "model_type")
