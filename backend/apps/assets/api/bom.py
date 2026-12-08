from uuid import UUID

from django.http import Http404, HttpResponse
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.assets.models import Asset, BomLine, BomRowKind
from apps.assets.services import bom as bom_services
from apps.assets.services import bom_import
from apps.core.api.base import scope_queryset
from apps.core.api.exports import FILE_FORMAT
from apps.core.rbac import has_perm_somewhere, has_site_perm, site_access
from apps.core.services.exports import CONTENT_TYPES, ExportColumn, render
from apps.inventory.models import Item

VIEW_ASSET = "assets.view_asset"
VIEW_ITEM = "inventory.view_item"
WRITE = {"POST": "add", "PUT": "change", "PATCH": "change", "DELETE": "delete"}


def require_catalogue(user) -> None:
    """Une nomenclature montre des articles : il faut aussi lire le catalogue."""
    if not has_perm_somewhere(user, VIEW_ITEM):
        raise PermissionDenied


class BomLineSerializer(serializers.ModelSerializer):
    item_code = serializers.CharField(source="item.code", read_only=True)
    item_name = serializers.CharField(source="item.name", read_only=True)
    stock_unit_code = serializers.CharField(source="item.stock_unit.code", read_only=True)
    criticality = serializers.CharField(source="item.criticality", read_only=True)

    class Meta:
        model = BomLine
        fields = [
            "id",
            "item",
            "item_code",
            "item_name",
            "stock_unit_code",
            "criticality",
            "installed_quantity",
            "position_ref",
            "source",
            "notes",
        ]
        read_only_fields = ["id", "source"]
        validators = []  # doublon contrôlé par le service, sur le champ « item »

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        user = getattr(request, "user", None)
        items = Item.objects.none()
        if user is not None and user.is_authenticated:
            items = Item.objects.all()
            if not (user.is_superuser and user.organisation_id is None):
                items = items.filter(organisation_id=user.organisation_id)
        fields["item"].queryset = items
        return fields


class SparePartSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=BomRowKind.choices)
    id = serializers.UUIDField(allow_null=True)
    asset = serializers.UUIDField()
    asset_code = serializers.CharField()
    asset_name = serializers.CharField()
    item = serializers.UUIDField()
    item_code = serializers.CharField()
    item_name = serializers.CharField()
    criticality = serializers.CharField()
    stock_unit_code = serializers.CharField()
    installed_quantity = serializers.DecimalField(max_digits=12, decimal_places=3)
    position_ref = serializers.CharField()
    source = serializers.CharField()


class WhereUsedSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=BomRowKind.choices)
    asset = serializers.UUIDField()
    asset_code = serializers.CharField()
    asset_name = serializers.CharField()
    node_type = serializers.CharField()
    status = serializers.CharField()
    site_code = serializers.CharField()
    machine = serializers.UUIDField()
    machine_code = serializers.CharField()
    installed_quantity = serializers.DecimalField(max_digits=12, decimal_places=3)
    position_ref = serializers.CharField()


ASSET_PK = OpenApiParameter("asset_pk", OpenApiTypes.UUID, OpenApiParameter.PATH)


class ImportedItemSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    name = serializers.CharField()


class BomImportRowSerializer(serializers.Serializer):
    row = serializers.IntegerField()
    position_ref = serializers.CharField()
    reference = serializers.CharField()
    designation = serializers.CharField()
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3, allow_null=True)
    status = serializers.ChoiceField(
        choices=[
            ("MATCHED", "MATCHED"),
            ("AMBIGUOUS", "AMBIGUOUS"),
            ("UNKNOWN", "UNKNOWN"),
            ("ERROR", "ERROR"),
        ]
    )
    item = ImportedItemSerializer(allow_null=True)
    candidates = ImportedItemSerializer(many=True)
    matched_by = serializers.CharField(allow_null=True)
    in_bom = serializers.BooleanField()
    errors = serializers.ListField(child=serializers.CharField())


class BomImportSummarySerializer(serializers.Serializer):
    matched = serializers.IntegerField()
    ambiguous = serializers.IntegerField()
    unknown = serializers.IntegerField()
    errors = serializers.IntegerField()


class BomImportPreviewSerializer(serializers.Serializer):
    rows = BomImportRowSerializer(many=True)
    summary = BomImportSummarySerializer()


class BomImportUploadSerializer(serializers.Serializer):
    file = serializers.FileField()


class NewItemSerializer(serializers.Serializer):
    category = serializers.UUIDField()
    stock_unit = serializers.UUIDField()
    name = serializers.CharField(max_length=250, allow_blank=True, required=False, default="")


class BomImportLineSerializer(serializers.Serializer):
    position_ref = serializers.CharField(
        max_length=30, allow_blank=True, required=False, default=""
    )
    reference = serializers.CharField(max_length=100, allow_blank=True, required=False, default="")
    quantity = serializers.CharField(max_length=30)
    item = serializers.UUIDField(required=False, allow_null=True)
    create = NewItemSerializer(required=False, allow_null=True)


class BomImportConfirmSerializer(serializers.Serializer):
    rows = BomImportLineSerializer(many=True, allow_empty=False)


class BomImportResultSerializer(serializers.Serializer):
    created_items = serializers.IntegerField()
    added_lines = serializers.IntegerField()
    updated_lines = serializers.IntegerField()


class BomImportMixin:
    """Liste du constructeur : `import/preview/` (fichier) puis `import/confirm/` (lignes)."""

    @extend_schema(
        parameters=[ASSET_PK],
        request={"multipart/form-data": BomImportUploadSerializer},
        responses=BomImportPreviewSerializer,
    )
    @action(
        detail=False,
        methods=["post"],
        url_path="import/preview",
        parser_classes=[MultiPartParser],
    )
    def import_preview(self, request, asset_pk=None):
        payload = BomImportUploadSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        result = bom_import.preview(self.get_asset(), payload.validated_data["file"])
        return Response(BomImportPreviewSerializer(result).data)

    @extend_schema(
        parameters=[ASSET_PK],
        request=BomImportConfirmSerializer,
        responses={201: BomImportResultSerializer},
    )
    @action(detail=False, methods=["post"], url_path="import/confirm")
    def import_confirm(self, request, asset_pk=None):
        payload = BomImportConfirmSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        rows = payload.validated_data["rows"]
        if (
            any(row.get("create") for row in rows)
            and not site_access(request.user, "inventory.add_item").all_sites
        ):
            raise PermissionDenied(_("Créer un article exige un rôle valable sur tous les sites."))
        # Ajouter la référence du constructeur écrit dans le catalogue (référentiel commun).
        add_references = site_access(request.user, "inventory.add_itemreference").all_sites
        result = bom_import.confirm(
            self.get_asset(), rows, user=request.user, add_references=add_references
        )
        return Response(BomImportResultSerializer(result).data, status=201)


@extend_schema_view(
    list=extend_schema(parameters=[ASSET_PK]),
    create=extend_schema(parameters=[ASSET_PK]),
    retrieve=extend_schema(parameters=[ASSET_PK]),
    update=extend_schema(parameters=[ASSET_PK]),
    partial_update=extend_schema(parameters=[ASSET_PK]),
    destroy=extend_schema(parameters=[ASSET_PK]),
)
class BomLineViewSet(BomImportMixin, viewsets.ModelViewSet):
    """Nomenclature propre à un nœud ; écriture avec `assets.*_bomline` sur son site."""

    serializer_class = BomLineSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not getattr(self, "swagger_fake_view", False):
            self.get_asset()  # droits vérifiés avant la validation des données

    def get_asset(self) -> Asset:
        if not hasattr(self, "_asset"):
            try:
                pk = UUID(str(self.kwargs["asset_pk"]))
            except ValueError:
                raise Http404 from None
            visible = scope_queryset(Asset.objects.all(), self.request.user, VIEW_ASSET)
            asset = visible.select_related("site").filter(pk=pk).first()
            if asset is None:
                raise Http404
            require_catalogue(self.request.user)
            method = self.request.method
            if method not in SAFE_METHODS and not has_site_perm(
                self.request.user, f"assets.{WRITE.get(method, 'change')}_bomline", asset.site_id
            ):
                raise PermissionDenied
            self._asset = asset
        return self._asset

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return BomLine.objects.none()
        return BomLine.objects.filter(asset=self.get_asset()).select_related(
            "item", "item__stock_unit"
        )

    def perform_create(self, serializer):
        serializer.instance = bom_services.add_line(
            self.get_asset(), user=self.request.user, **serializer.validated_data
        )

    def perform_update(self, serializer):
        bom_services.update_line(
            serializer.instance, user=self.request.user, **serializer.validated_data
        )

    def perform_destroy(self, instance):
        bom_services.delete_line(instance, user=self.request.user)


def spare_part_columns() -> list[ExportColumn]:
    return [
        ExportColumn(_("Nœud"), lambda row: row["asset_code"]),
        ExportColumn(_("Désignation du nœud"), lambda row: row["asset_name"]),
        ExportColumn(
            _("Nature de la ligne"),
            lambda row: _("Nomenclature") if row["kind"] == "BOM" else _("Pièce de remplacement"),
        ),
        ExportColumn(_("Article"), lambda row: row["item_code"]),
        ExportColumn(_("Désignation"), lambda row: row["item_name"]),
        ExportColumn(_("Quantité"), lambda row: row["installed_quantity"]),
        ExportColumn(_("Unité"), lambda row: row["stock_unit_code"]),
        ExportColumn(_("Repère"), lambda row: row["position_ref"]),
        ExportColumn(_("Criticité"), lambda row: row["criticality"]),
    ]


class SparePartsMixin:
    """Actions de la fiche d'un nœud : ses pièces de rechange (tout l'arbre) et leur export."""

    @extend_schema(responses=SparePartSerializer(many=True))
    @action(detail=True, methods=["get"], url_path="spare-parts", pagination_class=None)
    def spare_parts(self, request, pk=None):
        require_catalogue(request.user)
        rows = bom_services.spare_parts(self.get_object())
        return Response(SparePartSerializer(rows, many=True).data)

    @extend_schema(
        parameters=[FILE_FORMAT],
        responses={(200, "application/octet-stream"): OpenApiTypes.BINARY},
    )
    @action(detail=True, methods=["get"], url_path="spare-parts/export", pagination_class=None)
    def spare_parts_export(self, request, pk=None):
        require_catalogue(request.user)
        file_format = request.query_params.get("file_format", "xlsx")
        if file_format not in CONTENT_TYPES:
            raise serializers.ValidationError({"file_format": [_("Format attendu : xlsx ou csv.")]})
        asset = self.get_object()
        content = render(
            bom_services.spare_parts(asset),
            spare_part_columns(),
            file_format=file_format,
            sheet="pieces",
        )
        filename = f"pieces-{asset.code}-{timezone.localdate():%Y%m%d}.{file_format}"
        response = HttpResponse(content, content_type=CONTENT_TYPES[file_format])
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response


class ItemWhereUsedView(APIView):
    """Machines et composants qui utilisent un article, sur les sites de l'utilisateur."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[OpenApiParameter("item_pk", OpenApiTypes.UUID, OpenApiParameter.PATH)],
        responses=WhereUsedSerializer(many=True),
    )
    def get(self, request, item_pk):
        require_catalogue(request.user)
        user = request.user
        items = Item.objects.all()
        if not (user.is_superuser and user.organisation_id is None):
            items = items.filter(organisation_id=user.organisation_id)
        item = items.filter(pk=item_pk).first()
        if item is None:
            raise Http404
        access = site_access(user, VIEW_ASSET)
        sites = None if access.all_sites else set(access.site_ids)
        rows = bom_services.where_used(item, sites=sites)
        return Response(WhereUsedSerializer(rows, many=True).data)
