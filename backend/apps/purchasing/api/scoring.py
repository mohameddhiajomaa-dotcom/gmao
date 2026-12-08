"""Pondération des critères (AHP) et classements des fournisseurs (lot 10.2)."""

from django.db.models import Q
from django.http import Http404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.api.base import HasOrganisationPermission
from apps.core.rbac import has_perm_somewhere, site_access
from apps.inventory.models import Item
from apps.purchasing.api.quality import PERIOD, HistoryPagination, period
from apps.purchasing.services import ahp, ranking

VIEW_SCORING = "purchasing.view_supplierscoring"
CHANGE_SCORING = "purchasing.change_supplierscoring"
VIEW_CONDITIONS = "purchasing.view_supplieritem"


class ComparisonsSerializer(serializers.Serializer):
    comparisons = serializers.DictField(child=serializers.FloatField())


class ScoringPreviewSerializer(serializers.Serializer):
    weights = serializers.DictField(child=serializers.FloatField())
    consistency_ratio = serializers.FloatField()
    consistent = serializers.BooleanField()


class SupplierScoringSerializer(ScoringPreviewSerializer):
    criteria = serializers.ListField(child=serializers.CharField())
    pairs = serializers.ListField(child=serializers.CharField())
    comparisons = serializers.DictField(child=serializers.FloatField())
    updated_at = serializers.DateTimeField()
    updated_by_name = serializers.CharField(allow_null=True)
    can_edit = serializers.BooleanField()


def _payload(scoring, user) -> dict:
    ratio = float(scoring.consistency_ratio)
    return {
        "criteria": list(ahp.CRITERIA),
        "pairs": list(ahp.PAIRS),
        "comparisons": scoring.comparisons,
        "weights": scoring.weights,
        "consistency_ratio": ratio,
        "consistent": ratio <= ahp.MAX_CR,
        "updated_at": scoring.updated_at,
        "updated_by_name": scoring.updated_by.full_name if scoring.updated_by_id else None,
        "can_edit": site_access(user, CHANGE_SCORING).all_sites,
    }


class SupplierScoringView(APIView):
    """Pondération de l'organisation : lecture avec le droit sur un site ; écriture avec un rôle
    valable sur tous les sites (acheteur, administrateur)."""

    permission_classes = [IsAuthenticated, HasOrganisationPermission]

    def get_required_permission(self) -> str:
        return VIEW_SCORING if self.request.method in ("GET", "HEAD", "OPTIONS") else CHANGE_SCORING

    @extend_schema(responses=SupplierScoringSerializer)
    def get(self, request):
        scoring = ahp.current(request.user.organisation)
        return Response(SupplierScoringSerializer(_payload(scoring, request.user)).data)

    @extend_schema(request=ComparisonsSerializer, responses=SupplierScoringSerializer)
    def put(self, request):
        payload = ComparisonsSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        scoring = ahp.save(
            request.user.organisation, payload.validated_data["comparisons"], user=request.user
        )
        return Response(SupplierScoringSerializer(_payload(scoring, request.user)).data)


class SupplierScoringPreviewView(APIView):
    """Poids et cohérence d'un jeu de comparaisons, sans rien enregistrer (aperçu en direct)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(request=ComparisonsSerializer, responses=ScoringPreviewSerializer)
    def post(self, request):
        if not has_perm_somewhere(request.user, VIEW_SCORING):
            raise PermissionDenied
        payload = ComparisonsSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        return Response(
            ScoringPreviewSerializer(ahp.evaluate(payload.validated_data["comparisons"])).data
        )


# Classements


class RankingRowSerializer(serializers.Serializer):
    supplier_item = serializers.UUIDField()
    supplier = serializers.UUIDField()
    supplier_name = serializers.CharField()
    is_main = serializers.BooleanField()
    preference_rank = serializers.IntegerField()
    unit_price = serializers.DecimalField(max_digits=16, decimal_places=4)
    currency = serializers.CharField()
    price_tnd = serializers.DecimalField(max_digits=16, decimal_places=3, allow_null=True)
    lead_time_days = serializers.FloatField(allow_null=True)
    lead_time_source = serializers.ChoiceField(choices=["REAL", "ANNOUNCED"])
    on_time_rate = serializers.FloatField(allow_null=True)
    conformity_rate = serializers.FloatField(allow_null=True)
    no_history = serializers.BooleanField()
    scores = serializers.DictField(child=serializers.FloatField())
    estimated = serializers.ListField(child=serializers.CharField())
    total = serializers.FloatField()
    rank = serializers.IntegerField()


class ItemRankingSerializer(serializers.Serializer):
    weights = serializers.DictField(child=serializers.FloatField())
    consistency_ratio = serializers.FloatField()
    rows = RankingRowSerializer(many=True)


class RankingSummarySerializer(serializers.Serializer):
    item = serializers.UUIDField()
    item_code = serializers.CharField()
    item_name = serializers.CharField()
    candidates = serializers.IntegerField()
    main_supplier_name = serializers.CharField(allow_null=True)
    main_total = serializers.FloatField(allow_null=True)
    best_supplier_item = serializers.UUIDField()
    best_supplier_name = serializers.CharField()
    best_total = serializers.FloatField()
    main_is_best = serializers.BooleanField()


class RankingSummaryPageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.CharField(allow_null=True)
    previous = serializers.CharField(allow_null=True)
    results = RankingSummarySerializer(many=True)


class SupplierEvaluationRowSerializer(serializers.Serializer):
    supplier = serializers.UUIDField()
    supplier_name = serializers.CharField()
    received_lines = serializers.IntegerField()
    price_compliance_rate = serializers.FloatField(allow_null=True)
    lead_time_compliance_rate = serializers.FloatField(allow_null=True)
    on_time_rate = serializers.FloatField(allow_null=True)
    conformity_rate = serializers.FloatField(allow_null=True)
    avg_delay_days = serializers.FloatField(allow_null=True)
    lead_time_deviation_days = serializers.FloatField(allow_null=True)
    open_nonconformities = serializers.IntegerField()
    scores = serializers.DictField(child=serializers.FloatField())
    estimated = serializers.ListField(child=serializers.CharField())
    total = serializers.FloatField()
    rank = serializers.IntegerField()


def _require(user, perm: str) -> None:
    if not has_perm_somewhere(user, perm):
        raise PermissionDenied


class ItemSupplierRankingView(APIView):
    """Classement des fournisseurs d'un article (poids AHP de l'organisation)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[OpenApiParameter("item_pk", OpenApiTypes.UUID, OpenApiParameter.PATH)],
        responses=ItemRankingSerializer,
    )
    def get(self, request, item_pk):
        _require(request.user, VIEW_CONDITIONS)
        item = Item.objects.filter(pk=item_pk, organisation_id=request.user.organisation_id).first()
        if item is None:
            raise Http404
        return Response(ItemRankingSerializer(ranking.rank_item(item)).data)


class SupplierRankingsView(APIView):
    """Articles ayant au moins deux fournisseurs classés : principal et meilleur."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter("category", OpenApiTypes.UUID),
            OpenApiParameter("search", OpenApiTypes.STR),
            OpenApiParameter("mismatch", OpenApiTypes.BOOL),
            OpenApiParameter("page", OpenApiTypes.INT),
            OpenApiParameter("page_size", OpenApiTypes.INT),
        ],
        responses=RankingSummaryPageSerializer,
    )
    def get(self, request):
        _require(request.user, VIEW_CONDITIONS)
        items = (
            Item.objects.filter(
                organisation_id=request.user.organisation_id, supplier_items__is_active=True
            )
            .distinct()
            .order_by("code")
        )
        category = request.query_params.get("category")
        if category:
            items = items.filter(Q(category_id=category) | Q(category__parent_id=category))
        search = (request.query_params.get("search") or "").strip()
        if search:
            items = items.filter(Q(code__icontains=search) | Q(name__icontains=search))
        rows = ranking.rank_items(request.user.organisation, items)
        if request.query_params.get("mismatch") in ("true", "1"):
            rows = [row for row in rows if not row["main_is_best"]]
        paginator = HistoryPagination()
        page = paginator.paginate_queryset(rows, request, view=self)
        return Response(
            RankingSummaryPageSerializer(
                {
                    "count": paginator.page.paginator.count,
                    "next": paginator.get_next_link(),
                    "previous": paginator.get_previous_link(),
                    "results": page,
                }
            ).data
        )


class SupplierEvaluationView(APIView):
    """Classement global des fournisseurs (SPEC 11.7) sur la période (12 mois par défaut)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(parameters=PERIOD, responses=SupplierEvaluationRowSerializer(many=True))
    def get(self, request):
        _require(request.user, VIEW_SCORING)
        start, end = period(request)
        rows = ranking.rank_suppliers(request.user.organisation, start=start, end=end)
        return Response(SupplierEvaluationRowSerializer(rows, many=True).data)
