from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import FileResponse
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core import targets
from apps.core.api.audit_serializers import AuditActorSerializer
from apps.core.models import Document, DocumentKind
from apps.core.services import documents as document_services

TARGET_PARAM = OpenApiParameter(
    "target", OpenApiTypes.STR, OpenApiParameter.QUERY, description="app.modèle:uuid"
)


def require_target(request) -> str:
    target = request.query_params.get("target")
    if not target:
        raise serializers.ValidationError(
            {"target": [_("Précisez l'objet (target=app.modèle:id).")]}
        )
    return target


class DocumentSerializer(serializers.ModelSerializer):
    created_by = AuditActorSerializer(read_only=True, allow_null=True)

    class Meta:
        model = Document
        fields = [
            "id",
            "kind",
            "title",
            "original_name",
            "mime_type",
            "size_bytes",
            "document_date",
            "created_at",
            "created_by",
        ]
        read_only_fields = fields


class DocumentUploadSerializer(serializers.Serializer):
    target = serializers.CharField()
    kind = serializers.ChoiceField(choices=DocumentKind.choices)
    title = serializers.CharField(max_length=200)
    file = serializers.FileField()
    document_date = serializers.DateField(required=False, allow_null=True)


@extend_schema_view(list=extend_schema(parameters=[TARGET_PARAM]))
class DocumentViewSet(mixins.ListModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    """Documents d'un objet (`?target=app.modèle:uuid`), avec les droits de cet objet."""

    serializer_class = DocumentSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]
    filterset_fields = ["kind"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Document.objects.none()
        if self.action == "list":
            target = targets.resolve(self.request.user, require_target(self.request))
            return document_services.documents_of(target)
        organisation_id = self.request.user.organisation_id
        return Document.objects.filter(organisation_id=organisation_id)

    def _target_of(self, document: Document, *, write: bool):
        model = document.content_type.model_class()
        key = f"{model._meta.label_lower}:{document.object_id}"
        return targets.resolve(self.request.user, key, write=write)

    def get_object(self):
        document = super().get_object()
        # Le document suit les droits de son objet (404 si l'objet n'est pas lisible).
        self._target_of(document, write=self.action == "destroy")
        return document

    @extend_schema(request=DocumentUploadSerializer, responses={201: DocumentSerializer})
    def create(self, request):
        upload = DocumentUploadSerializer(data=request.data)
        upload.is_valid(raise_exception=True)
        data = upload.validated_data
        target = targets.resolve(request.user, data["target"], write=True)
        try:
            document = document_services.attach(
                target=target,
                upload=data["file"],
                kind=data["kind"],
                title=data["title"],
                document_date=data.get("document_date"),
                user=request.user,
            )
        except DjangoValidationError as error:
            raise serializers.ValidationError({"file": error.messages}) from error
        return Response(DocumentSerializer(document).data, status=status.HTTP_201_CREATED)

    def perform_destroy(self, instance):
        instance.delete(user=self.request.user)

    @extend_schema(responses={(200, "application/octet-stream"): OpenApiTypes.BINARY})
    @action(detail=True, methods=["get"])
    def download(self, request, pk=None):
        document = self.get_object()
        return FileResponse(
            document.file.open("rb"),
            as_attachment=True,
            filename=document.original_name,
            content_type=document.mime_type,
        )
