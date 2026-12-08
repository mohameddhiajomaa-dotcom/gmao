"""Équipes d'un site, par spécialité, avec leur chef (« son équipe », D2)."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.people.models import EmployeeStatus, Team


@transaction.atomic
def save_team(team: Team, *, actor=None) -> Team:
    errors: dict[str, list[str]] = {}
    team.code = (team.code or "").strip()
    team.name = (team.name or "").strip()
    duplicate = Team.objects.filter(site_id=team.site_id, code__iexact=team.code)
    if not team._state.adding:
        duplicate = duplicate.exclude(pk=team.pk)
    if duplicate.exists():
        errors["code"] = [_("Ce code existe déjà sur ce site.")]
    organisation_id = team.site.organisation_id
    if team.specialty is not None and team.specialty.organisation_id != organisation_id:
        errors["specialty"] = [_("Valeur d'une autre organisation.")]
    leader = team.leader
    if leader is not None and (
        leader.site_id != team.site_id or leader.status != EmployeeStatus.ACTIVE
    ):
        errors["leader"] = [_("Le chef d'équipe est une personne active du site de l'équipe.")]
    if errors:
        raise ValidationError(errors)
    if actor is not None:
        team.updated_by = actor
        if team._state.adding:
            team.created_by = actor
    team.save()
    return team


@transaction.atomic
def delete_team(team: Team, *, actor=None) -> None:
    count = team.members.filter(deleted_at__isnull=True).count()
    if count:
        raise BusinessRuleError(
            _("%(count)s personne(s) font partie de l'équipe.") % {"count": count}, code="in_use"
        )
    team.delete(user=actor)
