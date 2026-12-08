"""Inventaires (lot 11.2, E41) : lancer, compter à l'aveugle, terminer, valider les écarts.

La quantité attendue, l'écart et sa valeur ne sortent que pour qui peut valider
(`inventory.validate_stockcount` sur le site du magasin) : sinon ils valent `null`."""

import django_filters
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_field
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.core.api.base import SiteScopedViewSet, scope_queryset
from apps.core.rbac import has_site_perm
from apps.inventory.models import CountMode, StockCount, StockCountLine, Warehouse
from apps.inventory.services import counts as services

VIEW = "inventory.view_stockcount"
ADD = "inventory.add_stockcount"
CHANGE = "inventory.change_stockcount"
VALIDATE = "inventory.validate_stockcount"
QTY = {"max_digits": 14, "decimal_places": 3}
MONEY = {"max_digits": 16, "decimal_places": 3}
PREVIEW_SIZE = 20


def _can_validate(context, count: StockCount) -> bool:
    cache = context.setdefault("_can_validate", {})
    site_id = count.warehouse.site_id
    if site_id not in cache:
        request = context.get("request")
        cache[site_id] = bool(request) and has_site_perm(request.user, VALIDATE, site_id)
    return cache[site_id]


class StockCountLineSerializer(serializers.ModelSerializer):
    item = serializers.UUIDField(source="item_stock.item_id", read_only=True)
    item_code = serializers.CharField(source="item_stock.item.code", read_only=True)
    item_name = serializers.CharField(source="item_stock.item.name", read_only=True)
    stock_unit = serializers.CharField(source="item_stock.item.stock_unit.code", read_only=True)
    bin_code = serializers.CharField(
        source="item_stock.default_bin.code", read_only=True, default=None, allow_null=True
    )
    lot_number = serializers.CharField(
        source="lot.number", read_only=True, default=None, allow_null=True
    )
    lot_expires_on = serializers.DateField(
        source="lot.expires_on", read_only=True, default=None, allow_null=True
    )
    counted_by_name = serializers.CharField(
        source="counted_by.full_name", read_only=True, default=None, allow_null=True
    )
    expected_qty = serializers.SerializerMethodField()
    variance = serializers.SerializerMethodField()
    variance_value = serializers.SerializerMethodField()
    # Lot 20.1 (E74) : article sérialisé, compté par la liste de ses n°.
    tracking = serializers.CharField(source="item_stock.item.tracking", read_only=True)
    counted_serials = serializers.ListField(
        child=serializers.CharField(), read_only=True, allow_null=True
    )
    expected_serials = serializers.SerializerMethodField()

    class Meta:
        model = StockCountLine
        fields = [
            "id",
            "item",
            "item_code",
            "item_name",
            "stock_unit",
            "bin_code",
            "lot",
            "lot_number",
            "lot_expires_on",
            "counted_qty",
            "tracking",
            "counted_serials",
            "expected_serials",
            "counted_by_name",
            "counted_at",
            "expected_qty",
            "variance",
            "variance_value",
            "adjustment",
        ]
        read_only_fields = fields

    def _visible(self, line, field: str):
        if not _can_validate(self.context, line.stock_count):
            return None
        value = getattr(line, field)
        return None if value is None else f"{value:.3f}"

    @extend_schema_field(serializers.ListField(child=serializers.CharField(), allow_null=True))
    def get_expected_serials(self, line):
        """N° attendus : cachés comme l'attendu (comptage à l'aveugle)."""
        if not _can_validate(self.context, line.stock_count):
            return None
        return line.expected_serials

    @extend_schema_field(serializers.DecimalField(allow_null=True, **QTY))
    def get_expected_qty(self, line):
        return self._visible(line, "expected_qty")

    @extend_schema_field(serializers.DecimalField(allow_null=True, **QTY))
    def get_variance(self, line):
        return self._visible(line, "variance")

    @extend_schema_field(serializers.DecimalField(allow_null=True, **MONEY))
    def get_variance_value(self, line):
        return self._visible(line, "variance_value")


class StockCountSerializer(serializers.ModelSerializer):
    warehouse_code = serializers.CharField(source="warehouse.code", read_only=True)
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True)
    site = serializers.UUIDField(source="warehouse.site_id", read_only=True)
    validated_by_name = serializers.CharField(
        source="validated_by.full_name", read_only=True, default=None, allow_null=True
    )
    created_by_name = serializers.CharField(
        source="created_by.full_name", read_only=True, default=None, allow_null=True
    )
    lines_count = serializers.IntegerField(read_only=True)
    counted_lines = serializers.IntegerField(read_only=True)
    variance_lines = serializers.SerializerMethodField()
    variance_value = serializers.SerializerMethodField()
    can_validate = serializers.SerializerMethodField()

    class Meta:
        model = StockCount
        fields = [
            "id",
            "code",
            "warehouse",
            "warehouse_code",
            "warehouse_name",
            "site",
            "mode",
            "status",
            "planned_on",
            "selection",
            "counted_at",
            "validated_by_name",
            "validated_at",
            "comment",
            "created_by_name",
            "created_at",
            "lines_count",
            "counted_lines",
            "variance_lines",
            "variance_value",
            "can_validate",
        ]
        read_only_fields = fields

    @extend_schema_field(serializers.IntegerField(allow_null=True))
    def get_variance_lines(self, count):
        return count.variance_lines if _can_validate(self.context, count) else None

    @extend_schema_field(serializers.DecimalField(allow_null=True, **MONEY))
    def get_variance_value(self, count):
        if not _can_validate(self.context, count):
            return None
        return f"{(count.variance_total or 0):.3f}"

    def get_can_validate(self, count) -> bool:
        return _can_validate(self.context, count)


class StockCountDetailSerializer(StockCountSerializer):
    lines = serializers.SerializerMethodField()

    class Meta(StockCountSerializer.Meta):
        fields = [*StockCountSerializer.Meta.fields, "lines"]
        read_only_fields = fields

    @extend_schema_field(StockCountLineSerializer(many=True))
    def get_lines(self, count):
        lines = count.lines.select_related(
            "item_stock__item__stock_unit", "item_stock__default_bin", "lot", "counted_by"
        )
        for line in lines:
            line.stock_count = count  # évite une requête par ligne
        return StockCountLineSerializer(lines, many=True, context=self.context).data


class SelectionSerializer(serializers.Serializer):
    items = serializers.ListField(child=serializers.UUIDField(), required=False)
    categories = serializers.ListField(child=serializers.UUIDField(), required=False)
    bins = serializers.ListField(child=serializers.UUIDField(), required=False)
    importance = serializers.ListField(
        child=serializers.ChoiceField(choices=["A", "B", "C"]), required=False
    )
    segments = serializers.ListField(child=serializers.CharField(max_length=8), required=False)
    fsn = serializers.ListField(
        child=serializers.ChoiceField(choices=["F", "S", "N"]), required=False
    )


class StockCountCreateSerializer(serializers.Serializer):
    warehouse = serializers.PrimaryKeyRelatedField(queryset=Warehouse.objects.none())
    mode = serializers.ChoiceField(choices=CountMode.choices)
    planned_on = serializers.DateField(required=False, allow_null=True)
    selection = SelectionSerializer(required=False)

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        if request is not None and getattr(request.user, "is_authenticated", False):
            fields["warehouse"].queryset = scope_queryset(
                Warehouse.objects.filter(is_active=True), request.user, ADD
            )
        return fields


class PreviewLineSerializer(serializers.Serializer):
    item = serializers.UUIDField()
    item_code = serializers.CharField()
    item_name = serializers.CharField()
    bin_code = serializers.CharField(allow_null=True)
    lot_number = serializers.CharField(allow_null=True)


class PreviewSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    lines = PreviewLineSerializer(many=True)


class CountInputSerializer(serializers.Serializer):
    counted_qty = serializers.DecimalField(min_value=0, required=False, allow_null=True, **QTY)
    counted_serials = serializers.ListField(
        child=serializers.CharField(max_length=60), required=False, allow_null=True
    )

    def validate(self, data):
        if data.get("counted_qty") is None and data.get("counted_serials") is None:
            raise serializers.ValidationError(
                {"counted_qty": ["Indiquez la quantité comptée ou les n° de série."]}
            )
        return data


class ValidateInputSerializer(serializers.Serializer):
    comment = serializers.CharField(required=False, allow_blank=True)


class StockCountFilter(django_filters.FilterSet):
    site = django_filters.UUIDFilter(field_name="warehouse__site")

    class Meta:
        model = StockCount
        fields = ["warehouse", "status", "mode"]


LINE = r"lines/(?P<line_id>[^/.]+)"
LINE_PARAM = OpenApiParameter("line_id", OpenApiTypes.UUID, OpenApiParameter.PATH)


class StockCountViewSet(SiteScopedViewSet):
    queryset = StockCount.objects.select_related(
        "warehouse__site", "validated_by", "created_by"
    ).annotate(
        lines_count=Count("lines", distinct=True),
        counted_lines=Count("lines", filter=Q(lines__counted_qty__isnull=False), distinct=True),
        variance_lines=Count(
            "lines", filter=Q(lines__variance__isnull=False) & ~Q(lines__variance=0), distinct=True
        ),
        variance_total=Sum("lines__variance_value"),
    )
    serializer_class = StockCountSerializer
    http_method_names = ["get", "post", "head", "options"]
    site_id_lookup = "warehouse__site_id"
    organisation_lookup = "warehouse__site__organisation"
    permission_map = {
        "list": VIEW,
        "retrieve": VIEW,
        "create": ADD,
        "preview": ADD,
        "count": VIEW,
        "finish": VIEW,
        "recount": VIEW,
        "validate": VIEW,
        "cancel": VIEW,
    }
    filterset_class = StockCountFilter
    search_fields = ["code"]
    ordering_fields = ["created_at", "planned_on", "code"]
    ordering = ["-created_at"]

    def get_serializer_class(self):
        return StockCountDetailSerializer if self.action != "list" else StockCountSerializer

    def _require(self, count: StockCount, *perms: str) -> None:
        if not any(
            has_site_perm(self.request.user, perm, count.warehouse.site_id) for perm in perms
        ):
            raise PermissionDenied

    def _detail(self, count: StockCount, code=status.HTTP_200_OK) -> Response:
        fresh = self.get_queryset().get(pk=count.pk)
        return Response(self.get_serializer(fresh).data, status=code)

    def _creation_payload(self):
        payload = StockCountCreateSerializer(
            data=self.request.data, context={"request": self.request}
        )
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        selection = {
            key: [str(value) for value in values]
            for key, values in (data.get("selection") or {}).items()
        }
        return data, selection

    @extend_schema(request=StockCountCreateSerializer, responses={201: StockCountDetailSerializer})
    def create(self, request, *args, **kwargs):
        data, selection = self._creation_payload()
        count = services.create_count(
            data["warehouse"],
            user=request.user,
            mode=data["mode"],
            planned_on=data.get("planned_on"),
            selection=selection,
        )
        return self._detail(count, status.HTTP_201_CREATED)

    @extend_schema(request=StockCountCreateSerializer, responses=PreviewSerializer)
    @action(detail=False, methods=["post"])
    def preview(self, request):
        data, selection = self._creation_payload()
        _selection, lines = services.plan_lines(
            data["warehouse"], mode=data["mode"], selection=selection
        )
        rows = [
            {
                "item": line.item_id,
                "item_code": line.item.code,
                "item_name": line.item.name,
                "bin_code": line.default_bin.code if line.default_bin_id else None,
                "lot_number": lot.number if lot is not None else None,
            }
            for line, lot in lines[:PREVIEW_SIZE]
        ]
        return Response(PreviewSerializer({"count": len(lines), "lines": rows}).data)

    def _line(self, count: StockCount, line_id) -> StockCountLine:
        return get_object_or_404(StockCountLine, pk=line_id, stock_count=count)

    @extend_schema(
        request=CountInputSerializer, responses=StockCountLineSerializer, parameters=[LINE_PARAM]
    )
    @action(detail=True, methods=["post"], url_path=f"{LINE}/count")
    def count(self, request, pk=None, line_id=None):
        count = self.get_object()
        self._require(count, CHANGE)
        payload = CountInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        line = services.record(
            self._line(count, line_id),
            counted_qty=payload.validated_data.get("counted_qty"),
            counted_serials=payload.validated_data.get("counted_serials"),
            user=request.user,
        )
        line = StockCountLine.objects.select_related(
            "item_stock__item__stock_unit",
            "item_stock__default_bin",
            "lot",
            "counted_by",
            "stock_count__warehouse",
        ).get(pk=line.pk)
        return Response(StockCountLineSerializer(line, context={"request": request}).data)

    @extend_schema(request=None, responses=StockCountDetailSerializer)
    @action(detail=True, methods=["post"])
    def finish(self, request, pk=None):
        count = self.get_object()
        self._require(count, CHANGE)
        return self._detail(services.finish(count, user=request.user))

    @extend_schema(request=None, responses=StockCountDetailSerializer, parameters=[LINE_PARAM])
    @action(detail=True, methods=["post"], url_path=f"{LINE}/recount")
    def recount(self, request, pk=None, line_id=None):
        count = self.get_object()
        self._require(count, VALIDATE)
        return self._detail(services.recount(self._line(count, line_id), user=request.user))

    @extend_schema(request=ValidateInputSerializer, responses=StockCountDetailSerializer)
    @action(detail=True, methods=["post"])
    def validate(self, request, pk=None):
        count = self.get_object()
        self._require(count, VALIDATE)
        payload = ValidateInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        return self._detail(
            services.validate(
                count, user=request.user, comment=payload.validated_data.get("comment", "")
            )
        )

    @extend_schema(request=None, responses=StockCountDetailSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        count = self.get_object()
        self._require(count, CHANGE, VALIDATE)
        return self._detail(services.cancel(count, user=request.user))


# Lignes dues, par magasin et par classe d'importance


class CountDueSerializer(serializers.Serializer):
    warehouse = serializers.UUIDField()
    warehouse_code = serializers.CharField()
    warehouse_name = serializers.CharField()
    A = serializers.IntegerField()
    B = serializers.IntegerField()
    C = serializers.IntegerField()
    unclassified = serializers.IntegerField()
    total = serializers.IntegerField()


def count_due(user, warehouse_id=None) -> list[dict]:
    warehouses = scope_queryset(Warehouse.objects.filter(is_active=True), user, VIEW)
    if warehouse_id:
        warehouses = warehouses.filter(pk=warehouse_id)
    rows = []
    for warehouse in warehouses.order_by("site__code", "code"):
        row = {
            "warehouse": warehouse.pk,
            "warehouse_code": warehouse.code,
            "warehouse_name": warehouse.name,
            "A": 0,
            "B": 0,
            "C": 0,
            "unclassified": 0,
        }
        for line in services.due_lines(warehouse):
            classification = getattr(line.item, "classification", None)
            key = classification.importance if classification is not None else "unclassified"
            row[key] += 1
        row["total"] = row["A"] + row["B"] + row["C"] + row["unclassified"]
        rows.append(row)
    return rows
