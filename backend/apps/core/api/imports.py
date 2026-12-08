from django.conf import settings
from django.db import transaction
from django.http import HttpResponse
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core import importers
from apps.core.models import ImportJob
from apps.core.services.exports import CONTENT_TYPES, ExportColumn, render


class ImportJobSerializer(serializers.ModelSerializer):
    class Meta:
        model = ImportJob
        fields = [
            "id",
            "resource",
            "original_name",
            "status",
            "rows_total",
            "rows_ok",
            "errors",
            "created_at",
            "finished_at",
        ]
        read_only_fields = fields


class ImportUploadSerializer(serializers.Serializer):
    resource = serializers.CharField()
    file = serializers.FileField()

    def validate_file(self, upload):
        if not upload.name.lower().endswith((".xlsx", ".csv")):
            raise serializers.ValidationError(_("Fichier Excel (.xlsx) ou CSV attendu."))
        return upload


class ImportColumnSerializer(serializers.Serializer):
    key = serializers.CharField()
    header = serializers.CharField()
    required = serializers.BooleanField()
    help = serializers.CharField(allow_blank=True)


class ImportResourceSerializer(serializers.Serializer):
    resource = serializers.CharField()
    label = serializers.CharField()
    columns = ImportColumnSerializer(many=True)


def _importer_or_error(user, resource: str):
    importer = importers.get(resource)
    if importer is None:
        raise serializers.ValidationError({"resource": [_("Ressource d'import inconnue.")]})
    if not importers.can_import(user, importer):
        raise PermissionDenied(_("Vous n'avez pas les droits pour importer ces données."))
    return importer


class ImportJobViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Imports Excel/CSV de l'utilisateur ; chaque import est traité en tâche de fond."""

    serializer_class = ImportJobSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ImportJob.objects.none()
        return ImportJob.objects.filter(user=self.request.user)

    @extend_schema(request=ImportUploadSerializer, responses={201: ImportJobSerializer})
    def create(self, request):
        upload = ImportUploadSerializer(data=request.data)
        upload.is_valid(raise_exception=True)
        if request.user.organisation_id is None:
            raise serializers.ValidationError(
                {"resource": [_("Votre compte n'est rattaché à aucune organisation.")]}
            )
        importer = _importer_or_error(request.user, upload.validated_data["resource"])
        file = upload.validated_data["file"]
        if file.size > settings.IMPORT_MAX_SIZE:
            raise serializers.ValidationError(
                {
                    "file": [
                        _("Fichier trop volumineux (%(max)s octets au plus).")
                        % {"max": settings.IMPORT_MAX_SIZE}
                    ]
                }
            )
        job = ImportJob.objects.create(
            organisation_id=request.user.organisation_id,
            user=request.user,
            resource=importer.resource,
            file=file,
            original_name=file.name[:255],
            created_by=request.user,
            updated_by=request.user,
        )
        from apps.core.tasks import run_import_job

        job_id = str(job.pk)
        transaction.on_commit(lambda: run_import_job.delay(job_id))
        return Response(ImportJobSerializer(job).data, status=status.HTTP_201_CREATED)

    @extend_schema(responses=ImportResourceSerializer(many=True))
    @action(detail=False, methods=["get"], pagination_class=None)
    def resources(self, request):
        data = [
            {
                "resource": importer.resource,
                "label": str(importer.label),
                "columns": [
                    {
                        "key": column.key,
                        "header": str(column.header),
                        "required": column.required,
                        "help": str(column.help),
                    }
                    for column in importer.columns
                ],
            }
            for importer in importers.available(request.user)
        ]
        return Response(data)

    @extend_schema(responses={(200, "application/octet-stream"): OpenApiTypes.BINARY})
    @action(detail=False, methods=["get"], url_path=r"templates/(?P<resource>[^/.]+)")
    def template(self, request, resource=None):
        importer = importers.get(resource)
        if importer is None:
            raise NotFound
        _importer_or_error(request.user, resource)
        example = importer.example()
        columns = [
            ExportColumn(column.header, lambda row, key=column.key: row.get(key, ""))
            for column in importer.columns
        ]
        content = render([example], columns, file_format="xlsx", sheet=str(importer.label))
        response = HttpResponse(content, content_type=CONTENT_TYPES["xlsx"])
        response["Content-Disposition"] = f'attachment; filename="modele-{resource}.xlsx"'
        return response
