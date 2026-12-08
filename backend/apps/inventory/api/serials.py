"""Unités sérialisées (lot 20.1, E74) : liste, fiche, journal, poses, étiquettes."""

import django_filters
from django.db.models import Count, Prefetch
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.assets.api.mounting import lookup_label
from apps.assets.models import MountingHistory
from apps.core.api.base import SiteScopedViewSet
from apps.core.rbac import has_site_perm
from apps.inventory.api.scan import _pdf
from apps.inventory.models import SerialState, SerialUnit, SerialUnitEvent
from apps.inventory.services import labels, serials


def _open_mounting(unit):
    rows = getattr(unit, "open_mountings", None)
    if rows is None:
        rows = list(
            unit.mountings.filter(removed_at__isnull=True).select_related("machine", "asset")
        )
    return rows[0] if rows else None


class SerialUnitSerializer(serializers.ModelSerializer):
    item_code = serializers.CharField(source="item.code", read_only=True)
    item_name = serializers.CharField(source="item.name", read_only=True)
    state_display = serializers.CharField(source="get_state_display", read_only=True)
    condition_display = serializers.CharField(source="get_condition_display", read_only=True)
    warehouse_code = serializers.CharField(source="warehouse.code", read_only=True, allow_null=True)
    site_code = serializers.CharField(source="site.code", read_only=True, allow_null=True)
    supplier_name = serializers.CharField(source="supplier.name", read_only=True, allow_null=True)
    machine = serializers.SerializerMethodField()
    machine_code = serializers.SerializerMethodField()
    component = serializers.SerializerMethodField()
    component_code = serializers.SerializerMethodField()
    can_change = serializers.SerializerMethodField()

    class Meta:
        model = SerialUnit
        fields = [
            "id",
            "serial_number",
            "item",
            "item_code",
            "item_name",
            "state",
            "state_display",
            "condition",
            "condition_display",
            "warehouse",
            "warehouse_code",
            "site",
            "site_code",
            "machine",
            "machine_code",
            "component",
            "component_code",
            "supplier",
            "supplier_name",
            "received_on",
            "warranty_end",
            "cumulative_usage",
            "usage_since_repair",
            "usage_unit",
            "notes",
            "can_change",
        ]
        read_only_fields = [field for field in fields if field not in ("warranty_end", "notes")]

    def get_machine(self, unit) -> str | None:
        mounting = _open_mounting(unit)
        return str(mounting.machine_id) if mounting else None

    def get_machine_code(self, unit) -> str | None:
        mounting = _open_mounting(unit)
        return mounting.machine.code if mounting else None

    def get_component(self, unit) -> str | None:
        mounting = _open_mounting(unit)
        return str(mounting.asset_id) if mounting else None

    def get_component_code(self, unit) -> str | None:
        mounting = _open_mounting(unit)
        return mounting.asset.code if mounting else None

    def get_can_change(self, unit) -> bool:
        request = self.context.get("request")
        if request is None or unit.site_id is None:
            return False
        return has_site_perm(request.user, "inventory.change_serialunit", unit.site_id)


class SerialUnitEventSerializer(serializers.ModelSerializer):
    event_display = serializers.CharField(source="get_event_type_display", read_only=True)
    by_name = serializers.CharField(source="by.full_name", read_only=True, allow_null=True)
    warehouse_code = serializers.CharField(source="warehouse.code", read_only=True, allow_null=True)
    machine_code = serializers.CharField(source="machine.code", read_only=True, allow_null=True)
    component_code = serializers.CharField(source="component.code", read_only=True, allow_null=True)
    work_order_code = serializers.CharField(
        source="work_order.code", read_only=True, allow_null=True
    )

    class Meta:
        model = SerialUnitEvent
        fields = [
            "id",
            "event_type",
            "event_display",
            "at",
            "by_name",
            "from_state",
            "to_state",
            "warehouse",
            "warehouse_code",
            "machine",
            "machine_code",
            "component",
            "component_code",
            "work_order",
            "work_order_code",
            "movement",
            "comment",
        ]
        read_only_fields = fields


class UnitMountingSerializer(serializers.ModelSerializer):
    machine_code = serializers.CharField(source="machine.code", read_only=True)
    component_code = serializers.CharField(source="asset.code", read_only=True)
    component_name = serializers.CharField(source="asset.name", read_only=True)
    removal_reason_label = serializers.SerializerMethodField()
    mount_work_order_code = serializers.CharField(
        source="mount_work_order.code", read_only=True, allow_null=True
    )
    removal_work_order_code = serializers.CharField(
        source="removal_work_order.code", read_only=True, allow_null=True
    )

    class Meta:
        model = MountingHistory
        fields = [
            "id",
            "machine",
            "machine_code",
            "asset",
            "component_code",
            "component_name",
            "mounted_at",
            "removed_at",
            "removal_reason_label",
            "removal_destination",
            "usage",
            "mount_work_order",
            "mount_work_order_code",
            "removal_work_order",
            "removal_work_order_code",
        ]
        read_only_fields = fields

    def get_removal_reason_label(self, row) -> str | None:
        return lookup_label(row.removal_reason)


class StateCountSerializer(serializers.Serializer):
    state = serializers.ChoiceField(choices=SerialState.choices)
    count = serializers.IntegerField()


class SerialLabelsSerializer(serializers.Serializer):
    units = serializers.ListField(
        child=serializers.UUIDField(), min_length=1, max_length=labels.MAX_LABELS
    )


class SerialUnitFilter(django_filters.FilterSet):
    state = django_filters.MultipleChoiceFilter(choices=SerialState.choices)
    machine = django_filters.UUIDFilter(method="filter_machine")

    class Meta:
        model = SerialUnit
        fields = ["item", "warehouse", "site", "condition"]

    def filter_machine(self, queryset, name, value):
        return queryset.filter(
            mountings__machine_id=value, mountings__removed_at__isnull=True
        ).distinct()


class SerialUnitViewSet(SiteScopedViewSet):
    """Unités sérialisées des sites lisibles (site de l'unité : magasin ou machine)."""

    queryset = SerialUnit.objects.all()
    serializer_class = SerialUnitSerializer
    http_method_names = ["get", "patch", "post", "head", "options"]
    organisation_lookup = "item__organisation"
    permission_map = {
        "list": "inventory.view_serialunit",
        "retrieve": "inventory.view_serialunit",
        "events": "inventory.view_serialunit",
        "mountings": "inventory.view_serialunit",
        "labels": "inventory.view_serialunit",
        "summary": "inventory.view_serialunit",
        "partial_update": "inventory.change_serialunit",
    }
    filterset_class = SerialUnitFilter
    search_fields = ["serial_number", "item__code", "item__name"]
    ordering_fields = ["serial_number", "item__code", "state", "warranty_end"]
    ordering = ["item__code", "serial_number"]

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .select_related("item", "warehouse", "site", "supplier")
            .prefetch_related(
                Prefetch(
                    "mountings",
                    queryset=MountingHistory.objects.filter(removed_at__isnull=True).select_related(
                        "machine", "asset"
                    ),
                    to_attr="open_mountings",
                )
            )
        )

    def create(self, request, *args, **kwargs):  # une unité naît d'un mouvement
        return Response(status=405)

    def perform_update(self, serializer):
        data = serializer.validated_data
        serials.edit(
            serializer.instance,
            user=self.request.user,
            **{field: data[field] for field in ("warranty_end", "notes") if field in data},
        )

    @extend_schema(responses=SerialUnitEventSerializer(many=True))
    @action(detail=True, methods=["get"], pagination_class=None)
    def events(self, request, pk=None):
        unit = self.get_object()
        rows = unit.events.select_related(
            "by", "warehouse", "machine", "component", "work_order"
        ).order_by("-at", "-created_at")
        return Response(SerialUnitEventSerializer(rows, many=True).data)

    @extend_schema(responses=UnitMountingSerializer(many=True))
    @action(detail=True, methods=["get"], pagination_class=None)
    def mountings(self, request, pk=None):
        unit = self.get_object()
        rows = (
            MountingHistory.objects.filter(serial_unit=unit)
            .select_related(
                "machine", "asset", "removal_reason", "mount_work_order", "removal_work_order"
            )
            .order_by("-mounted_at", "-created_at")
        )
        return Response(UnitMountingSerializer(rows, many=True).data)

    @extend_schema(responses=StateCountSerializer(many=True))
    @action(detail=False, methods=["get"], pagination_class=None)
    def summary(self, request):
        """Nombre d'unités par état (mêmes filtres que la liste, sauf l'état)."""
        rows = self.filter_queryset(self.get_queryset()).order_by()
        rows = rows.values("state").annotate(count=Count("pk"))
        counts = {row["state"]: row["count"] for row in rows}
        data = [{"state": state, "count": counts.get(state, 0)} for state in SerialState.values]
        return Response(StateCountSerializer(data, many=True).data)

    @extend_schema(
        request=SerialLabelsSerializer, responses={(200, "application/pdf"): OpenApiTypes.BINARY}
    )
    @action(detail=False, methods=["post"])
    def labels(self, request):
        payload = SerialLabelsSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        ids = list(dict.fromkeys(payload.validated_data["units"]))
        found = self.get_queryset().select_related("item").in_bulk(ids)
        if len(found) != len(ids):
            raise serializers.ValidationError({"units": [_("Unité inconnue.")]})
        return _pdf(labels.unit_labels_pdf([found[pk] for pk in ids]), "unites")
