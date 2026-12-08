"""Conditions d'achat et historique des prix (lot 9)."""

import django_filters
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.api.base import OrganisationScopedViewSet
from apps.core.models import Company, UnitOfMeasure
from apps.inventory.models import Item
from apps.purchasing.models import PriceHistory, SupplierItem
from apps.purchasing.services import conditions as services

VIEW = "purchasing.view_supplieritem"


class SupplierItemSerializer(serializers.ModelSerializer):
    item_code = serializers.CharField(source="item.code", read_only=True)
    item_name = serializers.CharField(source="item.name", read_only=True)
    supplier_name = serializers.CharField(source="supplier.name", read_only=True)
    supplier_status = serializers.CharField(source="supplier.status", read_only=True)
    purchase_unit_code = serializers.CharField(
        source="purchase_unit.code", read_only=True, allow_null=True
    )
    is_main = serializers.BooleanField(read_only=True)

    class Meta:
        model = SupplierItem
        fields = [
            "id",
            "item",
            "item_code",
            "item_name",
            "supplier",
            "supplier_name",
            "supplier_status",
            "supplier_reference",
            "unit_price",
            "currency",
            "purchase_unit",
            "purchase_unit_code",
            "pack_quantity",
            "min_order_qty",
            "lead_time_days",
            "price_valid_until",
            "preference_rank",
            "is_active",
            "is_main",
        ]
        read_only_fields = ["id"]
        extra_kwargs = {
            "currency": {"required": False},
            "lead_time_days": {"required": False},
            "purchase_unit": {"required": False},
        }

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        organisation_id = getattr(getattr(request, "user", None), "organisation_id", None)
        fields["item"].queryset = Item.objects.filter(organisation_id=organisation_id)
        fields["supplier"].queryset = Company.objects.filter(organisation_id=organisation_id)
        fields["purchase_unit"].queryset = UnitOfMeasure.objects.filter(
            organisation_id=organisation_id
        )
        if isinstance(self.instance, SupplierItem):
            fields["item"].read_only = True
            fields["supplier"].read_only = True
        return fields


class PriceHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = PriceHistory
        fields = ["id", "unit_price", "currency", "effective_on", "source", "source_object_id"]
        read_only_fields = fields


class SupplierItemFilter(django_filters.FilterSet):
    active = django_filters.BooleanFilter(field_name="is_active")

    class Meta:
        model = SupplierItem
        fields = ["item", "supplier"]


class SupplierItemViewSet(OrganisationScopedViewSet):
    """Conditions d'achat de l'organisation ; écriture : acheteur (rôle sur tous les sites)."""

    queryset = SupplierItem.objects.select_related("item", "supplier", "purchase_unit")
    serializer_class = SupplierItemSerializer
    organisation_lookup = "item__organisation"
    sets_organisation = False
    permission_map = {
        "list": VIEW,
        "retrieve": VIEW,
        "price_history": VIEW,
        "create": "purchasing.add_supplieritem",
        "update": "purchasing.change_supplieritem",
        "partial_update": "purchasing.change_supplieritem",
        "destroy": "purchasing.delete_supplieritem",
        "make_main": "purchasing.change_supplieritem",
    }
    filterset_class = SupplierItemFilter
    search_fields = ["item__code", "item__name", "supplier__name", "supplier_reference"]
    ordering = ["item__code", "preference_rank"]

    def perform_create(self, serializer):
        serializer.instance = services.save_supplier_item(
            SupplierItem(**serializer.validated_data), user=self.request.user
        )

    def perform_update(self, serializer):
        row = serializer.instance
        for field, value in serializer.validated_data.items():
            setattr(row, field, value)
        serializer.instance = services.save_supplier_item(row, user=self.request.user)

    @extend_schema(request=None, responses=SupplierItemSerializer)
    @action(detail=True, methods=["post"], url_path="make-main")
    def make_main(self, request, pk=None):
        """Fait de cette condition le fournisseur principal (bouton du classement)."""
        from apps.purchasing.services import ranking

        row = ranking.make_main(self.get_object(), user=request.user)
        return Response(self.get_serializer(row).data)

    @extend_schema(responses=PriceHistorySerializer(many=True))
    @action(detail=True, methods=["get"], url_path="price-history", pagination_class=None)
    def price_history(self, request, pk=None):
        row = self.get_object()
        return Response(PriceHistorySerializer(row.prices.all(), many=True).data)
