"""Remplacement de composant depuis l'OT (lot 12.1, règle 5)."""

from decimal import Decimal

from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.assets.api.mounting import MOUNTING_SELECT, MountingHistorySerializer
from apps.assets.models import Asset, MountingHistory, RemovalDestination
from apps.core.models import LookupValue
from apps.core.rbac import has_site_perm
from apps.inventory.models import (
    Item,
    ItemStock,
    SerialState,
    SerialUnit,
    StockPolicy,
    Warehouse,
)
from apps.inventory.services.warehouses import default_warehouse
from apps.work.permissions import can_execute
from apps.work.services import components


class ReplaceComponentSerializer(serializers.Serializer):
    component = serializers.PrimaryKeyRelatedField(queryset=Asset.objects.all())
    removal_reason = serializers.PrimaryKeyRelatedField(queryset=LookupValue.objects.all())
    removal_comment = serializers.CharField(required=False, allow_blank=True, default="")
    item = serializers.PrimaryKeyRelatedField(
        queryset=Item.objects.all(), required=False, allow_null=True
    )
    warehouse = serializers.PrimaryKeyRelatedField(
        queryset=Warehouse.objects.all(), required=False, allow_null=True
    )
    quantity = serializers.DecimalField(
        max_digits=12, decimal_places=3, required=False, default=Decimal(1)
    )
    # Lot 20.1 (E74) : unité posée ; n° et destination de l'unité déposée.
    serial_unit = serializers.PrimaryKeyRelatedField(
        queryset=SerialUnit.objects.all(), required=False, allow_null=True
    )
    removed_serial_number = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=60
    )
    removed_unit_destination = serializers.ChoiceField(
        choices=RemovalDestination.choices, required=False, allow_blank=True, default=""
    )
    return_warehouse = serializers.PrimaryKeyRelatedField(
        queryset=Warehouse.objects.all(), required=False, allow_null=True
    )

    def validate_serial_unit(self, unit):
        request = self.context.get("request")
        if unit is not None and request is not None:
            if unit.item.organisation_id != request.user.organisation_id:
                raise serializers.ValidationError("Unité inconnue.")
        return unit


class MountedUnitSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    serial_number = serializers.CharField()
    usage_since_repair = serializers.DecimalField(max_digits=14, decimal_places=1)


class ReplaceableComponentSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    name = serializers.CharField()
    spare_item = serializers.UUIDField(allow_null=True)
    spare_item_code = serializers.CharField(allow_null=True)
    spare_item_name = serializers.CharField(allow_null=True)
    stocked = serializers.BooleanField()
    available = serializers.DecimalField(max_digits=12, decimal_places=3, allow_null=True)
    tracking = serializers.CharField(allow_null=True)
    mounted_unit = MountedUnitSerializer(allow_null=True)
    units_available = serializers.IntegerField(allow_null=True)


def can_replace(user, work_order) -> bool:
    """Mêmes droits que la sortie d'une pièce d'OT : magasinier du site ou qui exécute l'OT."""
    return has_site_perm(user, "inventory.issue_stock", work_order.site_id) or can_execute(
        user, work_order
    )


class ComponentReplacementMixin:
    """Actions `replace-component`, `replacements` et `replaceable-components` de l'OT."""

    @extend_schema(request=ReplaceComponentSerializer, responses={201: MountingHistorySerializer})
    @action(detail=True, methods=["post"], url_path="replace-component")
    def replace_component(self, request, pk=None):
        work_order = self.get_object()
        if not can_replace(request.user, work_order):
            raise PermissionDenied
        payload = ReplaceComponentSerializer(data=request.data, context={"request": request})
        payload.is_valid(raise_exception=True)
        mounted = components.replace_component(
            work_order, user=request.user, **payload.validated_data
        )
        mounted = MountingHistory.objects.select_related(*MOUNTING_SELECT).get(pk=mounted.pk)
        return Response(MountingHistorySerializer(mounted).data, status=201)

    @extend_schema(responses=MountingHistorySerializer(many=True))
    @action(detail=True, methods=["get"], pagination_class=None)
    def replacements(self, request, pk=None):
        work_order = self.get_object()
        rows = MountingHistory.objects.filter(mount_work_order=work_order).select_related(
            *MOUNTING_SELECT
        )
        return Response(MountingHistorySerializer(rows, many=True).data)

    @extend_schema(responses=ReplaceableComponentSerializer(many=True))
    @action(
        detail=True,
        methods=["get"],
        url_path="replaceable-components",
        pagination_class=None,
    )
    def replaceable_components(self, request, pk=None):
        work_order = self.get_object()
        nodes = components.replaceable_components(work_order)
        store = default_warehouse(work_order.site)
        available = {}
        if store is not None:
            available = {
                line.item_id: line.qty_available
                for line in ItemStock.objects.filter(
                    warehouse=store,
                    item_id__in=[node.spare_item_id for node in nodes if node.spare_item_id],
                )
            }
        mounted = {
            row.asset_id: row.serial_unit
            for row in MountingHistory.objects.filter(
                asset__in=nodes, removed_at__isnull=True, serial_unit__isnull=False
            ).select_related("serial_unit")
        }
        units = {}
        if store is not None:
            for item_id in SerialUnit.objects.filter(
                warehouse=store, state=SerialState.IN_STOCK
            ).values_list("item_id", flat=True):
                units[item_id] = units.get(item_id, 0) + 1
        rows = []
        for node in nodes:
            spare = node.spare_item
            stocked = spare is not None and spare.stock_policy == StockPolicy.STOCKED
            unit = mounted.get(node.pk)
            serial = spare is not None and spare.tracking == "SERIAL"
            rows.append(
                {
                    "id": node.pk,
                    "code": node.code,
                    "name": node.name,
                    "spare_item": spare.pk if spare else None,
                    "spare_item_code": spare.code if spare else None,
                    "spare_item_name": spare.name if spare else None,
                    "stocked": stocked,
                    "available": available.get(spare.pk, Decimal(0)) if stocked else None,
                    "tracking": spare.tracking if spare else None,
                    "mounted_unit": {
                        "id": unit.pk,
                        "serial_number": unit.serial_number,
                        "usage_since_repair": unit.usage_since_repair,
                    }
                    if unit is not None
                    else None,
                    "units_available": units.get(spare.pk, 0) if serial else None,
                }
            )
        return Response(ReplaceableComponentSerializer(rows, many=True).data)
