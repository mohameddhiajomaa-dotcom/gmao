"""Bons de commande (lot 9 ; suivi et réceptions au lot 10)."""

from datetime import date
from decimal import Decimal
from uuid import UUID

import django_filters
from django.http import Http404, HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiParameter,
    extend_schema,
    extend_schema_field,
    extend_schema_view,
)
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response

from apps.core.api.base import SiteScopedViewSet, scope_queryset
from apps.core.models import Company, CompanyContact
from apps.core.rbac import has_site_perm
from apps.purchasing import selectors
from apps.purchasing.api.quality import OrderQualitySerializer
from apps.purchasing.api.tracking import (
    ConfirmSerializer,
    RemindSerializer,
    RescheduleSerializer,
)
from apps.purchasing.models import PurchaseOrder, PurchaseOrderLine, PurchaseRequestLine
from apps.purchasing.services import orders as services
from apps.purchasing.services import quality, reminders, tracking
from apps.purchasing.services.pdf import purchase_order_pdf

VIEW = "purchasing.view_purchaseorder"
CHANGE = "purchasing.change_purchaseorder"


class PurchaseOrderLineSerializer(serializers.ModelSerializer):
    item_code = serializers.CharField(source="item.code", read_only=True, allow_null=True)
    item_tracking = serializers.CharField(source="item.tracking", read_only=True, default=None)
    item_has_expiry = serializers.BooleanField(
        source="item.has_expiry", read_only=True, default=False
    )
    supplier_reference = serializers.CharField(
        source="supplier_item.supplier_reference", read_only=True, allow_null=True
    )
    warehouse_code = serializers.CharField(source="warehouse.code", read_only=True, allow_null=True)
    work_order_code = serializers.CharField(
        source="work_order.code", read_only=True, allow_null=True
    )
    amount = serializers.DecimalField(max_digits=16, decimal_places=3, read_only=True)
    request_codes = serializers.SerializerMethodField()
    needed_on = serializers.SerializerMethodField()
    late_days = serializers.SerializerMethodField()
    is_at_risk = serializers.SerializerMethodField()
    next_reminder_on = serializers.SerializerMethodField()
    unit_cost_tnd = serializers.SerializerMethodField()
    amount_tnd = serializers.SerializerMethodField()
    quantity_rejected = serializers.SerializerMethodField()

    class Meta:
        model = PurchaseOrderLine
        fields = [
            "id",
            "item",
            "item_code",
            "item_tracking",
            "item_has_expiry",
            "description",
            "supplier_reference",
            "quantity_ordered",
            "quantity_received",
            "unit_price",
            "vat_rate",
            "amount",
            "warehouse",
            "warehouse_code",
            "work_order",
            "work_order_code",
            "requested_on",
            "request_codes",
            "initial_promised_on",
            "promised_on",
            "expected_on",
            "reschedule_count",
            "tracking_status",
            "reminder_count",
            "last_reminder_at",
            "needed_on",
            "late_days",
            "is_at_risk",
            "next_reminder_on",
            "unit_cost_tnd",
            "amount_tnd",
            "quantity_rejected",
        ]
        read_only_fields = [
            "id",
            "item",
            "quantity_received",
            "warehouse",
            "work_order",
            "initial_promised_on",
            "promised_on",
            "expected_on",
            "reschedule_count",
            "tracking_status",
            "reminder_count",
            "last_reminder_at",
        ]

    def get_request_codes(self, line) -> list[str]:
        return sorted({row.purchase_request.code for row in line.request_lines.all()})

    def _state(self, line):
        if not hasattr(line, "late_days"):
            selectors.decorate(line)
        return line

    def get_needed_on(self, line) -> date | None:
        return self._state(line).needed_on

    def get_late_days(self, line) -> int:
        return self._state(line).late_days

    def get_is_at_risk(self, line) -> bool:
        return self._state(line).is_at_risk

    def get_next_reminder_on(self, line) -> date | None:
        return reminders.next_reminder_on(line)

    @extend_schema_field(serializers.DecimalField(max_digits=16, decimal_places=4))
    def get_unit_cost_tnd(self, line) -> Decimal | None:
        cost = services.unit_cost_tnd(line.purchase_order, line.unit_price)
        return None if cost is None else f"{cost:.4f}"

    @extend_schema_field(serializers.DecimalField(max_digits=16, decimal_places=3))
    def get_amount_tnd(self, line) -> Decimal | None:
        cost = services.unit_cost_tnd(line.purchase_order, line.unit_price)
        if cost is None:
            return None
        return f"{(line.quantity_ordered * cost).quantize(Decimal('0.001')):.3f}"

    @extend_schema_field(serializers.DecimalField(max_digits=14, decimal_places=3))
    def get_quantity_rejected(self, line) -> Decimal:
        rejected = sum((row.quantity_rejected for row in line.receipt_lines.all()), Decimal(0))
        return f"{rejected:.3f}"


class PurchaseOrderSerializer(serializers.ModelSerializer):
    site_code = serializers.CharField(source="site.code", read_only=True)
    supplier_name = serializers.CharField(source="supplier.name", read_only=True)
    supplier_status = serializers.CharField(source="supplier.status", read_only=True)
    buyer_name = serializers.CharField(source="buyer.full_name", read_only=True)
    recipients = serializers.SerializerMethodField()
    total_incl_tax = serializers.DecimalField(max_digits=16, decimal_places=3, read_only=True)
    total_excl_tax_tnd = serializers.SerializerMethodField()
    total_incl_tax_tnd = serializers.SerializerMethodField()
    lines = PurchaseOrderLineSerializer(many=True, read_only=True)
    rfq = serializers.UUIDField(source="quote.rfq_id", read_only=True, allow_null=True)
    rfq_code = serializers.CharField(source="quote.rfq.code", read_only=True, allow_null=True)

    class Meta:
        model = PurchaseOrder
        fields = [
            "id",
            "site",
            "site_code",
            "code",
            "quote",
            "rfq",
            "rfq_code",
            "supplier",
            "supplier_name",
            "supplier_status",
            "supplier_contact",
            "recipients",
            "buyer_name",
            "status",
            "ordered_on",
            "sent_at",
            "supplier_order_ref",
            "confirmed_at",
            "requested_delivery_on",
            "currency",
            "exchange_rate",
            "incoterm",
            "shipping_fee",
            "payment_terms",
            "total_excl_tax",
            "total_tax",
            "total_incl_tax",
            "total_excl_tax_tnd",
            "total_incl_tax_tnd",
            "notes",
            "cancel_reason",
            "created_at",
            "lines",
        ]
        read_only_fields = [
            "id",
            "site",
            "code",
            "quote",
            "supplier",
            "status",
            "ordered_on",
            "sent_at",
            "supplier_order_ref",
            "confirmed_at",
            "currency",
            "total_excl_tax",
            "total_tax",
            "cancel_reason",
            "created_at",
        ]

    def get_fields(self):
        fields = super().get_fields()
        order = self.instance if isinstance(self.instance, PurchaseOrder) else None
        fields["supplier_contact"].queryset = (
            CompanyContact.objects.filter(company_id=order.supplier_id)
            if order is not None
            else CompanyContact.objects.none()
        )
        return fields

    def get_recipients(self, order) -> list[str]:
        return services.recipients(order)

    @extend_schema_field(serializers.DecimalField(max_digits=16, decimal_places=3))
    def get_total_excl_tax_tnd(self, order) -> Decimal | None:
        value = services.to_tnd(order, order.total_excl_tax)
        return None if value is None else f"{value:.3f}"

    @extend_schema_field(serializers.DecimalField(max_digits=16, decimal_places=3))
    def get_total_incl_tax_tnd(self, order) -> Decimal | None:
        value = services.to_tnd(order, order.total_incl_tax)
        return None if value is None else f"{value:.3f}"


class FromRequestsSerializer(serializers.Serializer):
    line_ids = serializers.ListField(child=serializers.UUIDField(), min_length=1)
    supplier = serializers.UUIDField()


class CancelSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True)


class PurchaseOrderFilter(django_filters.FilterSet):
    class Meta:
        model = PurchaseOrder
        fields = ["status", "supplier", "site"]


class PurchaseOrderViewSet(SiteScopedViewSet):
    """BC des sites lisibles ; écriture : acheteur sur le site."""

    queryset = PurchaseOrder.objects.select_related(
        "site", "supplier", "buyer", "supplier_contact", "organisation", "quote__rfq"
    ).prefetch_related(
        "lines__item",
        "lines__supplier_item",
        "lines__warehouse",
        "lines__work_order",
        "lines__request_lines__purchase_request__work_order",
        "lines__request_lines__work_order_part__work_order",
        "lines__receipt_lines",
    )
    serializer_class = PurchaseOrderSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]
    permission_map = {
        "list": VIEW,
        "retrieve": VIEW,
        "pdf": VIEW,
        "partial_update": CHANGE,
        "from_requests": "purchasing.add_purchaseorder",
        "send": CHANGE,
        "cancel": CHANGE,
        "close": CHANGE,
        "confirm": CHANGE,
        "remind": CHANGE,
        "quality": VIEW,
    }
    filterset_class = PurchaseOrderFilter
    search_fields = ["code", "supplier__name", "lines__item__code"]
    ordering_fields = ["created_at", "code", "total_excl_tax"]
    ordering = ["-created_at"]

    def create(self, request, *args, **kwargs):
        raise PermissionDenied  # un BC naît des lignes de DA approuvées (from-requests)

    def perform_update(self, serializer):
        serializer.instance = services.update_order(
            serializer.instance, user=self.request.user, **serializer.validated_data
        )

    def _respond(self, order, status=200):
        order = self.get_queryset().get(pk=order.pk)
        return Response(self.get_serializer(order).data, status=status)

    @extend_schema(request=FromRequestsSerializer, responses={201: PurchaseOrderSerializer})
    @action(detail=False, methods=["post"], url_path="from-requests")
    def from_requests(self, request):
        payload = FromRequestsSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        lines = list(
            PurchaseRequestLine.objects.filter(
                pk__in=data["line_ids"],
                purchase_request__organisation_id=request.user.organisation_id,
            ).select_related("purchase_request")
        )
        if len(lines) != len(set(data["line_ids"])):
            raise serializers.ValidationError({"line_ids": ["Ligne de DA inconnue."]})
        for line in lines:
            if not has_site_perm(
                request.user, "purchasing.add_purchaseorder", line.purchase_request.site_id
            ):
                raise PermissionDenied
        supplier = Company.objects.filter(
            pk=data["supplier"], organisation_id=request.user.organisation_id
        ).first()
        if supplier is None:
            raise serializers.ValidationError({"supplier": ["Fournisseur inconnu."]})
        order = services.from_request_lines(lines, supplier=supplier, user=request.user)
        return self._respond(order, status=201)

    @extend_schema(request=None, responses=PurchaseOrderSerializer)
    @action(detail=True, methods=["post"])
    def send(self, request, pk=None):
        return self._respond(services.send(self.get_object(), user=request.user))

    @extend_schema(request=CancelSerializer, responses=PurchaseOrderSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        payload = CancelSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        order = services.cancel(
            self.get_object(), user=request.user, reason=payload.validated_data.get("reason", "")
        )
        return self._respond(order)

    @extend_schema(request=None, responses=PurchaseOrderSerializer)
    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):
        return self._respond(services.close(self.get_object(), user=request.user))

    @extend_schema(request=ConfirmSerializer, responses=PurchaseOrderSerializer)
    @action(detail=True, methods=["post"])
    def confirm(self, request, pk=None):
        """Accusé de réception : n° du fournisseur et date promise de chaque ligne."""
        order = self.get_object()
        payload = ConfirmSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        by_id = {line.pk: line for line in order.lines.all()}
        unknown = [row["id"] for row in data["lines"] if row["id"] not in by_id]
        if unknown:
            raise serializers.ValidationError({"lines": ["Ligne inconnue sur ce BC."]})
        order = tracking.confirm(
            order,
            user=request.user,
            supplier_order_ref=data.get("supplier_order_ref", ""),
            lines=[(by_id[row["id"]], row["promised_on"]) for row in data["lines"]],
        )
        return self._respond(order)

    @extend_schema(request=RemindSerializer, responses=PurchaseOrderSerializer)
    @action(detail=True, methods=["post"])
    def remind(self, request, pk=None):
        """Relance immédiate du fournisseur par e-mail (toutes les lignes ouvertes)."""
        payload = RemindSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        order = self.get_object()
        reminders.remind_now(
            order, user=request.user, comment=payload.validated_data.get("comment", "")
        )
        return self._respond(order)

    @extend_schema(responses=OrderQualitySerializer)
    @action(detail=True, methods=["get"], pagination_class=None)
    def quality(self, request, pk=None):
        """Qualité du BC : commandé, reçu, conforme, non conforme, à temps (lignes et total)."""
        return Response(OrderQualitySerializer(quality.order_quality(self.get_object())).data)

    @extend_schema(responses={(200, "application/pdf"): OpenApiTypes.BINARY})
    @action(detail=True, methods=["get"], pagination_class=None)
    def pdf(self, request, pk=None):
        order = self.get_object()
        response = HttpResponse(purchase_order_pdf(order), content_type="application/pdf")
        response["Content-Disposition"] = f'inline; filename="{order.code}.pdf"'
        return response


ORDER_PK = OpenApiParameter("order_pk", OpenApiTypes.UUID, OpenApiParameter.PATH)


@extend_schema_view(
    partial_update=extend_schema(parameters=[ORDER_PK]),
    destroy=extend_schema(parameters=[ORDER_PK]),
    reschedule=extend_schema(
        parameters=[ORDER_PK], request=RescheduleSerializer, responses=PurchaseOrderLineSerializer
    ),
)
class PurchaseOrderLineViewSet(viewsets.GenericViewSet):
    """Lignes d'un BC en brouillon : quantité, prix, TVA ; suppression."""

    serializer_class = PurchaseOrderLineSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["post", "patch", "delete", "head", "options"]

    def get_order(self) -> PurchaseOrder:
        try:
            pk = UUID(str(self.kwargs["order_pk"]))
        except ValueError:
            raise Http404 from None
        order = (
            scope_queryset(PurchaseOrder.objects.all(), self.request.user, VIEW)
            .filter(pk=pk)
            .first()
        )
        if order is None:
            raise Http404
        if self.request.method not in SAFE_METHODS and not has_site_perm(
            self.request.user, CHANGE, order.site_id
        ):
            raise PermissionDenied
        return order

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return PurchaseOrderLine.objects.none()
        return self.get_order().lines.all()

    def partial_update(self, request, order_pk=None, pk=None):
        line = self.get_object()
        serializer = self.get_serializer(line, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        for field, value in serializer.validated_data.items():
            setattr(line, field, value)
        services.save_line(line, user=request.user)
        return Response(self.get_serializer(line).data)

    def destroy(self, request, order_pk=None, pk=None):
        line = self.get_object()
        services.delete_line(line, user=request.user)
        return Response(status=204)

    @action(detail=True, methods=["post"])
    def reschedule(self, request, order_pk=None, pk=None):
        """Report de la date promise (règle 22) : motif obligatoire."""
        line = self.get_object()
        payload = RescheduleSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        line = tracking.reschedule(
            line,
            user=request.user,
            new_date=payload.validated_data["new_promised_on"],
            reason=payload.validated_data.get("reason", ""),
        )
        return Response(self.get_serializer(line).data)
