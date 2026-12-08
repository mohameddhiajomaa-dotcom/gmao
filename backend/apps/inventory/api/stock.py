"""Stock, mouvements, lots et valeur du stock (lot 8, E36)."""

from datetime import timedelta

import django_filters
from django.core.exceptions import ObjectDoesNotExist
from django.db.models import Case, CharField, DecimalField, F, Q, Sum, Value, When
from django.db.models.functions import Coalesce, NullIf
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_field
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.api.base import OrganisationScopedViewSet, SiteScopedViewSet, scope_queryset
from apps.core.models import CostCenter, LookupValue
from apps.core.rbac import has_site_perm, writable_sites
from apps.inventory.api.counts import CountDueSerializer, count_due
from apps.inventory.api.replenishment import ReplenishmentActionsMixin
from apps.inventory.models import Bin, Item, ItemStock, Lot, StockMovement, Warehouse
from apps.inventory.models.items import StockPolicy, SupplyPolicy
from apps.inventory.models.stock import MovementType
from apps.inventory.selectors import BELOW_REORDER_POINT, BELOW_SAFETY_STOCK
from apps.inventory.services import stock as services
from apps.inventory.services.classification import effective_count_days, effective_policy
from apps.inventory.services.valuation import valuation

VIEW_STOCK = "inventory.view_itemstock"
VIEW_MOVEMENTS = "inventory.view_stockmovement"


# Lecture


class LotQuantitySerializer(serializers.Serializer):
    lot = serializers.UUIDField(source="lot_id")
    number = serializers.CharField(source="lot.number")
    expires_on = serializers.DateField(source="lot.expires_on", allow_null=True)
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3)
    expired = serializers.SerializerMethodField()

    def get_expired(self, row) -> bool:
        return row.lot.is_expired()


class ItemStockSerializer(serializers.ModelSerializer):
    item_code = serializers.CharField(source="item.code", read_only=True)
    item_name = serializers.CharField(source="item.name", read_only=True)
    stock_unit = serializers.CharField(source="item.stock_unit.code", read_only=True)
    tracking = serializers.CharField(source="item.tracking", read_only=True)
    warehouse_code = serializers.CharField(source="warehouse.code", read_only=True)
    site = serializers.UUIDField(source="warehouse.site_id", read_only=True)
    default_bin_code = serializers.CharField(
        source="default_bin.code", read_only=True, allow_null=True
    )
    qty_available = serializers.DecimalField(max_digits=14, decimal_places=3, read_only=True)
    value = serializers.DecimalField(max_digits=16, decimal_places=3, read_only=True)
    lots = serializers.SerializerMethodField()
    next_count_on = serializers.SerializerMethodField()
    supply_policy = serializers.SerializerMethodField()
    reorder_point = serializers.SerializerMethodField()
    safety_stock = serializers.SerializerMethodField()
    below_reorder_point = serializers.SerializerMethodField()
    below_safety_stock = serializers.SerializerMethodField()

    class Meta:
        model = ItemStock
        fields = [
            "id",
            "item",
            "item_code",
            "item_name",
            "stock_unit",
            "tracking",
            "warehouse",
            "warehouse_code",
            "site",
            "default_bin",
            "default_bin_code",
            "qty_on_hand",
            "qty_reserved",
            "qty_available",
            "qty_on_order",
            "qty_in_repair",
            "average_cost",
            "value",
            "last_movement_at",
            "last_issue_at",
            "last_counted_on",
            "next_count_on",
            "supply_policy",
            "reorder_point",
            "safety_stock",
            "below_reorder_point",
            "below_safety_stock",
            "lots",
        ]
        read_only_fields = [field for field in fields if field != "default_bin"]

    @extend_schema_field(serializers.DateField(allow_null=True))
    def get_next_count_on(self, line) -> str | None:
        """Prochain comptage : dernier comptage + fréquence choisie ou proposée (lot 11.2)."""
        if line.last_counted_on is None:
            return None
        return (line.last_counted_on + timedelta(days=effective_count_days(line.item))).isoformat()

    @extend_schema_field(serializers.ChoiceField(choices=SupplyPolicy.choices))
    def get_supply_policy(self, line) -> str:
        """Politique de l'article : choisie, sinon proposée (lot 11.1)."""
        return effective_policy(line.item)

    @extend_schema_field(serializers.DecimalField(max_digits=14, decimal_places=3, allow_null=True))
    def get_reorder_point(self, line):
        policy = _thresholds(line)
        return (
            None
            if policy is None or policy.reorder_point is None
            else f"{policy.reorder_point:.3f}"
        )

    @extend_schema_field(serializers.DecimalField(max_digits=14, decimal_places=3, allow_null=True))
    def get_safety_stock(self, line):
        policy = _thresholds(line)
        return (
            None if policy is None or policy.safety_stock is None else f"{policy.safety_stock:.3f}"
        )

    def get_below_reorder_point(self, line) -> bool:
        """Disponible + en commande sous le point de commande appliqué, comme la règle 9 (une
        commande en route compte : retour du 2026-11-16)."""
        policy = _thresholds(line)
        return bool(
            policy is not None
            and policy.reorder_point is not None
            and line.qty_available + line.qty_on_order < policy.reorder_point
        )

    def get_below_safety_stock(self, line) -> bool:
        policy = _thresholds(line)
        return bool(
            policy is not None and policy.safety_stock and line.qty_available < policy.safety_stock
        )

    @extend_schema_field(LotQuantitySerializer(many=True))
    def get_lots(self, line) -> list[dict]:
        rows = [row for row in line.lots.all() if row.quantity > 0]
        return LotQuantitySerializer(rows, many=True).data

    def get_fields(self):
        fields = super().get_fields()
        if isinstance(self.instance, ItemStock):
            fields["default_bin"].queryset = Bin.objects.filter(warehouse=self.instance.warehouse)
        return fields


def _thresholds(line):
    try:
        return line.replenishment
    except ObjectDoesNotExist:
        return None


def _threshold(line, field: str) -> str | None:
    value = getattr(_thresholds(line), field, None)
    return None if value is None else f"{value:.3f}"


EFFECTIVE_POLICY = Coalesce(
    NullIf(F("item__supply_policy"), Value("")),
    NullIf(F("item__classification__proposed_policy"), Value("")),
    Case(
        When(item__stock_policy=StockPolicy.NON_STOCKED, then=Value(SupplyPolicy.ON_DEMAND)),
        default=Value(SupplyPolicy.REORDER_POINT),
    ),
    output_field=CharField(),
)


class StockFilter(django_filters.FilterSet):
    site = django_filters.UUIDFilter(field_name="warehouse__site")
    supply_policy = django_filters.ChoiceFilter(
        choices=SupplyPolicy.choices, method="filter_supply_policy", label="Politique"
    )
    below_reorder_point = django_filters.BooleanFilter(
        method="filter_below_reorder_point", label="Sous le point de commande"
    )
    below_safety_stock = django_filters.BooleanFilter(
        method="filter_below_safety_stock", label="Sous le stock de sécurité"
    )
    category = django_filters.UUIDFilter(method="filter_category", label="Famille ou sous-famille")
    in_stock = django_filters.BooleanFilter(method="filter_in_stock", label="En stock seulement")

    class Meta:
        model = ItemStock
        fields = ["warehouse", "item"]

    def filter_category(self, queryset, name, value):
        return queryset.filter(Q(item__category_id=value) | Q(item__category__parent_id=value))

    def filter_in_stock(self, queryset, name, value):
        return queryset.filter(qty_on_hand__gt=0) if value else queryset

    def filter_supply_policy(self, queryset, name, value):
        return queryset.annotate(effective_policy=EFFECTIVE_POLICY).filter(effective_policy=value)

    def filter_below_reorder_point(self, queryset, name, value):
        below = BELOW_REORDER_POINT
        return queryset.filter(below) if value else queryset.exclude(below)

    def filter_below_safety_stock(self, queryset, name, value):
        below = BELOW_SAFETY_STOCK
        return queryset.filter(below) if value else queryset.exclude(below)


class MovementTotalsSerializer(serializers.Serializer):
    entries = serializers.DecimalField(max_digits=20, decimal_places=3)
    exits = serializers.DecimalField(max_digits=20, decimal_places=3)
    adjustments = serializers.DecimalField(max_digits=20, decimal_places=3)


class BalancePointSerializer(serializers.Serializer):
    at = serializers.DateTimeField()
    qty_after = serializers.DecimalField(max_digits=16, decimal_places=3)


class BalanceSeriesSerializer(serializers.Serializer):
    warehouse = serializers.UUIDField()
    warehouse_code = serializers.CharField()
    points = BalancePointSerializer(many=True)


class ItemMovementSummarySerializer(serializers.Serializer):
    totals = MovementTotalsSerializer()
    series = BalanceSeriesSerializer(many=True)


class StockSummarySerializer(serializers.Serializer):
    value = serializers.DecimalField(max_digits=16, decimal_places=3)
    below_safety = serializers.IntegerField()
    below_reorder = serializers.IntegerField()
    expiring = serializers.IntegerField()


class StockViewSet(ReplenishmentActionsMixin, SiteScopedViewSet):
    """Soldes par article et par magasin, dans les sites lisibles."""

    condition_schema = "stock"

    queryset = ItemStock.objects.select_related(
        "item__stock_unit", "item__classification", "warehouse", "default_bin", "replenishment"
    ).prefetch_related("lots__lot")
    serializer_class = ItemStockSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]
    site_id_lookup = "warehouse__site_id"
    organisation_lookup = "warehouse__site__organisation"
    permission_map = {
        "list": VIEW_STOCK,
        "retrieve": VIEW_STOCK,
        "partial_update": "inventory.change_warehouse",
        "count_due": "inventory.view_stockcount",
        "summary": VIEW_STOCK,
        **ReplenishmentActionsMixin.PERMISSIONS,
    }
    filterset_class = StockFilter
    search_fields = ["item__code", "item__name"]
    ordering_fields = ["item__code", "qty_on_hand", "average_cost"]
    ordering = ["item__code", "warehouse__code"]

    def perform_update(self, serializer):
        line = serializer.instance
        line.default_bin = serializer.validated_data.get("default_bin", line.default_bin)
        line.save(update_fields=["default_bin", "updated_at"])

    @extend_schema(
        parameters=[OpenApiParameter("warehouse", OpenApiTypes.UUID, required=False)],
        responses=CountDueSerializer(many=True),
    )
    @action(detail=False, methods=["get"], url_path="count-due", pagination_class=None)
    def count_due(self, request):
        """Lignes à compter (inventaire tournant) par magasin et par classe d'importance."""
        rows = count_due(request.user, request.query_params.get("warehouse") or None)
        return Response(CountDueSerializer(rows, many=True).data)

    @extend_schema(
        parameters=[
            OpenApiParameter("site", OpenApiTypes.UUID, required=False),
            OpenApiParameter("where", OpenApiTypes.STR, required=False),
            OpenApiParameter("in_stock", OpenApiTypes.BOOL, required=False),
            OpenApiParameter("search", OpenApiTypes.STR, required=False),
        ],
        responses=StockSummarySerializer,
    )
    @action(detail=False, methods=["get"], pagination_class=None)
    def summary(self, request):
        """Tuiles de la liste (bloc 5.1, E64) : valeur, lignes sous les seuils, lots qui
        périment ; mêmes filtres que la liste."""
        from apps.inventory.conditions_stock import expiring_q

        rows = self.filter_queryset(self.get_queryset()).order_by()
        value = rows.aggregate(
            total=Sum(
                F("qty_on_hand") * F("average_cost"),
                output_field=DecimalField(max_digits=20, decimal_places=6),
            )
        )["total"]
        body = {
            "value": value or 0,
            "below_safety": rows.filter(BELOW_SAFETY_STOCK).count(),
            "below_reorder": rows.filter(BELOW_REORDER_POINT).count(),
            "expiring": rows.filter(expiring_q(timezone.localdate())).distinct().count(),
        }
        return Response(StockSummarySerializer(body).data)


class StockMovementSerializer(serializers.ModelSerializer):
    item = serializers.UUIDField(source="item_stock.item_id", read_only=True)
    item_code = serializers.CharField(source="item_stock.item.code", read_only=True)
    item_name = serializers.CharField(source="item_stock.item.name", read_only=True)
    warehouse = serializers.UUIDField(source="item_stock.warehouse_id", read_only=True)
    warehouse_code = serializers.CharField(source="item_stock.warehouse.code", read_only=True)
    work_order_code = serializers.CharField(
        source="work_order.code", read_only=True, allow_null=True
    )
    asset_code = serializers.CharField(source="asset.code", read_only=True, allow_null=True)
    cost_center_code = serializers.CharField(
        source="cost_center.code", read_only=True, allow_null=True
    )
    lot_number = serializers.CharField(source="lot.number", read_only=True, allow_null=True)
    serial_numbers = serializers.SerializerMethodField()
    reason_label = serializers.CharField(source="reason.label_fr", read_only=True, allow_null=True)
    performed_by_name = serializers.CharField(
        source="performed_by.full_name", read_only=True, allow_null=True
    )

    class Meta:
        model = StockMovement
        fields = [
            "id",
            "movement_type",
            "item",
            "item_code",
            "item_name",
            "warehouse",
            "warehouse_code",
            "quantity",
            "unit_cost",
            "total_cost",
            "qty_after",
            "average_cost_after",
            "work_order",
            "work_order_code",
            "work_order_part",
            "asset",
            "asset_code",
            "cost_center",
            "cost_center_code",
            "lot",
            "lot_number",
            "serial_numbers",
            "transfer_group",
            "reason",
            "reason_label",
            "comment",
            "performed_by_name",
            "performed_at",
        ]
        read_only_fields = fields

    def get_serial_numbers(self, movement) -> list[str]:
        """N° des unités du mouvement (lot 20.1)."""
        return sorted(unit.serial_number for unit in movement.serial_units.all())


class MovementFilter(django_filters.FilterSet):
    item = django_filters.UUIDFilter(field_name="item_stock__item")
    warehouse = django_filters.UUIDFilter(field_name="item_stock__warehouse")
    site = django_filters.UUIDFilter(field_name="item_stock__warehouse__site")
    date_from = django_filters.DateFilter(field_name="performed_at", lookup_expr="date__gte")
    date_to = django_filters.DateFilter(field_name="performed_at", lookup_expr="date__lte")

    class Meta:
        model = StockMovement
        fields = ["movement_type", "work_order"]


# Écriture


class _MovementInput(serializers.Serializer):
    item = serializers.PrimaryKeyRelatedField(queryset=Item.objects.none())
    warehouse = serializers.PrimaryKeyRelatedField(queryset=Warehouse.objects.none())
    lot = serializers.PrimaryKeyRelatedField(
        queryset=Lot.objects.none(), required=False, allow_null=True
    )
    comment = serializers.CharField(required=False, allow_blank=True, max_length=250)
    # Lot 20.1 (E74) : n° des unités qui entrent, unités qui sortent.
    serial_numbers = serializers.ListField(
        child=serializers.CharField(max_length=60), required=False, allow_empty=True
    )
    serial_units = serializers.ListField(
        child=serializers.UUIDField(), required=False, allow_empty=True
    )

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        user = getattr(request, "user", None)
        organisation_id = getattr(user, "organisation_id", None)
        if user is None or not getattr(user, "is_authenticated", False):
            return fields  # génération du schéma
        warehouses = scope_queryset(
            Warehouse.objects.filter(is_active=True), user, "inventory.view_warehouse"
        )
        for name in ("warehouse", "target"):
            if name in fields:
                fields[name].queryset = warehouses
        fields["item"].queryset = Item.objects.filter(organisation_id=organisation_id)
        fields["lot"].queryset = Lot.objects.filter(item__organisation_id=organisation_id)
        if "cost_center" in fields:
            fields["cost_center"].queryset = CostCenter.objects.filter(
                site__organisation_id=organisation_id, is_active=True
            )
        if "work_order" in fields:
            from apps.work.models import WorkOrder

            fields["work_order"].queryset = scope_queryset(
                WorkOrder.objects.all(), user, "work.view_workorder"
            )
        if "reason" in fields:
            fields["reason"].queryset = LookupValue.objects.filter(
                organisation_id=organisation_id, domain="scrap_reason"
            )
        return fields


QTY = {"max_digits": 14, "decimal_places": 3}


class ReceiveSerializer(_MovementInput):
    quantity = serializers.DecimalField(**QTY)
    unit_cost = serializers.DecimalField(max_digits=16, decimal_places=4, min_value=0)
    lot_number = serializers.CharField(required=False, allow_blank=True, max_length=60)
    expires_on = serializers.DateField(required=False, allow_null=True)


class IssueSerializer(_MovementInput):
    quantity = serializers.DecimalField(**QTY)
    work_order = serializers.PrimaryKeyRelatedField(
        queryset=Item.objects.none(), required=False, allow_null=True
    )
    cost_center = serializers.PrimaryKeyRelatedField(
        queryset=CostCenter.objects.none(), required=False, allow_null=True
    )


class ReturnSerializer(IssueSerializer):
    unit_cost = serializers.DecimalField(
        max_digits=16, decimal_places=4, min_value=0, required=False, allow_null=True
    )


class TransferSerializer(_MovementInput):
    target = serializers.PrimaryKeyRelatedField(queryset=Warehouse.objects.none())
    quantity = serializers.DecimalField(**QTY)


class AdjustSerializer(_MovementInput):
    delta = serializers.DecimalField(**QTY)


class ScrapSerializer(_MovementInput):
    quantity = serializers.DecimalField(**QTY)
    reason = serializers.PrimaryKeyRelatedField(
        queryset=LookupValue.objects.none(), allow_null=True
    )


class IssueResultSerializer(serializers.Serializer):
    movements = StockMovementSerializer(many=True)
    served = serializers.DecimalField(**QTY)
    shortfall = serializers.DecimalField(**QTY)


def _as_list(result) -> list:
    if isinstance(result, tuple):
        out, arrival = result
        return [
            *(out if isinstance(out, list) else [out]),
            *(arrival if isinstance(arrival, list) else [arrival]),
        ]
    return result if isinstance(result, list) else [result]


class StockMovementViewSet(SiteScopedViewSet):
    """Journal des mouvements (lecture seule) et opérations de stock."""

    queryset = StockMovement.objects.select_related(
        "item_stock__item",
        "item_stock__warehouse",
        "work_order",
        "asset",
        "cost_center",
        "lot",
        "reason",
        "performed_by",
    ).prefetch_related("serial_units")
    serializer_class = StockMovementSerializer
    http_method_names = ["get", "post", "head", "options"]
    site_id_lookup = "item_stock__warehouse__site_id"
    organisation_lookup = "item_stock__warehouse__site__organisation"
    permission_map = {
        "list": VIEW_MOVEMENTS,
        "retrieve": VIEW_MOVEMENTS,
        "receive": VIEW_MOVEMENTS,
        "issue": VIEW_MOVEMENTS,
        "return_": VIEW_MOVEMENTS,
        "transfer": VIEW_MOVEMENTS,
        "adjust": VIEW_MOVEMENTS,
        "scrap": VIEW_MOVEMENTS,
        "item_summary": VIEW_MOVEMENTS,
    }
    filterset_class = MovementFilter
    search_fields = ["item_stock__item__code", "item_stock__item__name", "comment"]
    ordering_fields = ["performed_at"]
    ordering = ["-performed_at", "-created_at"]

    @extend_schema(
        parameters=[
            OpenApiParameter("item", OpenApiTypes.UUID, required=True),
            OpenApiParameter("warehouse", OpenApiTypes.UUID, required=False),
            OpenApiParameter("date_from", OpenApiTypes.DATE, required=False),
            OpenApiParameter("date_to", OpenApiTypes.DATE, required=False),
        ],
        responses=ItemMovementSummarySerializer,
    )
    @action(detail=False, methods=["get"], url_path="item-summary", pagination_class=None)
    def item_summary(self, request):
        """Onglet « Mouvements » d'une pièce (bloc 5.2, E65) : entrées, sorties et ajustements de
        la période, et solde après chaque mouvement, par magasin (au plus 500 points chacun)."""
        if not request.query_params.get("item"):
            raise ValidationError({"item": [_("Article obligatoire.")]})
        rows = self.filter_queryset(self.get_queryset()).order_by("performed_at", "created_at")
        moves = rows.exclude(movement_type=MovementType.ADJUSTMENT)
        decimal = DecimalField(max_digits=20, decimal_places=3)

        def total(queryset):
            return queryset.aggregate(
                value=Coalesce(Sum("quantity"), Value(0), output_field=decimal)
            )["value"]

        totals = {
            "entries": total(moves.filter(quantity__gt=0)),
            "exits": -total(moves.filter(quantity__lt=0)),
            "adjustments": total(rows.filter(movement_type=MovementType.ADJUSTMENT)),
        }
        series: dict = {}
        for row in rows.values(
            "item_stock__warehouse_id",
            "item_stock__warehouse__code",
            "performed_at",
            "qty_after",
        ):
            key = row["item_stock__warehouse_id"]
            entry = series.setdefault(
                key,
                {
                    "warehouse": key,
                    "warehouse_code": row["item_stock__warehouse__code"],
                    "points": [],
                },
            )
            entry["points"].append({"at": row["performed_at"], "qty_after": row["qty_after"]})
        for entry in series.values():
            entry["points"] = entry["points"][-500:]
        body = {
            "totals": totals,
            "series": sorted(series.values(), key=lambda entry: entry["warehouse_code"]),
        }
        return Response(ItemMovementSummarySerializer(body).data)

    def create(self, request, *args, **kwargs):  # pas de création directe
        raise PermissionDenied

    def _payload(self, serializer_class):
        payload = serializer_class(data=self.request.data, context={"request": self.request})
        payload.is_valid(raise_exception=True)
        return payload.validated_data

    def _require(self, perm: str, warehouse) -> None:
        if not has_site_perm(self.request.user, perm, warehouse.site_id):
            raise PermissionDenied

    @extend_schema(request=ReceiveSerializer, responses={201: StockMovementSerializer})
    @action(detail=False, methods=["post"])
    def receive(self, request):
        data = self._payload(ReceiveSerializer)
        self._require("inventory.receive_stock", data["warehouse"])
        movement = services.receive(
            data["item"],
            data["warehouse"],
            data["quantity"],
            data["unit_cost"],
            user=request.user,
            lot_number=data.get("lot_number", ""),
            expires_on=data.get("expires_on"),
            comment=data.get("comment", ""),
            serial_numbers=data.get("serial_numbers") or None,
        )
        return Response(StockMovementSerializer(movement).data, status=status.HTTP_201_CREATED)

    def _imputation(self, data):
        """Droit et imputation d'une sortie ou d'un retour : centre de coût (droit de sortie du
        magasin) ou OT et sa machine (droit de sortie, ou exécution de l'OT)."""
        from apps.work.permissions import can_execute

        warehouse = data["warehouse"]
        work_order = data.get("work_order")
        cost_center = data.get("cost_center")
        user = self.request.user
        allowed = has_site_perm(user, "inventory.issue_stock", warehouse.site_id)
        if work_order is not None and cost_center is None and not allowed:
            allowed = can_execute(user, work_order)
        if not allowed:
            raise PermissionDenied
        asset = work_order.asset if work_order is not None else None
        return {"work_order": work_order, "asset": asset, "cost_center": cost_center}

    def _part_for(self, work_order, item, warehouse, *, create: bool):
        """Pièce de l'OT pour cet article (règle 8 : la sortie se voit et se coûte sur l'OT)."""
        from apps.work.models import WorkOrderPart
        from apps.work.services import resources

        part = work_order.parts.filter(item=item).order_by("created_at").first()
        if part is None and create:
            part = resources.save_part(
                WorkOrderPart(
                    work_order=work_order, item=item, quantity_planned=0, warehouse=warehouse
                ),
                user=self.request.user,
            )
        return part

    @extend_schema(request=IssueSerializer, responses=IssueResultSerializer)
    @action(detail=False, methods=["post"])
    def issue(self, request):
        from apps.work.services import parts_stock

        data = self._payload(IssueSerializer)
        links = self._imputation(data)
        if links["work_order"] is not None and links["cost_center"] is None:
            part = self._part_for(links["work_order"], data["item"], data["warehouse"], create=True)
            result = parts_stock.issue_part(
                part,
                user=request.user,
                quantity=data["quantity"],
                warehouse=data["warehouse"],
                lot=data.get("lot"),
            )
            return Response(
                IssueResultSerializer(
                    {
                        "movements": result.movements,
                        "served": result.served,
                        "shortfall": result.shortfall,
                    }
                ).data
            )
        result = services.issue(
            data["item"],
            data["warehouse"],
            data["quantity"],
            user=request.user,
            lot=data.get("lot"),
            comment=data.get("comment", ""),
            **links,
        )
        return Response(
            IssueResultSerializer(
                {
                    "movements": result.movements,
                    "served": result.served,
                    "shortfall": result.shortfall,
                }
            ).data
        )

    @extend_schema(request=ReturnSerializer, responses={201: StockMovementSerializer})
    @action(detail=False, methods=["post"], url_path="return", url_name="return")
    def return_(self, request):
        from apps.work.services import parts_stock

        data = self._payload(ReturnSerializer)
        links = self._imputation(data)
        if links["work_order"] is not None and links["cost_center"] is None:
            part = self._part_for(
                links["work_order"], data["item"], data["warehouse"], create=False
            )
            if part is None:
                raise serializers.ValidationError(
                    {"work_order": [_("Aucune pièce de cet article sur cet OT.")]}
                )
            movement = parts_stock.return_part(
                part, user=request.user, quantity=data["quantity"], lot=data.get("lot")
            )
            return Response(StockMovementSerializer(movement).data, status=status.HTTP_201_CREATED)
        line = services.line_for(data["item"], data["warehouse"])
        unit_cost = data.get("unit_cost")
        movement = services.return_to_stock(
            data["item"],
            data["warehouse"],
            data["quantity"],
            line.average_cost if unit_cost is None else unit_cost,
            user=request.user,
            lot=data.get("lot"),
            comment=data.get("comment", ""),
            serial_units=data.get("serial_units") or None,
            **links,
        )
        return Response(StockMovementSerializer(movement).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=TransferSerializer, responses={201: StockMovementSerializer(many=True)})
    @action(detail=False, methods=["post"])
    def transfer(self, request):
        data = self._payload(TransferSerializer)
        self._require("inventory.transfer_stock", data["warehouse"])
        self._require("inventory.transfer_stock", data["target"])
        result = services.transfer(
            data["item"],
            data["warehouse"],
            data["target"],
            data["quantity"],
            user=request.user,
            lot=data.get("lot"),
            serial_units=data.get("serial_units") or None,
        )
        return Response(
            StockMovementSerializer(_as_list(result), many=True).data,
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(request=AdjustSerializer, responses={201: StockMovementSerializer(many=True)})
    @action(detail=False, methods=["post"])
    def adjust(self, request):
        data = self._payload(AdjustSerializer)
        self._require("inventory.adjust_stock", data["warehouse"])
        result = services.adjust(
            data["item"],
            data["warehouse"],
            data["delta"],
            user=request.user,
            comment=data.get("comment", ""),
            lot=data.get("lot"),
            serial_units=data.get("serial_units") or None,
            serial_numbers=data.get("serial_numbers") or None,
        )
        return Response(
            StockMovementSerializer(_as_list(result), many=True).data,
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(request=ScrapSerializer, responses={201: StockMovementSerializer(many=True)})
    @action(detail=False, methods=["post"])
    def scrap(self, request):
        data = self._payload(ScrapSerializer)
        self._require("inventory.adjust_stock", data["warehouse"])
        result = services.scrap(
            data["item"],
            data["warehouse"],
            data["quantity"],
            user=request.user,
            reason=data.get("reason"),
            lot=data.get("lot"),
            comment=data.get("comment", ""),
            serial_units=data.get("serial_units") or None,
        )
        return Response(
            StockMovementSerializer(_as_list(result), many=True).data,
            status=status.HTTP_201_CREATED,
        )


# Lots


class LotSerializer(serializers.ModelSerializer):
    item_code = serializers.CharField(source="item.code", read_only=True)
    item_name = serializers.CharField(source="item.name", read_only=True)
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3, read_only=True)
    expired = serializers.SerializerMethodField()

    class Meta:
        model = Lot
        fields = [
            "id",
            "item",
            "item_code",
            "item_name",
            "number",
            "expires_on",
            "received_on",
            "quantity",
            "expired",
        ]
        read_only_fields = fields

    def get_expired(self, lot) -> bool:
        return lot.is_expired()


class LotFilter(django_filters.FilterSet):
    warehouse = django_filters.UUIDFilter(
        field_name="stock_lines__item_stock__warehouse", distinct=True
    )
    expiring_within = django_filters.NumberFilter(
        method="filter_expiring", label="Périment sous N jours"
    )
    expired = django_filters.BooleanFilter(method="filter_expired")

    class Meta:
        model = Lot
        fields = ["item"]

    def filter_expiring(self, queryset, name, value):
        today = timezone.localdate()
        return queryset.filter(
            expires_on__gte=today, expires_on__lte=today + timezone.timedelta(days=int(value))
        )

    def filter_expired(self, queryset, name, value):
        today = timezone.localdate()
        return (
            queryset.filter(expires_on__lt=today)
            if value
            else queryset.exclude(expires_on__lt=today)
        )


class LotViewSet(OrganisationScopedViewSet):
    """Lots en stock (quantité totale > 0) des articles de l'organisation."""

    serializer_class = LotSerializer
    http_method_names = ["get", "head", "options"]
    organisation_lookup = "item__organisation"
    permission_map = {"list": "inventory.view_lot", "retrieve": "inventory.view_lot"}
    filterset_class = LotFilter
    search_fields = ["number", "item__code", "item__name"]
    ordering = ["expires_on", "number"]

    def get_queryset(self):
        from django.db.models import Sum

        return (
            super()
            .get_queryset()
            .select_related("item")
            .annotate(quantity=Sum("stock_lines__quantity"))
            .filter(quantity__gt=0)
        )

    queryset = Lot.objects.all()


# Valeur du stock


class ValuationRowSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    name = serializers.CharField()
    value = serializers.DecimalField(max_digits=18, decimal_places=3)
    exclusive_value = serializers.DecimalField(max_digits=18, decimal_places=3, required=False)
    shared_value = serializers.DecimalField(max_digits=18, decimal_places=3, required=False)


class ValuationView(APIView):
    """Valeur du stock au CUMP par famille, magasin ou machine (sites lisibles)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter("by", str, enum=["category", "warehouse", "machine"]),
            OpenApiParameter("site", OpenApiTypes.UUID),
        ],
        responses=ValuationRowSerializer(many=True),
    )
    def get(self, request):
        sites = writable_sites(request.user, VIEW_STOCK)
        site = request.query_params.get("site")
        if site:
            sites = sites.filter(pk=site) if _uuid(site) else sites.none()
        if not sites.exists():
            raise PermissionDenied
        by = request.query_params.get("by", "category")
        if by not in {"category", "warehouse", "machine"}:
            raise serializers.ValidationError({"by": [_("Choix inconnu.")]})
        rows = valuation(list(sites.values_list("pk", flat=True)), by)
        return Response(ValuationRowSerializer(rows, many=True).data)


def _uuid(value: str) -> bool:
    from uuid import UUID

    try:
        UUID(value)
    except ValueError:
        return False
    return True
