"""Indicateurs (SPEC 14, E34) : lecture seule, sur les sites où l'utilisateur lit les OT."""

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.analytics.api.serializers import (
    ComponentTypeRowSerializer,
    CostBreakdownRowSerializer,
    CostsByMonthRowSerializer,
    FailureAnalysisSerializer,
    FailureParetoSerializer,
    KpiQuerySerializer,
    KpiSummarySerializer,
    TopAssetSerializer,
)
from apps.analytics.services import costs, reliability
from apps.analytics.services.scope import labor_visible
from apps.core.rbac import writable_sites
from apps.work.services.cost_visibility import mask_block

READ = "work.view_workorder"

FILTERS = [
    OpenApiParameter("site", OpenApiTypes.UUID),
    OpenApiParameter("location", OpenApiTypes.UUID),
    OpenApiParameter("asset", OpenApiTypes.UUID),
    OpenApiParameter("include_components", OpenApiTypes.BOOL),
    OpenApiParameter("from", OpenApiTypes.DATE),
    OpenApiParameter("to", OpenApiTypes.DATE, description="Dernier jour inclus."),
]


class PreventiveBlockSerializer(serializers.Serializer):
    preventive_hours = serializers.DecimalField(max_digits=10, decimal_places=2)
    corrective_hours = serializers.DecimalField(max_digits=10, decimal_places=2)
    preventive_share = serializers.DecimalField(max_digits=6, decimal_places=3, allow_null=True)
    corrective_share = serializers.DecimalField(max_digits=6, decimal_places=3, allow_null=True)


class PmBlockSerializer(serializers.Serializer):
    due = serializers.IntegerField()
    on_time = serializers.IntegerField()
    rate = serializers.DecimalField(max_digits=6, decimal_places=3, allow_null=True)


class BacklogBlockSerializer(serializers.Serializer):
    remaining_hours = serializers.DecimalField(max_digits=10, decimal_places=2)
    weekly_capacity = serializers.DecimalField(max_digits=10, decimal_places=2)
    weeks = serializers.DecimalField(max_digits=8, decimal_places=2, allow_null=True)
    without_estimate = serializers.IntegerField()


class SupplierBlockSerializer(serializers.Serializer):
    received_lines = serializers.IntegerField()
    on_time_rate = serializers.FloatField(allow_null=True)
    conformity_rate = serializers.FloatField(allow_null=True)


class AdvancedKpiSerializer(serializers.Serializer):
    """Lot 25.1 (E80) : KPI de SPEC 14 selon 02 § 18."""

    preventive = PreventiveBlockSerializer()
    pm = PmBlockSerializer()
    backlog = BacklogBlockSerializer()
    suppliers = SupplierBlockSerializer()


class KpiViewSet(viewsets.ViewSet):
    """Indicateurs filtrés par site, emplacement ou machine, et période (12 mois par défaut)."""

    permission_classes = [IsAuthenticated]

    def _query(self, request) -> dict:
        sites = writable_sites(request.user, READ).select_related("organisation")
        if not sites.exists():
            raise PermissionDenied
        organisation = sites[0].organisation
        serializer = KpiQuerySerializer(
            data=request.query_params,
            context={"sites": sites, "timezone": organisation.timezone},
        )
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data

    @extend_schema(parameters=FILTERS, responses=KpiSummarySerializer)
    @action(detail=False, methods=["get"])
    def summary(self, request):
        query = self._query(request)
        scope = query["scope"]
        machine = query["machine"]
        visible = labor_visible(request.user, scope)
        totals = costs.totals(scope)
        data = {
            "period": query["period"],
            "reliability": reliability.metrics(scope),
            "costs": totals if visible else mask_block(totals),
            # Ratio sur 12 mois : visible de tous, il ne révèle pas un taux (E56).
            "replacement_ratio": None if machine is None else costs.replacement_ratio(machine),
            "labor_cost_visible": visible,
        }
        return Response(KpiSummarySerializer(data).data)

    @extend_schema(parameters=FILTERS, responses=AdvancedKpiSerializer)
    @action(detail=False, methods=["get"])
    def advanced(self, request):
        """Lot 25.1 : part du préventif, réalisation des PM, backlog, ponctualité fournisseurs."""
        from apps.analytics.services import advanced

        scope = self._query(request)["scope"]
        return Response(AdvancedKpiSerializer(advanced.advanced(scope)).data)

    @extend_schema(parameters=FILTERS, responses=FailureAnalysisSerializer)
    @action(detail=False, methods=["get"])
    def failures(self, request):
        """Bloc 1.2 : historique des pannes et défaillances, Pareto par mode, taux de classement."""
        from apps.analytics.services import failure_analysis

        scope = self._query(request)["scope"]
        pareto = failure_analysis.pareto(scope)
        data = {
            "rows": failure_analysis.history(scope),
            "pareto": pareto,
            "classified_rate": failure_analysis.classified_rate(scope),
            "to_classify": sum(row["count"] for row in pareto if row["to_classify"]),
        }
        return Response(FailureAnalysisSerializer(data).data)

    @extend_schema(parameters=FILTERS, responses=CostsByMonthRowSerializer(many=True))
    @action(detail=False, methods=["get"], url_path="costs-by-month")
    def costs_by_month(self, request):
        scope = self._query(request)["scope"]
        rows = costs.by_month(scope)
        if not labor_visible(request.user, scope):
            rows = [mask_block(row) for row in rows]
        return Response(CostsByMonthRowSerializer(rows, many=True).data)

    @extend_schema(
        parameters=[
            *FILTERS,
            OpenApiParameter("limit", OpenApiTypes.INT),
            OpenApiParameter("by", str, enum=["failures", "downtime", "cost"]),
        ],
        responses=TopAssetSerializer(many=True),
    )
    @action(detail=False, methods=["get"], url_path="top-assets")
    def top_assets(self, request):
        """Top des machines (lot 22.2) : tri par pannes (défaut), heures d'arrêt ou coût ; coût
        hors main-d'œuvre sans le droit de la voir (E56)."""
        scope = self._query(request)["scope"]
        try:
            limit = int(request.query_params.get("limit", 10))
        except ValueError:
            limit = 10
        by = request.query_params.get("by", "failures")
        rows = reliability.top_assets(
            scope,
            limit=max(1, min(limit, 50)),
            by=by if by in reliability.SORTS else "failures",
            with_labor=labor_visible(request.user, scope),
        )
        return Response(TopAssetSerializer(rows, many=True).data)

    @extend_schema(
        parameters=[*FILTERS, OpenApiParameter("by", str, enum=["machine", "cost"])],
        responses=FailureParetoSerializer,
    )
    @action(detail=False, methods=["get"], url_path="failure-pareto")
    def failure_pareto(self, request):
        """Pareto des pannes par machine ou par coût (lot 22.2) ; le Pareto par mode reste dans
        `failures/`."""
        from apps.analytics.services import failure_analysis

        scope = self._query(request)["scope"]
        by = "cost" if request.query_params.get("by") == "cost" else "machine"
        with_labor = labor_visible(request.user, scope)
        rows = (
            failure_analysis.pareto_by_cost(scope, with_labor=with_labor)
            if by == "cost"
            else failure_analysis.pareto_by_machine(scope)
        )
        data = {"by": by, "labor_included": with_labor or by != "cost", "rows": rows}
        return Response(FailureParetoSerializer(data).data)

    @extend_schema(parameters=FILTERS, responses=ComponentTypeRowSerializer(many=True))
    @action(detail=False, methods=["get"], url_path="component-types")
    def component_types(self, request):
        """MTBF et MTTR par type de composant, toutes machines du périmètre (lot 22.2)."""
        scope = self._query(request)["scope"]
        rows = reliability.by_component_type(scope)
        return Response(ComponentTypeRowSerializer(rows, many=True).data)

    @extend_schema(
        parameters=[*FILTERS, OpenApiParameter("by", str, enum=["line", "machine"])],
        responses=CostBreakdownRowSerializer(many=True),
    )
    @action(detail=False, methods=["get"], url_path="cost-breakdown")
    def cost_breakdown(self, request):
        scope = self._query(request)["scope"]
        by = "machine" if request.query_params.get("by") == "machine" else "line"
        rows = costs.breakdown(scope, by=by)
        if not labor_visible(request.user, scope):
            rows = [{**row, "total": None} for row in rows]
        return Response(CostBreakdownRowSerializer(rows, many=True).data)
