import django_filters
from django.db.models import Q
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_field
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.api.base import OrganisationScopedViewSet
from apps.core.api.exports import ExportMixin
from apps.core.models import UnitOfMeasure
from apps.core.services import search
from apps.core.services.exports import ExportColumn
from apps.inventory.api.categories import organisation_filter
from apps.inventory.api.classification import (
    ItemPolicySerializer,
    SupplyPolicyInputSerializer,
    item_policy,
)
from apps.inventory.api.references import ItemReferenceSerializer, ReferenceSearchResultSerializer
from apps.inventory.models import (
    Item,
    ItemCategory,
    ItemReference,
    ReferenceType,
    ReviewStatus,
    SupplyPolicy,
)
from apps.inventory.services import classification
from apps.inventory.services import items as item_services
from apps.inventory.services import references as reference_services

VIEW = "inventory.view_item"


class ItemSerializer(serializers.ModelSerializer):
    code = serializers.CharField(max_length=40, required=False, allow_blank=True)
    name = serializers.CharField(max_length=250, required=False, allow_blank=True)
    category_full_code = serializers.CharField(source="category.full_code", read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)
    family_name = serializers.CharField(source="category.parent.name", read_only=True)
    technical_family = serializers.CharField(source="category.technical_family", read_only=True)
    stock_unit_code = serializers.CharField(source="stock_unit.code", read_only=True)
    purchase_unit_code = serializers.CharField(
        source="purchase_unit.code", read_only=True, allow_null=True
    )
    references = ItemReferenceSerializer(many=True, read_only=True)
    supply_policy = serializers.ChoiceField(
        choices=SupplyPolicy.choices, allow_blank=True, read_only=True
    )
    effective_policy = serializers.SerializerMethodField()
    effective_count_days = serializers.SerializerMethodField()

    class Meta:
        model = Item
        fields = [
            "id",
            "code",
            "name",
            "category",
            "category_full_code",
            "category_name",
            "family_name",
            "technical_family",
            "stock_unit",
            "stock_unit_code",
            "purchase_unit",
            "purchase_unit_code",
            "purchase_factor",
            "attributes",
            "criticality",
            "is_strategic",
            "is_consumable",
            "is_repairable",
            "stock_policy",
            "tracking",
            "has_expiry",
            "shelf_life_days",
            "storage_conditions",
            "reference_cost",
            "references",
            "review_status",
            "review_reason",
            "supply_policy",
            "count_frequency_days",
            "supply_policy_confirmed_at",
            "effective_policy",
            "effective_count_days",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "review_status",
            "review_reason",
            "supply_policy",
            "count_frequency_days",
            "supply_policy_confirmed_at",
            "created_at",
            "updated_at",
        ]

    @extend_schema_field(serializers.ChoiceField(choices=SupplyPolicy.choices))
    def get_effective_policy(self, item) -> str:
        return classification.effective_policy(item)

    def get_effective_count_days(self, item) -> int:
        return classification.effective_count_days(item)

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        units = UnitOfMeasure.objects.none()
        found = ItemCategory.objects.none()
        if request is not None and request.user.is_authenticated:
            units = organisation_filter(UnitOfMeasure.objects.all(), request.user)
            found = organisation_filter(ItemCategory.objects.all(), request.user)
        fields["category"].queryset = found
        fields["stock_unit"].queryset = units
        fields["purchase_unit"].queryset = units
        if self.instance is not None and isinstance(self.instance, Item):
            fields["code"].read_only = True  # le code ne change plus après la création
        return fields


class MarkReviewedSerializer(serializers.Serializer):
    note = serializers.CharField(required=False, allow_blank=True, default="", max_length=1000)


class ItemFilter(django_filters.FilterSet):
    category = django_filters.UUIDFilter(
        method="filter_category",
        help_text=gettext_lazy("Une famille inclut ses sous-familles."),
    )
    technical_family = django_filters.CharFilter(field_name="category__technical_family")
    code = django_filters.CharFilter(field_name="code", lookup_expr="iexact")

    class Meta:
        model = Item
        fields = [
            "category",
            "technical_family",
            "criticality",
            "is_strategic",
            "is_consumable",
            "is_repairable",
            "stock_policy",
            "tracking",
            "review_status",
            "code",
        ]

    def filter_category(self, queryset, name, value):
        return queryset.filter(Q(category_id=value) | Q(category__parent_id=value))


def _references_text(item: Item) -> str:
    """« OEM SKF 6205-2RSH ; Constructeur de la machine Schuler 0815-4471 »."""
    parts = []
    for ref in item.references.all():
        label = ReferenceType(ref.reference_type).label
        company = f" {ref.company.name}" if ref.company else ""
        parts.append(f"{label}{company} {ref.reference}")
    return " ; ".join(parts)


def export_columns() -> list[ExportColumn]:
    return [
        ExportColumn(_("Code"), lambda i: i.code),
        ExportColumn(_("Désignation"), lambda i: i.name),
        ExportColumn(_("Famille"), lambda i: i.category.parent.name),
        ExportColumn(_("Sous-famille"), lambda i: i.category.name),
        ExportColumn(_("Unité de sortie"), lambda i: i.stock_unit.code),
        ExportColumn(_("Unité d'achat"), lambda i: i.purchase_unit.code if i.purchase_unit else ""),
        ExportColumn(_("Facteur"), lambda i: i.purchase_factor),
        ExportColumn(_("Criticité"), lambda i: i.get_criticality_display()),
        ExportColumn(_("Stratégique"), lambda i: i.is_strategic),
        ExportColumn(_("Consommable"), lambda i: i.is_consumable),
        ExportColumn(_("Réparable"), lambda i: i.is_repairable),
        ExportColumn(_("Gestion"), lambda i: i.get_stock_policy_display()),
        ExportColumn(_("Traçabilité"), lambda i: i.get_tracking_display()),
        ExportColumn(_("Coût de référence"), lambda i: i.reference_cost),
        ExportColumn(_("Références"), _references_text),
    ]


ITEM_QUERYSET = Item.objects.select_related(
    "category", "category__parent", "stock_unit", "purchase_unit", "classification"
).prefetch_related("references__company")


def register_search() -> None:
    search.register(
        search.SearchProvider(
            type="items",
            label=gettext_lazy("Articles"),
            permission=VIEW,
            queryset=lambda user: organisation_filter(ITEM_QUERYSET, user),
            fields=("code", "name"),
            to_result=lambda item: {
                "id": str(item.id),
                "code": item.code,
                "label": item.name,
                "sublabel": f"{item.category.name} · {item.get_criticality_display()}",
                "link": f"/items/{item.id}",
            },
        )
    )
    search.register(
        search.SearchProvider(
            type="item_references",
            label=gettext_lazy("Références d'articles"),
            permission=VIEW,
            queryset=lambda user: organisation_filter(
                ItemReference.objects.filter(item__deleted_at__isnull=True).select_related(
                    "item", "company"
                ),
                user,
                lookup="item__organisation_id",
            ),
            fields=("reference", "normalized"),
            to_result=lambda ref: {
                "id": str(ref.item_id),
                "code": ref.item.code,
                "label": ref.item.name,
                "sublabel": f"{ReferenceType(ref.reference_type).label} {ref.reference}",
                "link": f"/items/{ref.item_id}",
            },
        )
    )


class ConvertSerialSerializer(serializers.Serializer):
    numbers = serializers.DictField(
        child=serializers.ListField(child=serializers.CharField(max_length=60), allow_empty=True),
        required=False,
    )


class ConvertSerialResultSerializer(serializers.Serializer):
    units = serializers.IntegerField()


class ItemViewSet(ExportMixin, OrganisationScopedViewSet):
    """Catalogue des pièces de rechange ; le code est attribué dans la sous-famille."""

    queryset = ITEM_QUERYSET
    serializer_class = ItemSerializer
    permission_map = {
        "list": VIEW,
        "retrieve": VIEW,
        "create": "inventory.add_item",
        "update": "inventory.change_item",
        "partial_update": "inventory.change_item",
        "destroy": "inventory.delete_item",
        "by_reference": VIEW,
        "to_review": VIEW,
        "mark_reviewed": "inventory.change_item",
        "supply_policy": "inventory.set_supply_policy",
        "convert_to_serial": "inventory.convert_serial",
    }
    filterset_class = ItemFilter
    condition_schema = "items"
    search_fields = ["code", "name"]
    ordering_fields = ["code", "name", "criticality"]
    ordering = ["code"]
    export_name = "articles"

    def get_export_columns(self) -> list[ExportColumn]:
        return export_columns()

    def perform_create(self, serializer):
        self.get_organisation_id()  # refuse un super-administrateur sans organisation
        serializer.instance = item_services.create_item(
            organisation=self.request.user.organisation,
            user=self.request.user,
            **serializer.validated_data,
        )

    @extend_schema(request=SupplyPolicyInputSerializer, responses=ItemPolicySerializer)
    @action(detail=True, methods=["patch"], url_path="supply-policy")
    def supply_policy(self, request, pk=None):
        """Politique d'approvisionnement et fréquence de comptage choisies (vide : suivre la
        proposition de la classification)."""
        item = self.get_object()
        payload = SupplyPolicyInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        item = classification.set_policy(item, user=request.user, **payload.validated_data)
        return Response(ItemPolicySerializer(item_policy(item)).data)

    @extend_schema(request=ConvertSerialSerializer, responses=ConvertSerialResultSerializer)
    @action(detail=True, methods=["post"], url_path="convert-to-serial")
    def convert_to_serial(self, request, pk=None):
        """Passe l'article au suivi par n° de série en reprenant son stock (lot 20.1) : n° saisis
        par magasin, sinon n° provisoires générés."""
        from apps.inventory.services import serials

        item = self.get_object()
        payload = ConvertSerialSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        units = serials.convert_to_serial(
            item, user=request.user, numbers_by_warehouse=payload.validated_data.get("numbers")
        )
        return Response(ConvertSerialResultSerializer({"units": len(units)}).data)

    def perform_update(self, serializer):
        changes = {
            field: value
            for field, value in serializer.validated_data.items()
            if field in item_services.EDITABLE_FIELDS
        }
        item_services.update_item(serializer.instance, user=self.request.user, **changes)

    def perform_destroy(self, instance):
        item_services.delete_item(instance, user=self.request.user)

    @extend_schema(
        parameters=[OpenApiParameter("ref", str, required=True)],
        responses=ReferenceSearchResultSerializer(many=True),
    )
    @action(detail=False, methods=["get"], url_path="by-reference", pagination_class=None)
    def by_reference(self, request):
        """Recherche croisée : article, références et équivalents (prix : phase 2A)."""
        self.get_organisation_id()
        rows = reference_services.search(
            request.user.organisation, request.query_params.get("ref", "")
        )
        return Response(
            ReferenceSearchResultSerializer(
                rows, many=True, context=self.get_serializer_context()
            ).data
        )

    @extend_schema(responses=ItemSerializer(many=True))
    @action(detail=False, methods=["get"], url_path="to-review")
    def to_review(self, request):
        """Articles signalés par la règle 12 (mêmes filtres que la liste)."""
        rows = self.filter_queryset(self.get_queryset()).filter(
            review_status=ReviewStatus.TO_REVIEW
        )
        page = self.paginate_queryset(rows)
        return self.get_paginated_response(self.get_serializer(page, many=True).data)

    @extend_schema(request=MarkReviewedSerializer, responses=ItemSerializer)
    @action(detail=True, methods=["post"], url_path="mark-reviewed")
    def mark_reviewed(self, request, pk=None):
        payload = MarkReviewedSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        item = item_services.mark_reviewed(
            self.get_object(), note=payload.validated_data["note"], user=request.user
        )
        return Response(self.get_serializer(item).data)
