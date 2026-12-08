from django.utils.translation import gettext as _
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.api.base import OrganisationScopedViewSet
from apps.core.api.exports import ExportMixin
from apps.core.models import Role, Site, SiteMembership, User
from apps.core.services import users as user_services
from apps.core.services.exports import ExportColumn
from apps.core.services.passwords import schedule_password_email

LANGUAGES = [("fr", "Français"), ("en", "English")]


class SiteRefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Site
        fields = ["id", "code", "name"]


class RoleRefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Role
        fields = ["id", "code", "name"]


class MembershipSummarySerializer(serializers.ModelSerializer):
    site = SiteRefSerializer(read_only=True, allow_null=True)
    role = RoleRefSerializer(read_only=True)

    class Meta:
        model = SiteMembership
        fields = ["id", "site", "role"]


class UserSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    language = serializers.ChoiceField(choices=LANGUAGES, default="fr")
    default_site = serializers.PrimaryKeyRelatedField(
        queryset=Site.objects.all(), allow_null=True, required=False
    )
    memberships = MembershipSummarySerializer(many=True, read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "first_name",
            "last_name",
            "full_name",
            "language",
            "default_site",
            "is_active",
            "last_login",
            "date_joined",
            "memberships",
        ]
        read_only_fields = ["id", "is_active", "last_login", "date_joined"]
        extra_kwargs = {"email": {"validators": []}}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        organisation_id = getattr(getattr(request, "user", None), "organisation_id", None)
        self.fields["default_site"].queryset = Site.objects.filter(organisation_id=organisation_id)

    def validate_email(self, value: str) -> str:
        value = value.strip().lower()
        others = User.objects.filter(email__iexact=value)
        if self.instance is not None:
            others = others.exclude(pk=self.instance.pk)
        if others.exists():
            raise serializers.ValidationError(
                _("Un utilisateur avec cette adresse e-mail existe déjà.")
            )
        return value


def _role_labels(user) -> list[str]:
    return [
        f"{m.role.name} ({m.site.code if m.site else _('tous les sites')})"
        for m in user.memberships.all()
    ]


class UserViewSet(ExportMixin, OrganisationScopedViewSet):
    export_name = "users"

    def get_export_columns(self) -> list[ExportColumn]:
        return [
            ExportColumn(_("Nom"), lambda user: user.full_name),
            ExportColumn(_("Adresse e-mail"), lambda user: user.email),
            ExportColumn(_("Langue"), lambda user: user.language),
            ExportColumn(_("Actif"), lambda user: user.is_active),
            ExportColumn(_("Rôles"), _role_labels),
        ]

    """Comptes de l'organisation. On ne supprime pas un compte : on le désactive."""

    queryset = User.objects.prefetch_related("memberships__site", "memberships__role")
    serializer_class = UserSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]
    permission_map = {
        "list": "core.view_user",
        "retrieve": "core.view_user",
        "create": "core.add_user",
        "partial_update": "core.change_user",
        "deactivate": "core.change_user",
        "reactivate": "core.change_user",
        "send_password_reset": "core.change_user",
    }
    filterset_fields = ["is_active"]
    search_fields = ["email", "first_name", "last_name"]
    ordering_fields = ["last_name", "email"]
    ordering = ["last_name", "first_name", "email"]

    def perform_create(self, serializer):
        self.get_organisation_id()  # refuse un super-administrateur sans organisation
        serializer.instance = user_services.create_user(
            organisation=self.request.user.organisation, **serializer.validated_data
        )

    def perform_update(self, serializer):
        serializer.save()

    @extend_schema(request=None, responses=UserSerializer)
    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        user = user_services.deactivate_user(self.get_object(), by=request.user)
        return Response(self.get_serializer(user).data)

    @extend_schema(request=None, responses=UserSerializer)
    @action(detail=True, methods=["post"])
    def reactivate(self, request, pk=None):
        user = user_services.reactivate_user(self.get_object())
        return Response(self.get_serializer(user).data)

    @extend_schema(request=None, responses={204: None})
    @action(detail=True, methods=["post"], url_path="send-password-reset")
    def send_password_reset(self, request, pk=None):
        schedule_password_email(self.get_object(), "reset")
        return Response(status=status.HTTP_204_NO_CONTENT)
