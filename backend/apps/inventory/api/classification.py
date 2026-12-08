"""Classification multicritère des articles (lot 11.1) : pondération des critères,
classification calculée."""

from decimal import Decimal

import django_filters
from django.db.models import F, Q
from django.utils.translation import gettext_lazy
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.ahp import MAX_CR
from apps.core.api.base import HasOrganisationPermission
from apps.core.rbac import has_perm_somewhere, site_access
from apps.inventory.models import Item, ItemClassification, SupplyPolicy
from apps.inventory.services import classification

VIEW_SCORING = "inventory.view_itemscoring"
CHANGE_SCORING = "inventory.change_itemscoring"


class ItemComparisonsSerializer(serializers.Serializer):
    comparisons = serializers.DictField(child=serializers.FloatField())


class ItemScoringPreviewSerializer(serializers.Serializer):
    weights = serializers.DictField(child=serializers.FloatField())
    consistency_ratio = serializers.FloatField()
    consistent = serializers.BooleanField()


class ItemScoringSerializer(ItemScoringPreviewSerializer):
    criteria = serializers.ListField(child=serializers.CharField())
    pairs = serializers.ListField(child=serializers.CharField())
    comparisons = serializers.DictField(child=serializers.FloatField())
    updated_at = serializers.DateTimeField()
    updated_by_name = serializers.CharField(allow_null=True)
    can_edit = serializers.BooleanField()


def _payload(scoring, user) -> dict:
    ratio = float(scoring.consistency_ratio)
    return {
        "criteria": list(classification.CRITERIA),
        "pairs": list(classification.PAIRS),
        "comparisons": scoring.comparisons,
        "weights": scoring.weights,
        "consistency_ratio": ratio,
        "consistent": ratio <= MAX_CR,
        "updated_at": scoring.updated_at,
        "updated_by_name": scoring.updated_by.full_name if scoring.updated_by_id else None,
        "can_edit": site_access(user, CHANGE_SCORING).all_sites,
    }


class ItemScoringView(APIView):
    """Pondération des critères des articles : lecture avec le droit sur un site ; écriture
    avec un rôle valable sur tous les sites (magasinier, administrateur)."""

    permission_classes = [IsAuthenticated, HasOrganisationPermission]

    def get_required_permission(self) -> str:
        return VIEW_SCORING if self.request.method in ("GET", "HEAD", "OPTIONS") else CHANGE_SCORING

    @extend_schema(responses=ItemScoringSerializer)
    def get(self, request):
        scoring = classification.current_scoring(request.user.organisation)
        return Response(ItemScoringSerializer(_payload(scoring, request.user)).data)

    @extend_schema(request=ItemComparisonsSerializer, responses=ItemScoringSerializer)
    def put(self, request):
        payload = ItemComparisonsSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        scoring = classification.save_scoring(
            request.user.organisation, payload.validated_data["comparisons"], user=request.user
        )
        return Response(ItemScoringSerializer(_payload(scoring, request.user)).data)


class ItemScoringPreviewView(APIView):
    """Poids et cohérence d'un jeu de comparaisons, sans rien enregistrer."""

    permission_classes = [IsAuthenticated]

    @extend_schema(request=ItemComparisonsSerializer, responses=ItemScoringPreviewSerializer)
    def post(self, request):
        if not has_perm_somewhere(request.user, VIEW_SCORING):
            raise PermissionDenied
        payload = ItemComparisonsSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        return Response(
            ItemScoringPreviewSerializer(
                classification.evaluate(payload.validated_data["comparisons"])
            ).data
        )


# Classification des articles (tâche 2)

VIEW_CLASSIFICATION = "inventory.view_item"
SET_POLICY = "inventory.set_supply_policy"


class ItemClassificationFilter(django_filters.FilterSet):
    importance = django_filters.CharFilter(field_name="importance", lookup_expr="iexact")
    xyz = django_filters.CharFilter(field_name="xyz", lookup_expr="iexact")
    fsn = django_filters.CharFilter(field_name="fsn", lookup_expr="iexact")
    segment = django_filters.CharFilter(field_name="segment", lookup_expr="iexact")
    category = django_filters.UUIDFilter(
        method="filter_category",
        help_text=gettext_lazy("Une famille inclut ses sous-familles."),
    )
    item = django_filters.UUIDFilter(field_name="item_id")
    to_confirm = django_filters.BooleanFilter(
        method="filter_to_confirm",
        help_text=gettext_lazy("Politique pas encore choisie (la proposition s'applique)."),
    )
    policy_mismatch = django_filters.BooleanFilter(
        method="filter_policy_mismatch",
        help_text=gettext_lazy("Politique choisie différente de la proposée."),
    )

    class Meta:
        model = ItemClassification
        fields = ["importance", "xyz", "fsn", "segment", "category", "item"]

    def filter_category(self, queryset, name, value):
        return queryset.filter(Q(item__category_id=value) | Q(item__category__parent_id=value))

    def filter_to_confirm(self, queryset, name, value):
        if value is None:
            return queryset
        chosen = Q(item__supply_policy="")
        return queryset.filter(chosen) if value else queryset.exclude(chosen)

    def filter_policy_mismatch(self, queryset, name, value):
        if value is None:
            return queryset
        mismatch = ~Q(item__supply_policy="") & ~Q(item__supply_policy=F("proposed_policy"))
        return queryset.filter(mismatch) if value else queryset.exclude(mismatch)


class ItemClassificationSerializer(serializers.ModelSerializer):
    item_code = serializers.CharField(source="item.code", read_only=True)
    item_name = serializers.CharField(source="item.name", read_only=True)
    category_name = serializers.CharField(source="item.category.name", read_only=True)
    criticality = serializers.CharField(source="item.criticality", read_only=True)
    is_strategic = serializers.BooleanField(source="item.is_strategic", read_only=True)
    stock_policy = serializers.CharField(source="item.stock_policy", read_only=True)
    supply_policy = serializers.CharField(source="item.supply_policy", read_only=True)
    count_frequency_days = serializers.IntegerField(
        source="item.count_frequency_days", read_only=True, allow_null=True
    )
    scores = serializers.DictField(child=serializers.FloatField(), read_only=True)
    values = serializers.JSONField(read_only=True)
    importance = serializers.CharField(read_only=True)
    xyz = serializers.CharField(read_only=True)
    fsn = serializers.CharField(read_only=True)

    class Meta:
        model = ItemClassification
        fields = [
            "id",
            "item",
            "item_code",
            "item_name",
            "category_name",
            "criticality",
            "is_strategic",
            "stock_policy",
            "score",
            "scores",
            "values",
            "importance",
            "xyz",
            "fsn",
            "segment",
            "proposed_policy",
            "proposed_count_days",
            "supply_policy",
            "count_frequency_days",
            "reason",
            "computed_at",
        ]
        read_only_fields = fields


class MatrixCellSerializer(serializers.Serializer):
    importance = serializers.CharField()
    xyz = serializers.CharField()
    items = serializers.IntegerField()
    value = serializers.DecimalField(max_digits=16, decimal_places=3)


class FrequencyRowSerializer(serializers.Serializer):
    fsn = serializers.CharField()
    items = serializers.IntegerField()
    value = serializers.DecimalField(max_digits=16, decimal_places=3)


class ImportanceTotalsSerializer(serializers.Serializer):
    A = serializers.IntegerField()
    B = serializers.IntegerField()
    C = serializers.IntegerField()


class PolicyTotalsSerializer(serializers.Serializer):
    JUST_IN_TIME = serializers.IntegerField()
    CALENDAR = serializers.IntegerField()
    REORDER_POINT = serializers.IntegerField()
    ON_DEMAND = serializers.IntegerField()


class ClassificationMatrixSerializer(serializers.Serializer):
    cells = MatrixCellSerializer(many=True)
    fsn = FrequencyRowSerializer(many=True)
    items = serializers.IntegerField()
    computed_at = serializers.DateTimeField(allow_null=True)
    # Tuiles de la page (2026-11-16) : pièces par classe, à confirmer, par politique en vigueur.
    importance = ImportanceTotalsSerializer()
    to_confirm = serializers.IntegerField()
    policies = PolicyTotalsSerializer()


class ClassificationCountsSerializer(serializers.Serializer):
    items = serializers.IntegerField()
    importance = serializers.DictField(child=serializers.IntegerField())
    xyz = serializers.DictField(child=serializers.IntegerField())
    fsn = serializers.DictField(child=serializers.IntegerField())


class ConfirmPoliciesSerializer(serializers.Serializer):
    items = serializers.ListField(child=serializers.UUIDField(), allow_empty=False)


class ConfirmedSerializer(serializers.Serializer):
    confirmed = serializers.IntegerField()


class SupplyPolicyInputSerializer(serializers.Serializer):
    supply_policy = serializers.ChoiceField(
        choices=SupplyPolicy.choices, allow_blank=True, required=False
    )
    count_frequency_days = serializers.IntegerField(allow_null=True, required=False)


class ItemPolicySerializer(serializers.Serializer):
    supply_policy = serializers.CharField()
    count_frequency_days = serializers.IntegerField(allow_null=True)
    supply_policy_confirmed_at = serializers.DateTimeField(allow_null=True)
    supply_policy_confirmed_by_name = serializers.CharField(allow_null=True)
    effective_policy = serializers.CharField()
    effective_count_days = serializers.IntegerField()


def item_policy(item) -> dict:
    confirmed_by = item.supply_policy_confirmed_by
    return {
        "supply_policy": item.supply_policy,
        "count_frequency_days": item.count_frequency_days,
        "supply_policy_confirmed_at": item.supply_policy_confirmed_at,
        "supply_policy_confirmed_by_name": confirmed_by.full_name if confirmed_by else None,
        "effective_policy": classification.effective_policy(item),
        "effective_count_days": classification.effective_count_days(item),
    }


class ItemClassificationViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """Classification des articles : lecture avec le catalogue ; recalcul par qui gère le stock
    (rôle valable sur tous les sites)."""

    queryset = ItemClassification.objects.filter(item__deleted_at__isnull=True).select_related(
        "item", "item__category"
    )
    serializer_class = ItemClassificationSerializer
    permission_classes = [IsAuthenticated, HasOrganisationPermission]
    permission_map = {
        "list": VIEW_CLASSIFICATION,
        "matrix": VIEW_CLASSIFICATION,
        "recompute": CHANGE_SCORING,
        "confirm": SET_POLICY,
    }
    filterset_class = ItemClassificationFilter
    search_fields = ["item__code", "item__name"]
    ordering_fields = ["score", "item__code", "segment"]
    ordering = ["-score", "item__code"]

    def get_required_permission(self) -> str | None:
        return self.permission_map.get(self.action)

    def get_queryset(self):
        queryset = super().get_queryset()
        if getattr(self, "swagger_fake_view", False):
            return queryset.none()
        return queryset.filter(item__organisation_id=self.request.user.organisation_id)

    @extend_schema(responses=ClassificationMatrixSerializer)
    @action(detail=False, methods=["get"])
    def matrix(self, request):
        """Matrice importance × régularité (nombre d'articles, valeur consommée) et répartition
        par fréquence de mouvement."""
        cells = {(i, x): [0, Decimal(0)] for i in "ABC" for x in "XYZ"}
        frequencies = {f: [0, Decimal(0)] for f in "FSN"}
        latest = None
        importance_totals = dict.fromkeys("ABC", 0)
        policies = dict.fromkeys(SupplyPolicy.values, 0)
        to_confirm = 0
        rows = self.get_queryset().values_list(
            "importance",
            "xyz",
            "fsn",
            "values",
            "computed_at",
            "item__supply_policy",
            "proposed_policy",
        )
        for importance, regularity, frequency, values, computed_at, chosen, proposed in rows:
            importance_totals[importance] += 1
            to_confirm += not chosen
            if chosen or proposed:
                policies[chosen or proposed] += 1
            value = Decimal(str((values or {}).get("consumed_value") or 0))
            for bucket in (cells[(importance, regularity)], frequencies[frequency]):
                bucket[0] += 1
                bucket[1] += value
            latest = max(filter(None, [latest, computed_at]), default=None)
        payload = {
            "cells": [
                {"importance": i, "xyz": x, "items": count, "value": value}
                for (i, x), (count, value) in cells.items()
            ],
            "fsn": [
                {"fsn": f, "items": count, "value": value}
                for f, (count, value) in frequencies.items()
            ],
            "items": sum(count for count, _value in frequencies.values()),
            "computed_at": latest,
            "importance": importance_totals,
            "to_confirm": to_confirm,
            "policies": policies,
        }
        return Response(ClassificationMatrixSerializer(payload).data)

    @extend_schema(request=None, responses=ClassificationCountsSerializer)
    @action(detail=False, methods=["post"])
    def recompute(self, request):
        """Recalcule la classification de tous les articles de l'organisation."""
        counts = classification.classify(request.user.organisation)
        return Response(ClassificationCountsSerializer(counts).data)

    @extend_schema(request=ConfirmPoliciesSerializer, responses=ConfirmedSerializer)
    @action(detail=False, methods=["post"])
    def confirm(self, request):
        """« Confirmer les propositions » : la politique proposée devient la politique choisie
        des articles donnés."""
        payload = ConfirmPoliciesSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        chosen = Item.objects.filter(
            organisation_id=request.user.organisation_id, pk__in=payload.validated_data["items"]
        )
        count = classification.confirm(list(chosen), user=request.user)
        return Response(ConfirmedSerializer({"confirmed": count}).data)
