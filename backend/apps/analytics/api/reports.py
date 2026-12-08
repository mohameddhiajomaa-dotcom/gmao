"""API des rapports (lot 25.2, E80) : catalogue, demande d'export, mes exports, téléchargement
(réservé au demandeur)."""

from django.http import FileResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.analytics.reports import catalogue
from apps.analytics.services import report_exports
from apps.core.models import ReportExport, ReportFormat, ReportStatus


class ReportSerializer(serializers.Serializer):
    code = serializers.CharField()
    title = serializers.CharField()
    description = serializers.CharField()
    formats = serializers.ListField(child=serializers.ChoiceField(choices=ReportFormat.choices))
    params = serializers.ListField(child=serializers.CharField())


class ReportExportSerializer(serializers.ModelSerializer):
    title = serializers.SerializerMethodField()

    class Meta:
        model = ReportExport
        fields = [
            "id",
            "report_code",
            "title",
            "params",
            "file_format",
            "status",
            "filename",
            "error",
            "created_at",
            "finished_at",
            "expires_at",
        ]
        read_only_fields = fields

    def get_title(self, export) -> str:
        report = catalogue.REPORTS.get(export.report_code)
        return report.title if report else export.report_code


class ExportRequestSerializer(serializers.Serializer):
    format = serializers.CharField()
    params = serializers.DictField(child=serializers.CharField(allow_blank=True), required=False)


class ReportCatalogueView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=ReportSerializer(many=True))
    def get(self, request):
        rows = [
            {
                "code": report.code,
                "title": report.title,
                "description": report.description,
                "formats": list(report.formats),
                "params": list(report.params),
            }
            for report in catalogue.available(request.user)
        ]
        return Response(ReportSerializer(rows, many=True).data)


class ReportExportRequestView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=ExportRequestSerializer, responses={201: ReportExportSerializer})
    def post(self, request, code):
        payload = ExportRequestSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        export = report_exports.request_export(
            request.user,
            code,
            file_format=payload.validated_data["format"],
            params=payload.validated_data.get("params") or {},
        )
        return Response(ReportExportSerializer(export).data, status=status.HTTP_201_CREATED)


class ReportExportViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet
):
    """Mes rapports exportés (les 30 derniers jours) ; le fichier n'est servi qu'au demandeur."""

    serializer_class = ReportExportSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ReportExport.objects.none()
        return ReportExport.objects.filter(user=self.request.user).order_by("-created_at")

    @extend_schema(responses={(200, "application/octet-stream"): OpenApiTypes.BINARY})
    @action(detail=True, methods=["get"])
    def download(self, request, pk=None):
        export = self.get_object()
        if export.status == ReportStatus.EXPIRED:
            return Response({"detail": "Ce rapport a expiré."}, status=status.HTTP_410_GONE)
        if export.status != ReportStatus.DONE or not export.file:
            return Response({"detail": "Rapport pas encore prêt."}, status=status.HTTP_409_CONFLICT)
        return FileResponse(
            export.file.open("rb"), as_attachment=True, filename=export.filename or "rapport"
        )
