from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.translation import gettext as _
from rest_framework import serializers

from apps.core.api.base import OrganisationScopedViewSet
from apps.core.models import NumberingSequence
from apps.core.services.numbering import peek_code, validate_pattern

# Objets sans site : {SITE} ne peut pas y être remplacé (audit, défaut 10).
SITELESS_TYPES = ("COMPANY", "ITEM")


class NumberingSequenceSerializer(serializers.ModelSerializer):
    object_label = serializers.CharField(source="get_object_type_display", read_only=True)
    preview = serializers.SerializerMethodField()

    class Meta:
        model = NumberingSequence
        fields = [
            "id",
            "object_type",
            "object_label",
            "site",
            "scope_key",
            "pattern",
            "reset_policy",
            "next_value",
            "preview",
        ]
        read_only_fields = ["id", "object_type", "site", "scope_key"]

    def get_preview(self, sequence) -> str:
        return peek_code(sequence)

    def validate_pattern(self, value: str) -> str:
        value = value.strip()
        try:
            validate_pattern(value)
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.messages) from error
        sequence = self.instance
        if (
            "{SITE}" in value
            and sequence is not None
            and sequence.site_id is None
            and sequence.object_type in SITELESS_TYPES
        ):
            raise serializers.ValidationError(
                _("{SITE} est impossible ici : ces objets ne dépendent pas d'un site.")
            )
        return value

    def validate_next_value(self, value: int) -> int:
        if value < 1:
            raise serializers.ValidationError(_("Le prochain numéro commence à 1."))
        current = getattr(self.instance, "next_value", 1)
        if value < current:
            raise serializers.ValidationError(
                _("Le prochain numéro ne peut pas descendre sous %(current)s.")
                % {"current": current}
            )
        return value


class NumberingSequenceViewSet(OrganisationScopedViewSet):
    """Séquences créées par défaut pour chaque organisation : lecture et modification seules."""

    queryset = NumberingSequence.objects.select_related("site")
    serializer_class = NumberingSequenceSerializer
    http_method_names = ["get", "patch", "head", "options"]
    permission_map = {
        "list": "core.view_numberingsequence",
        "retrieve": "core.view_numberingsequence",
        "partial_update": "core.change_numberingsequence",
    }
    filterset_fields = ["object_type"]
    ordering = ["object_type", "scope_key"]
