"""Demandes de prix et offres (SPEC 11.5, lot 21, E76)."""

from uuid import UUID

import django_filters
from django.http import Http404, HttpResponse
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_field
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import MethodNotAllowed, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core.api.base import SiteScopedViewSet, scope_queryset
from apps.core.models import Company, CompanyContact
from apps.core.rbac import has_site_perm, writable_sites
from apps.inventory.models import Item
from apps.purchasing.models import (
    OPEN_RFQ_STATES,
    InvitationStatus,
    PurchaseRequestLine,
    Quote,
    QuoteLine,
    Rfq,
    RfqLine,
    RfqStatus,
    RfqSupplier,
)
from apps.purchasing.services import rfq_comparison, rfqs
from apps.purchasing.services.pdf import rfq_pdf

VIEW = "purchasing.view_rfq"
ADD = "purchasing.add_rfq"
CHANGE = "purchasing.change_rfq"


# Lecture


class QuoteLineSerializer(serializers.ModelSerializer):
    offered_item_code = serializers.CharField(
        source="offered_item.code", read_only=True, allow_null=True
    )
    offered_item_name = serializers.CharField(
        source="offered_item.name", read_only=True, allow_null=True
    )

    class Meta:
        model = QuoteLine
        fields = [
            "id",
            "rfq_line",
            "offered_item",
            "offered_item_code",
            "offered_item_name",
            "quantity",
            "unit_price",
            "lead_time_days",
            "comment",
            "awarded",
        ]
        read_only_fields = fields


class QuoteSerializer(serializers.ModelSerializer):
    supplier = serializers.UUIDField(source="rfq_supplier.supplier_id", read_only=True)
    supplier_name = serializers.CharField(source="rfq_supplier.supplier.name", read_only=True)
    lines = QuoteLineSerializer(many=True, read_only=True)

    class Meta:
        model = Quote
        fields = [
            "id",
            "rfq_supplier",
            "supplier",
            "supplier_name",
            "reference",
            "received_on",
            "valid_until",
            "currency",
            "exchange_rate",
            "incoterm",
            "payment_terms",
            "shipping_fee",
            "lead_time_days",
            "status",
            "notes",
            "lines",
        ]
        read_only_fields = fields


class RfqSupplierSerializer(serializers.ModelSerializer):
    supplier_name = serializers.CharField(source="supplier.name", read_only=True)
    supplier_status = serializers.CharField(source="supplier.status", read_only=True)
    supplier_currency = serializers.CharField(source="supplier.currency", read_only=True)
    contact_name = serializers.CharField(
        source="contact.full_name", read_only=True, allow_null=True
    )
    recipients = serializers.SerializerMethodField()
    quote = serializers.SerializerMethodField()

    class Meta:
        model = RfqSupplier
        fields = [
            "id",
            "supplier",
            "supplier_name",
            "supplier_status",
            "supplier_currency",
            "contact",
            "contact_name",
            "status",
            "sent_at",
            "last_sent_at",
            "reminder_count",
            "decline_reason",
            "recipients",
            "quote",
        ]
        read_only_fields = fields

    def get_recipients(self, row) -> list[str]:
        return rfqs.recipients(row)

    @extend_schema_field(QuoteSerializer(allow_null=True))
    def get_quote(self, row) -> dict | None:
        quote = row.quote if hasattr(row, "quote") else None
        return QuoteSerializer(quote).data if quote is not None else None


class RfqLineSerializer(serializers.ModelSerializer):
    item_code = serializers.CharField(source="item.code", read_only=True, allow_null=True)
    item_name = serializers.CharField(source="item.name", read_only=True, allow_null=True)
    unit_code = serializers.CharField(source="unit.code", read_only=True, allow_null=True)
    request_codes = serializers.SerializerMethodField()
    request_line_ids = serializers.SerializerMethodField()
    awarded_quote = serializers.SerializerMethodField()

    class Meta:
        model = RfqLine
        fields = [
            "id",
            "position",
            "item",
            "item_code",
            "item_name",
            "description",
            "quantity",
            "unit_code",
            "needed_by",
            "request_codes",
            "request_line_ids",
            "awarded_quote",
        ]
        read_only_fields = fields

    def get_request_codes(self, line) -> list[str]:
        return sorted({row.purchase_request.code for row in line.request_lines.all()})

    def get_request_line_ids(self, line) -> list[UUID]:
        return [row.pk for row in line.request_lines.all()]

    def get_awarded_quote(self, line) -> UUID | None:
        return next((row.quote_id for row in line.quote_lines.all() if row.awarded), None)


class RfqOrderSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    status = serializers.CharField()
    supplier_name = serializers.CharField()


class RfqSerializer(serializers.ModelSerializer):
    site_code = serializers.CharField(source="site.code", read_only=True)
    buyer_name = serializers.CharField(source="buyer.full_name", read_only=True)
    lines = RfqLineSerializer(many=True, read_only=True)
    suppliers = RfqSupplierSerializer(many=True, read_only=True)
    invited = serializers.SerializerMethodField()
    responses = serializers.SerializerMethodField()
    is_overdue = serializers.SerializerMethodField()
    purchase_orders = serializers.SerializerMethodField()

    class Meta:
        model = Rfq
        fields = [
            "id",
            "site",
            "site_code",
            "code",
            "status",
            "buyer",
            "buyer_name",
            "response_due_on",
            "sent_at",
            "closed_at",
            "notes",
            "cancel_reason",
            "invited",
            "responses",
            "is_overdue",
            "lines",
            "suppliers",
            "purchase_orders",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "site",
            "code",
            "status",
            "buyer",
            "sent_at",
            "closed_at",
            "cancel_reason",
            "created_at",
        ]

    def get_invited(self, rfq) -> int:
        return len(rfq.suppliers.all())

    def get_responses(self, rfq) -> int:
        return sum(1 for row in rfq.suppliers.all() if row.status == InvitationStatus.RESPONDED)

    def get_is_overdue(self, rfq) -> bool:
        return (
            rfq.status == RfqStatus.SENT
            and rfq.response_due_on is not None
            and rfq.response_due_on < timezone.localdate()
            and any(row.status == InvitationStatus.INVITED for row in rfq.suppliers.all())
        )

    @extend_schema_field(RfqOrderSerializer(many=True))
    def get_purchase_orders(self, rfq) -> list[dict]:
        orders = [order for quote in rfq.quotes.all() for order in quote.purchase_orders.all()]
        return RfqOrderSerializer(
            [
                {
                    "id": order.pk,
                    "code": order.code,
                    "status": order.status,
                    "supplier_name": order.supplier.name,
                }
                for order in sorted(orders, key=lambda order: order.code)
            ],
            many=True,
        ).data


# Écriture


class DirectItemSerializer(serializers.Serializer):
    item = serializers.UUIDField()
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3)
    needed_by = serializers.DateField(required=False, allow_null=True)


class LinesInputSerializer(serializers.Serializer):
    request_line_ids = serializers.ListField(child=serializers.UUIDField(), required=False)
    items = DirectItemSerializer(many=True, required=False)


class RfqCreateSerializer(LinesInputSerializer):
    site = serializers.UUIDField()
    supplier_ids = serializers.ListField(child=serializers.UUIDField(), required=False)
    response_due_on = serializers.DateField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True)


class AddSupplierSerializer(serializers.Serializer):
    supplier = serializers.UUIDField()
    contact = serializers.UUIDField(required=False, allow_null=True)


class ReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True)


class QuoteLineInputSerializer(serializers.Serializer):
    rfq_line = serializers.UUIDField()
    unit_price = serializers.DecimalField(max_digits=16, decimal_places=4)
    quantity = serializers.DecimalField(
        max_digits=14, decimal_places=3, required=False, allow_null=True
    )
    lead_time_days = serializers.IntegerField(required=False, allow_null=True, min_value=0)
    offered_item = serializers.UUIDField(required=False, allow_null=True)
    comment = serializers.CharField(required=False, allow_blank=True)


class QuoteInputSerializer(serializers.Serializer):
    rfq_supplier = serializers.UUIDField()
    reference = serializers.CharField(required=False, allow_blank=True, max_length=60)
    received_on = serializers.DateField(required=False, allow_null=True)
    valid_until = serializers.DateField(required=False, allow_null=True)
    currency = serializers.CharField(required=False, allow_blank=True, max_length=3)
    exchange_rate = serializers.DecimalField(
        max_digits=16, decimal_places=6, required=False, allow_null=True
    )
    incoterm = serializers.CharField(required=False, allow_blank=True, max_length=3)
    payment_terms = serializers.CharField(required=False, allow_blank=True, max_length=100)
    shipping_fee = serializers.DecimalField(
        max_digits=16, decimal_places=3, required=False, allow_null=True
    )
    lead_time_days = serializers.IntegerField(required=False, allow_null=True, min_value=0)
    notes = serializers.CharField(required=False, allow_blank=True)
    lines = QuoteLineInputSerializer(many=True)


class SelectSerializer(serializers.Serializer):
    rfq_line_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, allow_null=True
    )


class SelectResultSerializer(serializers.Serializer):
    purchase_order = serializers.UUIDField(allow_null=True)
    purchase_order_code = serializers.CharField(allow_null=True)
    supplier_items = serializers.ListField(child=serializers.UUIDField())
    rfq_status = serializers.CharField()


# Comparatif et suggestions (schéma des réponses calculées)


class ComparisonQuoteSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    reference = serializers.CharField()
    received_on = serializers.DateField(allow_null=True)
    valid_until = serializers.DateField(allow_null=True)
    expired = serializers.BooleanField()
    currency = serializers.CharField()
    exchange_rate = serializers.DecimalField(max_digits=16, decimal_places=6, allow_null=True)
    incoterm = serializers.CharField()
    payment_terms = serializers.CharField()
    shipping_fee = serializers.DecimalField(max_digits=16, decimal_places=3)
    shipping_fee_tnd = serializers.DecimalField(max_digits=16, decimal_places=3, allow_null=True)
    lead_time_days = serializers.IntegerField(allow_null=True)
    status = serializers.CharField()
    notes = serializers.CharField()


class ComparisonSupplierSerializer(serializers.Serializer):
    rfq_supplier = serializers.UUIDField()
    supplier = serializers.UUIDField()
    supplier_name = serializers.CharField()
    supplier_status = serializers.CharField()
    invitation_status = serializers.CharField()
    sent_at = serializers.DateTimeField(allow_null=True)
    reminder_count = serializers.IntegerField()
    decline_reason = serializers.CharField()
    quote = ComparisonQuoteSerializer(allow_null=True)
    quoted_lines = serializers.IntegerField()
    complete = serializers.BooleanField()
    total = serializers.DecimalField(max_digits=16, decimal_places=3, allow_null=True)
    total_tnd = serializers.DecimalField(max_digits=16, decimal_places=3, allow_null=True)
    rank = serializers.IntegerField(allow_null=True)
    score = serializers.IntegerField(allow_null=True)
    no_history = serializers.BooleanField()
    best_total = serializers.BooleanField()


class ComparisonCellSerializer(serializers.Serializer):
    quote = serializers.UUIDField()
    quote_line = serializers.UUIDField()
    unit_price = serializers.DecimalField(max_digits=16, decimal_places=4)
    unit_price_tnd = serializers.DecimalField(max_digits=16, decimal_places=4, allow_null=True)
    amount_tnd = serializers.DecimalField(max_digits=16, decimal_places=3, allow_null=True)
    lead_time_days = serializers.IntegerField(allow_null=True)
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3, allow_null=True)
    offered_item = serializers.UUIDField(allow_null=True)
    offered_item_code = serializers.CharField(allow_null=True)
    offered_item_name = serializers.CharField(allow_null=True)
    comment = serializers.CharField()
    awarded = serializers.BooleanField()
    gap_percent = serializers.DecimalField(max_digits=8, decimal_places=1, allow_null=True)
    best_price = serializers.BooleanField()


class ComparisonLineSerializer(serializers.Serializer):
    rfq_line = serializers.UUIDField()
    position = serializers.IntegerField()
    item = serializers.UUIDField(allow_null=True)
    item_code = serializers.CharField(allow_null=True)
    item_name = serializers.CharField(allow_null=True)
    description = serializers.CharField()
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3)
    unit_code = serializers.CharField(allow_null=True)
    needed_by = serializers.DateField(allow_null=True)
    estimated_unit_price = serializers.DecimalField(
        max_digits=16, decimal_places=4, allow_null=True
    )
    request_codes = serializers.ListField(child=serializers.CharField())
    awarded_quote = serializers.UUIDField(allow_null=True)
    cells = serializers.ListField(child=ComparisonCellSerializer(allow_null=True))


class ComparisonSerializer(serializers.Serializer):
    rfq = serializers.UUIDField()
    currency = serializers.CharField()
    suppliers = ComparisonSupplierSerializer(many=True)
    lines = ComparisonLineSerializer(many=True)


class SuggestionSerializer(serializers.Serializer):
    supplier = serializers.UUIDField()
    supplier_name = serializers.CharField()
    status = serializers.CharField()
    items = serializers.IntegerField()
    best_rank = serializers.IntegerField()
    is_main = serializers.BooleanField()
    consulted = serializers.BooleanField()


# Vues


class RfqFilter(django_filters.FilterSet):
    supplier = django_filters.UUIDFilter(method="filter_supplier")
    open = django_filters.BooleanFilter(method="filter_open")
    overdue = django_filters.BooleanFilter(method="filter_overdue")

    class Meta:
        model = Rfq
        fields = ["status", "site"]

    def filter_supplier(self, queryset, name, value):
        return queryset.filter(suppliers__supplier_id=value).distinct()

    def filter_open(self, queryset, name, value):
        if value is None:
            return queryset
        if value:
            return queryset.filter(status__in=OPEN_RFQ_STATES)
        return queryset.exclude(status__in=OPEN_RFQ_STATES)

    def filter_overdue(self, queryset, name, value):
        if not value:
            return queryset
        return queryset.filter(
            status=RfqStatus.SENT,
            response_due_on__lt=timezone.localdate(),
            suppliers__status=InvitationStatus.INVITED,
        ).distinct()


ROW = OpenApiParameter("row_id", OpenApiTypes.UUID, OpenApiParameter.PATH)
LINE = OpenApiParameter("line_id", OpenApiTypes.UUID, OpenApiParameter.PATH)


def _uuid(value) -> UUID:
    try:
        return UUID(str(value))
    except ValueError:
        raise Http404 from None


class RfqViewSet(SiteScopedViewSet):
    """Demandes de prix des sites lisibles ; écriture : acheteur (et administrateur) du site."""

    queryset = Rfq.objects.select_related("site", "buyer", "organisation").prefetch_related(
        "lines__item",
        "lines__unit",
        "lines__request_lines__purchase_request",
        "lines__quote_lines",
        "suppliers__supplier__contacts",
        "suppliers__contact",
        "suppliers__quote__lines__offered_item",
        "suppliers__quote__rfq_supplier__supplier",
        "quotes__purchase_orders__supplier",
    )
    serializer_class = RfqSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    permission_map = {
        "list": VIEW,
        "retrieve": VIEW,
        "comparison": VIEW,
        "suggestions": VIEW,
        "supplier_pdf": VIEW,
        "create": ADD,
        "partial_update": CHANGE,
        "send": CHANGE,
        "close": CHANGE,
        "cancel": CHANGE,
        "add_lines": CHANGE,
        "remove_line": CHANGE,
        "add_supplier": CHANGE,
        "remove_supplier": CHANGE,
        "send_to_supplier": CHANGE,
        "decline_supplier": CHANGE,
        "quotes": CHANGE,
        "destroy": CHANGE,
    }
    filterset_class = RfqFilter
    search_fields = ["code", "lines__item__code", "lines__item__name", "suppliers__supplier__name"]
    ordering_fields = ["created_at", "code", "response_due_on"]
    ordering = ["-created_at"]

    def _respond(self, rfq, status=200):
        rfq = self.get_queryset().get(pk=rfq.pk)
        return Response(
            RfqSerializer(rfq, context=self.get_serializer_context()).data, status=status
        )

    def _request_lines(self, ids) -> list[PurchaseRequestLine]:
        ids = list(dict.fromkeys(ids or []))
        lines = list(
            PurchaseRequestLine.objects.filter(
                pk__in=ids, purchase_request__organisation_id=self.request.user.organisation_id
            )
        )
        if len(lines) != len(ids):
            raise serializers.ValidationError({"request_line_ids": ["Ligne de DA inconnue."]})
        return lines

    def _items(self, rows) -> list[dict]:
        rows = rows or []
        found = Item.objects.filter(
            pk__in=[row["item"] for row in rows], organisation_id=self.request.user.organisation_id
        ).in_bulk()
        if any(row["item"] not in found for row in rows):
            raise serializers.ValidationError({"items": ["Article inconnu."]})
        return [
            {
                "item": found[row["item"]],
                "quantity": row["quantity"],
                "needed_by": row.get("needed_by"),
            }
            for row in rows
        ]

    def _company(self, pk) -> Company:
        company = Company.objects.filter(
            pk=pk, organisation_id=self.request.user.organisation_id
        ).first()
        if company is None:
            raise serializers.ValidationError({"supplier": ["Fournisseur inconnu."]})
        return company

    def _row(self, rfq, row_id) -> RfqSupplier:
        row = rfq.suppliers.filter(pk=_uuid(row_id)).select_related("supplier", "rfq").first()
        if row is None:
            raise Http404
        return row

    @extend_schema(request=RfqCreateSerializer, responses={201: RfqSerializer})
    def create(self, request, *args, **kwargs):
        payload = RfqCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        site = writable_sites(request.user, ADD).filter(pk=data["site"]).first()
        if site is None:
            raise serializers.ValidationError({"site": ["Site inconnu."]})
        rfq = rfqs.create(
            site=site,
            user=request.user,
            request_lines=self._request_lines(data.get("request_line_ids")),
            items=self._items(data.get("items")),
            suppliers=[self._company(pk) for pk in data.get("supplier_ids") or []],
            response_due_on=data.get("response_due_on"),
            notes=data.get("notes", ""),
        )
        return self._respond(rfq, status=201)

    def perform_update(self, serializer):
        fields = {
            key: value
            for key, value in serializer.validated_data.items()
            if key in {"response_due_on", "notes"}
        }
        serializer.instance = rfqs.update(serializer.instance, user=self.request.user, **fields)

    def destroy(self, request, *args, **kwargs):
        raise MethodNotAllowed("DELETE")

    @extend_schema(request=None, responses=RfqSerializer)
    @action(detail=True, methods=["post"])
    def send(self, request, pk=None):
        return self._respond(rfqs.send(self.get_object(), user=request.user))

    @extend_schema(request=None, responses=RfqSerializer)
    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):
        return self._respond(rfqs.close(self.get_object(), user=request.user))

    @extend_schema(request=ReasonSerializer, responses=RfqSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        payload = ReasonSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        rfq = rfqs.cancel(
            self.get_object(), user=request.user, reason=payload.validated_data.get("reason", "")
        )
        return self._respond(rfq)

    @extend_schema(responses=ComparisonSerializer)
    @action(detail=True, methods=["get"], pagination_class=None)
    def comparison(self, request, pk=None):
        return Response(ComparisonSerializer(rfq_comparison.compare(self.get_object())).data)

    @extend_schema(responses=SuggestionSerializer(many=True))
    @action(detail=True, methods=["get"], pagination_class=None)
    def suggestions(self, request, pk=None):
        return Response(
            SuggestionSerializer(rfqs.suggest_suppliers(self.get_object()), many=True).data
        )

    @extend_schema(request=LinesInputSerializer, responses=RfqSerializer)
    @action(detail=True, methods=["post"], url_path="lines")
    def add_lines(self, request, pk=None):
        rfq = self.get_object()
        payload = LinesInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        rfqs.add_lines(
            rfq,
            user=request.user,
            request_lines=self._request_lines(data.get("request_line_ids")),
            items=self._items(data.get("items")),
        )
        return self._respond(rfq)

    @extend_schema(parameters=[LINE], request=None, responses=RfqSerializer)
    @action(detail=True, methods=["delete"], url_path=r"lines/(?P<line_id>[^/.]+)")
    def remove_line(self, request, pk=None, line_id=None):
        rfq = self.get_object()
        line = rfq.lines.filter(pk=_uuid(line_id)).first()
        if line is None:
            raise Http404
        rfqs.remove_line(line, user=request.user)
        return self._respond(rfq)

    @extend_schema(request=AddSupplierSerializer, responses=RfqSerializer)
    @action(detail=True, methods=["post"], url_path="suppliers")
    def add_supplier(self, request, pk=None):
        rfq = self.get_object()
        payload = AddSupplierSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        supplier = self._company(payload.validated_data["supplier"])
        contact = None
        if payload.validated_data.get("contact"):
            contact = CompanyContact.objects.filter(
                pk=payload.validated_data["contact"], company=supplier
            ).first()
            if contact is None:
                raise serializers.ValidationError({"contact": ["Contact inconnu."]})
        rfqs.add_supplier(rfq, supplier, user=request.user, contact=contact)
        return self._respond(rfq)

    @extend_schema(parameters=[ROW], request=None, responses=RfqSerializer)
    @action(detail=True, methods=["delete"], url_path=r"suppliers/(?P<row_id>[^/.]+)")
    def remove_supplier(self, request, pk=None, row_id=None):
        rfq = self.get_object()
        rfqs.remove_supplier(self._row(rfq, row_id), user=request.user)
        return self._respond(rfq)

    @extend_schema(parameters=[ROW], request=None, responses=RfqSerializer)
    @action(detail=True, methods=["post"], url_path=r"suppliers/(?P<row_id>[^/.]+)/send")
    def send_to_supplier(self, request, pk=None, row_id=None):
        rfq = self.get_object()
        rfqs.send_to(self._row(rfq, row_id), user=request.user)
        return self._respond(rfq)

    @extend_schema(parameters=[ROW], request=ReasonSerializer, responses=RfqSerializer)
    @action(detail=True, methods=["post"], url_path=r"suppliers/(?P<row_id>[^/.]+)/decline")
    def decline_supplier(self, request, pk=None, row_id=None):
        rfq = self.get_object()
        payload = ReasonSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        rfqs.decline(
            self._row(rfq, row_id),
            user=request.user,
            reason=payload.validated_data.get("reason", ""),
        )
        return self._respond(rfq)

    @extend_schema(parameters=[ROW], responses={(200, "application/pdf"): OpenApiTypes.BINARY})
    @action(
        detail=True,
        methods=["get"],
        url_path=r"suppliers/(?P<row_id>[^/.]+)/pdf",
        pagination_class=None,
    )
    def supplier_pdf(self, request, pk=None, row_id=None):
        rfq = self.get_object()
        row = self._row(rfq, row_id)
        response = HttpResponse(rfq_pdf(row), content_type="application/pdf")
        response["Content-Disposition"] = f'inline; filename="{rfq.code}.pdf"'
        return response

    @extend_schema(request=QuoteInputSerializer, responses=RfqSerializer)
    @action(detail=True, methods=["post"])
    def quotes(self, request, pk=None):
        """Crée ou remplace l'offre d'un fournisseur consulté."""
        rfq = self.get_object()
        payload = QuoteInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        row = self._row(rfq, data.pop("rfq_supplier"))
        lines_by_id = {line.pk: line for line in rfq.lines.select_related("item")}
        offered_ids = [line["offered_item"] for line in data["lines"] if line.get("offered_item")]
        offered = Item.objects.filter(
            pk__in=offered_ids, organisation_id=request.user.organisation_id
        ).in_bulk()
        lines = []
        for line in data.pop("lines"):
            if line["rfq_line"] not in lines_by_id:
                raise serializers.ValidationError({"lines": ["Ligne inconnue sur cette demande."]})
            if line.get("offered_item") and line["offered_item"] not in offered:
                raise serializers.ValidationError({"lines": ["Article équivalent inconnu."]})
            lines.append(
                {
                    **line,
                    "rfq_line": lines_by_id[line["rfq_line"]],
                    "offered_item": offered.get(line.get("offered_item")),
                }
            )
        for key in ("shipping_fee",):
            if data.get(key) is None:
                data.pop(key, None)
        rfqs.record_quote(row, user=request.user, lines=lines, **data)
        return self._respond(rfq)


class QuoteViewSet(mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Offre saisie ; « Retenir » → BC brouillon (lignes de DA) et conditions d'achat."""

    serializer_class = QuoteSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Quote.objects.none()
        return scope_queryset(
            Quote.objects.select_related("rfq", "rfq_supplier__supplier").prefetch_related(
                "lines__offered_item"
            ),
            self.request.user,
            VIEW,
            site_id_lookup="rfq__site_id",
            organisation_lookup="rfq__organisation",
        )

    @extend_schema(request=SelectSerializer, responses=SelectResultSerializer)
    @action(detail=True, methods=["post"])
    def select(self, request, pk=None):
        quote = self.get_object()
        if not has_site_perm(request.user, CHANGE, quote.rfq.site_id):
            raise PermissionDenied
        payload = SelectSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        result = rfqs.select(
            quote, user=request.user, rfq_line_ids=payload.validated_data.get("rfq_line_ids")
        )
        order = result["purchase_order"]
        quote.rfq.refresh_from_db()
        return Response(
            SelectResultSerializer(
                {
                    "purchase_order": order.pk if order is not None else None,
                    "purchase_order_code": order.code if order is not None else None,
                    "supplier_items": [row.pk for row in result["supplier_items"]],
                    "rfq_status": quote.rfq.status,
                }
            ).data
        )
