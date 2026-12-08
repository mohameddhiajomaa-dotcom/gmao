from django.utils.translation import gettext as _
from rest_framework import serializers

from apps.core.api.base import OrganisationScopedViewSet
from apps.core.models import UnitOfMeasure


class UnitOfMeasureSerializer(serializers.ModelSerializer):
    class Meta:
        model = UnitOfMeasure
        fields = ["id", "code", "label", "quantity_kind", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_code(self, value: str) -> str:
        value = value.strip()
        if not value or " " in value:
            raise serializers.ValidationError(_("Code sans espace."))
        organisation_id = self.context["request"].user.organisation_id
        others = UnitOfMeasure.objects.filter(organisation_id=organisation_id, code=value)
        if self.instance is not None:
            others = others.exclude(pk=self.instance.pk)
        if others.exists():
            raise serializers.ValidationError(_("Cette unité existe déjà."))
        return value


class UnitOfMeasureViewSet(OrganisationScopedViewSet):
    queryset = UnitOfMeasure.objects.all()
    serializer_class = UnitOfMeasureSerializer
    permission_map = {
        "list": "core.view_unitofmeasure",
        "retrieve": "core.view_unitofmeasure",
        "create": "core.add_unitofmeasure",
        "update": "core.change_unitofmeasure",
        "partial_update": "core.change_unitofmeasure",
        "destroy": "core.delete_unitofmeasure",
    }
    filterset_fields = ["quantity_kind"]
    search_fields = ["code", "label"]
    ordering_fields = ["code", "label"]
    ordering = ["code"]
