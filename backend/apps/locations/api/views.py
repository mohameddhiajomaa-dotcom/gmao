from uuid import UUID

import django_filters
from django.db.models import Exists, OuterRef
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.api.base import SiteScopedViewSet, scope_queryset
from apps.core.api.exports import ExportMixin
from apps.core.services import search
from apps.core.services.exports import ExportColumn
from apps.locations import services
from apps.locations.api.serializers import (
    LocationSerializer,
    LocationTreeNodeSerializer,
    MoveLocationSerializer,
)
from apps.locations.models import Location

VIEW = "locations.view_location"
TREE_LIMIT = 500


def _uuid(raw: str, field: str) -> UUID:
    try:
        return UUID(raw)
    except ValueError:
        raise serializers.ValidationError({field: [_("Identifiant invalide.")]}) from None


def _with_children(queryset):
    alive_children = Location.objects.filter(parent=OuterRef("pk"))
    return queryset.annotate(has_children=Exists(alive_children))


class LocationFilter(django_filters.FilterSet):
    parent = django_filters.CharFilter(
        method="filter_parent", help_text=gettext_lazy("« null » : emplacements à la racine.")
    )

    class Meta:
        model = Location
        fields = ["site", "location_type", "is_active", "parent"]

    def filter_parent(self, queryset, name, value):
        if value == "null":
            return queryset.filter(parent__isnull=True)
        try:
            return queryset.filter(parent_id=UUID(value))
        except ValueError:
            return queryset.none()


class LocationViewSet(ExportMixin, SiteScopedViewSet):
    """Emplacements : site → bâtiment → niveau → zone ou atelier → ligne → poste."""

    export_name = "emplacements"
    queryset = Location.objects.select_related("site", "parent")
    serializer_class = LocationSerializer
    permission_map = {
        "list": VIEW,
        "retrieve": VIEW,
        "tree": VIEW,
        "create": "locations.add_location",
        "update": "locations.change_location",
        "partial_update": "locations.change_location",
        "move": "locations.change_location",
        "destroy": "locations.delete_location",
    }
    filterset_class = LocationFilter
    search_fields = ["code", "name"]
    ordering_fields = ["code", "name", "location_type"]
    ordering = ["site__code", "path"]

    def get_queryset(self):
        return _with_children(super().get_queryset())

    def get_serializer(self, *args, **kwargs):
        serializer = super().get_serializer(*args, **kwargs)
        parent_field = getattr(serializer, "fields", {}).get("parent")
        if parent_field is not None and not parent_field.read_only:
            parent_field.queryset = self.visible_locations()
        return serializer

    def visible_locations(self):
        if getattr(self, "swagger_fake_view", False):
            return Location.objects.none()  # génération du schéma, sans utilisateur
        return scope_queryset(Location.objects.all(), self.request.user, VIEW)

    def perform_create(self, serializer):
        serializer.instance = services.create_location(
            **serializer.validated_data, user=self.request.user
        )

    def perform_update(self, serializer):
        changes = {
            field: value
            for field, value in serializer.validated_data.items()
            if field in services.EDITABLE_FIELDS
        }
        services.update_location(serializer.instance, user=self.request.user, **changes)

    def perform_destroy(self, instance):
        services.delete_location(instance, user=self.request.user)

    @extend_schema(
        parameters=[
            OpenApiParameter("site", str, description="Racines d'un site (sans `parent`)."),
            OpenApiParameter("parent", str, description="Enfants directs d'un emplacement."),
        ],
        responses=LocationTreeNodeSerializer(many=True),
    )
    @action(detail=False, methods=["get"], pagination_class=None)
    def tree(self, request):
        """Enfants directs d'un emplacement, ou racines d'un site (chargement à la demande)."""
        rows = self.get_queryset()
        parent = request.query_params.get("parent")
        site = request.query_params.get("site")
        if parent:
            rows = rows.filter(parent_id=_uuid(parent, "parent"))
        elif site:
            rows = rows.filter(site_id=_uuid(site, "site"), parent__isnull=True)
        else:
            raise serializers.ValidationError({"site": [_("Indiquez un site ou un parent.")]})
        rows = rows.order_by("floor_number", "code")[:TREE_LIMIT]
        return Response(LocationTreeNodeSerializer(rows, many=True).data)

    @extend_schema(request=MoveLocationSerializer, responses=LocationSerializer)
    @action(detail=True, methods=["post"])
    def move(self, request, pk=None):
        location = self.get_object()
        payload = MoveLocationSerializer(data=request.data)
        payload.fields["parent"].queryset = self.visible_locations()
        payload.is_valid(raise_exception=True)
        services.move_location(location, payload.validated_data["parent"], user=request.user)
        return Response(LocationSerializer(location, context=self.get_serializer_context()).data)

    def _path_codes(self, location: Location) -> str:
        codes = self.__dict__.setdefault("_export_codes", {})
        missing = [ancestor for ancestor in location.ancestor_ids if ancestor not in codes]
        if missing:
            codes.update(Location.all_objects.filter(id__in=missing).values_list("id", "code"))
        return " / ".join([codes[ancestor] for ancestor in location.ancestor_ids] + [location.code])

    def get_export_columns(self) -> list[ExportColumn]:
        return [
            ExportColumn(_("Site"), lambda location: location.site.code),
            ExportColumn(_("Code"), lambda location: location.code),
            ExportColumn(_("Désignation"), lambda location: location.name),
            ExportColumn(_("Type"), lambda location: location.get_location_type_display()),
            ExportColumn(_("N° d'étage"), lambda location: location.floor_number),
            ExportColumn(
                _("Parent"), lambda location: location.parent.code if location.parent else ""
            ),
            ExportColumn(_("Chemin"), self._path_codes),
        ]


def register_search() -> None:
    search.register(
        search.SearchProvider(
            type="locations",
            label=gettext_lazy("Emplacements"),
            permission=VIEW,
            queryset=lambda user: scope_queryset(
                Location.objects.select_related("site"), user, VIEW
            ),
            fields=("name", "code"),
            to_result=lambda location: {
                "id": str(location.id),
                "code": location.code,
                "label": location.name,
                "sublabel": f"{location.get_location_type_display()} · {location.site.code}",
                "link": f"/locations?location={location.id}",
            },
        )
    )
