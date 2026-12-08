"""Magasins et emplacements de rangement (lot 8)."""

from uuid import UUID

from django.db.models import Count, Q
from django.http import Http404
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response

from apps.assets.api.floor_plans import WarehousePositionMixin
from apps.core.api.base import SiteScopedViewSet, scope_queryset
from apps.core.rbac import has_site_perm
from apps.inventory.models import Bin, ItemStock, Warehouse
from apps.inventory.services import warehouses as services
from apps.people.models import Employee

VIEW = "inventory.view_warehouse"
CHANGE = "inventory.change_warehouse"


class WarehouseSerializer(serializers.ModelSerializer):
    site_code = serializers.CharField(source="site.code", read_only=True)
    manager_name = serializers.CharField(
        source="manager.full_name", read_only=True, allow_null=True
    )
    bins_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Warehouse
        fields = [
            "id",
            "site",
            "site_code",
            "code",
            "name",
            "manager",
            "manager_name",
            "is_default",
            "is_active",
            "bins_count",
        ]
        read_only_fields = ["id"]

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        organisation_id = getattr(getattr(request, "user", None), "organisation_id", None)
        fields["manager"].queryset = Employee.objects.filter(organisation_id=organisation_id)
        if isinstance(self.instance, Warehouse):
            fields["site"].read_only = True
        return fields


class WarehouseViewSet(WarehousePositionMixin, SiteScopedViewSet):
    """Magasins des sites lisibles ; écriture : `inventory.change_warehouse` (magasinier)."""

    queryset = Warehouse.objects.select_related("site", "manager").annotate(
        bins_count=Count("bins")
    )
    serializer_class = WarehouseSerializer
    permission_map = {
        "list": VIEW,
        "retrieve": VIEW,
        "create": "inventory.add_warehouse",
        "update": CHANGE,
        "partial_update": CHANGE,
        "destroy": "inventory.delete_warehouse",
        # Plan d'usine (lot 19.1) : qui modifie le plan y place les magasins.
        "position": "locations.change_floorplan",
    }
    filterset_fields = ["site", "is_active", "is_default"]
    search_fields = ["code", "name"]
    ordering_fields = ["code", "name"]
    ordering = ["site__code", "code"]

    def perform_create(self, serializer):
        serializer.instance = services.save_warehouse(
            Warehouse(**serializer.validated_data), user=self.request.user
        )

    def perform_update(self, serializer):
        warehouse = serializer.instance
        for field, value in serializer.validated_data.items():
            setattr(warehouse, field, value)
        serializer.instance = services.save_warehouse(warehouse, user=self.request.user)

    def perform_destroy(self, instance):
        services.delete_warehouse(instance, user=self.request.user)


class BinSerializer(serializers.ModelSerializer):
    # Articles rangés ici (emplacement par défaut, quantité en stock > 0), bloc 5.2 (E65).
    items_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Bin
        fields = ["id", "aisle", "rack", "level", "slot", "code", "is_active", "items_count"]
        read_only_fields = ["id", "code", "items_count"]


class BinLotSerializer(serializers.Serializer):
    number = serializers.CharField()
    quantity = serializers.DecimalField(max_digits=16, decimal_places=3)
    expires_on = serializers.DateField(allow_null=True)


class BinContentSerializer(serializers.Serializer):
    item = serializers.UUIDField()
    item_code = serializers.CharField()
    item_name = serializers.CharField()
    stock_unit = serializers.CharField()
    qty_on_hand = serializers.DecimalField(max_digits=16, decimal_places=3)
    qty_available = serializers.DecimalField(max_digits=16, decimal_places=3)
    lots = BinLotSerializer(many=True)


class GenerateBinsSerializer(serializers.Serializer):
    aisles = serializers.CharField(max_length=60)
    racks = serializers.IntegerField(min_value=1, max_value=services.MAX_GRID)
    levels = serializers.IntegerField(min_value=1, max_value=services.MAX_GRID)
    slots = serializers.IntegerField(min_value=0, max_value=services.MAX_GRID, default=0)


class GeneratedBinsSerializer(serializers.Serializer):
    created = serializers.IntegerField()


class BinViewSet(viewsets.ModelViewSet):
    """Emplacements d'un magasin ; mêmes droits que le magasin."""

    serializer_class = BinSerializer
    permission_classes = [IsAuthenticated]

    def get_warehouse(self) -> Warehouse:
        if not hasattr(self, "_warehouse"):
            try:
                pk = UUID(str(self.kwargs["warehouse_pk"]))
            except ValueError:
                raise Http404 from None
            visible = scope_queryset(Warehouse.objects.all(), self.request.user, VIEW)
            warehouse = visible.filter(pk=pk).first()
            if warehouse is None:
                raise Http404
            if self.request.method not in SAFE_METHODS and not has_site_perm(
                self.request.user, CHANGE, warehouse.site_id
            ):
                raise PermissionDenied
            self._warehouse = warehouse
        return self._warehouse

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Bin.objects.none()
        return (
            Bin.objects.filter(warehouse=self.get_warehouse())
            .annotate(
                items_count=Count(
                    "stock_lines", filter=Q(stock_lines__qty_on_hand__gt=0), distinct=True
                )
            )
            .order_by("code")
        )

    def perform_create(self, serializer):
        serializer.instance = services.save_bin(
            Bin(warehouse=self.get_warehouse(), **serializer.validated_data), user=self.request.user
        )

    def perform_update(self, serializer):
        row = serializer.instance
        for field, value in serializer.validated_data.items():
            setattr(row, field, value)
        serializer.instance = services.save_bin(row, user=self.request.user)

    @extend_schema(responses=BinContentSerializer(many=True))
    @action(detail=True, methods=["get"], pagination_class=None)
    def contents(self, request, warehouse_pk=None, pk=None):
        """Articles rangés dans l'emplacement (bloc 5.2, E65) : lignes de stock dont c'est
        l'emplacement par défaut et qui ont du stock, avec leurs lots."""
        row = self.get_object()
        if not has_site_perm(request.user, "inventory.view_itemstock", row.warehouse.site_id):
            raise PermissionDenied
        lines = (
            ItemStock.objects.filter(default_bin=row, qty_on_hand__gt=0)
            .select_related("item__stock_unit")
            .prefetch_related("lots__lot")
            .order_by("item__code")
        )
        body = [
            {
                "item": line.item_id,
                "item_code": line.item.code,
                "item_name": line.item.name,
                "stock_unit": line.item.stock_unit.code,
                "qty_on_hand": line.qty_on_hand,
                "qty_available": line.qty_on_hand - line.qty_reserved,
                "lots": [
                    {
                        "number": lot.lot.number,
                        "quantity": lot.quantity,
                        "expires_on": lot.lot.expires_on,
                    }
                    for lot in line.lots.all()
                    if lot.quantity > 0
                ],
            }
            for line in lines
        ]
        return Response(BinContentSerializer(body, many=True).data)

    @extend_schema(request=GenerateBinsSerializer, responses=GeneratedBinsSerializer)
    @action(detail=False, methods=["post"])
    def generate(self, request, warehouse_pk=None):
        payload = GenerateBinsSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        created = services.generate_bins(
            self.get_warehouse(), user=request.user, **payload.validated_data
        )
        return Response({"created": created})
