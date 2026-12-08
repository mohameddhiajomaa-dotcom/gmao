import re

from django.utils.translation import gettext as _
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.common.exceptions import BusinessRuleError
from apps.core.api.base import OrganisationScopedViewSet
from apps.core.lookup_domains import DOMAIN_CHOICES, DOMAINS
from apps.core.models import LookupValue

CODE_PATTERN = re.compile(r"[A-Z0-9_]{1,30}")
COLOR_PATTERN = re.compile(r"#[0-9a-fA-F]{6}")


class LookupValueSerializer(serializers.ModelSerializer):
    domain = serializers.ChoiceField(choices=DOMAIN_CHOICES)

    class Meta:
        model = LookupValue
        fields = [
            "id",
            "domain",
            "code",
            "label_fr",
            "label_en",
            "system_category",
            "rank",
            "color",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def get_fields(self):
        fields = super().get_fields()
        if self.instance is not None and not isinstance(self.instance, list | tuple):
            fields["domain"].read_only = True
            fields["system_category"].read_only = True
        return fields

    def validate_code(self, value: str) -> str:
        value = value.strip().upper()
        if not CODE_PATTERN.fullmatch(value):
            raise serializers.ValidationError(
                _("Lettres majuscules, chiffres et « _ » uniquement.")
            )
        return value

    def validate_color(self, value: str) -> str:
        if value and not COLOR_PATTERN.fullmatch(value):
            raise serializers.ValidationError(_("Couleur au format #RRGGBB."))
        return value.lower()

    def validate(self, attrs):
        domain = attrs.get("domain", getattr(self.instance, "domain", None))
        category = attrs.get("system_category", "")
        if category and category not in DOMAINS[domain].category_codes:
            raise serializers.ValidationError(
                {"system_category": _("Catégorie inconnue pour cette liste.")}
            )
        code = attrs.get("code", getattr(self.instance, "code", None))
        organisation_id = self.context["request"].user.organisation_id
        others = LookupValue.objects.filter(
            organisation_id=organisation_id, domain=domain, code=code
        )
        if self.instance is not None:
            others = others.exclude(pk=self.instance.pk)
        if others.exists():
            raise serializers.ValidationError({"code": _("Ce code existe déjà dans cette liste.")})
        return attrs


class LookupCategorySerializer(serializers.Serializer):
    code = serializers.CharField()
    label = serializers.CharField()


class LookupDomainSerializer(serializers.Serializer):
    code = serializers.CharField()
    label = serializers.CharField()
    categories = LookupCategorySerializer(many=True)


class LookupValueViewSet(OrganisationScopedViewSet):
    queryset = LookupValue.objects.all()
    serializer_class = LookupValueSerializer
    permission_map = {
        "list": "core.view_lookupvalue",
        "retrieve": "core.view_lookupvalue",
        "domains": "core.view_lookupvalue",
        "create": "core.add_lookupvalue",
        "update": "core.change_lookupvalue",
        "partial_update": "core.change_lookupvalue",
        "destroy": "core.delete_lookupvalue",
    }
    filterset_fields = ["domain", "is_active"]
    search_fields = ["code", "label_fr", "label_en"]
    ordering_fields = ["rank", "code", "label_fr"]
    ordering = ["domain", "rank", "label_fr"]

    def perform_destroy(self, instance):
        if instance.system_category:
            raise BusinessRuleError(
                _("Cette valeur est utilisée par l'application : désactivez-la plutôt."),
                code="system_lookup",
            )
        super().perform_destroy(instance)

    @extend_schema(responses=LookupDomainSerializer(many=True))
    @action(detail=False, methods=["get"], pagination_class=None)
    def domains(self, request):
        data = [
            {
                "code": domain.code,
                "label": str(domain.label),
                "categories": [
                    {"code": code, "label": str(label)} for code, label in domain.categories
                ],
            }
            for domain in DOMAINS.values()
        ]
        return Response(data)
