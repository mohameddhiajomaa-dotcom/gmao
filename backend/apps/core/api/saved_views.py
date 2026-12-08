from django.db import transaction
from django.db.models import Q
from django.utils.translation import gettext as _
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import serializers, viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated

from apps.common.exceptions import BusinessRuleError
from apps.core.api.audit_serializers import AuditActorSerializer
from apps.core.models import SavedView


class SavedViewSerializer(serializers.ModelSerializer):
    owner = AuditActorSerializer(source="user", read_only=True)
    is_owner = serializers.SerializerMethodField()

    class Meta:
        model = SavedView
        fields = [
            "id",
            "resource",
            "name",
            "filters",
            "columns",
            "ordering",
            "is_shared",
            "is_default",
            "is_pinned",
            "owner",
            "is_owner",
        ]
        read_only_fields = ["id", "owner", "is_owner"]
        validators = []

    def get_is_owner(self, view) -> bool:
        return view.user_id == self.context["request"].user.id

    def validate(self, attrs):
        user = self.context["request"].user
        resource = attrs.get("resource", getattr(self.instance, "resource", None))
        name = attrs.get("name", getattr(self.instance, "name", None))
        same = SavedView.objects.filter(user=user, resource=resource, name=name)
        if self.instance is not None:
            same = same.exclude(pk=self.instance.pk)
        if same.exists():
            raise serializers.ValidationError({"name": _("Vous avez déjà une vue de ce nom.")})
        return attrs


RESOURCE = OpenApiParameter("resource", str, OpenApiParameter.QUERY)


@extend_schema_view(list=extend_schema(parameters=[RESOURCE]))
class SavedViewViewSet(viewsets.ModelViewSet):
    """Vues d'une liste : les siennes et celles partagées dans l'organisation."""

    serializer_class = SavedViewSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return SavedView.objects.none()
        user = self.request.user
        qs = SavedView.objects.filter(organisation_id=user.organisation_id).filter(
            Q(user=user) | Q(is_shared=True)
        )
        resource = self.request.query_params.get("resource")
        if resource:
            qs = qs.filter(resource=resource)
        return qs.select_related("user")

    def _check_owner(self, view: SavedView) -> None:
        if view.user_id != self.request.user.id:
            raise PermissionDenied(_("Seul le propriétaire peut modifier cette vue."))

    @transaction.atomic
    def _save(self, serializer, **extra):
        view = serializer.save(**extra)
        if view.is_default:
            SavedView.objects.filter(user=view.user, resource=view.resource).exclude(
                pk=view.pk
            ).update(is_default=False)

    def perform_create(self, serializer):
        user = self.request.user
        if user.organisation_id is None:
            raise BusinessRuleError(_("Aucune organisation."), code="no_organisation")
        self._save(
            serializer,
            user=user,
            organisation_id=user.organisation_id,
            created_by=user,
            updated_by=user,
        )

    def perform_update(self, serializer):
        self._check_owner(serializer.instance)
        self._save(serializer, updated_by=self.request.user)

    def perform_destroy(self, instance):
        self._check_owner(instance)
        instance.delete()
