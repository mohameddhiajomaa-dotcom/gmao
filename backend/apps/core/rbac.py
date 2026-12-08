from dataclasses import dataclass, field
from uuid import UUID

from django.contrib.auth.models import Permission
from django.db.models import Q, QuerySet

from apps.core.models import Role, Site, SiteMembership
from apps.core.system_roles import (
    ALL,
    MANAGED_APPS,
    SENSITIVE_PERMISSIONS,
    SYSTEM_ROLES,
    VIEW_ALL,
)


@dataclass(frozen=True)
class SiteAccess:
    """Sites sur lesquels un utilisateur détient une permission."""

    all_sites: bool = False
    site_ids: frozenset[UUID] = field(default_factory=frozenset)

    def allows(self, site_id) -> bool:
        return self.all_sites or site_id in self.site_ids

    @property
    def is_empty(self) -> bool:
        return not self.all_sites and not self.site_ids


NO_ACCESS = SiteAccess()
FULL_ACCESS = SiteAccess(all_sites=True)


def _split(perm: str) -> tuple[str, str]:
    app_label, codename = perm.split(".", 1)
    return app_label, codename


def resolve_permissions(spec: tuple[str, ...] | str) -> QuerySet[Permission]:
    managed = Permission.objects.filter(content_type__app_label__in=MANAGED_APPS)
    if spec == ALL:
        return managed
    if spec == VIEW_ALL:
        sensitive = Q(pk__in=[])
        for perm in SENSITIVE_PERMISSIONS:
            app_label, codename = _split(perm)
            sensitive |= Q(content_type__app_label=app_label, codename=codename)
        return managed.filter(codename__startswith="view_").exclude(sensitive)
    query = Q(pk__in=[])
    for perm in spec:
        app_label, codename = _split(perm)
        query |= Q(content_type__app_label=app_label, codename=codename)
    return Permission.objects.filter(query)


def sync_system_roles() -> None:
    """Crée ou met à jour les rôles système et leurs permissions (idempotent)."""
    for spec in SYSTEM_ROLES:
        role, _ = Role.objects.update_or_create(
            organisation=None,
            code=spec.code,
            defaults={"name": spec.name, "is_system": True},
        )
        role.permissions.set(resolve_permissions(spec.permissions))


def sync_system_roles_handler(sender, **kwargs) -> None:
    sync_system_roles()


def site_access(user, perm: str) -> SiteAccess:
    if not getattr(user, "is_authenticated", False) or not user.is_active:
        return NO_ACCESS
    if user.is_superuser:
        return FULL_ACCESS
    cache: dict[str, SiteAccess] = user.__dict__.setdefault("_site_access_cache", {})
    if perm in cache:
        return cache[perm]
    app_label, codename = _split(perm)
    rows = (
        SiteMembership.objects.filter(
            user=user,
            role__permissions__content_type__app_label=app_label,
            role__permissions__codename=codename,
        )
        .filter(Q(site__isnull=True) | Q(site__deleted_at__isnull=True))
        .values_list("site_id", flat=True)
        .distinct()
    )
    ids = set(rows)
    access = SiteAccess(
        all_sites=None in ids,
        site_ids=frozenset(site_id for site_id in ids if site_id is not None),
    )
    cache[perm] = access
    return access


def has_site_perm(user, perm: str, site_id) -> bool:
    return site_access(user, perm).allows(site_id)


def has_perm_somewhere(user, perm: str) -> bool:
    return not site_access(user, perm).is_empty


def permissions_by_site(user) -> dict[str, list[str]]:
    """Permissions groupées par site pour `/me/` ; la clé « * » vaut pour tous les sites."""
    rows = (
        SiteMembership.objects.filter(user=user)
        .filter(Q(site__isnull=True) | Q(site__deleted_at__isnull=True))
        .values_list(
            "site_id",
            "role__permissions__content_type__app_label",
            "role__permissions__codename",
        )
        .distinct()
    )
    grouped: dict[str, set[str]] = {}
    for site_id, app_label, codename in rows:
        if codename is None:
            continue
        key = "*" if site_id is None else str(site_id)
        grouped.setdefault(key, set()).add(f"{app_label}.{codename}")
    return {key: sorted(perms) for key, perms in grouped.items()}


def accessible_sites(user) -> QuerySet[Site]:
    """Sites où l'utilisateur détient au moins un rôle (tous ceux de l'organisation si un
    rôle porte sur « tous les sites »)."""
    if not getattr(user, "is_authenticated", False) or not user.is_active:
        return Site.objects.none()
    sites = Site.objects.all()
    if user.organisation_id is not None:
        sites = sites.filter(organisation_id=user.organisation_id)
    if user.is_superuser:
        return sites
    if user.organisation_id is None:  # mauvaise configuration : aucun site d'une autre organisation
        return Site.objects.none()
    memberships = SiteMembership.objects.filter(user=user)
    if memberships.filter(site__isnull=True).exists():
        return sites
    return sites.filter(id__in=memberships.values("site_id"))


def writable_sites(user, perm: str) -> QuerySet[Site]:
    """Sites vivants de l'organisation de l'utilisateur où il détient `perm`."""
    if not getattr(user, "is_authenticated", False) or not user.is_active:
        return Site.objects.none()
    sites = Site.objects.all()
    if user.organisation_id is not None:
        sites = sites.filter(organisation_id=user.organisation_id)
    elif not user.is_superuser:
        return Site.objects.none()
    access = site_access(user, perm)
    if access.all_sites:
        return sites
    return sites.filter(id__in=access.site_ids)


def users_with_perm(perm: str, site_id, organisation_id):
    """Utilisateurs actifs de l'organisation qui détiennent `perm` sur `site_id` (ou sur tous
    les sites) : destinataires d'une notification, ex. les approbateurs d'un OT."""
    from apps.core.models import User

    app_label, codename = _split(perm)
    memberships = SiteMembership.objects.filter(
        role__permissions__content_type__app_label=app_label,
        role__permissions__codename=codename,
    ).filter(Q(site__isnull=True) | Q(site_id=site_id))
    return User.objects.filter(
        organisation_id=organisation_id,
        is_active=True,
        pk__in=memberships.values("user_id"),
    )
