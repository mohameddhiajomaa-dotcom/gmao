from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.core.models import Organisation, Site, User
from apps.core.rbac import accessible_sites, permissions_by_site


class OrganisationSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Organisation
        fields = ["id", "code", "name", "currency", "timezone"]


class SiteSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Site
        fields = ["id", "code", "name"]


class RoleGrantSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()
    site_id = serializers.UUIDField(allow_null=True)


class MeSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    organisation = OrganisationSummarySerializer(read_only=True)
    sites = serializers.SerializerMethodField()
    roles = serializers.SerializerMethodField()
    permissions = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "first_name",
            "last_name",
            "full_name",
            "language",
            "is_superuser",
            "organisation",
            "default_site",
            "sites",
            "roles",
            "permissions",
        ]
        read_only_fields = fields

    @extend_schema_field(SiteSummarySerializer(many=True))
    def get_sites(self, user):
        return SiteSummarySerializer(accessible_sites(user), many=True).data

    @extend_schema_field(RoleGrantSerializer(many=True))
    def get_roles(self, user):
        memberships = user.memberships.select_related("role").order_by("role__name")
        return [
            {
                "code": m.role.code,
                "name": m.role.name,
                "site_id": str(m.site_id) if m.site_id else None,
            }
            for m in memberships
        ]

    @extend_schema_field(
        serializers.DictField(child=serializers.ListField(child=serializers.CharField()))
    )
    def get_permissions(self, user):
        return permissions_by_site(user)


class MeUpdateSerializer(serializers.ModelSerializer):
    language = serializers.ChoiceField(choices=[("fr", "Français"), ("en", "English")])

    class Meta:
        model = User
        fields = ["language", "default_site"]

    def validate_default_site(self, site):
        if site is not None and not accessible_sites(self.instance).filter(pk=site.pk).exists():
            raise serializers.ValidationError(_("Ce site ne fait pas partie de vos sites."))
        return site


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)


class LoginResponseSerializer(serializers.Serializer):
    access = serializers.CharField()
    user = MeSerializer()


class AccessTokenSerializer(serializers.Serializer):
    access = serializers.CharField()
