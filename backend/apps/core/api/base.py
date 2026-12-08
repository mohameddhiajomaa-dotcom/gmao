from django.db.models import QuerySet
from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import extend_schema
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import SAFE_METHODS, BasePermission, IsAuthenticated

from apps.common.exceptions import BusinessRuleError
from apps.common.models import SoftDeleteModel
from apps.core.api.audit_serializers import AuditLogEntrySerializer
from apps.core.rbac import has_perm_somewhere, site_access, writable_sites
from apps.core.services.audit import history_for


def scope_queryset(
    qs: QuerySet,
    user,
    perm: str,
    *,
    site_id_lookup: str = "site_id",
    organisation_lookup: str = "site__organisation",
) -> QuerySet:
    """Limite `qs` à l'organisation de l'utilisateur et aux sites où il détient `perm`."""
    if user.is_superuser and user.organisation_id is None:
        return qs
    qs = qs.filter(**{organisation_lookup: user.organisation_id})
    access = site_access(user, perm)
    if access.all_sites:
        return qs
    return qs.filter(**{f"{site_id_lookup}__in": access.site_ids})


def _method_not_allowed(request, view) -> bool:
    return request.method.lower() not in getattr(view, "http_method_names", ())


class HasSitePermission(BasePermission):
    message = _("Vous n'avez pas les droits nécessaires pour cette action.")

    def has_permission(self, request, view) -> bool:
        if _method_not_allowed(request, view):
            return True  # DRF répond ensuite 405, plus juste qu'un 403
        perm = view.get_required_permission()
        return perm is not None and has_perm_somewhere(request.user, perm)


class HasOrganisationPermission(BasePermission):
    """Référentiels communs à l'organisation : lecture avec la permission sur au moins un
    site, écriture seulement avec un rôle valable sur tous les sites."""

    message = _("Cette action exige un rôle valable sur tous les sites de l'organisation.")

    def has_permission(self, request, view) -> bool:
        if _method_not_allowed(request, view):
            return True  # DRF répond ensuite 405, plus juste qu'un 403
        perm = view.get_required_permission()
        if perm is None:
            return False
        if request.method in SAFE_METHODS:
            return has_perm_somewhere(request.user, perm)
        return site_access(request.user, perm).all_sites


class HistoryMixin:
    """Ajoute `GET /<ressource>/{id}/history/` : le journal d'audit de l'objet."""

    @extend_schema(responses=AuditLogEntrySerializer(many=True))
    @action(detail=True, methods=["get"], serializer_class=AuditLogEntrySerializer)
    def history(self, request, *args, **kwargs):
        entries = history_for(self.get_object())
        page = self.paginate_queryset(entries)
        serializer = AuditLogEntrySerializer(page, many=True, context=self.get_serializer_context())
        return self.get_paginated_response(serializer.data)


class SiteScopedViewSet(HistoryMixin, viewsets.ModelViewSet):
    """Base de toutes les ressources : droits par action et cloisonnement par site (règle 18).

    Un objet hors du périmètre de l'utilisateur renvoie 404 (son existence n'est pas révélée).
    """

    permission_classes = [IsAuthenticated, HasSitePermission]
    permission_map: dict[str, str] = {}
    site_id_lookup = "site_id"
    organisation_lookup = "site__organisation"

    def get_required_permission(self) -> str | None:
        if self.action == "history":
            return self.permission_map.get("history", self.permission_map.get("retrieve"))
        if self.action == "export":
            return self.permission_map.get("export", self.permission_map.get("list"))
        return self.permission_map.get(self.action)

    def get_queryset(self):
        qs = super().get_queryset()
        if getattr(self, "swagger_fake_view", False):
            return qs.none()
        perm = self.get_required_permission() or self.permission_map["list"]
        return scope_queryset(
            qs,
            self.request.user,
            perm,
            site_id_lookup=self.site_id_lookup,
            organisation_lookup=self.organisation_lookup,
        )

    def get_serializer(self, *args, **kwargs):
        serializer = super().get_serializer(*args, **kwargs)
        site_field = getattr(serializer, "fields", {}).get("site")
        if site_field is not None and self.action in {"create", "update", "partial_update"}:
            # Écriture limitée aux sites où l'utilisateur détient la permission de l'action ;
            # un autre site est refusé comme inconnu (son existence n'est pas révélée).
            site_field.queryset = writable_sites(self.request.user, self.get_required_permission())
        return serializer

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)

    def perform_destroy(self, instance):
        instance.delete(user=self.request.user)


class OrganisationScopedViewSet(HistoryMixin, viewsets.ModelViewSet):
    """Base des référentiels communs à l'organisation (utilisateurs, rôles, listes, tiers…).

    Lecture : permission sur au moins un site. Écriture : rôle valable sur tous les sites.
    Un objet d'une autre organisation renvoie 404.
    """

    permission_classes = [IsAuthenticated, HasOrganisationPermission]
    permission_map: dict[str, str] = {}
    organisation_lookup = "organisation"
    sets_organisation = True

    def get_required_permission(self) -> str | None:
        if self.action == "history":
            return self.permission_map.get("history", self.permission_map.get("retrieve"))
        if self.action == "export":
            return self.permission_map.get("export", self.permission_map.get("list"))
        return self.permission_map.get(self.action)

    def get_queryset(self):
        qs = super().get_queryset()
        if getattr(self, "swagger_fake_view", False):
            return qs.none()
        user = self.request.user
        if user.is_superuser and user.organisation_id is None:
            return qs
        return qs.filter(**{self.organisation_lookup: user.organisation_id})

    def get_organisation_id(self):
        organisation_id = self.request.user.organisation_id
        if organisation_id is None:
            raise BusinessRuleError(
                _(
                    "Un super-administrateur de la plateforme gère ces données "
                    "depuis l'administration technique."
                ),
                code="no_organisation",
            )
        return organisation_id

    def perform_create(self, serializer):
        extra = {"created_by": self.request.user, "updated_by": self.request.user}
        if self.sets_organisation:
            extra["organisation_id"] = self.get_organisation_id()
        serializer.save(**extra)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)

    def perform_destroy(self, instance):
        if isinstance(instance, SoftDeleteModel):
            instance.delete(user=self.request.user)
        else:
            instance.delete()
