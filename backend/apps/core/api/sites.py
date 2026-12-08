import re
from zoneinfo import available_timezones

from django.utils.translation import gettext as _
from django_countries.serializers import CountryFieldMixin
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied

from apps.common.exceptions import BusinessRuleError
from apps.core.api.base import SiteScopedViewSet
from apps.core.api.exports import ExportMixin
from apps.core.models import TUNISIA, Site
from apps.core.rbac import site_access
from apps.core.services.exports import ExportColumn

CODE_PATTERN = re.compile(r"[A-Z0-9][A-Z0-9_-]{0,29}")


class SiteSerializer(CountryFieldMixin, serializers.ModelSerializer):
    class Meta:
        model = Site
        fields = [
            "id",
            "code",
            "name",
            "site_type",
            "address",
            "country",
            "governorate",
            "latitude",
            "longitude",
            "timezone",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]
        extra_kwargs = {
            "latitude": {"min_value": -90, "max_value": 90},
            "longitude": {"min_value": -180, "max_value": 180},
        }

    def validate_code(self, value: str) -> str:
        value = value.strip().upper()
        if not CODE_PATTERN.fullmatch(value):
            raise serializers.ValidationError(
                _(
                    "Le code ne peut contenir que des lettres majuscules, des chiffres, "
                    "« - » et « _ »."
                )
            )
        siblings = Site.objects.filter(
            organisation_id=self.context["request"].user.organisation_id, code=value
        )
        if self.instance is not None:
            siblings = siblings.exclude(pk=self.instance.pk)
        if siblings.exists():
            raise serializers.ValidationError(_("Un site avec ce code existe déjà."))
        return value

    def validate_timezone(self, value: str) -> str:
        if value not in available_timezones():
            raise serializers.ValidationError(_("Fuseau horaire inconnu."))
        return value

    def validate(self, attrs: dict) -> dict:
        # En modification partielle, la règle porte sur la combinaison finale.
        country = attrs.get("country", getattr(self.instance, "country", TUNISIA))
        governorate = attrs.get("governorate", getattr(self.instance, "governorate", ""))
        if governorate and str(country) != TUNISIA:
            raise serializers.ValidationError(
                {"governorate": _("Le gouvernorat ne s'applique qu'aux sites situés en Tunisie.")}
            )
        return attrs


class SiteViewSet(ExportMixin, SiteScopedViewSet):
    export_name = "sites"

    def get_export_columns(self) -> list[ExportColumn]:
        return [
            ExportColumn(_("Code"), lambda site: site.code),
            ExportColumn(_("Nom"), lambda site: site.name),
            ExportColumn(_("Type de site"), lambda site: site.get_site_type_display()),
            ExportColumn(_("Pays"), lambda site: site.country.name),
            ExportColumn(_("Gouvernorat"), lambda site: site.get_governorate_display()),
            ExportColumn(_("Latitude"), lambda site: site.latitude),
            ExportColumn(_("Longitude"), lambda site: site.longitude),
            ExportColumn(_("Actif"), lambda site: site.is_active),
        ]

    queryset = Site.objects.all()
    serializer_class = SiteSerializer
    site_id_lookup = "id"
    organisation_lookup = "organisation"
    permission_map = {
        "list": "core.view_site",
        "retrieve": "core.view_site",
        "create": "core.add_site",
        "update": "core.change_site",
        "partial_update": "core.change_site",
        "destroy": "core.delete_site",
    }
    filterset_fields = ["is_active", "country", "site_type"]
    search_fields = ["code", "name"]
    ordering_fields = ["code", "name", "created_at"]
    ordering = ["code"]

    def perform_create(self, serializer):
        user = self.request.user
        if user.organisation_id is None:
            raise BusinessRuleError(
                _(
                    "Un super-administrateur de la plateforme crée les sites "
                    "depuis l'administration technique."
                ),
                code="no_organisation",
            )
        if not site_access(user, "core.add_site").all_sites:
            raise PermissionDenied(_("Créer un site exige des droits sur toute l'organisation."))
        serializer.save(organisation_id=user.organisation_id, created_by=user, updated_by=user)
