"""Réceptions (lot 10.1) : réceptionner un BC ; liste de toutes les réceptions (espace du
magasinier), valeurs en TND."""

from decimal import Decimal

import django_filters
from django.db.models import Q
from drf_spectacular.utils import extend_schema, extend_schema_field, extend_schema_view
from rest_framework import mixins, serializers, viewsets
from rest_framework.response import Response

from apps.core.api.base import SiteScopedViewSet
from apps.purchasing.api.tracking import ORDER_PK, OrderChildMixin
from apps.purchasing.models import (
    NonConformityType,
    PurchaseOrderLine,
    Receipt,
    ReceiptLine,
    Shipment,
)
from apps.purchasing.services import receipts as services


class ReceiptLineSerializer(serializers.ModelSerializer):
    item = serializers.UUIDField(source="purchase_order_line.item_id", read_only=True)
    item_code = serializers.CharField(
        source="purchase_order_line.item.code", read_only=True, default=None
    )
    description = serializers.SerializerMethodField()
    warehouse_code = serializers.CharField(
        source="purchase_order_line.warehouse.code", read_only=True, default=None
    )
    value_tnd = serializers.SerializerMethodField()

    serial_numbers = serializers.ListField(child=serializers.CharField(), read_only=True)

    class Meta:
        model = ReceiptLine
        fields = [
            "id",
            "purchase_order_line",
            "item",
            "item_code",
            "description",
            "warehouse_code",
            "quantity_received",
            "quantity_accepted",
            "quantity_rejected",
            "unit_cost",
            "value_tnd",
            "lot_number",
            "expires_on",
            "serial_numbers",
        ]
        read_only_fields = fields

    def get_description(self, row) -> str:
        line = row.purchase_order_line
        return line.item.name if line.item_id else line.description

    @extend_schema_field(serializers.DecimalField(max_digits=16, decimal_places=3))
    def get_value_tnd(self, row) -> Decimal:
        return f"{row.value:.3f}"


class ReceiptSerializer(serializers.ModelSerializer):
    order_code = serializers.CharField(source="purchase_order.code", read_only=True)
    supplier = serializers.UUIDField(source="purchase_order.supplier_id", read_only=True)
    supplier_name = serializers.CharField(source="purchase_order.supplier.name", read_only=True)
    site_code = serializers.CharField(source="purchase_order.site.code", read_only=True)
    received_by_name = serializers.CharField(
        source="received_by.full_name", read_only=True, default=None
    )
    lines = ReceiptLineSerializer(many=True, read_only=True)
    lines_count = serializers.SerializerMethodField()
    rejected_lines = serializers.SerializerMethodField()
    value_tnd = serializers.SerializerMethodField()

    class Meta:
        model = Receipt
        fields = [
            "id",
            "code",
            "purchase_order",
            "order_code",
            "supplier",
            "supplier_name",
            "site_code",
            "shipment",
            "received_at",
            "received_by_name",
            "delivery_note_ref",
            "comment",
            "lines_count",
            "rejected_lines",
            "value_tnd",
            "lines",
        ]
        read_only_fields = fields

    def get_lines_count(self, receipt) -> int:
        return len(receipt.lines.all())

    def get_rejected_lines(self, receipt) -> int:
        return sum(1 for row in receipt.lines.all() if row.quantity_rejected > 0)

    @extend_schema_field(serializers.DecimalField(max_digits=16, decimal_places=3))
    def get_value_tnd(self, receipt) -> Decimal:
        total = sum((row.value for row in receipt.lines.all()), Decimal(0))
        return f"{total:.3f}"


class OrderReceiveLineSerializer(serializers.Serializer):
    line = serializers.PrimaryKeyRelatedField(queryset=PurchaseOrderLine.objects.none())
    quantity_received = serializers.DecimalField(max_digits=14, decimal_places=3)
    quantity_accepted = serializers.DecimalField(max_digits=14, decimal_places=3)
    nc_type = serializers.ChoiceField(
        choices=NonConformityType.choices, required=False, allow_blank=True
    )
    nc_description = serializers.CharField(required=False, allow_blank=True)
    lot_number = serializers.CharField(max_length=60, required=False, allow_blank=True)
    expires_on = serializers.DateField(required=False, allow_null=True)
    serial_numbers = serializers.ListField(
        child=serializers.CharField(max_length=60), required=False, allow_empty=True
    )


class OrderReceiveSerializer(serializers.Serializer):
    delivery_note_ref = serializers.CharField(max_length=60, required=False, allow_blank=True)
    shipment = serializers.PrimaryKeyRelatedField(
        queryset=Shipment.objects.none(), required=False, allow_null=True
    )
    received_at = serializers.DateTimeField(required=False, allow_null=True)
    comment = serializers.CharField(required=False, allow_blank=True)
    lines = OrderReceiveLineSerializer(many=True, allow_empty=False)

    def get_fields(self):
        fields = super().get_fields()
        order = self.context.get("order")
        if order is not None:
            fields["lines"].child.fields["line"].queryset = order.lines.all()
            fields["shipment"].queryset = order.shipments.all()
        return fields


RECEIPT_PREFETCH = (
    "lines__purchase_order_line__item",
    "lines__purchase_order_line__warehouse",
)


@extend_schema_view(
    list=extend_schema(parameters=[ORDER_PK]),
    create=extend_schema(
        parameters=[ORDER_PK], request=OrderReceiveSerializer, responses={201: ReceiptSerializer}
    ),
)
class OrderReceiptViewSet(
    OrderChildMixin, mixins.ListModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet
):
    """Réceptions d'un BC ; `POST` : réceptionner (acheteur, magasinier)."""

    serializer_class = ReceiptSerializer
    pagination_class = None
    write_perm = "purchasing.add_receipt"

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Receipt.objects.none()
        return (
            self.get_order()
            .receipts.select_related("purchase_order__supplier", "purchase_order__site")
            .select_related("received_by")
            .prefetch_related(*RECEIPT_PREFETCH)
        )

    def create(self, request, order_pk=None):
        order = self.get_order()
        payload = OrderReceiveSerializer(data=request.data, context={"order": order})
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        receipt = services.receive(
            order,
            user=request.user,
            lines=[dict(row) for row in data["lines"]],
            delivery_note_ref=data.get("delivery_note_ref", ""),
            shipment=data.get("shipment"),
            received_at=data.get("received_at"),
            comment=data.get("comment", ""),
        )
        receipt = self.get_queryset().get(pk=receipt.pk)
        return Response(ReceiptSerializer(receipt).data, status=201)


class ReceiptFilter(django_filters.FilterSet):
    supplier = django_filters.UUIDFilter(field_name="purchase_order__supplier")
    site = django_filters.UUIDFilter(field_name="purchase_order__site")
    purchase_order = django_filters.UUIDFilter(field_name="purchase_order")
    # `from` est un mot réservé : le filtre est déclaré sous un autre nom puis renommé.
    received_from = django_filters.DateFilter(field_name="received_at", lookup_expr="date__gte")
    received_to = django_filters.DateFilter(field_name="received_at", lookup_expr="date__lte")
    search = django_filters.CharFilter(method="filter_search")

    class Meta:
        model = Receipt
        fields = ["supplier", "site", "purchase_order"]

    def __init__(self, data=None, *args, **kwargs):
        if data is not None:
            data = data.copy()
            for public, internal in (("from", "received_from"), ("to", "received_to")):
                if public in data and internal not in data:
                    data[internal] = data[public]
        super().__init__(data, *args, **kwargs)

    def filter_search(self, queryset, name, value):
        value = value.strip()
        if not value:
            return queryset
        return queryset.filter(
            Q(code__icontains=value)
            | Q(delivery_note_ref__icontains=value)
            | Q(purchase_order__code__icontains=value)
        )


class ReceiptViewSet(SiteScopedViewSet):
    """Toutes les réceptions des sites de l'utilisateur, plus récentes d'abord."""

    queryset = Receipt.objects.select_related(
        "purchase_order__supplier", "purchase_order__site", "received_by"
    ).prefetch_related(*RECEIPT_PREFETCH)
    serializer_class = ReceiptSerializer
    http_method_names = ["get", "head", "options"]
    permission_map = {"list": "purchasing.view_receipt", "retrieve": "purchasing.view_receipt"}
    site_id_lookup = "purchase_order__site_id"
    organisation_lookup = "purchase_order__site__organisation"
    filterset_class = ReceiptFilter
    ordering_fields = ["received_at", "code"]
    ordering = ["-received_at", "-created_at"]
