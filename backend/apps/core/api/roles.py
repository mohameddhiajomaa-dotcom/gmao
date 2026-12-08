import re

from django.db import transaction
from django.db.models import Count, Q
from django.utils.translation import gettext as _
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.exceptions import BusinessRuleError
from apps.core.api.base import HasOrganisationPermission, OrganisationScopedViewSet
from apps.core.models import Role
from apps.core.services import roles as role_services

CODE_PATTERN = re.compile(r"[a-z][a-z0-9_]{1,49}")


class PermissionCodesField(serializers.ListField):
    """Permissions d'un rôle sous la forme « app.codename »."""

    child = serializers.CharField()

    def to_representation(self, manager):
        return sorted(f"{p.content_type.app_label}.{p.codename}" for p in manager.all())


class RoleSerializer(serializers.ModelSerializer):
    permissions = PermissionCodesField(required=False)
    members_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Role
        fields = ["id", "code", "name", "is_system", "permissions", "members_count"]
        read_only_fields = ["id", "is_system"]
        validators = []

    def validate_code(self, value: str) -> str:
        value = value.strip()
        if not CODE_PATTERN.fullmatch(value):
            raise serializers.ValidationError(_("Code en minuscules : lettres, chiffres et « _ »."))
        if Role.objects.filter(organisation__isnull=True, code=value).exists():
            raise serializers.ValidationError(_("Ce code est réservé à un rôle système."))
        organisation_id = self.context["request"].user.organisation_id
        others = Role.objects.filter(organisation_id=organisation_id, code=value)
        if self.instance is not None:
            others = others.exclude(pk=self.instance.pk)
        if others.exists():
            raise serializers.ValidationError(_("Un rôle avec ce code existe déjà."))
        return value

    def validate_permissions(self, codes: list[str]) -> list[str]:
        try:
            role_services.resolve_codes(codes)
        except ValueError as error:
            raise serializers.ValidationError(
                _("Permission inconnue : %(code)s.") % {"code": error.args[0]}
            ) from error
        return codes


class DuplicateRoleSerializer(RoleSerializer):
    class Meta(RoleSerializer.Meta):
        fields = ["code", "name"]


class PermissionCatalogEntrySerializer(serializers.Serializer):
    code = serializers.CharField()
    action = serializers.CharField()
    name = serializers.CharField()


class PermissionCatalogModelSerializer(serializers.Serializer):
    model = serializers.CharField()
    name = serializers.CharField()
    permissions = PermissionCatalogEntrySerializer(many=True)


class PermissionCatalogModuleSerializer(serializers.Serializer):
    app_label = serializers.CharField()
    app_name = serializers.CharField()
    models = PermissionCatalogModelSerializer(many=True)


def _readonly_if_system(role: Role) -> None:
    if role.is_system:
        raise BusinessRuleError(
            _("Un rôle système ne se modifie pas : dupliquez-le."), code="system_role_readonly"
        )


class RoleViewSet(OrganisationScopedViewSet):
    """Rôles système (lecture seule) et rôles propres à l'organisation."""

    queryset = Role.objects.all()
    serializer_class = RoleSerializer
    permission_map = {
        "list": "core.view_role",
        "retrieve": "core.view_role",
        "create": "core.add_role",
        "duplicate": "core.add_role",
        "partial_update": "core.change_role",
        "update": "core.change_role",
        "destroy": "core.delete_role",
    }
    search_fields = ["code", "name"]
    ordering_fields = ["name", "code"]
    ordering = ["-is_system", "name"]

    def get_queryset(self):
        qs = Role.objects.annotate(members_count=Count("memberships")).prefetch_related(
            "permissions__content_type"
        )
        if getattr(self, "swagger_fake_view", False):
            return qs.none()
        user = self.request.user
        if user.is_superuser and user.organisation_id is None:
            return qs
        return qs.filter(Q(organisation__isnull=True) | Q(organisation_id=user.organisation_id))

    @transaction.atomic
    def perform_create(self, serializer):
        codes = serializer.validated_data.pop("permissions", [])
        super().perform_create(serializer)
        role_services.set_role_permissions(serializer.instance, codes)

    @transaction.atomic
    def perform_update(self, serializer):
        _readonly_if_system(serializer.instance)
        codes = serializer.validated_data.pop("permissions", None)
        super().perform_update(serializer)
        if codes is not None:
            role_services.set_role_permissions(serializer.instance, codes)

    def perform_destroy(self, instance):
        _readonly_if_system(instance)
        if instance.memberships.exists():
            raise BusinessRuleError(
                _("Ce rôle est attribué à des utilisateurs : retirez-le d'abord."),
                code="role_in_use",
            )
        instance.delete()

    @extend_schema(request=DuplicateRoleSerializer, responses={201: RoleSerializer})
    @action(detail=True, methods=["post"])
    def duplicate(self, request, pk=None):
        source = self.get_object()
        serializer = DuplicateRoleSerializer(
            data=request.data, context=self.get_serializer_context()
        )
        serializer.is_valid(raise_exception=True)
        copy = role_services.duplicate_role(
            source,
            organisation=request.user.organisation,
            code=serializer.validated_data["code"],
            name=serializer.validated_data["name"],
        )
        copy = self.get_queryset().get(pk=copy.pk)
        return Response(RoleSerializer(copy).data, status=status.HTTP_201_CREATED)


class PermissionCatalogView(APIView):
    """Permissions distribuables aux rôles, groupées par module et par modèle."""

    permission_classes = [IsAuthenticated, HasOrganisationPermission]

    def get_required_permission(self) -> str:
        return "core.view_role"

    @extend_schema(responses=PermissionCatalogModuleSerializer(many=True))
    def get(self, request):
        return Response(role_services.permission_catalog())
