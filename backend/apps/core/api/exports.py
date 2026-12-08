from django.http import HttpResponse
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.decorators import action

from apps.core.services.exports import CONTENT_TYPES, ExportColumn, render

MAX_ROWS = 10_000
FILE_FORMAT = OpenApiParameter(
    "file_format", str, OpenApiParameter.QUERY, enum=["xlsx", "csv"], default="xlsx"
)


# Ajoute `GET /<ressource>/export/?file_format=xlsx|csv`, avec les filtres de la liste.
# `format` étant réservé par DRF (négociation de contenu), le paramètre s'appelle
# `file_format`. La vue déclare `export_name` et `get_export_columns()`.
# (Pas de docstring : drf-spectacular la reprendrait comme description de la ressource.)
class ExportMixin:
    export_name = "export"

    def get_export_columns(self) -> list[ExportColumn]:
        raise NotImplementedError

    @extend_schema(
        parameters=[FILE_FORMAT],
        responses={(200, "application/octet-stream"): OpenApiTypes.BINARY},
    )
    @action(detail=False, methods=["get"], pagination_class=None)
    def export(self, request, *args, **kwargs):
        file_format = request.query_params.get("file_format", "xlsx")
        if file_format not in CONTENT_TYPES:
            raise serializers.ValidationError({"file_format": [_("Format attendu : xlsx ou csv.")]})
        rows = self.filter_queryset(self.get_queryset())[:MAX_ROWS]
        content = render(
            rows, self.get_export_columns(), file_format=file_format, sheet=self.export_name
        )
        filename = f"{self.export_name}-{timezone.localdate():%Y%m%d}.{file_format}"
        response = HttpResponse(content, content_type=CONTENT_TYPES[file_format])
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response
