"""API des compteurs, des relevés et de la durée de vie des composants (lot 15)."""

from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.assets.models import Asset, AssetStatus, Meter, MeterReading
from apps.assets.services import meters as services
from apps.assets.services import usage
from apps.core.api.base import SiteScopedViewSet
from apps.core.rbac import has_site_perm

VIEW = "assets.view_asset"
CHANGE = "assets.change_asset"
READINGS_SHOWN = 200
RECORDERS = (CHANGE, "work.execute_own_workorder", "work.execute_team_workorder")


def can_record(user, site_id) -> bool:
    """Saisir un relevé : qui modifie la machine ou exécute des OT sur le site."""
    return any(has_site_perm(user, perm, site_id) for perm in RECORDERS)


class MeterSerializer(serializers.ModelSerializer):
    asset_code = serializers.CharField(source="asset.code", read_only=True)
    can_record = serializers.SerializerMethodField()

    class Meta:
        model = Meter
        fields = [
            "id",
            "asset",
            "asset_code",
            "code",
            "name",
            "meter_type",
            "unit",
            "current_value",
            "last_reading_at",
            "avg_daily_usage",
            "can_record",
        ]
        read_only_fields = ["id", "current_value", "last_reading_at", "avg_daily_usage"]
        validators = []

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        organisation_id = getattr(getattr(request, "user", None), "organisation_id", None)
        fields["asset"].queryset = Asset.objects.filter(site__organisation_id=organisation_id)
        if isinstance(self.instance, Meter):
            fields["asset"].read_only = True
        return fields

    def get_can_record(self, meter: Meter) -> bool:
        request = self.context.get("request")
        user = getattr(request, "user", None)
        return bool(user and can_record(user, meter.asset.site_id))


class MeterReadingSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(
        source="created_by.full_name", read_only=True, allow_null=True
    )

    class Meta:
        model = MeterReading
        fields = [
            "id",
            "value",
            "delta",
            "read_at",
            "is_reset",
            "source",
            "work_order",
            "created_by_name",
        ]
        read_only_fields = ["id", "delta", "source", "created_by_name"]
        extra_kwargs = {"read_at": {"required": False}, "work_order": {"required": False}}


class MeterViewSet(SiteScopedViewSet):
    """Compteurs d'une machine ou d'un composant ; relevés datés (SPEC 2.4)."""

    queryset = Meter.objects.select_related("asset")
    serializer_class = MeterSerializer
    permission_map = {
        "list": VIEW,
        "retrieve": VIEW,
        "create": CHANGE,
        "update": CHANGE,
        "partial_update": CHANGE,
        "destroy": CHANGE,
        "readings": VIEW,
    }
    site_id_lookup = "asset__site_id"
    organisation_lookup = "asset__site__organisation"
    filterset_fields = ["asset", "meter_type"]
    ordering = ["asset__code", "code"]

    def perform_create(self, serializer):
        asset = serializer.validated_data["asset"]
        if not has_site_perm(self.request.user, CHANGE, asset.site_id):
            raise PermissionDenied
        serializer.instance = services.save_meter(
            Meter(**serializer.validated_data), actor=self.request.user
        )

    def perform_update(self, serializer):
        meter = serializer.instance
        for field, value in serializer.validated_data.items():
            setattr(meter, field, value)
        services.save_meter(meter, actor=self.request.user)

    def perform_destroy(self, instance):
        services.delete_meter(instance, actor=self.request.user)

    @extend_schema(request=MeterReadingSerializer, responses=MeterReadingSerializer(many=True))
    @action(detail=True, methods=["get", "post"], pagination_class=None)
    def readings(self, request, pk=None):
        """GET : les 200 derniers relevés ; POST : nouveau relevé (immuable)."""
        meter = self.get_object()
        if request.method == "POST":
            if not can_record(request.user, meter.asset.site_id):
                raise PermissionDenied
            payload = MeterReadingSerializer(data=request.data)
            payload.is_valid(raise_exception=True)
            data = payload.validated_data
            reading = services.add_reading(
                meter,
                value=data["value"],
                read_at=data.get("read_at"),
                is_reset=data.get("is_reset", False),
                work_order=data.get("work_order"),
                actor=request.user,
            )
            return Response(MeterReadingSerializer(reading).data, status=status.HTTP_201_CREATED)
        rows = meter.readings.select_related("created_by").order_by("-read_at", "-id")[
            :READINGS_SHOWN
        ]
        return Response(MeterReadingSerializer(rows, many=True).data)


class ComponentLifeSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    name = serializers.CharField()
    expected_life_value = serializers.DecimalField(max_digits=12, decimal_places=1)
    expected_life_unit = serializers.CharField()
    usage_since_install = serializers.DecimalField(max_digits=14, decimal_places=1)
    life_pct = serializers.IntegerField()
    threshold = serializers.IntegerField()
    alert = serializers.BooleanField()
    installed_on = serializers.DateField(allow_null=True)


def component_life_rows(root: Asset) -> list[dict]:
    """Composants de l'arbre avec une durée de vie prévue, du plus usé au moins usé."""
    components = (
        Asset.objects.filter(
            path__startswith=root.path, node_type="COMPONENT", expected_life_value__isnull=False
        )
        .exclude(status=AssetStatus.DECOMMISSIONED)
        .select_related("site__organisation")
    )
    rows = []
    for component in components:
        ratio = usage.life_ratio(component) or 0
        threshold = usage.alert_threshold(component)
        pct = int(ratio * 100)
        rows.append(
            {
                "id": component.pk,
                "code": component.code,
                "name": component.name,
                "expected_life_value": component.expected_life_value,
                "expected_life_unit": component.expected_life_unit,
                "usage_since_install": component.usage_since_install,
                "life_pct": pct,
                "threshold": threshold,
                "alert": pct >= threshold,
                "installed_on": component.installed_on,
            }
        )
    rows.sort(key=lambda row: (-row["life_pct"], row["code"]))
    return rows


class ComponentLifeMixin:
    """`GET /assets/{id}/component-life/` : durée de vie des composants de l'arbre (règle 19)."""

    @extend_schema(responses=ComponentLifeSerializer(many=True))
    @action(detail=True, methods=["get"], url_path="component-life", pagination_class=None)
    def component_life(self, request, pk=None):
        asset = self.get_object()
        return Response(ComponentLifeSerializer(component_life_rows(asset), many=True).data)
