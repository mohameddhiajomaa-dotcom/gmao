"""API du plan d'usine (lot 19.1, E72) : plans, calibrage, versions, calques, état en direct,
zones, points de sécurité, positions des machines (règle 6) et des magasins.

Les modèles du plan sont dans `locations` (qui ne dépend pas des machines) ; l'API vit ici parce
que les calques et l'état en direct combinent plan, machines et OT."""

from django.db import transaction
from django.http import FileResponse, Http404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_field
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from apps.analytics.api.maps import HeatmapSerializer
from apps.assets.models import Asset, AssetPosition, NodeType
from apps.assets.services import plan_live, positions
from apps.core.api.audit_serializers import AuditActorSerializer
from apps.core.api.base import SiteScopedViewSet, scope_queryset
from apps.locations import floor_plans
from apps.locations.models import (
    FloorPlan,
    Location,
    PlanZone,
    SafetyPoint,
)

VIEW = "locations.view_floorplan"
CHANGE = "locations.change_floorplan"
VIEW_ASSET = "assets.view_asset"
SVG_POLICY = "default-src 'none'; style-src 'unsafe-inline'; img-src data:"


def _plan_queryset():
    return FloorPlan.objects.select_related("site", "location", "image_document")


# Sérialiseurs


class FloorPlanSerializer(serializers.ModelSerializer):
    location_code = serializers.CharField(source="location.code", read_only=True)
    location_name = serializers.CharField(source="location.name", read_only=True)
    location_type = serializers.CharField(source="location.location_type", read_only=True)
    width_m = serializers.DecimalField(max_digits=14, decimal_places=3, read_only=True)
    height_m = serializers.DecimalField(max_digits=14, decimal_places=3, read_only=True)
    is_calibrated = serializers.BooleanField(read_only=True)
    image_mime_type = serializers.SerializerMethodField()

    class Meta:
        model = FloorPlan
        fields = [
            "id",
            "site",
            "location",
            "location_code",
            "location_name",
            "location_type",
            "name",
            "version",
            "status",
            "status_message",
            "width_px",
            "height_px",
            "meters_per_pixel",
            "width_m",
            "height_m",
            "is_calibrated",
            "calibration",
            "image_mime_type",
            "updated_at",
        ]
        read_only_fields = [field for field in fields if field != "name"]

    @extend_schema_field(OpenApiTypes.STR)
    def get_image_mime_type(self, plan: FloorPlan) -> str:
        return plan.image_document.mime_type if plan.image_document_id else ""


class FloorPlanCreateSerializer(serializers.Serializer):
    location = serializers.PrimaryKeyRelatedField(queryset=Location.objects.none())
    name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    file = serializers.FileField()


class FloorPlanFileSerializer(serializers.Serializer):
    file = serializers.FileField()


class CalibrateSerializer(serializers.Serializer):
    p1 = serializers.ListField(child=serializers.FloatField(), min_length=2, max_length=2)
    p2 = serializers.ListField(child=serializers.FloatField(), min_length=2, max_length=2)
    distance_m = serializers.DecimalField(max_digits=10, decimal_places=3)


class PlanZoneSerializer(serializers.ModelSerializer):
    floor_plan = serializers.PrimaryKeyRelatedField(queryset=FloorPlan.objects.none())
    polygon = serializers.ListField(
        child=serializers.ListField(child=serializers.FloatField(), min_length=2, max_length=2)
    )

    class Meta:
        model = PlanZone
        fields = [
            "id",
            "floor_plan",
            "location",
            "name",
            "zone_type",
            "atex_zone",
            "polygon",
            "color",
        ]

    def get_fields(self):
        fields = super().get_fields()
        if self.instance is not None and not isinstance(self.instance, list):
            fields["floor_plan"].read_only = True
        return fields


def _isolated_machines(point: SafetyPoint) -> list[dict]:
    """Machines dont la fiche sécurité relie un point de consignation à ce point du plan."""
    rows = point.machine_isolations.select_related("profile__asset").order_by(
        "profile__asset__code"
    )
    seen, machines = set(), []
    for row in rows:
        asset = row.profile.asset
        if asset.pk not in seen and asset.deleted_at is None:
            seen.add(asset.pk)
            machines.append({"id": asset.pk, "code": asset.code, "name": asset.name})
    return machines


class IsolatedMachineSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    name = serializers.CharField()


class SafetyPointSerializer(serializers.ModelSerializer):
    floor_plan = serializers.PrimaryKeyRelatedField(queryset=FloorPlan.objects.none())
    machines = serializers.SerializerMethodField()

    @extend_schema_field(IsolatedMachineSerializer(many=True))
    def get_machines(self, point: SafetyPoint) -> list[dict]:
        return _isolated_machines(point)

    class Meta:
        model = SafetyPoint
        fields = [
            "id",
            "floor_plan",
            "code",
            "label",
            "point_type",
            "energy_type",
            "x_m",
            "y_m",
            "machines",
        ]

    def get_fields(self):
        fields = super().get_fields()
        if self.instance is not None and not isinstance(self.instance, list):
            fields["floor_plan"].read_only = True
        return fields


class PlacedMachineSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="asset.id", read_only=True)
    position_id = serializers.UUIDField(source="pk", read_only=True)
    code = serializers.CharField(source="asset.code", read_only=True)
    name = serializers.CharField(source="asset.name", read_only=True)
    status = serializers.CharField(source="asset.status", read_only=True)
    criticality = serializers.CharField(source="asset.criticality", read_only=True)
    family = serializers.UUIDField(source="asset.asset_class_id", read_only=True, allow_null=True)
    family_name = serializers.CharField(source="asset.asset_class.name", read_only=True, default="")

    class Meta:
        model = AssetPosition
        fields = [
            "id",
            "position_id",
            "code",
            "name",
            "status",
            "criticality",
            "family",
            "family_name",
            "x_m",
            "y_m",
            "rotation_deg",
            "width_m",
            "depth_m",
        ]
        read_only_fields = fields


class UnplacedMachineSerializer(serializers.ModelSerializer):
    family_name = serializers.CharField(source="asset_class.name", read_only=True, default="")
    location_code = serializers.CharField(source="location.code", read_only=True)

    class Meta:
        model = Asset
        fields = ["id", "code", "name", "status", "family_name", "location_code"]
        read_only_fields = fields


class PlanWarehouseSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    name = serializers.CharField()
    x_m = serializers.DecimalField(max_digits=9, decimal_places=3, allow_null=True)
    y_m = serializers.DecimalField(max_digits=9, decimal_places=3, allow_null=True)


class PlanSafetyPointSerializer(serializers.ModelSerializer):
    machines = serializers.SerializerMethodField()

    class Meta:
        model = SafetyPoint
        fields = ["id", "code", "label", "point_type", "energy_type", "x_m", "y_m", "machines"]
        read_only_fields = fields

    @extend_schema_field(IsolatedMachineSerializer(many=True))
    def get_machines(self, point: SafetyPoint) -> list[dict]:
        return _isolated_machines(point)


class LayersSerializer(serializers.Serializer):
    machines = PlacedMachineSerializer(many=True)
    unplaced = UnplacedMachineSerializer(many=True)
    zones = PlanZoneSerializer(many=True)
    safety_points = PlanSafetyPointSerializer(many=True)
    warehouses = PlanWarehouseSerializer(many=True)
    site_warehouses = PlanWarehouseSerializer(many=True)


class LiveHealthSerializer(serializers.Serializer):
    """Santé de la machine (lot 28) : mêmes bandes que `/assets/{id}/health/`."""

    score = serializers.IntegerField()
    band = serializers.ChoiceField(choices=("CRITICAL", "WATCH", "GOOD"))


class LiveMachineSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    status = serializers.CharField()
    family = serializers.UUIDField(allow_null=True)
    criticality = serializers.CharField()
    open_work_orders = serializers.IntegerField()
    overdue_work_orders = serializers.IntegerField()
    health = LiveHealthSerializer(allow_null=True)


class LiveSerializer(serializers.Serializer):
    refreshed_at = serializers.DateTimeField()
    machines = LiveMachineSerializer(many=True)


class AssetPositionSerializer(serializers.ModelSerializer):
    moved_by = AuditActorSerializer(allow_null=True, read_only=True)
    floor_plan_name = serializers.CharField(source="floor_plan.name", read_only=True)
    floor_plan_location = serializers.CharField(source="floor_plan.location.name", read_only=True)

    class Meta:
        model = AssetPosition
        fields = [
            "id",
            "floor_plan",
            "floor_plan_name",
            "floor_plan_location",
            "x_m",
            "y_m",
            "rotation_deg",
            "width_m",
            "depth_m",
            "valid_from",
            "valid_to",
            "moved_by",
            "reason",
        ]
        read_only_fields = fields


class PlaceSerializer(serializers.Serializer):
    floor_plan = serializers.PrimaryKeyRelatedField(queryset=FloorPlan.objects.none())
    x_m = serializers.DecimalField(max_digits=9, decimal_places=3)
    y_m = serializers.DecimalField(max_digits=9, decimal_places=3)
    rotation_deg = serializers.IntegerField(min_value=0, max_value=359, default=0)
    width_m = serializers.DecimalField(
        max_digits=7, decimal_places=2, required=False, allow_null=True
    )
    depth_m = serializers.DecimalField(
        max_digits=7, decimal_places=2, required=False, allow_null=True
    )
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class SummaryWorkOrderSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    title = serializers.CharField()
    priority = serializers.IntegerField()
    status_label = serializers.CharField()
    status_color = serializers.CharField()
    overdue = serializers.BooleanField()


class SummaryPMSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    name = serializers.CharField()
    due_date = serializers.DateField()


class PlanIsolationPointSerializer(serializers.Serializer):
    """Point de consignation de la fiche sécurité de la machine, et son point sur le plan."""

    sequence = serializers.IntegerField()
    energy_type = serializers.CharField()
    isolation_point = serializers.CharField()
    instruction = serializers.CharField()
    safety_point = serializers.UUIDField(source="safety_point_id", allow_null=True)
    safety_point_code = serializers.CharField(
        source="safety_point.code", allow_null=True, default=None
    )
    floor_plan = serializers.UUIDField(
        source="safety_point.floor_plan_id", allow_null=True, default=None
    )


class PlanSummarySerializer(serializers.Serializer):
    id = serializers.UUIDField(source="asset.id")
    code = serializers.CharField(source="asset.code")
    name = serializers.CharField(source="asset.name")
    status = serializers.CharField(source="asset.status")
    criticality = serializers.CharField(source="asset.criticality")
    family_name = serializers.CharField(source="asset.asset_class.name", default="")
    open_count = serializers.IntegerField()
    open_work_orders = SummaryWorkOrderSerializer(many=True)
    next_pm = SummaryPMSerializer(allow_null=True)
    isolation_points = PlanIsolationPointSerializer(many=True)
    position = AssetPositionSerializer(allow_null=True)


class WarehousePositionSerializer(serializers.Serializer):
    floor_plan = serializers.PrimaryKeyRelatedField(
        queryset=FloorPlan.objects.none(), allow_null=True
    )
    x_m = serializers.DecimalField(max_digits=9, decimal_places=3, required=False, allow_null=True)
    y_m = serializers.DecimalField(max_digits=9, decimal_places=3, required=False, allow_null=True)


def _plans_for(user, perm: str):
    return scope_queryset(FloorPlan.objects.all(), user, perm)


def _warehouse_rows(rows) -> list[dict]:
    return [
        {"id": row.id, "code": row.code, "name": row.name, "x_m": row.x_m, "y_m": row.y_m}
        for row in rows
    ]


# Vues


class FloorPlanViewSet(SiteScopedViewSet):
    """Plans des bâtiments et des niveaux ; une version vivante par emplacement."""

    queryset = _plan_queryset()
    serializer_class = FloorPlanSerializer
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    permission_map = {
        "list": VIEW,
        "retrieve": VIEW,
        "image": VIEW,
        "layers": VIEW,
        "live": VIEW,
        "heatmap": VIEW,
        "create": "locations.add_floorplan",
        "partial_update": CHANGE,
        "calibrate": CHANGE,
        "new_version": CHANGE,
        "destroy": "locations.delete_floorplan",
    }
    filterset_fields = ["site", "location", "status"]
    ordering = ["site__code", "location__path"]

    @extend_schema(request={"multipart/form-data": FloorPlanCreateSerializer})
    def create(self, request, *args, **kwargs):
        payload = FloorPlanCreateSerializer(data=request.data)
        payload.fields["location"].queryset = scope_queryset(
            Location.objects.all(), request.user, "locations.add_floorplan"
        )
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        plan = floor_plans.create_floor_plan(
            location=data["location"],
            name=data.get("name", ""),
            upload=data["file"],
            user=request.user,
        )
        return Response(self._data(plan), status=201)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)

    @transaction.atomic
    def perform_destroy(self, instance):
        positions.close_plan(instance, user=self.request.user)
        instance.delete(user=self.request.user)

    def _data(self, plan: FloorPlan) -> dict:
        plan = _plan_queryset().get(pk=plan.pk)
        return FloorPlanSerializer(plan, context=self.get_serializer_context()).data

    @extend_schema(responses={(200, "image/*"): OpenApiTypes.BINARY})
    @action(detail=True, methods=["get"])
    def image(self, request, pk=None):
        plan = self.get_object()
        if not plan.image_document_id:
            raise Http404
        document = plan.image_document
        response = FileResponse(document.file.open("rb"), content_type=document.mime_type)
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, max-age=3600"
        if document.mime_type == floor_plans.SVG_MIME:
            response["Content-Security-Policy"] = SVG_POLICY
        return response

    @extend_schema(request=CalibrateSerializer, responses=FloorPlanSerializer)
    @action(detail=True, methods=["post"])
    def calibrate(self, request, pk=None):
        payload = CalibrateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        plan = floor_plans.calibrate(self.get_object(), user=request.user, **payload.validated_data)
        return Response(self._data(plan))

    @extend_schema(
        request={"multipart/form-data": FloorPlanFileSerializer}, responses=FloorPlanSerializer
    )
    @action(detail=True, methods=["post"], url_path="new-version")
    def new_version(self, request, pk=None):
        payload = FloorPlanFileSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        plan = floor_plans.new_version(
            self.get_object(), upload=payload.validated_data["file"], user=request.user
        )
        return Response(self._data(plan))

    @extend_schema(responses=LayersSerializer)
    @action(detail=True, methods=["get"], pagination_class=None)
    def layers(self, request, pk=None):
        from apps.inventory.models import Warehouse

        plan = self.get_object()
        warehouses = Warehouse.objects.filter(site_id=plan.site_id, is_active=True)
        data = {
            "machines": plan_live.placed_positions(plan),
            "unplaced": plan_live.unplaced_machines(plan),
            "zones": plan.zones.all(),
            "safety_points": plan.safety_points.all(),
            "warehouses": _warehouse_rows(warehouses.filter(floor_plan=plan)),
            "site_warehouses": _warehouse_rows(warehouses.order_by("code")),
        }
        return Response(LayersSerializer(data, context=self.get_serializer_context()).data)

    @extend_schema(
        parameters=[
            OpenApiParameter("metric", str, enum=["failures", "costs"], required=True),
            OpenApiParameter("from", OpenApiTypes.DATE),
            OpenApiParameter("to", OpenApiTypes.DATE),
        ],
        responses=HeatmapSerializer,
    )
    @action(detail=True, methods=["get"], pagination_class=None, filterset_fields=[])
    def heatmap(self, request, pk=None):
        """Lot 25.3 : carte de chaleur des pannes ou des coûts par zone (positions actuelles)."""
        from datetime import date

        from django.utils import timezone

        from apps.analytics.api.serializers import default_period
        from apps.analytics.services import maps

        params = request.query_params
        metric = params.get("metric")
        if metric not in ("failures", "costs"):
            raise serializers.ValidationError({"metric": ["failures ou costs."]})
        start, end = default_period(timezone.localdate())
        try:
            start = date.fromisoformat(params["from"]) if params.get("from") else start
            end = date.fromisoformat(params["to"]) if params.get("to") else end
        except ValueError as error:
            raise serializers.ValidationError({"from": ["Date attendue (AAAA-MM-JJ)."]}) from error
        if start > end:
            raise serializers.ValidationError({"to": ["La fin précède le début."]})
        data = maps.heatmap(self.get_object(), request.user, metric=metric, start=start, end=end)
        return Response(HeatmapSerializer(data).data)

    @extend_schema(
        parameters=[
            OpenApiParameter("family", str),
            OpenApiParameter("criticality", str),
            OpenApiParameter("status", str),
            OpenApiParameter("overdue", bool),
        ],
        responses=LiveSerializer,
    )
    @action(detail=True, methods=["get"], pagination_class=None, filterset_fields=[])
    def live(self, request, pk=None):
        params = request.query_params
        data = plan_live.live(
            self.get_object(),
            user=request.user,
            family=params.get("family") or None,
            criticality=params.get("criticality") or None,
            status=params.get("status") or None,
            overdue=params.get("overdue") in ("1", "true", "True"),
        )
        return Response(LiveSerializer(data).data)


class _PlanItemViewSet(SiteScopedViewSet):
    """Éléments d'un plan : droits du plan, cloisonnement par le site du plan."""

    site_id_lookup = "floor_plan__site_id"
    organisation_lookup = "floor_plan__site__organisation"
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    permission_map = {
        "list": VIEW,
        "retrieve": VIEW,
        "create": CHANGE,
        "partial_update": CHANGE,
        "destroy": CHANGE,
    }
    filterset_fields = {"floor_plan": ["exact"], "floor_plan__site": ["exact"]}
    pagination_class = None

    def get_serializer(self, *args, **kwargs):
        serializer = super().get_serializer(*args, **kwargs)
        fields = getattr(serializer, "fields", {})
        if "floor_plan" in fields and not fields["floor_plan"].read_only:
            if getattr(self, "swagger_fake_view", False):
                fields["floor_plan"].queryset = FloorPlan.objects.none()
            else:
                fields["floor_plan"].queryset = _plans_for(self.request.user, CHANGE)
        return serializer

    def _save(self, serializer, instance):
        for field, value in serializer.validated_data.items():
            setattr(instance, field, value)
        return self.save_item(instance)


class PlanZoneViewSet(_PlanItemViewSet):
    queryset = PlanZone.objects.select_related("floor_plan", "location")
    serializer_class = PlanZoneSerializer
    ordering = ["name"]

    def save_item(self, zone):
        return floor_plans.save_zone(zone, user=self.request.user)

    def perform_create(self, serializer):
        serializer.instance = self._save(serializer, PlanZone())

    def perform_update(self, serializer):
        serializer.instance = self._save(serializer, serializer.instance)

    def perform_destroy(self, instance):
        instance.delete()


class SafetyPointViewSet(_PlanItemViewSet):
    """Points de sécurité et de consignation ; les machines consignées se relient depuis la
    fiche sécurité de la machine (points de consignation, bloc 3.1)."""

    queryset = SafetyPoint.objects.select_related("floor_plan")
    serializer_class = SafetyPointSerializer
    ordering = ["code"]

    def save_item(self, point):
        return floor_plans.save_safety_point(point, user=self.request.user)

    def perform_create(self, serializer):
        serializer.instance = self._save(serializer, SafetyPoint())

    def perform_update(self, serializer):
        serializer.instance = self._save(serializer, serializer.instance)

    def perform_destroy(self, instance):
        instance.delete(user=self.request.user)


class PlanPositionMixin:
    """Actions de `AssetViewSet` : position sur le plan (règle 6), frise, fiche résumée."""

    def plan_permission(self) -> str | None:
        if self.action == "position" and self.request.method in ("PUT", "DELETE"):
            return CHANGE
        return None

    @extend_schema(
        methods=["GET"], responses=AssetPositionSerializer, description="Position actuelle."
    )
    @extend_schema(methods=["PUT"], request=PlaceSerializer, responses=AssetPositionSerializer)
    @extend_schema(methods=["DELETE"], responses={204: None})
    @action(detail=True, methods=["get", "put", "delete"])
    def position(self, request, pk=None):
        asset = self.get_object()
        if request.method == "GET":
            current = positions.current_position(asset)
            if current is None:
                raise Http404
            return Response(AssetPositionSerializer(current).data)
        if request.method == "DELETE":
            positions.remove(asset, reason=request.data.get("reason", ""), user=request.user)
            return Response(status=204)
        payload = PlaceSerializer(data=request.data)
        payload.fields["floor_plan"].queryset = _plans_for(request.user, CHANGE)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        plan = data.pop("floor_plan")
        placed = positions.place(asset, plan, user=request.user, **data)
        return Response(AssetPositionSerializer(placed).data)

    @extend_schema(responses=AssetPositionSerializer(many=True))
    @action(detail=True, methods=["get"], pagination_class=None)
    def positions(self, request, pk=None):
        """Frise des positions sur le plan, de la plus récente à la plus ancienne (règle 6)."""
        rows = (
            self.get_object()
            .positions.select_related("moved_by", "floor_plan", "floor_plan__location")
            .order_by("-valid_from")
        )
        return Response(AssetPositionSerializer(rows, many=True).data)

    @extend_schema(responses=PlanSummarySerializer)
    @action(detail=True, methods=["get"], url_path="plan-summary")
    def plan_summary(self, request, pk=None):
        asset = self.get_object()
        if asset.node_type != NodeType.MACHINE:
            raise Http404
        return Response(PlanSummarySerializer(plan_live.summary(asset)).data)


class WarehousePositionMixin:
    """`PUT /warehouses/{id}/position/` : magasin placé sur un plan (vide = retiré du plan)."""

    @extend_schema(request=WarehousePositionSerializer, responses=PlanWarehouseSerializer)
    @action(detail=True, methods=["put"])
    def position(self, request, pk=None):
        warehouse = self.get_object()
        payload = WarehousePositionSerializer(data=request.data)
        payload.fields["floor_plan"].queryset = _plans_for(request.user, CHANGE)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        warehouse = positions.place_warehouse(
            warehouse,
            data["floor_plan"],
            x_m=data.get("x_m"),
            y_m=data.get("y_m"),
            user=request.user,
        )
        return Response(PlanWarehouseSerializer(_warehouse_rows([warehouse])[0]).data)
