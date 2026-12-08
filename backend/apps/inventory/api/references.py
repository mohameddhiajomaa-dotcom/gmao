from uuid import UUID

from django.http import Http404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_field
from rest_framework import serializers, viewsets
from rest_framework.permissions import IsAuthenticated

from apps.core.api.base import HasOrganisationPermission
from apps.core.models import Company
from apps.inventory.api.categories import organisation_filter
from apps.inventory.models import Item, ItemEquivalence, ItemReference
from apps.inventory.services import references as reference_services

VIEW = "inventory.view_item"


class ItemSummarySerializer(serializers.ModelSerializer):
    category_full_code = serializers.CharField(source="category.full_code", read_only=True)

    class Meta:
        model = Item
        fields = ["id", "code", "name", "criticality", "category_full_code"]
        read_only_fields = fields


class ItemReferenceSerializer(serializers.ModelSerializer):
    company_name = serializers.CharField(source="company.name", read_only=True, allow_null=True)

    class Meta:
        model = ItemReference
        fields = ["id", "reference_type", "company", "company_name", "reference", "normalized"]
        read_only_fields = ["id", "normalized"]

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        companies = Company.objects.none()
        if request is not None and request.user.is_authenticated:
            companies = organisation_filter(Company.objects.all(), request.user)
        fields["company"].queryset = companies
        return fields


class ItemEquivalenceSerializer(serializers.ModelSerializer):
    """Vue depuis un article : `equivalent_*` désigne l'autre article de la ligne."""

    equivalent_code = serializers.SerializerMethodField()
    equivalent_name = serializers.SerializerMethodField()
    equivalent_id = serializers.SerializerMethodField()
    can_replace_this = serializers.SerializerMethodField()
    this_replaces = serializers.SerializerMethodField()
    validated_by_name = serializers.CharField(
        source="validated_by.full_name", read_only=True, allow_null=True
    )

    class Meta:
        model = ItemEquivalence
        fields = [
            "id",
            "equivalent_item",
            "equivalent_id",
            "equivalent_code",
            "equivalent_name",
            "interchangeability",
            "two_way",
            "conditions",
            "can_replace_this",
            "this_replaces",
            "validated_by_name",
        ]
        read_only_fields = ["id", "validated_by_name"]

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        found = Item.objects.none()
        if request is not None and request.user.is_authenticated:
            found = organisation_filter(Item.objects.all(), request.user)
        fields["equivalent_item"].queryset = found
        if self.instance is not None and isinstance(self.instance, ItemEquivalence):
            fields["equivalent_item"].read_only = True
        return fields

    def _this(self) -> Item:
        return self.context["item"]

    def _other(self, row: ItemEquivalence) -> Item:
        return row.item if row.equivalent_item_id == self._this().pk else row.equivalent_item

    @extend_schema_field(OpenApiTypes.UUID)
    def get_equivalent_id(self, row: ItemEquivalence) -> str:
        return str(self._other(row).pk)

    def get_equivalent_code(self, row: ItemEquivalence) -> str:
        return self._other(row).code

    def get_equivalent_name(self, row: ItemEquivalence) -> str:
        return self._other(row).name

    def get_can_replace_this(self, row: ItemEquivalence) -> bool:
        return row.item_id == self._this().pk or row.two_way

    def get_this_replaces(self, row: ItemEquivalence) -> bool:
        return row.equivalent_item_id == self._this().pk or row.two_way


class MatchedReferenceSerializer(serializers.Serializer):
    reference_type = serializers.CharField()
    company_name = serializers.CharField()
    reference = serializers.CharField()


class EquivalentSerializer(serializers.Serializer):
    item = ItemSummarySerializer()
    interchangeability = serializers.CharField()
    two_way = serializers.BooleanField()
    conditions = serializers.CharField()


class ReferenceSearchResultSerializer(serializers.Serializer):
    item = ItemSummarySerializer()
    matched = MatchedReferenceSerializer(allow_null=True)
    references = ItemReferenceSerializer(many=True)
    equivalents = EquivalentSerializer(many=True)


ITEM_PK = OpenApiParameter("item_pk", OpenApiTypes.UUID, OpenApiParameter.PATH)


class _ItemChildViewSet(viewsets.ModelViewSet):
    """Lignes rattachées à un article de l'organisation ; article absent → 404."""

    permission_classes = [IsAuthenticated, HasOrganisationPermission]
    pagination_class = None
    write_permissions: dict[str, str] = {}

    def get_required_permission(self) -> str:
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return VIEW
        return self.write_permissions[self.request.method]

    def get_item(self) -> Item:
        if not hasattr(self, "_item"):
            try:
                pk = UUID(str(self.kwargs["item_pk"]))
            except ValueError:
                raise Http404 from None
            item = organisation_filter(Item.objects.all(), self.request.user).filter(pk=pk).first()
            if item is None:
                raise Http404
            self._item = item
        return self._item

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if not getattr(self, "swagger_fake_view", False) and "item_pk" in self.kwargs:
            context["item"] = self.get_item()
        return context


@extend_schema(parameters=[ITEM_PK])
class ItemReferenceViewSet(_ItemChildViewSet):
    """Références OEM, constructeur, fournisseur d'un article."""

    serializer_class = ItemReferenceSerializer
    write_permissions = {
        "POST": "inventory.add_itemreference",
        "PUT": "inventory.change_itemreference",
        "PATCH": "inventory.change_itemreference",
        "DELETE": "inventory.delete_itemreference",
    }

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ItemReference.objects.none()
        return self.get_item().references.select_related("company")

    def perform_create(self, serializer):
        serializer.instance = reference_services.add_reference(
            self.get_item(), user=self.request.user, **serializer.validated_data
        )

    def perform_update(self, serializer):
        reference_services.update_reference(
            serializer.instance, user=self.request.user, **serializer.validated_data
        )

    def perform_destroy(self, instance):
        reference_services.delete_reference(instance, user=self.request.user)


@extend_schema(parameters=[ITEM_PK])
class ItemEquivalenceViewSet(_ItemChildViewSet):
    """Équivalences d'un article, dans les deux sens ; une création dit « peut remplacer »."""

    serializer_class = ItemEquivalenceSerializer
    write_permissions = dict.fromkeys(("POST", "PUT", "PATCH", "DELETE"), "inventory.change_item")

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ItemEquivalence.objects.none()
        return reference_services.equivalences_touching(self.get_item()).order_by("created_at")

    def perform_create(self, serializer):
        serializer.instance = reference_services.add_equivalence(
            self.get_item(), user=self.request.user, **serializer.validated_data
        )

    def perform_update(self, serializer):
        changes = {
            field: value
            for field, value in serializer.validated_data.items()
            if field in reference_services.EQUIVALENCE_FIELDS
        }
        reference_services.update_equivalence(
            serializer.instance, user=self.request.user, **changes
        )

    def perform_destroy(self, instance):
        reference_services.delete_equivalence(instance, user=self.request.user)
