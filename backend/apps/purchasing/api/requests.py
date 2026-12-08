"""Demandes d'achat et règles d'approbation (lot 9)."""

from uuid import UUID

import django_filters
from drf_spectacular.utils import extend_schema, extend_schema_field
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.core.api.base import OrganisationScopedViewSet, SiteScopedViewSet
from apps.core.models import Company, UnitOfMeasure
from apps.core.rbac import has_site_perm
from apps.inventory.models import Item, Warehouse
from apps.purchasing.models import (
    OPEN_RFQ_STATES,
    ApprovalRule,
    PurchaseApproval,
    PurchaseRequest,
    PurchaseRequestLine,
)
from apps.purchasing.services import approvals
from apps.purchasing.services import requests as services

VIEW = "purchasing.view_purchaserequest"
CHANGE = "purchasing.change_purchaserequest"


class PurchaseRequestLineSerializer(serializers.ModelSerializer):
    item_code = serializers.CharField(source="item.code", read_only=True, allow_null=True)
    item_name = serializers.CharField(source="item.name", read_only=True, allow_null=True)
    unit_code = serializers.CharField(source="unit.code", read_only=True, allow_null=True)
    warehouse_code = serializers.CharField(source="warehouse.code", read_only=True, allow_null=True)
    amount = serializers.DecimalField(max_digits=16, decimal_places=3, read_only=True)
    ordered = serializers.SerializerMethodField()
    open_rfq = serializers.SerializerMethodField()
    open_rfq_code = serializers.SerializerMethodField()

    class Meta:
        model = PurchaseRequestLine
        fields = [
            "id",
            "item",
            "item_code",
            "item_name",
            "description",
            "quantity",
            "unit",
            "unit_code",
            "estimated_unit_price",
            "amount",
            "warehouse",
            "warehouse_code",
            "work_order_part",
            "ordered",
            "open_rfq",
            "open_rfq_code",
        ]
        read_only_fields = ["id", "work_order_part"]
        extra_kwargs = {"unit": {"required": False}, "estimated_unit_price": {"required": False}}

    def get_ordered(self, line) -> bool:
        return getattr(line, "purchase_order_line_id", None) is not None

    def _open_rfq(self, line):
        """Demande de prix ouverte qui consulte la ligne (lot 21) ; préchargée par la vue."""
        if getattr(line, "pk", None) is None:
            return None
        for rfq_line in line.rfq_lines.all():
            if rfq_line.rfq.status in OPEN_RFQ_STATES:
                return rfq_line.rfq
        return None

    def get_open_rfq(self, line) -> UUID | None:
        rfq = self._open_rfq(line)
        return rfq.pk if rfq is not None else None

    def get_open_rfq_code(self, line) -> str | None:
        rfq = self._open_rfq(line)
        return rfq.code if rfq is not None else None

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        organisation_id = getattr(getattr(request, "user", None), "organisation_id", None)
        fields["item"].queryset = Item.objects.filter(organisation_id=organisation_id)
        fields["unit"].queryset = UnitOfMeasure.objects.filter(organisation_id=organisation_id)
        fields["warehouse"].queryset = Warehouse.objects.filter(
            site__organisation_id=organisation_id
        )
        return fields


class ApprovalSerializer(serializers.ModelSerializer):
    approver_name = serializers.CharField(source="approver.full_name", read_only=True)

    class Meta:
        model = PurchaseApproval
        fields = ["id", "level", "approver_name", "decision", "decided_at", "comment"]
        read_only_fields = fields


class LevelSerializer(serializers.Serializer):
    level = serializers.IntegerField()
    role_name = serializers.CharField()
    min_amount = serializers.DecimalField(max_digits=16, decimal_places=3)
    state = serializers.ChoiceField(choices=["done", "current", "pending", "rejected"])


class PurchaseRequestSerializer(serializers.ModelSerializer):
    site_code = serializers.CharField(source="site.code", read_only=True)
    requested_by_name = serializers.CharField(source="requested_by.full_name", read_only=True)
    work_order_code = serializers.CharField(
        source="work_order.code", read_only=True, allow_null=True
    )
    preferred_supplier_name = serializers.CharField(
        source="preferred_supplier.name", read_only=True, allow_null=True
    )
    lines = PurchaseRequestLineSerializer(many=True)
    approvals = ApprovalSerializer(many=True, read_only=True)
    levels = serializers.SerializerMethodField()
    can_approve = serializers.SerializerMethodField()
    can_edit = serializers.SerializerMethodField()
    unpriced_lines = serializers.SerializerMethodField()

    class Meta:
        model = PurchaseRequest
        fields = [
            "id",
            "site",
            "site_code",
            "code",
            "origin",
            "priority",
            "status",
            "requested_by_name",
            "work_order",
            "work_order_code",
            "preferred_supplier",
            "preferred_supplier_name",
            "needed_by",
            "estimated_total",
            "current_level",
            "justification",
            "created_at",
            "lines",
            "approvals",
            "levels",
            "can_approve",
            "can_edit",
            "unpriced_lines",
        ]
        read_only_fields = [
            "id",
            "code",
            "origin",
            "status",
            "estimated_total",
            "current_level",
            "created_at",
        ]

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        organisation_id = getattr(getattr(request, "user", None), "organisation_id", None)
        fields["preferred_supplier"].queryset = Company.objects.filter(
            organisation_id=organisation_id
        )
        if isinstance(self.instance, PurchaseRequest):
            fields["site"].read_only = True
            fields["lines"].required = False
        return fields

    def get_unpriced_lines(self, request) -> int:
        """Lignes sans prix estimé, « à chiffrer » par l'acheteur (bloc 5.2, E65)."""
        return sum(1 for line in request.lines.all() if line.estimated_unit_price is None)

    @extend_schema_field(LevelSerializer(many=True))
    def get_levels(self, request) -> list[dict]:
        decisions = {row.level: row.decision for row in request.approvals.all()}
        rows = []
        for rule in approvals.required_levels(request):
            decision = decisions.get(rule.level)
            if decision == "REJECTED":
                state = "rejected"
            elif decision == "APPROVED":
                state = "done"
            elif request.status == "SUBMITTED" and request.current_level == rule.level:
                state = "current"
            else:
                state = "pending"
            rows.append(
                {
                    "level": rule.level,
                    "role_name": rule.role.name,
                    "min_amount": rule.min_amount,
                    "state": state,
                }
            )
        return LevelSerializer(rows, many=True).data

    def get_can_approve(self, request) -> bool:
        user = getattr(self.context.get("request"), "user", None)
        return bool(user) and approvals.can_approve(user, request)

    def get_can_edit(self, request) -> bool:
        user = getattr(self.context.get("request"), "user", None)
        return request.status == "DRAFT" and _may_manage(user, request)


def _may_manage(user, request) -> bool:
    """Le demandeur, ou l'acheteur (modifier les DA) sur le site."""
    return request.requested_by_id == getattr(user, "pk", None) or has_site_perm(
        user, CHANGE, request.site_id
    )


class PurchaseRequestFilter(django_filters.FilterSet):
    to_approve = django_filters.BooleanFilter(
        method="filter_to_approve", label="À approuver par moi"
    )

    class Meta:
        model = PurchaseRequest
        fields = ["status", "site", "origin", "priority", "work_order"]

    def filter_to_approve(self, queryset, name, value):
        if not value:
            return queryset
        user = self.request.user
        ids = [
            row.pk
            for row in queryset.filter(status="SUBMITTED")
            if approvals.can_approve(user, row)
        ]
        return queryset.filter(pk__in=ids)


class CommentSerializer(serializers.Serializer):
    comment = serializers.CharField(required=False, allow_blank=True)


class PurchaseRequestViewSet(SiteScopedViewSet):
    """DA des sites lisibles ; création : `add_purchaserequest` ; modification : le demandeur ou
    l'acheteur ; approbation : le rôle du niveau en attente (pas le demandeur)."""

    queryset = PurchaseRequest.objects.select_related(
        "site", "requested_by", "work_order", "preferred_supplier"
    ).prefetch_related(
        "lines__item",
        "lines__unit",
        "lines__warehouse",
        "lines__rfq_lines__rfq",
        "approvals__approver",
    )
    serializer_class = PurchaseRequestSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]
    permission_map = {
        "list": VIEW,
        "retrieve": VIEW,
        "create": "purchasing.add_purchaserequest",
        "partial_update": VIEW,
        "submit": VIEW,
        "approve": VIEW,
        "reject": VIEW,
        "back_to_draft": VIEW,
        "cancel": VIEW,
    }
    filterset_class = PurchaseRequestFilter
    search_fields = ["code", "justification", "lines__item__code", "lines__description"]
    ordering_fields = ["created_at", "estimated_total", "code"]
    ordering = ["-created_at"]

    def _lines(self, rows):
        return [dict(row) for row in rows]

    def perform_create(self, serializer):
        data = dict(serializer.validated_data)
        lines = self._lines(data.pop("lines", []))
        site = data.pop("site")
        serializer.instance = services.create_request(
            user=self.request.user, site=site, lines=lines, **data
        )

    def perform_update(self, serializer):
        request = serializer.instance
        if not _may_manage(self.request.user, request):
            raise PermissionDenied
        data = dict(serializer.validated_data)
        lines = data.pop("lines", None)
        serializer.instance = services.update_request(
            request,
            user=self.request.user,
            lines=self._lines(lines) if lines is not None else None,
            **data,
        )

    def _respond(self, request_obj):
        request_obj = self.get_queryset().get(pk=request_obj.pk)
        return Response(self.get_serializer(request_obj).data)

    def _managed(self):
        request_obj = self.get_object()
        if not _may_manage(self.request.user, request_obj):
            raise PermissionDenied
        return request_obj

    @extend_schema(request=None, responses=PurchaseRequestSerializer)
    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        return self._respond(services.submit(self._managed(), user=request.user))

    @extend_schema(request=CommentSerializer, responses=PurchaseRequestSerializer)
    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        payload = CommentSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        done = services.approve(
            self.get_object(), user=request.user, comment=payload.validated_data.get("comment", "")
        )
        return self._respond(done)

    @extend_schema(request=CommentSerializer, responses=PurchaseRequestSerializer)
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        payload = CommentSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        done = services.reject(
            self.get_object(), user=request.user, comment=payload.validated_data.get("comment", "")
        )
        return self._respond(done)

    @extend_schema(request=None, responses=PurchaseRequestSerializer)
    @action(detail=True, methods=["post"], url_path="back-to-draft")
    def back_to_draft(self, request, pk=None):
        return self._respond(services.back_to_draft(self._managed(), user=request.user))

    @extend_schema(request=None, responses=PurchaseRequestSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        return self._respond(services.cancel(self._managed(), user=request.user))


class ApprovalRuleSerializer(serializers.ModelSerializer):
    role_name = serializers.CharField(source="role.name", read_only=True)

    class Meta:
        model = ApprovalRule
        fields = ["id", "level", "min_amount", "role", "role_name"]
        read_only_fields = ["id"]


class ApprovalRuleViewSet(OrganisationScopedViewSet):
    """Niveaux d'approbation des DA ; modification : administrateur."""

    queryset = ApprovalRule.objects.select_related("role")
    serializer_class = ApprovalRuleSerializer
    pagination_class = None
    permission_map = {
        "list": "purchasing.view_approvalrule",
        "retrieve": "purchasing.view_approvalrule",
        "create": "purchasing.add_approvalrule",
        "update": "purchasing.change_approvalrule",
        "partial_update": "purchasing.change_approvalrule",
        "destroy": "purchasing.delete_approvalrule",
    }
    ordering = ["level"]
