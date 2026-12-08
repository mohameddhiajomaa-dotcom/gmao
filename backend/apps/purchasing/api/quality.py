"""Qualité des commandes et des fournisseurs, historique des commandes d'un article (lot 10.2)."""

from datetime import date, timedelta

from django.http import Http404
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.models import Company
from apps.core.rbac import site_access
from apps.inventory.models import Item
from apps.purchasing.services import quality

VIEW = "purchasing.view_purchaseorder"
QTY = {"max_digits": 14, "decimal_places": 3}
RATE = {"allow_null": True}


class QualityRowSerializer(serializers.Serializer):
    line = serializers.UUIDField(required=False)
    label = serializers.CharField(required=False)
    ordered = serializers.DecimalField(**QTY)
    received = serializers.DecimalField(**QTY)
    accepted = serializers.DecimalField(**QTY)
    rejected = serializers.DecimalField(**QTY)
    on_time = serializers.DecimalField(**QTY)
    late = serializers.DecimalField(**QTY)
    remaining = serializers.DecimalField(**QTY)
    conformity_rate = serializers.FloatField(**RATE)
    on_time_rate = serializers.FloatField(**RATE)
    fill_rate = serializers.FloatField(**RATE)


class OrderQualitySerializer(serializers.Serializer):
    lines = QualityRowSerializer(many=True)
    totals = QualityRowSerializer()
    open_nonconformities = serializers.IntegerField()


class MonthlyQualitySerializer(serializers.Serializer):
    month = serializers.CharField()
    received_lines = serializers.IntegerField()
    on_time_rate = serializers.FloatField(**RATE)
    conformity_rate = serializers.FloatField(**RATE)


class OpenOrdersSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    amount = serializers.DecimalField(max_digits=16, decimal_places=3)


class SupplierQualitySerializer(serializers.Serializer):
    start = serializers.DateField()
    end = serializers.DateField()
    received_lines = serializers.IntegerField()
    on_time_rate = serializers.FloatField(**RATE)
    conformity_rate = serializers.FloatField(**RATE)
    avg_delay_days = serializers.FloatField(**RATE)
    lead_time_deviation_days = serializers.FloatField(**RATE)
    lead_time_compliance_rate = serializers.FloatField(**RATE)
    price_compliance_rate = serializers.FloatField(**RATE)
    confirmation_rate = serializers.FloatField(**RATE)
    avg_reschedules = serializers.FloatField(**RATE)
    open_orders = OpenOrdersSerializer()
    late_lines = serializers.IntegerField()
    at_risk_lines = serializers.IntegerField()
    open_nonconformities = serializers.IntegerField()
    monthly = MonthlyQualitySerializer(many=True)


class PurchaseHistoryLineSerializer(serializers.Serializer):
    order_id = serializers.UUIDField()
    order_code = serializers.CharField()
    order_status = serializers.CharField()
    site_code = serializers.CharField()
    supplier = serializers.UUIDField()
    supplier_name = serializers.CharField()
    ordered_on = serializers.DateField(allow_null=True)
    quantity_ordered = serializers.DecimalField(**QTY)
    quantity_received = serializers.DecimalField(**QTY)
    quantity_accepted = serializers.DecimalField(**QTY)
    quantity_rejected = serializers.DecimalField(**QTY)
    unit_price = serializers.DecimalField(max_digits=16, decimal_places=4)
    currency = serializers.CharField()
    unit_cost_tnd = serializers.DecimalField(max_digits=16, decimal_places=4, allow_null=True)
    amount_tnd = serializers.DecimalField(max_digits=16, decimal_places=3, allow_null=True)
    reference_date = serializers.DateField(allow_null=True)
    last_receipt_on = serializers.DateField(allow_null=True)
    on_time = serializers.BooleanField(allow_null=True)
    delay_days = serializers.IntegerField()
    tracking_status = serializers.CharField(allow_blank=True)


class SupplierSummarySerializer(serializers.Serializer):
    supplier = serializers.UUIDField()
    supplier_name = serializers.CharField()
    orders = serializers.IntegerField()
    quantity_ordered = serializers.DecimalField(**QTY)
    quantity_accepted = serializers.DecimalField(**QTY)
    quantity_rejected = serializers.DecimalField(**QTY)
    on_time_rate = serializers.FloatField(**RATE)
    conformity_rate = serializers.FloatField(**RATE)
    avg_cost_tnd = serializers.DecimalField(max_digits=16, decimal_places=3, allow_null=True)
    last_cost_tnd = serializers.DecimalField(max_digits=16, decimal_places=4, allow_null=True)
    last_ordered_on = serializers.DateField(allow_null=True)


class ItemPurchaseHistorySerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.CharField(allow_null=True)
    previous = serializers.CharField(allow_null=True)
    results = PurchaseHistoryLineSerializer(many=True)
    by_supplier = SupplierSummarySerializer(many=True)


PERIOD = [
    OpenApiParameter("from", OpenApiTypes.DATE, description="Début (12 mois par défaut)"),
    OpenApiParameter("to", OpenApiTypes.DATE, description="Fin (aujourd'hui par défaut)"),
]


def period(request) -> tuple[date, date]:
    """Bornes `from` et `to` (incluses) ; par défaut les 12 derniers mois."""
    today = timezone.localdate()
    try:
        end = (
            date.fromisoformat(request.query_params["to"])
            if "to" in request.query_params
            else today
        )
        start = (
            date.fromisoformat(request.query_params["from"])
            if "from" in request.query_params
            else end - timedelta(days=365)
        )
    except ValueError:
        raise serializers.ValidationError({"from": ["Date invalide (AAAA-MM-JJ)."]}) from None
    if start > end:
        raise serializers.ValidationError({"from": ["Le début doit précéder la fin."]})
    return start, end


def readable_sites(user) -> set | None:
    """Sites où l'utilisateur lit les BC (`None` = tous) ; 403 s'il n'en lit aucun."""
    access = site_access(user, VIEW)
    if access.all_sites:
        return None
    if not access.site_ids:
        raise PermissionDenied
    return set(access.site_ids)


class SupplierQualityView(APIView):
    """Évaluation d'un fournisseur sur la période (SPEC 11.7), sur les sites de l'utilisateur."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter("company_pk", OpenApiTypes.UUID, OpenApiParameter.PATH),
            *PERIOD,
        ],
        responses=SupplierQualitySerializer,
    )
    def get(self, request, company_pk):
        sites = readable_sites(request.user)
        company = Company.objects.filter(
            pk=company_pk, organisation_id=request.user.organisation_id
        ).first()
        if company is None:
            raise Http404
        start, end = period(request)
        result = quality.supplier_quality(company, start=start, end=end, site_ids=sites)
        return Response(SupplierQualitySerializer({**result, "start": start, "end": end}).data)


class HistoryPagination(PageNumberPagination):
    page_size = 25
    page_size_query_param = "page_size"
    max_page_size = 200


class ItemPurchaseHistoryView(APIView):
    """Historique des commandes d'un article, fournisseur par fournisseur, en TND."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter("item_pk", OpenApiTypes.UUID, OpenApiParameter.PATH),
            OpenApiParameter("supplier", OpenApiTypes.UUID),
            OpenApiParameter("page", OpenApiTypes.INT),
            OpenApiParameter("page_size", OpenApiTypes.INT),
            OpenApiParameter("from", OpenApiTypes.DATE),
            OpenApiParameter("to", OpenApiTypes.DATE),
        ],
        responses=ItemPurchaseHistorySerializer,
    )
    def get(self, request, item_pk):
        sites = readable_sites(request.user)
        item = Item.objects.filter(pk=item_pk, organisation_id=request.user.organisation_id).first()
        if item is None:
            raise Http404
        supplier = None
        if request.query_params.get("supplier"):
            supplier = Company.objects.filter(
                pk=request.query_params["supplier"], organisation_id=request.user.organisation_id
            ).first()
            if supplier is None:
                raise serializers.ValidationError({"supplier": ["Fournisseur inconnu."]})
        start = end = None
        if "from" in request.query_params or "to" in request.query_params:
            start, end = period(request)
        history = quality.item_purchase_history(
            item, site_ids=sites, start=start, end=end, supplier=supplier
        )
        paginator = HistoryPagination()
        page = paginator.paginate_queryset(history["lines"], request, view=self)
        return Response(
            ItemPurchaseHistorySerializer(
                {
                    "count": paginator.page.paginator.count,
                    "next": paginator.get_next_link(),
                    "previous": paginator.get_previous_link(),
                    "results": page,
                    "by_supplier": history["by_supplier"],
                }
            ).data
        )
