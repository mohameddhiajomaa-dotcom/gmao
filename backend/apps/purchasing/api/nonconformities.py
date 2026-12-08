"""Non-conformités des réceptions (lot 10.1) : liste, déclaration après coup, réclamation,
retour, clôture."""

import django_filters
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.core.api.base import SiteScopedViewSet
from apps.core.rbac import has_site_perm
from apps.purchasing.models import (
    NonConformity,
    NonConformityType,
    ReceiptLine,
    Resolution,
)
from apps.purchasing.services import nonconformities as services

VIEW = "purchasing.view_nonconformity"
CHANGE = "purchasing.change_nonconformity"


class NonConformitySerializer(serializers.ModelSerializer):
    order_code = serializers.CharField(source="purchase_order.code", read_only=True)
    supplier_name = serializers.CharField(source="supplier.name", read_only=True)
    site_code = serializers.CharField(source="site.code", read_only=True)
    item_code = serializers.CharField(source="item.code", read_only=True, default=None)
    item_name = serializers.SerializerMethodField()
    receipt = serializers.UUIDField(source="receipt_line.receipt_id", read_only=True)
    receipt_code = serializers.CharField(source="receipt_line.receipt.code", read_only=True)
    received_at = serializers.DateTimeField(
        source="receipt_line.receipt.received_at", read_only=True
    )
    closed_by_name = serializers.CharField(
        source="closed_by.full_name", read_only=True, default=None
    )
    can_edit = serializers.SerializerMethodField()

    class Meta:
        model = NonConformity
        fields = [
            "id",
            "code",
            "site",
            "site_code",
            "purchase_order",
            "order_code",
            "supplier",
            "supplier_name",
            "receipt",
            "receipt_code",
            "received_at",
            "receipt_line",
            "item",
            "item_code",
            "item_name",
            "nc_type",
            "quantity",
            "description",
            "in_stock",
            "status",
            "claimed_at",
            "returned_at",
            "return_ref",
            "resolution",
            "resolution_comment",
            "closed_at",
            "closed_by_name",
            "created_at",
            "can_edit",
        ]
        read_only_fields = fields

    def get_item_name(self, nc) -> str:
        line = nc.receipt_line.purchase_order_line
        return line.item.name if line.item_id else line.description

    def get_can_edit(self, nc) -> bool:
        request = self.context.get("request")
        return bool(request) and has_site_perm(request.user, CHANGE, nc.site_id)


class NonConformityDeclareSerializer(serializers.Serializer):
    receipt_line = serializers.PrimaryKeyRelatedField(queryset=ReceiptLine.objects.none())
    nc_type = serializers.ChoiceField(choices=NonConformityType.choices)
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3)
    description = serializers.CharField(allow_blank=True)

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        if request is not None and request.user.is_authenticated:
            fields["receipt_line"].queryset = ReceiptLine.objects.filter(
                receipt__purchase_order__organisation_id=request.user.organisation_id
            ).select_related("receipt__purchase_order")
        return fields


class NonConformityReturnSerializer(serializers.Serializer):
    return_ref = serializers.CharField(max_length=60, required=False, allow_blank=True)
    returned_on = serializers.DateTimeField(required=False, allow_null=True)
    serial_units = serializers.ListField(
        child=serializers.UUIDField(), required=False, allow_empty=True
    )


class NonConformityCloseSerializer(serializers.Serializer):
    resolution = serializers.ChoiceField(choices=Resolution.choices, allow_blank=True)
    comment = serializers.CharField(required=False, allow_blank=True)
    serial_numbers = serializers.ListField(
        child=serializers.CharField(max_length=60), required=False, allow_empty=True
    )


class NonConformityFilter(django_filters.FilterSet):
    class Meta:
        model = NonConformity
        fields = ["status", "supplier", "site", "purchase_order", "nc_type", "item"]


class NonConformityViewSet(SiteScopedViewSet):
    """Non-conformités des sites lisibles ; écriture : acheteur et magasinier du site."""

    queryset = NonConformity.objects.select_related(
        "purchase_order",
        "supplier",
        "site",
        "item",
        "closed_by",
        "receipt_line__receipt",
        "receipt_line__purchase_order_line__item",
    )
    serializer_class = NonConformitySerializer
    http_method_names = ["get", "post", "head", "options"]
    permission_map = {
        "list": VIEW,
        "retrieve": VIEW,
        "history": VIEW,
        "create": "purchasing.add_nonconformity",
        "claim": CHANGE,
        "record_return": CHANGE,
        "close": CHANGE,
    }
    filterset_class = NonConformityFilter
    search_fields = ["code", "purchase_order__code", "item__code", "supplier__name"]
    ordering_fields = ["created_at", "code"]
    ordering = ["-created_at"]

    def _respond(self, nc, status=200):
        nc = self.get_queryset().get(pk=nc.pk)
        return Response(self.get_serializer(nc).data, status=status)

    @extend_schema(request=NonConformityDeclareSerializer, responses={201: NonConformitySerializer})
    def create(self, request, *args, **kwargs):
        payload = NonConformityDeclareSerializer(data=request.data, context={"request": request})
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        receipt_line = data["receipt_line"]
        if not has_site_perm(
            request.user,
            "purchasing.add_nonconformity",
            receipt_line.receipt.purchase_order.site_id,
        ):
            raise PermissionDenied
        nc = services.declare(
            receipt_line,
            nc_type=data["nc_type"],
            quantity=data["quantity"],
            description=data["description"],
            user=request.user,
        )
        return self._respond(nc, status=201)

    @extend_schema(request=None, responses=NonConformitySerializer)
    @action(detail=True, methods=["post"])
    def claim(self, request, pk=None):
        return self._respond(services.claim(self.get_object(), user=request.user))

    @extend_schema(request=NonConformityReturnSerializer, responses=NonConformitySerializer)
    @action(detail=True, methods=["post"], url_path="return")
    def record_return(self, request, pk=None):
        payload = NonConformityReturnSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        nc = services.record_return(
            self.get_object(),
            user=request.user,
            return_ref=payload.validated_data.get("return_ref", ""),
            returned_on=payload.validated_data.get("returned_on"),
            serial_units=payload.validated_data.get("serial_units") or None,
        )
        return self._respond(nc)

    @extend_schema(request=NonConformityCloseSerializer, responses=NonConformitySerializer)
    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):
        payload = NonConformityCloseSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        nc = services.close(
            self.get_object(),
            user=request.user,
            resolution=payload.validated_data["resolution"],
            comment=payload.validated_data.get("comment", ""),
            serial_numbers=payload.validated_data.get("serial_numbers") or None,
        )
        return self._respond(nc)
