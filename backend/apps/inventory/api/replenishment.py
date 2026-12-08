"""Seuils de réapprovisionnement d'une ligne de stock (lot 11.3, E42) : lecture, recalcul,
appliquer la proposition, forcer ses valeurs. Routes sous `/stock/{id}/replenishment/`."""

from django.db import transaction
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_field
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.rbac import has_site_perm
from apps.inventory.models import ReplenishmentPolicy
from apps.inventory.models.items import SupplyPolicy
from apps.inventory.models.replenishment import DemandModel, OrderQtyRule
from apps.inventory.services import replenishment as services
from apps.inventory.services.classification import effective_policy

CHANGE = "inventory.change_replenishmentpolicy"
QTY = {"max_digits": 14, "decimal_places": 3}


class ProposalSerializer(serializers.Serializer):
    policy = serializers.ChoiceField(choices=SupplyPolicy.choices)
    daily_mean = serializers.FloatField()
    sigma = serializers.FloatField()
    lead_days = serializers.IntegerField()
    lead_source = serializers.ChoiceField(choices=["SUPPLIER_ITEM", "SUPPLIER", "DEFAULT"])
    period_days = serializers.IntegerField(allow_null=True)
    service_level = serializers.FloatField()
    z = serializers.FloatField()
    model = serializers.ChoiceField(choices=DemandModel.choices)
    safety_stock = serializers.IntegerField()
    reorder_point = serializers.IntegerField(allow_null=True)
    order_up_to = serializers.IntegerField(allow_null=True)
    eoq = serializers.FloatField(allow_null=True)
    max_qty = serializers.IntegerField(allow_null=True)
    unit_cost = serializers.FloatField()
    explanation = serializers.CharField()


class AppliedSerializer(serializers.Serializer):
    min_qty = serializers.DecimalField(allow_null=True, **QTY)
    max_qty = serializers.DecimalField(allow_null=True, **QTY)
    safety_stock = serializers.DecimalField(allow_null=True, **QTY)
    reorder_point = serializers.DecimalField(allow_null=True, **QTY)
    order_up_to = serializers.DecimalField(allow_null=True, **QTY)
    review_period_days = serializers.IntegerField(allow_null=True)
    order_qty_rule = serializers.ChoiceField(choices=OrderQtyRule.choices)
    fixed_order_qty = serializers.DecimalField(allow_null=True, **QTY)
    eoq = serializers.DecimalField(allow_null=True, **QTY)
    service_level = serializers.DecimalField(max_digits=4, decimal_places=3, allow_null=True)
    demand_model = serializers.ChoiceField(choices=DemandModel.choices)


class OpenRequestSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    status = serializers.CharField()


class NeedSerializer(serializers.Serializer):
    work_order_part = serializers.UUIDField()
    work_order = serializers.UUIDField()
    work_order_code = serializers.CharField()
    needed_by = serializers.DateField(allow_null=True)
    quantity_needed = serializers.DecimalField(**QTY)
    order_by = serializers.DateField(allow_null=True)
    open_request = OpenRequestSerializer(allow_null=True)


class PackagingSerializer(serializers.Serializer):
    supplier = serializers.UUIDField()
    supplier_name = serializers.CharField()
    purchase_unit = serializers.CharField()
    factor = serializers.DecimalField(**QTY)
    pack_quantity = serializers.DecimalField(**QTY)
    min_order_qty = serializers.DecimalField(**QTY)
    pack_stock_qty = serializers.DecimalField(**QTY)
    min_stock_qty = serializers.DecimalField(**QTY)


class ReplenishmentSerializer(serializers.Serializer):
    item_stock = serializers.UUIDField(source="item_stock_id")
    item = serializers.UUIDField(source="item_stock.item_id")
    warehouse = serializers.UUIDField(source="item_stock.warehouse_id")
    warehouse_code = serializers.CharField(source="item_stock.warehouse.code")
    policy = serializers.SerializerMethodField()
    applied = serializers.SerializerMethodField()
    proposal = serializers.SerializerMethodField()
    computed_at = serializers.DateTimeField(allow_null=True)
    is_manual = serializers.BooleanField()
    applied_at = serializers.DateTimeField(allow_null=True)
    applied_by_name = serializers.SerializerMethodField()
    last_reviewed_on = serializers.DateField(allow_null=True)
    can_change = serializers.SerializerMethodField()
    needs = serializers.SerializerMethodField()
    packaging = serializers.SerializerMethodField()
    next_order_qty = serializers.SerializerMethodField()

    @extend_schema_field(serializers.ChoiceField(choices=SupplyPolicy.choices))
    def get_policy(self, row) -> str:
        return effective_policy(row.item_stock.item)

    @extend_schema_field(AppliedSerializer)
    def get_applied(self, row) -> dict:
        return AppliedSerializer(row).data

    @extend_schema_field(ProposalSerializer(allow_null=True))
    def get_proposal(self, row) -> dict | None:
        return ProposalSerializer(row.computed).data if row.computed else None

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_applied_by_name(self, row) -> str | None:
        user = row.applied_by
        return (user.full_name or user.email) if user is not None else None

    @extend_schema_field(NeedSerializer(many=True))
    def get_needs(self, row) -> list[dict]:
        """Juste-à-temps et à la demande : prochains besoins des OT et date de commande."""
        from apps.purchasing.services.auto_requests import needs_for

        if self.get_policy(row) not in (SupplyPolicy.JUST_IN_TIME, SupplyPolicy.ON_DEMAND):
            return []
        return NeedSerializer(needs_for(row.item_stock), many=True).data

    @extend_schema_field(PackagingSerializer(allow_null=True))
    def get_packaging(self, row) -> dict | None:
        """Conditionnement du fournisseur principal (retour du 2026-11-16)."""
        from apps.purchasing.services.auto_requests import packaging

        packing = packaging(row.item_stock.item)
        return PackagingSerializer(packing).data if packing else None

    @extend_schema_field(serializers.DecimalField(allow_null=True, **QTY))
    def get_next_order_qty(self, row):
        """Quantité qu'une DA commanderait maintenant (seuils appliqués, conditionnement)."""
        from apps.purchasing.services.auto_requests import order_quantity

        if row.pk is None or (row.reorder_point is None and row.max_qty is None):
            return None
        return f"{order_quantity(row, row.item_stock):.3f}"

    def get_can_change(self, row) -> bool:
        request = self.context.get("request")
        site_id = row.item_stock.warehouse.site_id
        return bool(request) and has_site_perm(request.user, CHANGE, site_id)


class ForceSerializer(serializers.Serializer):
    min_qty = serializers.DecimalField(required=False, allow_null=True, **QTY)
    max_qty = serializers.DecimalField(required=False, allow_null=True, **QTY)
    safety_stock = serializers.DecimalField(required=False, allow_null=True, **QTY)
    reorder_point = serializers.DecimalField(required=False, allow_null=True, **QTY)
    order_up_to = serializers.DecimalField(required=False, allow_null=True, **QTY)
    review_period_days = serializers.IntegerField(required=False, allow_null=True)
    order_qty_rule = serializers.ChoiceField(choices=OrderQtyRule.choices, required=False)
    fixed_order_qty = serializers.DecimalField(required=False, allow_null=True, **QTY)


def _row(line) -> ReplenishmentPolicy:
    """Seuils de la ligne, sans les créer (lecture) : une ligne neuve n'a rien d'appliqué."""
    row = ReplenishmentPolicy.objects.select_related("applied_by").filter(item_stock=line).first()
    if row is None:
        row = ReplenishmentPolicy(item_stock=line)
    row.item_stock = line
    return row


class ReplenishmentActionsMixin:
    """Actions de `StockViewSet` (permission_map : voir `PERMISSIONS`)."""

    PERMISSIONS = {
        "replenishment": "inventory.view_itemstock",
        "force_replenishment": CHANGE,
        "recompute_replenishment": CHANGE,
        "apply_replenishment": CHANGE,
    }

    def _replenishment_response(self, line):
        return Response(ReplenishmentSerializer(_row(line), context={"request": self.request}).data)

    @extend_schema(request=None, responses=ReplenishmentSerializer)
    @action(detail=True, methods=["get"], url_path="replenishment")
    def replenishment(self, request, pk=None):
        """Politique de l'article, valeurs appliquées et proposition pour ce magasin."""
        return self._replenishment_response(self.get_object())

    @extend_schema(request=ForceSerializer, responses=ReplenishmentSerializer)
    @replenishment.mapping.patch
    def force_replenishment(self, request, pk=None):
        """Forcer ses valeurs (max ≥ point de commande ≥ stock de sécurité)."""
        line = self.get_object()
        payload = ForceSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        with transaction.atomic():
            row, _created = ReplenishmentPolicy.objects.get_or_create(item_stock=line)
            services.force(row, user=request.user, **payload.validated_data)
        return self._replenishment_response(line)

    @extend_schema(request=None, responses=ReplenishmentSerializer)
    @action(detail=True, methods=["post"], url_path="replenishment/recompute")
    def recompute_replenishment(self, request, pk=None):
        line = self.get_object()
        services.recompute(line)
        return self._replenishment_response(line)

    @extend_schema(request=None, responses=ReplenishmentSerializer)
    @action(detail=True, methods=["post"], url_path="replenishment/apply")
    def apply_replenishment(self, request, pk=None):
        """La proposition devient les valeurs appliquées."""
        line = self.get_object()
        with transaction.atomic():
            row, _created = ReplenishmentPolicy.objects.get_or_create(item_stock=line)
            services.apply(row, user=request.user)
        return self._replenishment_response(line)


# Propositions de réapprovisionnement (tâche 5).

VIEW_PROPOSALS = "purchasing.view_purchaserequest"
CREATE_REQUESTS = "purchasing.add_purchaserequest"


class ProposalRowSerializer(serializers.Serializer):
    key = serializers.CharField()
    reason = serializers.ChoiceField(
        choices=["REORDER_POINT", "CALENDAR", "JUST_IN_TIME", "ON_DEMAND", "SAFETY_STOCK"]
    )
    policy = serializers.ChoiceField(choices=SupplyPolicy.choices)
    item = serializers.UUIDField()
    item_code = serializers.CharField()
    item_name = serializers.CharField()
    criticality = serializers.CharField()
    item_stock = serializers.UUIDField(allow_null=True)
    work_order_part = serializers.UUIDField(allow_null=True)
    work_order_code = serializers.CharField(allow_null=True)
    site = serializers.UUIDField()
    warehouse = serializers.UUIDField(allow_null=True)
    warehouse_code = serializers.CharField(allow_null=True)
    qty_available = serializers.DecimalField(allow_null=True, **QTY)
    qty_on_order = serializers.DecimalField(allow_null=True, **QTY)
    threshold = serializers.DecimalField(allow_null=True, **QTY)
    proposed_qty = serializers.DecimalField(**QTY)
    pack_stock_qty = serializers.DecimalField(allow_null=True, **QTY)
    needed_by = serializers.DateField(allow_null=True)
    main_supplier = serializers.UUIDField(allow_null=True)
    main_supplier_name = serializers.CharField(allow_null=True)
    open_request = OpenRequestSerializer(allow_null=True)
    urgent = serializers.BooleanField()


class CreateRequestsSerializer(serializers.Serializer):
    keys = serializers.ListField(child=serializers.CharField(max_length=80), max_length=500)


class CreatedRequestSerializer(serializers.Serializer):
    id = serializers.UUIDField(source="pk")
    code = serializers.CharField()
    origin = serializers.CharField()
    priority = serializers.CharField()
    lines_count = serializers.SerializerMethodField()

    def get_lines_count(self, request) -> int:
        return request.lines.count()


def _sites(user, perm):
    from apps.core.rbac import site_access

    access = site_access(user, perm)
    if access.is_empty:
        raise PermissionDenied()
    return None if access.all_sites else access.site_ids


class ProposalsView(APIView):
    """Propositions du jour, par politique (point de commande, calendaire, juste-à-temps, à la
    demande) et pièces vitales sous leur stock de sécurité, dans les sites de l'utilisateur."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter("site", OpenApiTypes.UUID),
            OpenApiParameter("warehouse", OpenApiTypes.UUID),
            OpenApiParameter("policy", OpenApiTypes.STR, enum=SupplyPolicy.values),
        ],
        responses=ProposalRowSerializer(many=True),
    )
    def get(self, request):
        from apps.purchasing.services import auto_requests

        rows = auto_requests.proposals(
            request.user.organisation,
            site_ids=_sites(request.user, VIEW_PROPOSALS),
            site=request.query_params.get("site") or None,
            warehouse=request.query_params.get("warehouse") or None,
            policy=request.query_params.get("policy") or None,
        )
        return Response(
            ProposalRowSerializer([auto_requests.public(row) for row in rows], many=True).data
        )


class CreateRequestsView(APIView):
    """« Créer les DA » : DA brouillon regroupées par site et par origine."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=CreateRequestsSerializer, responses={201: CreatedRequestSerializer(many=True)}
    )
    def post(self, request):
        from apps.purchasing.services import auto_requests

        site_ids = _sites(request.user, CREATE_REQUESTS)
        payload = CreateRequestsSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        created = auto_requests.create_from_proposals(
            request.user.organisation,
            payload.validated_data["keys"],
            user=request.user,
            site_ids=site_ids,
        )
        return Response(
            CreatedRequestSerializer(created, many=True).data, status=status.HTTP_201_CREATED
        )


# Paramètres du réapprovisionnement (défaut laissé de côté, corrigé le 2026-11-16).


class ByCriticalityFloatSerializer(serializers.Serializer):
    VITAL = serializers.FloatField()
    IMPORTANT = serializers.FloatField()
    STANDARD = serializers.FloatField()


class ByCriticalityDaysSerializer(serializers.Serializer):
    VITAL = serializers.IntegerField()
    IMPORTANT = serializers.IntegerField()
    STANDARD = serializers.IntegerField()


class ReplenishmentSettingsSerializer(serializers.Serializer):
    service_levels = ByCriticalityFloatSerializer()
    default_lead_days = ByCriticalityDaysSerializer()
    ordering_cost = serializers.FloatField()
    holding_rate = serializers.FloatField()
    poisson_max_mean = serializers.FloatField()
    calendar_period_days = serializers.IntegerField()
    jit_margin_days = serializers.IntegerField()
    can_change = serializers.BooleanField(read_only=True)


def _can_change_settings(user) -> bool:
    from apps.core.rbac import site_access

    return site_access(user, CHANGE).all_sites


class ReplenishmentSettingsView(APIView):
    """Taux de service, délais par défaut selon la criticité, coûts de passation et de
    possession, seuil de Poisson, période calendaire, marge du juste-à-temps. Lecture avec le
    stock ; écriture avec un rôle valable sur tous les sites (référentiel de l'organisation)."""

    permission_classes = [IsAuthenticated]

    def _response(self, request, values):
        data = {**values, "can_change": _can_change_settings(request.user)}
        return Response(ReplenishmentSettingsSerializer(data).data)

    @extend_schema(responses=ReplenishmentSettingsSerializer)
    def get(self, request):
        _sites(request.user, "inventory.view_itemstock")
        return self._response(request, services.settings_for(request.user.organisation))

    @extend_schema(
        request=ReplenishmentSettingsSerializer, responses=ReplenishmentSettingsSerializer
    )
    def put(self, request):
        if not _can_change_settings(request.user):
            raise PermissionDenied()
        payload = ReplenishmentSettingsSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        values = services.save_settings(request.user.organisation, payload.validated_data)
        return self._response(request, values)
