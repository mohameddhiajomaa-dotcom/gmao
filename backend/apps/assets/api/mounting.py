"""Poses et déposes d'un composant (lot 12.1, règle 5) : historique sur la fiche du nœud."""

from django.utils.translation import get_language
from drf_spectacular.utils import extend_schema, extend_schema_field
from rest_framework import serializers
from rest_framework.decorators import action

from apps.assets.models import MountingHistory, NodeType

MOUNTING_SELECT = (
    "asset",
    "machine",
    "item",
    "removal_reason",
    "mount_work_order",
    "removal_work_order",
    "work_order_part",
    "replaces__item",
    "replaces__removal_reason",
    "serial_unit",
    "replaces__serial_unit",
)


def lookup_label(value) -> str | None:
    if value is None:
        return None
    language = get_language() or "fr"
    if language.startswith("en") and value.label_en:
        return value.label_en
    return value.label_fr


class ReplacedSerializer(serializers.Serializer):
    removed_at = serializers.DateTimeField(allow_null=True)
    removal_reason_label = serializers.CharField(allow_null=True)
    removal_comment = serializers.CharField()
    item_code = serializers.CharField(allow_null=True)
    serial_number = serializers.CharField(allow_null=True)
    removal_destination = serializers.CharField()


class MountingHistorySerializer(serializers.ModelSerializer):
    asset_code = serializers.CharField(source="asset.code", read_only=True)
    asset_name = serializers.CharField(source="asset.name", read_only=True)
    machine_code = serializers.CharField(source="machine.code", read_only=True)
    item_code = serializers.CharField(source="item.code", read_only=True, allow_null=True)
    item_name = serializers.CharField(source="item.name", read_only=True, allow_null=True)
    removal_reason_label = serializers.SerializerMethodField()
    mount_work_order_code = serializers.CharField(
        source="mount_work_order.code", read_only=True, allow_null=True
    )
    removal_work_order_code = serializers.CharField(
        source="removal_work_order.code", read_only=True, allow_null=True
    )
    part_cost = serializers.SerializerMethodField()
    replaced = serializers.SerializerMethodField()
    serial_number = serializers.CharField(
        source="serial_unit.serial_number", read_only=True, allow_null=True
    )

    class Meta:
        model = MountingHistory
        fields = [
            "id",
            "asset",
            "asset_code",
            "asset_name",
            "machine_code",
            "item",
            "item_code",
            "item_name",
            "quantity",
            "mounted_at",
            "removed_at",
            "removal_reason",
            "removal_reason_label",
            "removal_comment",
            "mount_work_order",
            "mount_work_order_code",
            "removal_work_order",
            "removal_work_order_code",
            "part_cost",
            "replaced",
            "serial_unit",
            "serial_number",
            "removal_destination",
            "usage",
        ]
        read_only_fields = fields

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_removal_reason_label(self, row: MountingHistory) -> str | None:
        return lookup_label(row.removal_reason)

    @extend_schema_field(serializers.DecimalField(max_digits=14, decimal_places=3, allow_null=True))
    def get_part_cost(self, row: MountingHistory):
        part = row.work_order_part
        if part is None or part.cost is None:
            return None
        return f"{part.cost:.3f}"

    @extend_schema_field(ReplacedSerializer(allow_null=True))
    def get_replaced(self, row: MountingHistory) -> dict | None:
        previous = row.replaces
        if previous is None:
            return None
        return {
            "removed_at": previous.removed_at,
            "removal_reason_label": lookup_label(previous.removal_reason),
            "removal_comment": previous.removal_comment,
            "item_code": previous.item.code if previous.item_id else None,
            "serial_number": previous.serial_unit.serial_number
            if previous.serial_unit_id
            else None,
            "removal_destination": previous.removal_destination,
        }


class MountingHistoryMixin:
    """Action `mounting-history` de la fiche : le composant, ou tout l'arbre d'une machine."""

    @extend_schema(responses=MountingHistorySerializer(many=True))
    @action(detail=True, methods=["get"], url_path="mounting-history")
    def mounting_history(self, request, pk=None):
        node = self.get_object()
        rows = MountingHistory.objects.select_related(*MOUNTING_SELECT)
        if node.node_type == NodeType.COMPONENT:
            rows = rows.filter(asset=node)
        else:
            rows = rows.filter(asset__path__startswith=node.path)
        page = self.paginate_queryset(rows)
        return self.get_paginated_response(MountingHistorySerializer(page, many=True).data)
