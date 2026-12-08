from django.utils.translation import gettext as _
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core import targets
from apps.core.api.audit_serializers import AuditActorSerializer
from apps.core.api.documents import TARGET_PARAM, require_target
from apps.core.models import Comment


class CommentSerializer(serializers.ModelSerializer):
    author = AuditActorSerializer(read_only=True)
    can_delete = serializers.SerializerMethodField()

    class Meta:
        model = Comment
        fields = ["id", "body", "author", "created_at", "can_delete"]
        read_only_fields = fields

    def get_can_delete(self, comment) -> bool:
        return comment.author_id == self.context["request"].user.id


class CommentCreateSerializer(serializers.Serializer):
    target = serializers.CharField()
    body = serializers.CharField(max_length=5000)


@extend_schema_view(list=extend_schema(parameters=[TARGET_PARAM]))
class CommentViewSet(mixins.ListModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    """Fil de commentaires d'un objet : qui peut lire l'objet peut le commenter."""

    serializer_class = CommentSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Comment.objects.none()
        if self.action == "list":
            target = targets.resolve(self.request.user, require_target(self.request))
            return Comment.objects.filter(
                content_type=targets.content_type_of(target), object_id=target.pk
            ).select_related("author")
        return Comment.objects.filter(organisation_id=self.request.user.organisation_id)

    def get_object(self):
        comment = super().get_object()
        model = comment.content_type.model_class()
        targets.resolve(self.request.user, f"{model._meta.label_lower}:{comment.object_id}")
        return comment

    @extend_schema(request=CommentCreateSerializer, responses={201: CommentSerializer})
    def create(self, request):
        payload = CommentCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        target = targets.resolve(request.user, payload.validated_data["target"])
        comment = Comment.objects.create(
            organisation_id=targets.organisation_id_of(target),
            site_id=targets.site_id_of(target),
            content_type=targets.content_type_of(target),
            object_id=target.pk,
            author=request.user,
            body=payload.validated_data["body"],
            created_by=request.user,
            updated_by=request.user,
        )
        serializer = CommentSerializer(comment, context=self.get_serializer_context())
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def perform_destroy(self, instance):
        if instance.author_id != self.request.user.id:
            raise PermissionDenied(_("Seul l'auteur peut supprimer son commentaire."))
        instance.delete(user=self.request.user)
