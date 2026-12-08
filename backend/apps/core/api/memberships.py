from django.db.models import Q
from django.utils.translation import gettext as _
from rest_framework import serializers

from apps.core.api.base import OrganisationScopedViewSet
from apps.core.models import EventType, Role, Site, SiteMembership, User
from apps.core.services.notifications import notify
from apps.core.services.users import ensure_not_last_admin


class SiteMembershipSerializer(serializers.ModelSerializer):
    user = serializers.PrimaryKeyRelatedField(queryset=User.objects.all())
    site = serializers.PrimaryKeyRelatedField(
        queryset=Site.objects.all(), allow_null=True, required=False
    )
    role = serializers.PrimaryKeyRelatedField(queryset=Role.objects.all())

    class Meta:
        model = SiteMembership
        fields = ["id", "user", "site", "role"]
        # Le validateur automatique de DRF ignore nulls_distinct=False : contrôle dans validate().
        validators = []

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        organisation_id = getattr(getattr(request, "user", None), "organisation_id", None)
        self.fields["user"].queryset = User.objects.filter(organisation_id=organisation_id)
        self.fields["site"].queryset = Site.objects.filter(organisation_id=organisation_id)
        self.fields["role"].queryset = Role.objects.filter(
            Q(organisation__isnull=True) | Q(organisation_id=organisation_id)
        )

    def validate(self, attrs):
        duplicate = SiteMembership.objects.filter(
            user=attrs["user"], site=attrs.get("site"), role=attrs["role"]
        )
        if duplicate.exists():
            raise serializers.ValidationError(
                _("Ce rôle est déjà attribué à cet utilisateur sur ce site.")
            )
        return attrs


class SiteMembershipViewSet(OrganisationScopedViewSet):
    """Rôles d'un utilisateur sur un site (ou sur tous les sites si `site` est vide)."""

    queryset = SiteMembership.objects.select_related("user", "site", "role")
    serializer_class = SiteMembershipSerializer
    http_method_names = ["get", "post", "delete", "head", "options"]
    organisation_lookup = "user__organisation"
    sets_organisation = False
    permission_map = {
        "list": "core.view_sitemembership",
        "retrieve": "core.view_sitemembership",
        "create": "core.add_sitemembership",
        "destroy": "core.delete_sitemembership",
    }
    filterset_fields = ["user"]

    def perform_create(self, serializer):
        super().perform_create(serializer)
        membership = serializer.instance
        site = membership.site.code if membership.site else _("tous les sites")
        notify(
            [membership.user],
            EventType.ACCESS_GRANTED,
            title=_("Nouvel accès : %(role)s — %(site)s")
            % {"role": membership.role.name, "site": site},
            link="/",
        )

    def perform_destroy(self, instance):
        ensure_not_last_admin(instance.user.organisation_id, excluding_membership_id=instance.pk)
        instance.delete()
