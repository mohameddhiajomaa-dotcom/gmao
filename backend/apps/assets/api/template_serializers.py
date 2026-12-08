from rest_framework import serializers

from apps.assets.models import AssetClass, MachineTemplate
from apps.core.models import Company


def _organisation_filter(queryset, user, lookup="organisation_id"):
    if user.is_superuser and user.organisation_id is None:
        return queryset
    return queryset.filter(**{lookup: user.organisation_id})


class MachineTemplateSerializer(serializers.ModelSerializer):
    asset_class_name = serializers.CharField(source="asset_class.name", read_only=True)
    manufacturer_name = serializers.CharField(
        source="manufacturer.name", read_only=True, allow_null=True
    )
    machine_defaults = serializers.DictField(child=serializers.JSONField(), required=False)
    attributes = serializers.DictField(child=serializers.JSONField(), required=False)
    sub_assembly_count = serializers.IntegerField(read_only=True)
    component_count = serializers.IntegerField(read_only=True)
    machine_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = MachineTemplate
        fields = [
            "id",
            "code",
            "name",
            "version",
            "status",
            "asset_class",
            "asset_class_name",
            "manufacturer",
            "manufacturer_name",
            "model",
            "machine_defaults",
            "attributes",
            "description",
            "sub_assembly_count",
            "component_count",
            "machine_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "version", "status", "created_at", "updated_at"]

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            fields["asset_class"].queryset = _organisation_filter(
                AssetClass.objects.filter(kind="MACHINE_FAMILY"), user
            )
            fields["manufacturer"].queryset = _organisation_filter(Company.objects.all(), user)
        else:  # génération du schéma
            fields["asset_class"].queryset = AssetClass.objects.none()
            fields["manufacturer"].queryset = Company.objects.none()
        if isinstance(self.instance, MachineTemplate):
            fields["code"].read_only = True
        return fields

    def to_representation(self, instance):
        # Compteurs annotés par la vue ; recalculés pour un objet qui vient d'être écrit.
        for name, node_type in (
            ("sub_assembly_count", "SUB_ASSEMBLY"),
            ("component_count", "COMPONENT"),
        ):
            if not hasattr(instance, name):
                setattr(instance, name, instance.nodes.filter(node_type=node_type).count())
        if not hasattr(instance, "machine_count"):
            instance.machine_count = instance.assets.count()
        return super().to_representation(instance)
