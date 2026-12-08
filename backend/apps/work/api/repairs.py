"""Réparations des unités sérialisées (lot 20.2, E75)."""

import django_filters
from django.utils import timezone
from drf_spectacular.utils import extend_schema, extend_schema_field
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.core.api.base import SiteScopedViewSet, scope_queryset
from apps.core.models import Company
from apps.core.rbac import has_site_perm
from apps.inventory.models import SerialUnit, Warehouse
from apps.work.models import ComponentRepair, RepairResult, RepairStatus, RepairType
from apps.work.services import repairs

VIEW = "work.view_componentrepair"
ADD = "work.add_componentrepair"
CHANGE = "work.change_componentrepair"


class ComponentRepairSerializer(serializers.ModelSerializer):
    serial_number = serializers.CharField(source="serial_unit.serial_number", read_only=True)
    item = serializers.UUIDField(source="serial_unit.item_id", read_only=True)
    item_code = serializers.CharField(source="serial_unit.item.code", read_only=True)
    item_name = serializers.CharField(source="serial_unit.item.name", read_only=True)
    repairer_name = serializers.CharField(source="repairer.name", read_only=True, default=None)
    work_order_code = serializers.CharField(source="work_order.code", read_only=True, default=None)
    work_order_state = serializers.CharField(
        source="work_order.base_state", read_only=True, default=None
    )
    purchase_order = serializers.UUIDField(
        source="purchase_order_line.purchase_order_id", read_only=True, default=None
    )
    purchase_order_code = serializers.CharField(
        source="purchase_order_line.purchase_order.code", read_only=True, default=None
    )
    purchase_order_status = serializers.CharField(
        source="purchase_order_line.purchase_order.status", read_only=True, default=None
    )
    warehouse_code = serializers.CharField(source="warehouse.code", read_only=True)
    site_code = serializers.CharField(source="site.code", read_only=True)
    component_code = serializers.CharField(
        source="removal.asset.code", read_only=True, default=None
    )
    machine_code = serializers.CharField(
        source="removal.machine.code", read_only=True, default=None
    )
    is_overdue = serializers.SerializerMethodField()
    can_change = serializers.SerializerMethodField()

    class Meta:
        model = ComponentRepair
        fields = [
            "id",
            "code",
            "serial_unit",
            "serial_number",
            "item",
            "item_code",
            "item_name",
            "repair_type",
            "status",
            "result",
            "origin_state",
            "repairer",
            "repairer_name",
            "work_order",
            "work_order_code",
            "work_order_state",
            "purchase_order",
            "purchase_order_code",
            "purchase_order_status",
            "warehouse",
            "warehouse_code",
            "site",
            "site_code",
            "component_code",
            "machine_code",
            "sent_at",
            "expected_return_on",
            "returned_at",
            "cost",
            "failure_description",
            "diagnosis",
            "is_overdue",
            "can_change",
        ]
        read_only_fields = [
            field for field in fields if field not in ("expected_return_on", "diagnosis")
        ]

    @extend_schema_field(serializers.BooleanField())
    def get_is_overdue(self, repair) -> bool:
        return bool(
            repair.status == RepairStatus.IN_REPAIR
            and repair.expected_return_on
            and repair.expected_return_on < timezone.localdate()
        )

    @extend_schema_field(serializers.BooleanField())
    def get_can_change(self, repair) -> bool:
        request = self.context.get("request")
        return bool(request and has_site_perm(request.user, CHANGE, repair.site_id))


class SendToRepairSerializer(serializers.Serializer):
    serial_unit = serializers.PrimaryKeyRelatedField(queryset=SerialUnit.objects.none())
    repair_type = serializers.ChoiceField(choices=RepairType.choices)
    warehouse = serializers.PrimaryKeyRelatedField(
        queryset=Warehouse.objects.none(), required=False, allow_null=True
    )
    repairer = serializers.PrimaryKeyRelatedField(
        queryset=Company.objects.none(), required=False, allow_null=True
    )
    expected_return_on = serializers.DateField(required=False, allow_null=True)
    failure_description = serializers.CharField(required=False, allow_blank=True, default="")
    unit_price = serializers.DecimalField(
        max_digits=16, decimal_places=4, min_value=0, required=False, allow_null=True
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return
        self.fields["serial_unit"].queryset = scope_queryset(
            SerialUnit.objects.all(),
            user,
            "inventory.view_serialunit",
            organisation_lookup="item__organisation",
        )
        self.fields["warehouse"].queryset = scope_queryset(
            Warehouse.objects.filter(is_active=True), user, ADD
        )
        self.fields["repairer"].queryset = Company.objects.filter(
            organisation_id=user.organisation_id
        )


class ReturnFromRepairSerializer(serializers.Serializer):
    result = serializers.ChoiceField(choices=RepairResult.choices)
    cost = serializers.DecimalField(
        max_digits=16, decimal_places=3, min_value=0, required=False, allow_null=True
    )
    warehouse = serializers.PrimaryKeyRelatedField(
        queryset=Warehouse.objects.none(), required=False, allow_null=True
    )
    diagnosis = serializers.CharField(required=False, allow_blank=True, default="")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            self.fields["warehouse"].queryset = scope_queryset(
                Warehouse.objects.filter(is_active=True), user, CHANGE
            )


class CancelRepairSerializer(serializers.Serializer):
    comment = serializers.CharField(required=False, allow_blank=True, default="")


class RepairFilter(django_filters.FilterSet):
    status = django_filters.MultipleChoiceFilter(choices=RepairStatus.choices)
    item = django_filters.UUIDFilter(field_name="serial_unit__item")
    overdue = django_filters.BooleanFilter(method="filter_overdue")

    class Meta:
        model = ComponentRepair
        fields = ["repair_type", "serial_unit", "site", "result"]

    def filter_overdue(self, queryset, name, value):
        late = {"status": RepairStatus.IN_REPAIR, "expected_return_on__lt": timezone.localdate()}
        return queryset.filter(**late) if value else queryset.exclude(**late)


class ComponentRepairViewSet(SiteScopedViewSet):
    """Réparations des sites lisibles ; POST envoie une unité en réparation."""

    queryset = ComponentRepair.objects.select_related(
        "serial_unit__item",
        "repairer",
        "work_order",
        "purchase_order_line__purchase_order",
        "warehouse",
        "site",
        "removal__asset",
        "removal__machine",
    )
    serializer_class = ComponentRepairSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]
    organisation_lookup = "organisation"
    permission_map = {
        "list": VIEW,
        "retrieve": VIEW,
        "create": ADD,
        "partial_update": CHANGE,
        "return_": CHANGE,
        "cancel": CHANGE,
    }
    filterset_class = RepairFilter
    search_fields = ["code", "serial_unit__serial_number", "serial_unit__item__code"]
    ordering_fields = ["sent_at", "expected_return_on", "code"]
    ordering = ["-sent_at"]

    def _respond(self, repair, code=status.HTTP_200_OK):
        repair = self.get_queryset().get(pk=repair.pk)
        return Response(self.get_serializer(repair).data, status=code)

    @extend_schema(request=SendToRepairSerializer, responses={201: ComponentRepairSerializer})
    def create(self, request, *args, **kwargs):
        payload = SendToRepairSerializer(data=request.data, context={"request": request})
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        unit = data.pop("serial_unit")
        site_id = data["warehouse"].site_id if data.get("warehouse") else unit.site_id
        if site_id is None or not has_site_perm(request.user, ADD, site_id):
            raise PermissionDenied
        repair = repairs.send(unit, user=request.user, **data)
        return self._respond(repair, status.HTTP_201_CREATED)

    def perform_update(self, serializer):
        data = serializer.validated_data
        repair = serializer.instance
        for field in ("expected_return_on", "diagnosis"):
            if field in data:
                setattr(repair, field, data[field])
        repair.updated_by = self.request.user
        repair.save()

    @extend_schema(request=ReturnFromRepairSerializer, responses=ComponentRepairSerializer)
    @action(detail=True, methods=["post"], url_path="return", url_name="return")
    def return_(self, request, pk=None):
        repair = self.get_object()
        payload = ReturnFromRepairSerializer(data=request.data, context={"request": request})
        payload.is_valid(raise_exception=True)
        repair = repairs.close(repair, user=request.user, **payload.validated_data)
        return self._respond(repair)

    @extend_schema(request=CancelRepairSerializer, responses=ComponentRepairSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        repair = self.get_object()
        payload = CancelRepairSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        repair = repairs.cancel(repair, user=request.user, **payload.validated_data)
        return self._respond(repair)
