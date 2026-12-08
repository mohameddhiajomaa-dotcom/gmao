"""Suivi des commandes (lot 10.1) : accusé de réception, reports, journal de suivi."""

from datetime import date
from uuid import UUID

import django_filters
from django.db.models import F
from django.http import Http404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiParameter,
    extend_schema,
    extend_schema_field,
    extend_schema_view,
)
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response

from apps.core.api.base import scope_queryset
from apps.core.models import CompanyContact
from apps.core.rbac import has_site_perm
from apps.purchasing import selectors
from apps.purchasing.models import (
    ACTIVE_SHIPMENT_STATES,
    OPEN_ORDER_STATES,
    LineTracking,
    OrderFollowUp,
    PurchaseOrder,
    PurchaseOrderLine,
    Shipment,
    ShipmentLine,
    ShipmentStatus,
)
from apps.purchasing.models.tracking import FollowUpChannel, FollowUpEvent
from apps.purchasing.services import shipments, tracking

VIEW = "purchasing.view_purchaseorder"
CHANGE = "purchasing.change_purchaseorder"
ORDER_PK = OpenApiParameter("order_pk", OpenApiTypes.UUID, OpenApiParameter.PATH)


class OrderChildMixin:
    """Ressource rattachée à un BC : lecture avec le droit de voir le BC, écriture avec
    `write_perm` sur son site."""

    permission_classes = [IsAuthenticated]
    write_perm = CHANGE

    def get_order(self) -> PurchaseOrder:
        try:
            pk = UUID(str(self.kwargs["order_pk"]))
        except ValueError:
            raise Http404 from None
        order = (
            scope_queryset(PurchaseOrder.objects.all(), self.request.user, VIEW)
            .select_related("supplier", "buyer", "site", "organisation")
            .filter(pk=pk)
            .first()
        )
        if order is None:
            raise Http404
        if self.request.method not in SAFE_METHODS and not has_site_perm(
            self.request.user, self.get_write_perm(), order.site_id
        ):
            raise PermissionDenied
        return order

    def get_write_perm(self) -> str:
        return self.write_perm


class ConfirmLineSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    promised_on = serializers.DateField()


class ConfirmSerializer(serializers.Serializer):
    supplier_order_ref = serializers.CharField(max_length=60, required=False, allow_blank=True)
    lines = ConfirmLineSerializer(many=True, allow_empty=False)


class RemindSerializer(serializers.Serializer):
    comment = serializers.CharField(required=False, allow_blank=True)


class RescheduleSerializer(serializers.Serializer):
    new_promised_on = serializers.DateField()
    reason = serializers.CharField(required=False, allow_blank=True)


class FollowUpSerializer(serializers.ModelSerializer):
    author_name = serializers.CharField(source="author.full_name", read_only=True, default=None)
    contact_name = serializers.CharField(source="contact.full_name", read_only=True, default=None)
    line_label = serializers.SerializerMethodField()
    event_type = serializers.ChoiceField(choices=FollowUpEvent.choices)
    channel = serializers.ChoiceField(
        choices=FollowUpChannel.choices, required=False, allow_blank=True
    )

    class Meta:
        model = OrderFollowUp
        fields = [
            "id",
            "event_type",
            "channel",
            "is_automatic",
            "line",
            "line_label",
            "contact",
            "contact_name",
            "old_date",
            "new_date",
            "comment",
            "author_name",
            "occurred_at",
        ]
        read_only_fields = ["id", "is_automatic", "old_date", "new_date", "occurred_at"]

    def get_fields(self):
        fields = super().get_fields()
        order = self.context.get("order")
        fields["line"].queryset = (
            order.lines.all() if order is not None else PurchaseOrderLine.objects.none()
        )
        fields["contact"].queryset = (
            CompanyContact.objects.filter(company_id=order.supplier_id)
            if order is not None
            else CompanyContact.objects.none()
        )
        return fields

    def get_line_label(self, event) -> str | None:
        line = event.line
        if line is None:
            return None
        return line.item.code if line.item_id else line.description


@extend_schema_view(
    list=extend_schema(parameters=[ORDER_PK]),
    create=extend_schema(parameters=[ORDER_PK]),
)
class OrderFollowUpViewSet(
    OrderChildMixin, mixins.ListModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet
):
    """Journal de suivi d'un BC ; `POST` : note ou relance manuelle (appel, e-mail, visite)."""

    serializer_class = FollowUpSerializer
    pagination_class = None

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if not getattr(self, "swagger_fake_view", False):
            context["order"] = self.get_order()
        return context

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return OrderFollowUp.objects.none()
        return self.get_order().follow_ups.select_related("author", "contact", "line__item")

    def create(self, request, order_pk=None):
        order = self.get_order()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        event = tracking.add_note(
            order,
            user=request.user,
            event_type=data["event_type"],
            channel=data.get("channel", ""),
            comment=data.get("comment", ""),
            line=data.get("line"),
            contact=data.get("contact"),
        )
        return Response(self.get_serializer(event).data, status=201)


class ShipmentLineSerializer(serializers.ModelSerializer):
    item_code = serializers.CharField(
        source="purchase_order_line.item.code", read_only=True, default=None
    )
    description = serializers.CharField(
        source="purchase_order_line.description", read_only=True, default=""
    )

    class Meta:
        model = ShipmentLine
        fields = ["id", "purchase_order_line", "item_code", "description", "quantity"]
        read_only_fields = ["id"]


class ShipmentSerializer(serializers.ModelSerializer):
    lines = ShipmentLineSerializer(many=True)

    class Meta:
        model = Shipment
        fields = [
            "id",
            "supplier_shipment_ref",
            "shipped_on",
            "transport_mode",
            "carrier_name",
            "tracking_number",
            "tracking_url",
            "forwarder_name",
            "customs_status",
            "customs_ref",
            "eta",
            "arrived_on",
            "status",
            "lines",
            "created_at",
        ]
        read_only_fields = ["id", "arrived_on", "created_at"]

    def get_fields(self):
        fields = super().get_fields()
        order = self.context.get("order")
        child = fields["lines"].child
        child.fields["purchase_order_line"].queryset = (
            order.lines.all() if order is not None else PurchaseOrderLine.objects.none()
        )
        if self.instance is not None:
            fields["lines"].read_only = True
        return fields


@extend_schema_view(
    list=extend_schema(parameters=[ORDER_PK]),
    create=extend_schema(parameters=[ORDER_PK]),
    partial_update=extend_schema(parameters=[ORDER_PK]),
    cancel=extend_schema(parameters=[ORDER_PK], request=None, responses=ShipmentSerializer),
)
class ShipmentViewSet(
    OrderChildMixin,
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Expéditions d'un BC : annoncer (acheteur, magasinier), mettre à jour, annuler."""

    serializer_class = ShipmentSerializer
    pagination_class = None
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_write_perm(self) -> str:
        if self.action == "create":
            return "purchasing.add_shipment"
        return "purchasing.change_shipment"

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if not getattr(self, "swagger_fake_view", False):
            context["order"] = self.get_order()
        return context

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Shipment.objects.none()
        return self.get_order().shipments.prefetch_related("lines__purchase_order_line__item")

    def create(self, request, order_pk=None):
        order = self.get_order()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        lines = [(row["purchase_order_line"], row["quantity"]) for row in data.pop("lines")]
        shipment = shipments.announce(order, user=request.user, lines=lines, **data)
        return Response(self.get_serializer(shipment).data, status=201)

    def partial_update(self, request, order_pk=None, pk=None):
        shipment = self.get_object()
        serializer = self.get_serializer(shipment, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        data.pop("lines", None)
        shipment = shipments.update(shipment, user=request.user, **data)
        return Response(self.get_serializer(shipment).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, order_pk=None, pk=None):
        shipment = shipments.cancel(self.get_object(), user=request.user)
        return Response(self.get_serializer(shipment).data)


class WorkOrderRefSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()


class TrackedLineSerializer(serializers.ModelSerializer):
    """Ligne de BC suivie : retard, risque, prochaine relance, coût en TND."""

    order_id = serializers.UUIDField(source="purchase_order_id", read_only=True)
    order_code = serializers.CharField(source="purchase_order.code", read_only=True)
    order_status = serializers.CharField(source="purchase_order.status", read_only=True)
    supplier = serializers.UUIDField(source="purchase_order.supplier_id", read_only=True)
    supplier_name = serializers.CharField(source="purchase_order.supplier.name", read_only=True)
    buyer_name = serializers.CharField(source="purchase_order.buyer.full_name", read_only=True)
    site_code = serializers.CharField(source="purchase_order.site.code", read_only=True)
    currency = serializers.CharField(source="purchase_order.currency", read_only=True)
    item_code = serializers.CharField(source="item.code", read_only=True, default=None)
    item_name = serializers.CharField(source="item.name", read_only=True, default=None)
    warehouse_code = serializers.CharField(source="warehouse.code", read_only=True, default=None)
    remaining = serializers.DecimalField(max_digits=14, decimal_places=3, read_only=True)
    unit_cost_tnd = serializers.SerializerMethodField()
    needed_on = serializers.DateField(read_only=True)
    late_days = serializers.IntegerField(read_only=True)
    is_at_risk = serializers.BooleanField(read_only=True)
    shipment_status = serializers.SerializerMethodField()
    next_reminder_on = serializers.SerializerMethodField()
    work_orders = serializers.SerializerMethodField()

    class Meta:
        model = PurchaseOrderLine
        fields = [
            "id",
            "order_id",
            "order_code",
            "order_status",
            "supplier",
            "supplier_name",
            "buyer_name",
            "site_code",
            "item",
            "item_code",
            "item_name",
            "description",
            "warehouse_code",
            "quantity_ordered",
            "quantity_received",
            "remaining",
            "unit_price",
            "currency",
            "unit_cost_tnd",
            "requested_on",
            "needed_on",
            "initial_promised_on",
            "promised_on",
            "expected_on",
            "shipment_status",
            "tracking_status",
            "late_days",
            "is_at_risk",
            "reschedule_count",
            "reminder_count",
            "next_reminder_on",
            "work_orders",
        ]
        read_only_fields = fields

    @extend_schema_field(serializers.DecimalField(max_digits=16, decimal_places=4))
    def get_unit_cost_tnd(self, line) -> str | None:
        from apps.purchasing.services.orders import unit_cost_tnd

        cost = unit_cost_tnd(line.purchase_order, line.unit_price)
        return None if cost is None else f"{cost:.4f}"

    @extend_schema_field(serializers.ChoiceField(choices=ShipmentStatus.choices, allow_null=True))
    def get_shipment_status(self, line) -> str | None:
        active = [
            row.shipment
            for row in line.shipment_lines.all()
            if row.shipment.status in ACTIVE_SHIPMENT_STATES
        ]
        active.sort(key=lambda shipment: (shipment.eta is None, shipment.eta or date.max))
        return active[0].status if active else None

    def get_next_reminder_on(self, line) -> date | None:
        from apps.purchasing.services.reminders import next_reminder_on

        return next_reminder_on(line)

    @extend_schema_field(WorkOrderRefSerializer(many=True))
    def get_work_orders(self, line):
        return [
            {"id": work_order.pk, "code": work_order.code}
            for work_order in tracking.work_orders_of(line)
        ]


class OrderTrackingFilter(django_filters.FilterSet):
    supplier = django_filters.UUIDFilter(field_name="purchase_order__supplier")
    buyer = django_filters.UUIDFilter(field_name="purchase_order__buyer")
    site = django_filters.UUIDFilter(field_name="purchase_order__site")
    warehouse = django_filters.UUIDFilter(field_name="warehouse")
    tracking_status = django_filters.ChoiceFilter(choices=LineTracking.choices)
    expected_before = django_filters.DateFilter(field_name="expected_on", lookup_expr="lte")
    late = django_filters.BooleanFilter(method="after_decoration")
    at_risk = django_filters.BooleanFilter(method="after_decoration")

    class Meta:
        model = PurchaseOrderLine
        fields = ["supplier", "buyer", "site", "warehouse", "tracking_status"]

    def after_decoration(self, queryset, name, value):
        return queryset  # retard et risque se calculent après la requête (non stockés)


class OrderTrackingViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """Suivi des commandes, tous fournisseurs : lignes ouvertes des BC en cours ; à risque, puis
    en retard (retard décroissant), puis par arrivée prévue."""

    serializer_class = TrackedLineSerializer
    permission_classes = [IsAuthenticated]
    filterset_class = OrderTrackingFilter
    filter_backends = [django_filters.rest_framework.DjangoFilterBackend]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return PurchaseOrderLine.objects.none()
        lines = PurchaseOrderLine.objects.filter(
            purchase_order__status__in=OPEN_ORDER_STATES,
            purchase_order__deleted_at__isnull=True,
            quantity_received__lt=F("quantity_ordered"),
        ).select_related(
            "purchase_order__organisation",
            "purchase_order__supplier",
            "purchase_order__buyer",
            "purchase_order__site",
            "item",
            "warehouse",
            "work_order",
        )
        return scope_queryset(
            lines,
            self.request.user,
            VIEW,
            site_id_lookup="purchase_order__site_id",
            organisation_lookup="purchase_order__organisation",
        )

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset()).prefetch_related(
            "shipment_lines__shipment"
        )
        rows = selectors.tracked_lines(queryset)
        if request.query_params.get("late") in ("true", "1"):
            rows = [line for line in rows if line.late_days > 0]
        if request.query_params.get("at_risk") in ("true", "1"):
            rows = [line for line in rows if line.is_at_risk]
        rows.sort(
            key=lambda line: (
                not line.is_at_risk,
                -line.late_days,
                line.expected_on is None,
                line.expected_on or date.max,
                line.purchase_order.code,
            )
        )
        page = self.paginate_queryset(rows)
        serializer = self.get_serializer(page if page is not None else rows, many=True)
        if page is not None:
            return self.get_paginated_response(serializer.data)
        return Response(serializer.data)
