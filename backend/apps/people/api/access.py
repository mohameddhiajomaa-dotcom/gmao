"""Lecture des fiches du personnel (lot 5.1, E30) : partagée par les fiches, les absences et
les heures supplémentaires (lot 13.1)."""

from django.db.models import Q
from django.utils.translation import gettext_lazy
from rest_framework.permissions import BasePermission

from apps.core.rbac import has_perm_somewhere, site_access
from apps.people.models import Employee

VIEW = "people.view_employee"
VIEW_TEAM = "people.view_team_employee"
VIEW_OWN = "people.view_own_employee"


def visible_employees(user):
    """Fiches que `user` peut lire : celles de ses sites (`view_employee`), les membres des
    équipes qu'il dirige (`view_team_employee`) et sa propre fiche (`view_own_employee`)."""
    rows = Employee.objects.all()
    if user.is_superuser and user.organisation_id is None:
        return rows
    rows = rows.filter(organisation_id=user.organisation_id)
    access = site_access(user, VIEW)
    if access.all_sites:
        return rows
    visible = Q(site_id__in=access.site_ids)
    if has_perm_somewhere(user, VIEW_TEAM):
        visible |= Q(team__leader__user=user, team__deleted_at__isnull=True)
    if has_perm_somewhere(user, VIEW_OWN):
        visible |= Q(user=user)
    return rows.filter(visible)


def can_read_employees(user) -> bool:
    return any(has_perm_somewhere(user, perm) for perm in (VIEW, VIEW_TEAM, VIEW_OWN))


class CanReadEmployees(BasePermission):
    message = gettext_lazy("Vous n'avez pas les droits nécessaires pour cette action.")

    def has_permission(self, request, view) -> bool:
        return can_read_employees(request.user)
