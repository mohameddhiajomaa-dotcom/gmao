from django.utils.translation import gettext as _
from rest_framework import serializers

from apps.core.api.base import SiteScopedViewSet
from apps.core.models import CostCenter, Site


class CostCenterSerializer(serializers.ModelSerializer):
    site = serializers.PrimaryKeyRelatedField(queryset=Site.objects.all())

    class Meta:
        model = CostCenter
        fields = ["id", "site", "code", "name", "is_active", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]
        validators = []

    def validate_code(self, value: str) -> str:
        return value.strip().upper()

    def validate(self, attrs):
        site = attrs.get("site", getattr(self.instance, "site", None))
        code = attrs.get("code", getattr(self.instance, "code", None))
        others = CostCenter.objects.filter(site=site, code=code)
        if self.instance is not None:
            others = others.exclude(pk=self.instance.pk)
        if others.exists():
            raise serializers.ValidationError({"code": _("Ce code existe déjà sur ce site.")})
        return attrs


class CostCenterViewSet(SiteScopedViewSet):
    queryset = CostCenter.objects.select_related("site")
    serializer_class = CostCenterSerializer
    permission_map = {
        "list": "core.view_costcenter",
        "retrieve": "core.view_costcenter",
        "create": "core.add_costcenter",
        "update": "core.change_costcenter",
        "partial_update": "core.change_costcenter",
        "destroy": "core.delete_costcenter",
    }
    filterset_fields = ["site", "is_active"]
    search_fields = ["code", "name"]
    ordering_fields = ["code", "name"]
    ordering = ["site__code", "code"]
