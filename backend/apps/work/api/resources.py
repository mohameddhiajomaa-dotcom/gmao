from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _
from drf_spectacular.utils import extend_schema, extend_schema_field
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.core.models import Company, CostCenter, LookupValue
from apps.core.rbac import has_site_perm
from apps.inventory.models import Item, Lot, Reservation, Warehouse
from apps.purchasing import selectors as purchasing_selectors
from apps.purchasing.models import LineTracking, PurchaseRequest, PurchaseRequestStatus
from apps.purchasing.services import requests as purchase_requests
from apps.work.api.nested import WorkOrderChildViewSet
from apps.work.models import WorkOrderPart, WorkOrderService, WorkOrderTool
from apps.work.permissions import can_change, can_execute
from apps.work.services import parts_stock
from apps.work.services import resources as services


def _organisation_rows(serializer, queryset):
    work_order = serializer.context.get("work_order")
    if work_order is None:  # génération du schéma
        return queryset.none()
    return queryset.filter(organisation_id=work_order.organisation_id)


class PurchaseRequestRefSerializer(serializers.ModelSerializer):
    status = serializers.ChoiceField(choices=PurchaseRequestStatus.choices, read_only=True)

    class Meta:
        model = PurchaseRequest
        fields = ["id", "code", "status"]
        read_only_fields = fields


class RequestPurchaseSerializer(serializers.Serializer):
    quantity = serializers.DecimalField(
        max_digits=14, decimal_places=3, required=False, allow_null=True
    )


class SupplyRefSerializer(serializers.Serializer):
    """Commande qui sert la pièce : BC, statut de suivi, dates et retard (SPEC 11.6)."""

    order_id = serializers.UUIDField()
    order_code = serializers.CharField()
    tracking_status = serializers.ChoiceField(choices=LineTracking.choices, allow_blank=True)
    promised_on = serializers.DateField(allow_null=True)
    expected_on = serializers.DateField(allow_null=True)
    late_days = serializers.IntegerField()


class WorkOrderPartSerializer(serializers.ModelSerializer):
    item_code = serializers.CharField(source="item.code", read_only=True, allow_null=True)
    item_name = serializers.CharField(source="item.name", read_only=True, allow_null=True)
    unit_code = serializers.CharField(
        source="item.stock_unit.code", read_only=True, allow_null=True
    )
    warehouse_code = serializers.CharField(source="warehouse.code", read_only=True, allow_null=True)
    is_stocked = serializers.SerializerMethodField()
    qty_reserved = serializers.SerializerMethodField()
    qty_available = serializers.SerializerMethodField()
    purchase_request = serializers.SerializerMethodField()
    supply = serializers.SerializerMethodField()

    class Meta:
        model = WorkOrderPart
        fields = [
            "id",
            "item",
            "item_code",
            "item_name",
            "description",
            "quantity_planned",
            "quantity_used",
            "unit_cost",
            "cost",
            "unit_code",
            "warehouse",
            "warehouse_code",
            "is_stocked",
            "qty_reserved",
            "qty_available",
            "purchase_request",
            "supply",
        ]
        read_only_fields = ["id", "cost"]

    def get_fields(self):
        fields = super().get_fields()
        fields["item"].queryset = _organisation_rows(self, Item.objects.all())
        work_order = self.context.get("work_order")
        fields["warehouse"].queryset = (
            Warehouse.objects.filter(site_id=work_order.site_id, is_active=True)
            if work_order is not None
            else Warehouse.objects.none()
        )
        return fields

    def get_is_stocked(self, part) -> bool:
        return parts_stock.is_stocked(part)

    @extend_schema_field(serializers.DecimalField(max_digits=14, decimal_places=3))
    def get_qty_reserved(self, part):
        reservation = Reservation.objects.filter(work_order_part=part, status="ACTIVE").first()
        return f"{reservation.quantity:.3f}" if reservation else "0.000"

    @extend_schema_field(serializers.DecimalField(max_digits=14, decimal_places=3, allow_null=True))
    def get_qty_available(self, part):
        if not parts_stock.is_stocked(part):
            return None
        warehouse = parts_stock.source_warehouse(part)
        if warehouse is None:
            return None
        line = part.item.stock_lines.filter(warehouse=warehouse).first()
        return f"{line.qty_available:.3f}" if line else "0.000"

    @extend_schema_field(PurchaseRequestRefSerializer(allow_null=True))
    def get_purchase_request(self, part):
        request = purchase_requests.latest_for_part(part)
        return PurchaseRequestRefSerializer(request).data if request is not None else None

    @extend_schema_field(SupplyRefSerializer(allow_null=True))
    def get_supply(self, part):
        line = purchasing_selectors.supply_for_part(part)
        if line is None:
            return None
        return SupplyRefSerializer(
            {
                "order_id": line.purchase_order_id,
                "order_code": line.purchase_order.code,
                "tracking_status": line.tracking_status,
                "promised_on": line.promised_on,
                "expected_on": line.expected_on,
                "late_days": line.late_days,
            }
        ).data


def _lots(serializer):
    work_order = serializer.context.get("work_order")
    if work_order is None:
        return Lot.objects.none()
    return Lot.objects.filter(item__organisation_id=work_order.organisation_id)


class IssuePartSerializer(serializers.Serializer):
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3)
    warehouse = serializers.PrimaryKeyRelatedField(
        queryset=Warehouse.objects.none(), required=False, allow_null=True
    )
    lot = serializers.PrimaryKeyRelatedField(
        queryset=Lot.objects.none(), required=False, allow_null=True
    )
    cost_center = serializers.PrimaryKeyRelatedField(
        queryset=CostCenter.objects.none(), required=False, allow_null=True
    )

    def get_fields(self):
        fields = super().get_fields()
        work_order = self.context.get("work_order")
        fields["lot"].queryset = _lots(self)
        if work_order is not None:
            fields["warehouse"].queryset = Warehouse.objects.filter(site_id=work_order.site_id)
            fields["cost_center"].queryset = CostCenter.objects.filter(
                site__organisation_id=work_order.organisation_id
            )
        return fields


class ReturnPartSerializer(serializers.Serializer):
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3)
    lot = serializers.PrimaryKeyRelatedField(
        queryset=Lot.objects.none(), required=False, allow_null=True
    )

    def get_fields(self):
        fields = super().get_fields()
        fields["lot"].queryset = _lots(self)
        return fields


class IssuePartResultSerializer(serializers.Serializer):
    part = WorkOrderPartSerializer()
    served = serializers.DecimalField(max_digits=14, decimal_places=3)
    shortfall = serializers.DecimalField(max_digits=14, decimal_places=3)


class WorkOrderToolSerializer(serializers.ModelSerializer):
    tool_label = serializers.CharField(source="tool.label_fr", read_only=True)

    class Meta:
        model = WorkOrderTool
        fields = ["id", "tool", "tool_label", "quantity"]
        read_only_fields = ["id"]

    def get_fields(self):
        fields = super().get_fields()
        fields["tool"].queryset = _organisation_rows(
            self, LookupValue.objects.filter(domain="tool")
        )
        return fields


class WorkOrderServiceSerializer(serializers.ModelSerializer):
    company_name = serializers.CharField(source="company.name", read_only=True)

    class Meta:
        model = WorkOrderService
        fields = ["id", "company", "company_name", "description", "estimated_cost", "actual_cost"]
        read_only_fields = ["id"]

    def get_fields(self):
        fields = super().get_fields()
        fields["company"].queryset = _organisation_rows(self, Company.objects.all())
        return fields


class _ResourceViewSet(WorkOrderChildViewSet):
    """Création et modification par le service du modèle (règles, coûts recalculés)."""

    save = staticmethod(lambda row, *, user: row)
    remove = staticmethod(lambda row, *, user: None)

    def perform_create(self, serializer):
        model = serializer.Meta.model
        row = model(work_order=self.get_work_order(), **serializer.validated_data)
        serializer.instance = self.save(row, user=self.request.user)

    def perform_update(self, serializer):
        row = serializer.instance
        for field, value in serializer.validated_data.items():
            setattr(row, field, value)
        serializer.instance = self.save(row, user=self.request.user)

    def perform_destroy(self, instance):
        self.remove(instance, user=self.request.user)


class WorkOrderPartViewSet(_ResourceViewSet):
    """Pièces prévues et utilisées ; le coût unitaire d'un article ne se corrige qu'avec le droit
    de modifier l'OT (il est figé au coût de référence)."""

    serializer_class = WorkOrderPartSerializer
    related_name = "parts"
    save = staticmethod(services.save_part)
    remove = staticmethod(services.delete_part)

    def get_queryset(self):
        return super().get_queryset().select_related("item", "item__stock_unit", "warehouse")

    def can_write(self, work_order) -> bool:
        if self.action == "request_purchase":  # qui crée des DA sur le site de l'OT
            return has_site_perm(
                self.request.user, "purchasing.add_purchaserequest", work_order.site_id
            )
        if self.action in {"issue", "return_"}:  # magasinier, ou qui exécute l'OT (matrice)
            user = self.request.user
            return has_site_perm(user, "inventory.issue_stock", work_order.site_id) or can_execute(
                user, work_order
            )
        return super().can_write(work_order)

    @staticmethod
    def _declared_quantity_refused(item, quantity, current) -> None:
        """Pièce stockée : la quantité utilisée vient des sorties du magasin (règle 8)."""
        if (
            item is not None
            and item.stock_policy == "STOCKED"
            and quantity is not None
            and quantity != current
        ):
            raise ValidationError({"quantity_used": [_("Sortez la pièce du magasin.")]})

    def perform_create(self, serializer):
        data = serializer.validated_data
        self._declared_quantity_refused(data.get("item"), data.get("quantity_used"), 0)
        super().perform_create(serializer)

    def perform_update(self, serializer):
        part = serializer.instance
        data = serializer.validated_data
        changes_cost = "unit_cost" in data
        if changes_cost and part.item_id and not can_change(self.request.user, part.work_order):
            raise PermissionDenied
        self._declared_quantity_refused(
            data.get("item", part.item), data.get("quantity_used"), part.quantity_used
        )
        super().perform_update(serializer)

    @extend_schema(request=IssuePartSerializer, responses=IssuePartResultSerializer)
    @action(detail=True, methods=["post"])
    def issue(self, request, work_order_pk=None, pk=None):
        part = self.get_object()
        payload = IssuePartSerializer(data=request.data, context=self.get_serializer_context())
        payload.is_valid(raise_exception=True)
        result = parts_stock.issue_part(part, user=request.user, **payload.validated_data)
        part.refresh_from_db()
        return Response(
            {
                "part": self.get_serializer(part).data,
                "served": f"{result.served:.3f}",
                "shortfall": f"{result.shortfall:.3f}",
            }
        )

    @extend_schema(request=ReturnPartSerializer, responses=WorkOrderPartSerializer)
    @action(detail=True, methods=["post"], url_path="return", url_name="return")
    def return_(self, request, work_order_pk=None, pk=None):
        part = self.get_object()
        payload = ReturnPartSerializer(data=request.data, context=self.get_serializer_context())
        payload.is_valid(raise_exception=True)
        parts_stock.return_part(part, user=request.user, **payload.validated_data)
        part.refresh_from_db()
        return Response(self.get_serializer(part).data)

    @extend_schema(request=RequestPurchaseSerializer, responses={201: PurchaseRequestRefSerializer})
    @action(detail=True, methods=["post"], url_path="request-purchase", url_name="request-purchase")
    def request_purchase(self, request, work_order_pk=None, pk=None):
        part = self.get_object()
        payload = RequestPurchaseSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        created = purchase_requests.from_work_order_part(
            part, user=request.user, quantity=payload.validated_data.get("quantity")
        )
        return Response(PurchaseRequestRefSerializer(created).data, status=201)


class WorkOrderToolViewSet(_ResourceViewSet):
    serializer_class = WorkOrderToolSerializer
    related_name = "tools"
    save = staticmethod(services.save_tool)
    remove = staticmethod(services.delete_tool)

    def get_queryset(self):
        return super().get_queryset().select_related("tool")


class WorkOrderServiceViewSet(_ResourceViewSet):
    serializer_class = WorkOrderServiceSerializer
    related_name = "services"
    save = staticmethod(services.save_service)
    remove = staticmethod(services.delete_service)

    def get_queryset(self):
        return super().get_queryset().select_related("company")


class CostBlockSerializer(serializers.Serializer):
    labor = serializers.DecimalField(max_digits=14, decimal_places=3, allow_null=True)
    parts = serializers.DecimalField(max_digits=14, decimal_places=3)
    services = serializers.DecimalField(max_digits=14, decimal_places=3)
    total = serializers.DecimalField(max_digits=14, decimal_places=3, allow_null=True)


class CostsSerializer(serializers.Serializer):
    planned = CostBlockSerializer()
    actual = CostBlockSerializer()
    production_loss = serializers.DecimalField(max_digits=14, decimal_places=3, allow_null=True)
    downtime_hours = serializers.FloatField(allow_null=True)
    downtime_cost_per_hour = serializers.DecimalField(
        max_digits=14, decimal_places=3, allow_null=True
    )
    incomplete = serializers.ListField(child=serializers.CharField())
    labor_cost_visible = serializers.BooleanField()


class DowntimeSerializer(serializers.Serializer):
    production_stopped = serializers.BooleanField()
    downtime_start = serializers.DateTimeField(required=False, allow_null=True)
    downtime_end = serializers.DateTimeField(required=False, allow_null=True)
