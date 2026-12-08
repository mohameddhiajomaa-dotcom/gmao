import re
from zoneinfo import available_timezones

from django.http import Http404
from django.utils.translation import gettext as _
from django_countries.serializers import CountryFieldMixin
from rest_framework import generics, serializers
from rest_framework.permissions import IsAuthenticated

from apps.core.api.base import HasOrganisationPermission
from apps.core.models import Organisation

LANGUAGES = [("fr", "Français"), ("en", "English")]


class OrganisationSettingsSerializer(CountryFieldMixin, serializers.ModelSerializer):
    # Sans longueur maximale : le format est contrôlé par validate_currency, avec son message.
    currency = serializers.CharField()
    default_language = serializers.ChoiceField(choices=LANGUAGES)

    class Meta:
        model = Organisation
        fields = ["id", "code", "name", "country", "currency", "timezone", "default_language"]
        read_only_fields = ["id", "code", "country"]

    def validate_currency(self, value: str) -> str:
        value = value.strip().upper()
        if not re.fullmatch(r"[A-Z]{3}", value):
            raise serializers.ValidationError(
                _("Code de devise à trois lettres attendu (ex. TND).")
            )
        return value

    def validate_timezone(self, value: str) -> str:
        if value not in available_timezones():
            raise serializers.ValidationError(_("Fuseau horaire inconnu."))
        return value


class OrganisationView(generics.RetrieveUpdateAPIView):
    """Paramètres de l'organisation de l'utilisateur."""

    serializer_class = OrganisationSettingsSerializer
    permission_classes = [IsAuthenticated, HasOrganisationPermission]
    http_method_names = ["get", "patch", "head", "options"]

    def get_required_permission(self) -> str:
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return "core.view_organisation"
        return "core.change_organisation"

    def get_object(self) -> Organisation:
        organisation = getattr(self.request.user, "organisation", None)
        if organisation is None:
            raise Http404
        return organisation

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)
