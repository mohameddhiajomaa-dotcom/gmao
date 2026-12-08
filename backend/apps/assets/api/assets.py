from uuid import UUID

import django_filters
from django.db import models
from django.db.models import Exists, OuterRef, Q, Subquery
from django.http import HttpResponse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_field
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.assets.api.bom import SparePartsMixin
from apps.assets.api.criticality import CriticalityAssessmentSerializer
from apps.assets.api.floor_plans import PlanPositionMixin
from apps.assets.api.meters import ComponentLifeMixin
from apps.assets.api.mounting import MountingHistoryMixin
from apps.assets.api.template_serializers import MachineTemplateSerializer
from apps.assets.models import (
    Asset,
    AssetClass,
    AssetMovement,
    AssetStatus,
    Criticality,
    MountingHistory,
    NodeType,
)
from apps.assets.services import assets as asset_services
from apps.assets.services import criticality as criticality_services
from apps.assets.services import labels as label_services
from apps.assets.services import movements as movement_services
from apps.assets.services import status as status_services
from apps.assets.services import templates as template_services
from apps.assets.services.classes import descendant_ids
from apps.core.api.audit_serializers import AuditActorSerializer
from apps.core.api.base import SiteScopedViewSet, scope_queryset
from apps.core.api.exports import ExportMixin
from apps.core.models import Company, CostCenter
from apps.core.rbac import site_access
from apps.core.services import search
from apps.core.services.exports import ExportColumn
from apps.inventory.models import Item
from apps.locations.api.serializers import LocationRefSerializer
from apps.locations.models import Location

VIEW = "assets.view_asset"
TREE_LIMIT = 500
WRITE_ONCE = ("site", "node_type", "parent", "location")


def _uuid(raw: str, field: str) -> UUID:
    try:
        return UUID(raw)
    except ValueError:
        raise serializers.ValidationError({field: [_("Identifiant invalide.")]}) from None


def _organisation_filter(queryset, user, lookup="organisation_id"):
    if user.is_superuser and user.organisation_id is None:
        return queryset
    return queryset.filter(**{lookup: user.organisation_id})


def with_children(queryset):
    return queryset.annotate(has_children=Exists(Asset.objects.filter(parent=OuterRef("pk"))))


class AssetRefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Asset
        fields = ["id", "code", "name", "node_type"]


class MachineRefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Asset
        fields = ["id", "code", "name"]


def _bulk(context: dict, key: str, model, ids: list) -> dict:
    """Cache par requête (partagé par toutes les lignes d'une page) des objets d'un modèle."""
    cache = context.setdefault(key, {})
    missing = [pk for pk in ids if pk not in cache]
    if missing:
        cache.update(model.all_objects.in_bulk(missing))
    return cache


class AssetListSerializer(serializers.ListSerializer):
    """Précharge, pour toute la page, les ancêtres des actifs et des emplacements."""

    def to_representation(self, data):
        items = list(data.all() if isinstance(data, models.manager.BaseManager) else data)
        ancestors = _bulk(
            self.context, "asset_rows", Asset, list({a for i in items for a in i.ancestor_ids})
        )
        location_ids = {
            (ancestors[item.ancestor_ids[0]] if item.ancestor_ids else item).location_id
            for item in items
        } - {None}
        locations = _bulk(self.context, "location_rows", Location, list(location_ids))
        _bulk(
            self.context,
            "location_rows",
            Location,
            list({a for pk in location_ids for a in locations[pk].ancestor_ids}),
        )
        return [self.child.to_representation(item) for item in items]


class AssetSerializer(serializers.ModelSerializer):
    site_code = serializers.CharField(source="site.code", read_only=True)
    asset_class_name = serializers.CharField(
        source="asset_class.name", read_only=True, allow_null=True
    )
    manufacturer_name = serializers.CharField(
        source="manufacturer.name", read_only=True, allow_null=True
    )
    integrator_name = serializers.CharField(
        source="integrator.name", read_only=True, allow_null=True
    )
    template_code = serializers.CharField(source="template.code", read_only=True, allow_null=True)
    spare_item_code = serializers.CharField(
        source="spare_item.code", read_only=True, allow_null=True
    )
    spare_item_name = serializers.CharField(
        source="spare_item.name", read_only=True, allow_null=True
    )
    cost_center_code = serializers.CharField(
        source="cost_center.code", read_only=True, allow_null=True
    )
    cost_center_name = serializers.CharField(
        source="cost_center.name", read_only=True, allow_null=True
    )
    attributes = serializers.DictField(child=serializers.JSONField(), required=False)
    version = serializers.IntegerField(
        min_value=1,
        required=False,
        help_text=gettext_lazy("Obligatoire en modification : version lue avant de modifier."),
    )
    criticality = serializers.ChoiceField(
        choices=Criticality.choices,
        allow_blank=True,
        read_only=True,
        help_text=gettext_lazy("Vide : criticité non évaluée."),
    )
    machine = serializers.SerializerMethodField()
    ancestors = serializers.SerializerMethodField()
    location_path = serializers.SerializerMethodField()
    has_children = serializers.SerializerMethodField()

    class Meta:
        model = Asset
        list_serializer_class = AssetListSerializer
        fields = [
            "id",
            "site",
            "site_code",
            "node_type",
            "parent",
            "location",
            "asset_class",
            "asset_class_name",
            "code",
            "name",
            "manufacturer",
            "manufacturer_name",
            "manufacturer_ref",
            "model",
            "manufacture_year",
            "serial_number",
            "integrator",
            "integrator_name",
            "supply_voltage_v",
            "installed_power_kw",
            "compressed_air_bar",
            "water_required",
            "length_mm",
            "width_mm",
            "height_mm",
            "weight_kg",
            "nominal_rate_per_hour",
            "shifts_per_day",
            "annual_operating_hours",
            "status",
            "status_reason",
            "status_changed_at",
            "criticality",
            "criticality_score",
            "downtime_cost_per_hour",
            "acquisition_cost",
            "replacement_value",
            "purchase_date",
            "commissioning_date",
            "installed_on",
            "warranty_end",
            "expected_life_value",
            "expected_life_unit",
            "usage_since_install",
            "life_alert_pct",
            "spare_item",
            "spare_item_code",
            "spare_item_name",
            "cost_center",
            "cost_center_code",
            "cost_center_name",
            "attributes",
            "template",
            "template_code",
            "template_version",
            "version",
            "machine",
            "ancestors",
            "location_path",
            "has_children",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "usage_since_install",
            "status",
            "status_reason",
            "status_changed_at",
            "criticality",
            "criticality_score",
            "template",
            "template_version",
            "created_at",
            "updated_at",
        ]

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            fields["parent"].queryset = scope_queryset(Asset.objects.all(), user, VIEW)
            fields["location"].queryset = scope_queryset(
                Location.objects.all(), user, "locations.view_location"
            )
            fields["asset_class"].queryset = _organisation_filter(AssetClass.objects.all(), user)
            companies = _organisation_filter(Company.objects.all(), user)
            fields["manufacturer"].queryset = companies
            fields["integrator"].queryset = companies
            fields["spare_item"].queryset = _organisation_filter(Item.objects.all(), user)
            fields["cost_center"].queryset = _organisation_filter(
                CostCenter.objects.all(), user, "site__organisation_id"
            )
        else:  # génération du schéma
            for name in (
                "parent",
                "location",
                "asset_class",
                "manufacturer",
                "integrator",
                "spare_item",
                "cost_center",
            ):
                fields[name].queryset = fields[name].queryset.none()
        if isinstance(self.instance, Asset):
            for name in WRITE_ONCE:
                fields[name].read_only = True
        return fields

    def validate(self, attrs):
        if self.instance is not None and "version" not in attrs:
            raise serializers.ValidationError({"version": [_("Ce champ est obligatoire.")]})
        return attrs

    def _ancestor_rows(self, asset: Asset) -> list[Asset]:
        rows = _bulk(self.context, "asset_rows", Asset, asset.ancestor_ids)
        return [rows[pk] for pk in asset.ancestor_ids]

    @extend_schema_field(MachineRefSerializer(allow_null=True))
    def get_machine(self, asset: Asset):
        if asset.node_type == NodeType.MACHINE or not asset.ancestor_ids:
            return None
        return MachineRefSerializer(self._ancestor_rows(asset)[0]).data

    @extend_schema_field(AssetRefSerializer(many=True))
    def get_ancestors(self, asset: Asset) -> list[dict]:
        return AssetRefSerializer(self._ancestor_rows(asset), many=True).data

    @extend_schema_field(LocationRefSerializer(many=True))
    def get_location_path(self, asset: Asset) -> list[dict]:
        root = self._ancestor_rows(asset)[0] if asset.ancestor_ids else asset
        if root.location_id is None:
            return []
        location = _bulk(self.context, "location_rows", Location, [root.location_id])[
            root.location_id
        ]
        rows = _bulk(self.context, "location_rows", Location, location.ancestor_ids)
        return LocationRefSerializer(
            [rows[pk] for pk in location.ancestor_ids] + [location], many=True
        ).data

    @extend_schema_field(OpenApiTypes.BOOL)
    def get_has_children(self, asset: Asset) -> bool:
        annotated = getattr(asset, "has_children", None)
        if annotated is not None:
            return annotated
        return asset.children.filter(deleted_at__isnull=True).exists()


class AssetTreeNodeSerializer(serializers.ModelSerializer):
    criticality = serializers.ChoiceField(
        choices=Criticality.choices, allow_blank=True, read_only=True
    )
    asset_class_name = serializers.CharField(
        source="asset_class.name", read_only=True, allow_null=True
    )
    has_children = serializers.BooleanField(read_only=True)
    # Lot 20.1 (E74) : unité sérialisée montée sur le composant.
    mounted_unit = serializers.SerializerMethodField()
    mounted_serial = serializers.SerializerMethodField()

    class Meta:
        model = Asset
        fields = [
            "id",
            "code",
            "name",
            "node_type",
            "status",
            "criticality",
            "asset_class_name",
            "has_children",
            "mounted_unit",
            "mounted_serial",
        ]
        read_only_fields = fields

    def get_mounted_unit(self, asset) -> str | None:
        value = getattr(asset, "mounted_unit_id", None)
        return str(value) if value else None

    def get_mounted_serial(self, asset) -> str | None:
        return getattr(asset, "mounted_serial", None)


class DeclareMountedUnitSerializer(serializers.Serializer):
    serial_number = serializers.CharField(max_length=60)
    condition = serializers.ChoiceField(
        choices=[("NEW", "NEW"), ("REPAIRED", "REPAIRED"), ("USED", "USED")], default="USED"
    )
    cumulative_usage = serializers.DecimalField(
        max_digits=14, decimal_places=1, min_value=0, required=False, default=0
    )
    usage_since_repair = serializers.DecimalField(
        max_digits=14, decimal_places=1, min_value=0, required=False, allow_null=True
    )


class DeclaredUnitSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    serial_number = serializers.CharField()


class LocationShortSerializer(serializers.ModelSerializer):
    class Meta:
        model = Location
        fields = ["id", "code", "name"]


class AssetMovementSerializer(serializers.ModelSerializer):
    moved_by = AuditActorSerializer(allow_null=True, read_only=True)
    from_location = LocationShortSerializer(allow_null=True, read_only=True)
    to_location = LocationShortSerializer(allow_null=True, read_only=True)
    from_parent = MachineRefSerializer(allow_null=True, read_only=True)
    to_parent = MachineRefSerializer(allow_null=True, read_only=True)

    class Meta:
        model = AssetMovement
        fields = [
            "id",
            "moved_at",
            "moved_by",
            "from_location",
            "to_location",
            "from_parent",
            "to_parent",
            "reason",
        ]
        read_only_fields = fields


class ChangeStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=AssetStatus.choices)
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class MoveAssetSerializer(serializers.Serializer):
    location = serializers.PrimaryKeyRelatedField(
        queryset=Location.objects.none(),
        allow_null=True,
        required=False,
        help_text=gettext_lazy("Machine : nouvel emplacement (vide = non installée)."),
    )
    parent = serializers.PrimaryKeyRelatedField(
        queryset=Asset.objects.none(),
        required=False,
        help_text=gettext_lazy("Sous-ensemble ou composant : nouveau parent."),
    )
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class LabelsRequestSerializer(serializers.Serializer):
    assets = serializers.ListField(
        child=serializers.UUIDField(),
        min_length=1,
        max_length=label_services.MAX_LABELS,
        error_messages={
            "min_length": gettext_lazy("Choisissez au moins une machine."),
            "max_length": gettext_lazy("100 étiquettes au plus par planche."),
        },
    )


class SaveAsTemplateSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=40)
    name = serializers.CharField(max_length=200)


class AssetFilter(django_filters.FilterSet):
    location = django_filters.UUIDFilter(
        method="filter_location",
        help_text=gettext_lazy("Machines de l'emplacement et de ses sous-emplacements."),
    )
    asset_class = django_filters.UUIDFilter(
        method="filter_asset_class", help_text=gettext_lazy("Famille et ses sous-familles.")
    )
    status = django_filters.CharFilter(
        method="filter_status",
        help_text=gettext_lazy("Un ou plusieurs statuts séparés par des virgules."),
    )
    under_warranty = django_filters.BooleanFilter(method="filter_under_warranty")
    code = django_filters.CharFilter(
        method="filter_code", help_text=gettext_lazy("Code exact, sans tenir compte de la casse.")
    )
    template = django_filters.UUIDFilter(
        method="filter_template",
        help_text=gettext_lazy("Machines créées depuis ce modèle, toutes versions confondues."),
    )

    class Meta:
        model = Asset
        fields = ["site", "node_type", "parent", "manufacturer", "criticality"]

    def filter_location(self, queryset, name, value):
        location = Location.objects.filter(pk=value).first()
        if location is None:
            return queryset.none()
        return queryset.filter(location__path__startswith=location.path)

    def filter_asset_class(self, queryset, name, value):
        asset_class = AssetClass.objects.filter(pk=value).first()
        if asset_class is None:
            return queryset.none()
        return queryset.filter(asset_class_id__in=descendant_ids(asset_class))

    def filter_status(self, queryset, name, value):
        statuses = [part.strip() for part in value.split(",") if part.strip()]
        return queryset.filter(status__in=statuses)

    def filter_under_warranty(self, queryset, name, value):
        today = timezone.localdate()
        if value:
            return queryset.filter(warranty_end__gte=today)
        return queryset.filter(Q(warranty_end__lt=today) | Q(warranty_end__isnull=True))

    def filter_code(self, queryset, name, value):
        return queryset.filter(code__iexact=value.strip())

    def filter_template(self, queryset, name, value):
        from apps.assets.models import MachineTemplate

        template = MachineTemplate.all_objects.filter(pk=value).first()
        if template is None:
            return queryset.none()
        return queryset.filter(
            template__organisation_id=template.organisation_id,
            template__code__iexact=template.code,
        )


class AssetViewSet(
    PlanPositionMixin,
    ComponentLifeMixin,
    SparePartsMixin,
    MountingHistoryMixin,
    ExportMixin,
    SiteScopedViewSet,
):
    """Machines, sous-ensembles et composants (un arbre par machine)."""

    export_name = "machines"
    queryset = Asset.objects.select_related(
        "site", "asset_class", "manufacturer", "integrator", "location", "template", "cost_center"
    )
    serializer_class = AssetSerializer
    permission_map = {
        "list": VIEW,
        "retrieve": VIEW,
        "tree": VIEW,
        "movements": VIEW,
        "change_status": "assets.change_asset",
        "move": "assets.change_asset",
        "mounted_unit": "assets.change_asset",
        "criticality_assessments": VIEW,
        "qr_code": VIEW,
        "labels": VIEW,
        "save_as_template": VIEW,
        "spare_parts": VIEW,
        "spare_parts_export": VIEW,
        "mounting_history": VIEW,
        "component_life": VIEW,
        # Plan d'usine (lot 19.1) : placer et retirer exigent le droit de modifier le plan.
        "position": VIEW,
        "positions": VIEW,
        "plan_summary": VIEW,
        "create": "assets.add_asset",
        "update": "assets.change_asset",
        "partial_update": "assets.change_asset",
        "destroy": "assets.delete_asset",
    }
    filterset_class = AssetFilter
    condition_schema = "assets"
    search_fields = ["code", "name", "serial_number", "model"]
    ordering_fields = ["code", "name", "status", "criticality"]
    ordering = ["code"]

    def get_required_permission(self) -> str | None:
        if self.action == "criticality_assessments" and self.request.method == "POST":
            return "assets.change_asset"
        return self.plan_permission() or super().get_required_permission()

    def get_queryset(self):
        return with_children(super().get_queryset())

    def perform_create(self, serializer):
        data = dict(serializer.validated_data)
        data.pop("version", None)
        serializer.instance = asset_services.create_asset(user=self.request.user, **data)

    def perform_update(self, serializer):
        data = dict(serializer.validated_data)
        version = data.pop("version")
        changes = {
            field: value for field, value in data.items() if field in asset_services.EDITABLE_FIELDS
        }
        serializer.instance = asset_services.update_asset(
            serializer.instance, expected_version=version, user=self.request.user, **changes
        )

    def perform_destroy(self, instance):
        asset_services.delete_asset(instance, user=self.request.user)

    @extend_schema(request=ChangeStatusSerializer, responses=AssetSerializer)
    @action(detail=True, methods=["post"], url_path="change-status")
    def change_status(self, request, pk=None):
        payload = ChangeStatusSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        asset = status_services.change_status(
            self.get_object(),
            payload.validated_data["status"],
            payload.validated_data["reason"],
            user=request.user,
        )
        return Response(AssetSerializer(asset, context=self.get_serializer_context()).data)

    @extend_schema(request=MoveAssetSerializer, responses={201: AssetMovementSerializer})
    @action(detail=True, methods=["post"])
    def move(self, request, pk=None):
        asset = self.get_object()
        payload = MoveAssetSerializer(data=request.data)
        payload.fields["location"].queryset = scope_queryset(
            Location.objects.all(), request.user, "locations.view_location"
        )
        payload.fields["parent"].queryset = scope_queryset(Asset.objects.all(), request.user, VIEW)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        target = {key: data[key] for key in ("location", "parent") if key in data}
        movement = movement_services.move_asset(
            asset, reason=data["reason"], user=request.user, **target
        )
        return Response(AssetMovementSerializer(movement).data, status=201)

    @extend_schema(responses=AssetMovementSerializer(many=True))
    @action(detail=True, methods=["get"])
    def movements(self, request, pk=None):
        """Historique des déplacements, du plus récent au plus ancien (règle 6)."""
        rows = (
            self.get_object()
            .movements.select_related(
                "moved_by", "from_location", "to_location", "from_parent", "to_parent"
            )
            .order_by("-moved_at")
        )
        page = self.paginate_queryset(rows)
        return self.get_paginated_response(AssetMovementSerializer(page, many=True).data)

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "location", str, description="Machines installées sur cet emplacement."
            ),
            OpenApiParameter("parent", str, description="Enfants directs d'un nœud."),
        ],
        responses=AssetTreeNodeSerializer(many=True),
    )
    @action(detail=False, methods=["get"], pagination_class=None)
    def tree(self, request):
        """Arbre machines → sous-ensembles → composants, chargé à la demande."""
        rows = self.get_queryset()
        parent = request.query_params.get("parent")
        location = request.query_params.get("location")
        if parent:
            rows = rows.filter(parent_id=_uuid(parent, "parent"))
        elif location:
            rows = rows.filter(location_id=_uuid(location, "location"), node_type=NodeType.MACHINE)
        else:
            raise serializers.ValidationError(
                {"location": [_("Indiquez un emplacement ou un parent.")]}
            )
        open_units = MountingHistory.objects.filter(
            asset=OuterRef("pk"), removed_at__isnull=True, serial_unit__isnull=False
        )
        rows = rows.annotate(
            mounted_unit_id=Subquery(open_units.values("serial_unit_id")[:1]),
            mounted_serial=Subquery(open_units.values("serial_unit__serial_number")[:1]),
        ).order_by("code")[:TREE_LIMIT]
        return Response(AssetTreeNodeSerializer(rows, many=True).data)

    @extend_schema(request=DeclareMountedUnitSerializer, responses={201: DeclaredUnitSerializer})
    @action(detail=True, methods=["post"], url_path="mounted-unit")
    def mounted_unit(self, request, pk=None):
        """Déclare l'unité sérialisée déjà montée sur le composant (reprise de l'existant)."""
        from apps.assets.services import serial_mounting

        component = self.get_object()
        payload = DeclareMountedUnitSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        unit = serial_mounting.declare(component, user=request.user, **payload.validated_data)
        return Response(DeclaredUnitSerializer(unit).data, status=201)

    @extend_schema(methods=["GET"], responses=CriticalityAssessmentSerializer(many=True))
    @extend_schema(
        methods=["POST"],
        request=CriticalityAssessmentSerializer,
        responses={201: CriticalityAssessmentSerializer},
    )
    @action(detail=True, methods=["get", "post"], url_path="criticality-assessments")
    def criticality_assessments(self, request, pk=None):
        """Évaluations de criticité (grille pondérée) ; la dernière fixe la classe A/B/C."""
        asset = self.get_object()
        if request.method == "POST":
            payload = CriticalityAssessmentSerializer(data=request.data)
            payload.is_valid(raise_exception=True)
            assessment = criticality_services.assess(
                asset,
                payload.validated_data["scores"],
                payload.validated_data.get("comment", ""),
                user=request.user,
            )
            return Response(CriticalityAssessmentSerializer(assessment).data, status=201)
        rows = asset.criticality_assessments.select_related("assessed_by").order_by("-assessed_at")
        page = self.paginate_queryset(rows)
        return self.get_paginated_response(CriticalityAssessmentSerializer(page, many=True).data)

    @extend_schema(responses={(200, "image/svg+xml"): OpenApiTypes.BINARY})
    @action(detail=True, methods=["get"], url_path="qr-code")
    def qr_code(self, request, pk=None):
        """QR code de la fiche (SVG) : il contient l'adresse de la fiche dans l'interface."""
        asset = self.get_object()
        svg = label_services.qr_svg(label_services.sheet_url(asset))
        return HttpResponse(svg, content_type="image/svg+xml")

    @extend_schema(
        request=LabelsRequestSerializer,
        responses={(200, "application/pdf"): OpenApiTypes.BINARY},
    )
    @action(detail=False, methods=["post"], pagination_class=None)
    def labels(self, request):
        """Planche d'étiquettes PDF (A4, 24 par page) des machines choisies, dans l'ordre."""
        payload = LabelsRequestSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        ids = list(dict.fromkeys(payload.validated_data["assets"]))
        found = self.get_queryset().in_bulk(ids)
        if len(found) != len(ids):
            raise serializers.ValidationError({"assets": [_("Machine inconnue.")]})
        pdf = label_services.labels_pdf([found[pk] for pk in ids])
        response = HttpResponse(pdf, content_type="application/pdf")
        filename = f"etiquettes-{timezone.localdate():%Y%m%d}.pdf"
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response

    @extend_schema(request=SaveAsTemplateSerializer, responses={201: MachineTemplateSerializer})
    @action(detail=True, methods=["post"], url_path="save-as-template")
    def save_as_template(self, request, pk=None):
        """Crée un modèle de machine (brouillon) à partir de cette machine et de son arbre."""
        machine = self.get_object()
        # Un modèle est un référentiel de l'organisation : rôle valable sur tous les sites.
        if not site_access(request.user, "assets.add_machinetemplate").all_sites:
            raise PermissionDenied
        payload = SaveAsTemplateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        template = template_services.save_as_template(
            machine, user=request.user, **payload.validated_data
        )
        data = MachineTemplateSerializer(template, context=self.get_serializer_context()).data
        return Response(data, status=201)

    def _location_code(self, asset: Asset) -> str:
        location = asset_services.effective_location(asset)
        return location.code if location else ""

    def _machine_code(self, asset: Asset) -> str:
        return (
            "" if asset.node_type == NodeType.MACHINE else asset_services.root_machine(asset).code
        )

    def get_export_columns(self) -> list[ExportColumn]:
        return [
            ExportColumn(_("Site"), lambda asset: asset.site.code),
            ExportColumn(_("Code"), lambda asset: asset.code),
            ExportColumn(_("Désignation"), lambda asset: asset.name),
            ExportColumn(_("Type"), lambda asset: asset.get_node_type_display()),
            ExportColumn(
                _("Famille ou type"),
                lambda asset: asset.asset_class.name if asset.asset_class else "",
            ),
            ExportColumn(_("Emplacement"), self._location_code),
            ExportColumn(_("Machine"), self._machine_code),
            ExportColumn(
                _("Constructeur"),
                lambda asset: asset.manufacturer.name if asset.manufacturer else "",
            ),
            ExportColumn(_("Modèle"), lambda asset: asset.model),
            ExportColumn(_("Année"), lambda asset: asset.manufacture_year),
            ExportColumn(_("N° de série"), lambda asset: asset.serial_number),
            ExportColumn(_("Statut"), lambda asset: asset.get_status_display()),
            ExportColumn(_("Criticité"), lambda asset: asset.criticality),
            ExportColumn(_("Coût horaire d'arrêt"), lambda asset: asset.downtime_cost_per_hour),
            ExportColumn(_("Fin de garantie"), lambda asset: asset.warranty_end),
        ]


def register_search() -> None:
    search.register(
        search.SearchProvider(
            type="assets",
            label=gettext_lazy("Machines et composants"),
            permission=VIEW,
            queryset=lambda user: scope_queryset(Asset.objects.select_related("site"), user, VIEW),
            fields=("code", "name", "serial_number"),
            to_result=lambda asset: {
                "id": str(asset.id),
                "code": asset.code,
                "label": asset.name,
                "sublabel": f"{asset.get_node_type_display()} · {asset.site.code}",
                "link": f"/assets/{asset.id}",
            },
        )
    )
