from uuid import UUID

from django.http import Http404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import serializers, viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated

from apps.assets.models import Asset
from apps.assets.models.suppliers import AssetSupplier
from apps.assets.services import suppliers as supplier_services
from apps.core.api.base import scope_queryset
from apps.core.models import Company, CompanyContact
from apps.core.rbac import has_site_perm


def _organisation_filter(queryset, user, lookup):
    if user.is_superuser and user.organisation_id is None:
        return queryset
    return queryset.filter(**{lookup: user.organisation_id})


class AssetSupplierSerializer(serializers.ModelSerializer):
    company_name = serializers.CharField(source="company.name", read_only=True)
    contact_name = serializers.CharField(
        source="contact.full_name", read_only=True, allow_null=True
    )
    contact_phone = serializers.SerializerMethodField()
    contact_email = serializers.CharField(source="contact.email", read_only=True, allow_null=True)

    class Meta:
        model = AssetSupplier
        fields = [
            "id",
            "company",
            "company_name",
            "role",
            "contact",
            "contact_name",
            "contact_phone",
            "contact_email",
            "notes",
        ]
        read_only_fields = ["id"]
        # Le doublon (machine, tiers, rôle) est contrôlé par le service, sur le champ « company ».
        validators = []

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            fields["company"].queryset = _organisation_filter(
                Company.objects.all(), user, "organisation_id"
            )
            fields["contact"].queryset = _organisation_filter(
                CompanyContact.objects.all(), user, "company__organisation_id"
            )
        else:  # génération du schéma
            fields["company"].queryset = Company.objects.none()
            fields["contact"].queryset = CompanyContact.objects.none()
        return fields

    def get_contact_phone(self, link: AssetSupplier) -> str | None:
        if link.contact is None:
            return None
        return link.contact.phone or link.contact.mobile


ASSET_PK = OpenApiParameter("asset_pk", OpenApiTypes.UUID, OpenApiParameter.PATH)


@extend_schema_view(
    list=extend_schema(parameters=[ASSET_PK]),
    create=extend_schema(parameters=[ASSET_PK]),
    retrieve=extend_schema(parameters=[ASSET_PK]),
    update=extend_schema(parameters=[ASSET_PK]),
    partial_update=extend_schema(parameters=[ASSET_PK]),
    destroy=extend_schema(parameters=[ASSET_PK]),
)
class AssetSupplierViewSet(viewsets.ModelViewSet):
    """Constructeur, SAV et prestataires d'une machine ; mêmes droits que la machine."""

    serializer_class = AssetSupplierSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None

    def get_asset(self) -> Asset:
        if not hasattr(self, "_asset"):
            try:
                pk = UUID(str(self.kwargs["asset_pk"]))
            except ValueError:
                raise Http404 from None
            visible = scope_queryset(Asset.objects.all(), self.request.user, "assets.view_asset")
            asset = visible.select_related("site").filter(pk=pk).first()
            if asset is None:
                raise Http404
            if self.request.method not in SAFE_METHODS and not has_site_perm(
                self.request.user, "assets.change_asset", asset.site_id
            ):
                raise PermissionDenied
            self._asset = asset
        return self._asset

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return AssetSupplier.objects.none()
        return AssetSupplier.objects.filter(asset=self.get_asset()).select_related(
            "company", "contact"
        )

    def perform_create(self, serializer):
        link = AssetSupplier(
            asset=self.get_asset(),
            created_by=self.request.user,
            updated_by=self.request.user,
            **serializer.validated_data,
        )
        serializer.instance = supplier_services.save_supplier(link)

    def perform_update(self, serializer):
        link = serializer.instance
        for field, value in serializer.validated_data.items():
            setattr(link, field, value)
        link.updated_by = self.request.user
        supplier_services.save_supplier(link)
