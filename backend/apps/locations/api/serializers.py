from django.db import models
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.locations.models import Location


class LocationRefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Location
        fields = ["id", "code", "name", "location_type"]


class LocationListSerializer(serializers.ListSerializer):
    """Charge en une requête les ancêtres de toute la page (fil d'ariane de chaque ligne)."""

    def to_representation(self, data):
        items = list(data.all() if isinstance(data, models.manager.BaseManager) else data)
        ids = {ancestor for item in items for ancestor in item.ancestor_ids}
        self.context["ancestor_rows"] = Location.all_objects.in_bulk(ids)
        return [self.child.to_representation(item) for item in items]


class LocationSerializer(serializers.ModelSerializer):
    ancestors = serializers.SerializerMethodField()
    has_children = serializers.SerializerMethodField()

    class Meta:
        model = Location
        list_serializer_class = LocationListSerializer
        fields = [
            "id",
            "site",
            "parent",
            "code",
            "name",
            "location_type",
            "floor_number",
            "description",
            "is_active",
            "ancestors",
            "has_children",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]
        extra_kwargs = {"floor_number": {"min_value": -20, "max_value": 200}}

    def get_fields(self):
        fields = super().get_fields()
        if self.instance is not None and not isinstance(self.instance, list | models.QuerySet):
            # Site et parent changent par « Déplacer » seulement.
            fields["site"].read_only = True
            fields["parent"].read_only = True
        return fields

    @extend_schema_field(LocationRefSerializer(many=True))
    def get_ancestors(self, location: Location) -> list[dict]:
        rows = self.context.get("ancestor_rows")
        ids = location.ancestor_ids
        if rows is None or any(ancestor not in rows for ancestor in ids):
            rows = Location.all_objects.in_bulk(ids)
        return LocationRefSerializer([rows[ancestor] for ancestor in ids], many=True).data

    @extend_schema_field(OpenApiTypes.BOOL)
    def get_has_children(self, location: Location) -> bool:
        annotated = getattr(location, "has_children", None)
        if annotated is not None:
            return annotated
        return location.children.filter(deleted_at__isnull=True).exists()


class LocationTreeNodeSerializer(serializers.ModelSerializer):
    has_children = serializers.BooleanField(read_only=True)

    class Meta:
        model = Location
        fields = ["id", "code", "name", "location_type", "floor_number", "has_children"]


class MoveLocationSerializer(serializers.Serializer):
    parent = serializers.PrimaryKeyRelatedField(queryset=Location.objects.none(), allow_null=True)
