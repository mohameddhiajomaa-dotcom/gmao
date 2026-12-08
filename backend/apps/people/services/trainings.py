"""Formations (lot 24.1, SPEC 9.6, E79) : sessions, inscriptions, plan annuel et règle 20.

Règle 20 : une participation « réussie » à une formation réalisée met à jour la compétence visée
(jamais en baisse) et crée l'habilitation visée. Le droit de valider une participation suffit :
l'effet s'applique sans exiger le droit d'écrire les niveaux ou les habilitations (les RH valident
les formations sans modifier eux-mêmes la matrice)."""

from decimal import Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.core.rbac import has_site_perm
from apps.people.models import (
    Certification,
    EmployeeSkill,
    EmployeeStatus,
    Training,
    TrainingBudget,
    TrainingParticipation,
    TrainingResult,
    TrainingStatus,
)
from apps.people.services import certifications, skills

LOCKED_FIELDS = ("skill_id", "target_level", "certification_type_id")


def _check(actor, perm: str, site_id) -> None:
    if actor is not None and not has_site_perm(actor, perm, site_id):
        raise PermissionDenied(_("Vous n'avez pas les droits nécessaires pour cette action."))


def _stamp(row, actor) -> None:
    if actor is not None:
        row.updated_by = actor
        if row._state.adding:
            row.created_by = actor


@transaction.atomic
def save_training(training: Training, *, actor=None) -> Training:
    adding = training._state.adding
    _check(actor, f"people.{'add' if adding else 'change'}_training", training.site_id)
    org_id = training.site.organisation_id
    training.organisation_id = org_id
    errors: dict[str, list[str]] = {}
    training.title = (training.title or "").strip()
    if not training.title:
        errors["title"] = [_("Ce champ est obligatoire.")]
    if (training.skill_id is None) != (training.target_level is None):
        errors["target_level"] = [_("Indiquez la compétence et le niveau visé ensemble.")]
    elif training.target_level is not None and not 1 <= training.target_level <= 4:
        errors["target_level"] = [_("Le niveau visé va de 1 à 4.")]
    for field in ("skill", "certification_type", "provider"):
        value = getattr(training, field)
        if value is not None and value.organisation_id != org_id:
            errors[field] = [_("Valeur inconnue.")]
    if training.duration_hours is None or training.duration_hours <= 0:
        errors["duration_hours"] = [_("La durée doit être positive.")]
    if training.cost is None or training.cost < 0:
        errors["cost"] = [_("Le coût ne peut pas être négatif.")]
    if training.starts_on and training.ends_on and training.ends_on < training.starts_on:
        errors["ends_on"] = [_("La fin précède le début.")]
    if training.plan_year is None and training.starts_on:
        training.plan_year = training.starts_on.year
    if errors:
        raise ValidationError(errors)
    if adding:
        training.status = TrainingStatus.PLANNED
    else:
        before = Training.objects.get(pk=training.pk)
        validated = training.participations.filter(validated_at__isnull=False).exists()
        if validated and any(
            getattr(before, field) != getattr(training, field) for field in LOCKED_FIELDS
        ):
            raise BusinessRuleError(
                _(
                    "Des participations sont validées : la compétence et l'habilitation "
                    "visées ne changent plus."
                ),
                code="training_validated",
            )
        training.status = before.status
    training.provider_name = (training.provider_name or "").strip()
    _stamp(training, actor)
    training.save()
    return training


def _move(
    training: Training, actor, target: str, allowed: tuple[str, ...], message: str
) -> Training:
    _check(actor, "people.change_training", training.site_id)
    if training.status not in allowed:
        raise BusinessRuleError(message, code="training_status")
    training.status = target
    _stamp(training, actor)
    training.save(update_fields=["status", "updated_by", "updated_at"])
    return training


@transaction.atomic
def complete(training: Training, *, actor=None) -> Training:
    if training.starts_on > timezone.localdate():
        raise BusinessRuleError(
            _("La formation n'a pas encore commencé."), code="training_not_started"
        )
    return _move(
        training,
        actor,
        TrainingStatus.DONE,
        (TrainingStatus.PLANNED,),
        _("Seule une formation prévue peut être déclarée réalisée."),
    )


@transaction.atomic
def cancel(training: Training, *, actor=None) -> Training:
    if training.participations.filter(validated_at__isnull=False).exists():
        raise BusinessRuleError(_("Des participations sont validées."), code="training_validated")
    return _move(
        training,
        actor,
        TrainingStatus.CANCELLED,
        (TrainingStatus.PLANNED,),
        _("Seule une formation prévue peut être annulée."),
    )


@transaction.atomic
def add_participants(training: Training, employees, *, actor=None) -> list[TrainingParticipation]:
    """Inscrit des personnes actives du site de la formation ; les déjà inscrits sont ignorés."""
    _check(actor, "people.add_trainingparticipation", training.site_id)
    if training.status == TrainingStatus.CANCELLED:
        raise BusinessRuleError(_("La formation est annulée."), code="training_status")
    people = list(employees)
    strangers = [
        person.full_name
        for person in people
        if person.site_id != training.site_id or person.status != EmployeeStatus.ACTIVE
    ]
    if strangers:
        raise ValidationError(
            {"employees": [_("Personnes hors du site ou inactives : %s.") % ", ".join(strangers)]}
        )
    enrolled = set(training.participations.values_list("employee_id", flat=True))
    created = []
    for person in people:
        if person.pk in enrolled:
            continue
        row = TrainingParticipation(training=training, employee=person)
        _stamp(row, actor)
        row.save()
        enrolled.add(person.pk)
        created.append(row)
    return created


@transaction.atomic
def remove_participant(participation: TrainingParticipation, *, actor=None) -> None:
    _check(actor, "people.delete_trainingparticipation", participation.training.site_id)
    if participation.validated_at is not None:
        raise BusinessRuleError(
            _("Cette participation est validée."), code="participation_validated"
        )
    participation.delete()


def _apply_rule_20(participation: TrainingParticipation, actor) -> str:
    training = participation.training
    person = participation.employee
    parts = []
    if training.skill_id and training.target_level:
        skill = training.skill
        current = (
            EmployeeSkill.objects.filter(employee=person, skill=skill)
            .values_list("level", flat=True)
            .first()
            or 0
        )
        if current < training.target_level:
            row = skills.set_level(
                person, skill, training.target_level, assessed_on=training.finished_on
            )
            row.assessed_by = actor
            _stamp(row, actor)
            row.save(update_fields=["assessed_by", "updated_by", "updated_at"])
            parts.append(f"{skill.name} {current} → {training.target_level}")
        else:
            parts.append(
                _("%(skill)s : niveau %(level)s déjà atteint")
                % {"skill": skill.name, "level": current}
            )
    if training.certification_type_id:
        cert_type = training.certification_type
        provider = training.provider.name if training.provider_id else training.provider_name
        certification = certifications.save_certification(
            Certification(
                employee=person,
                certification_type=cert_type,
                obtained_on=training.finished_on,
                issuing_body=provider[:150],
            )
        )
        if actor is not None:
            Certification.objects.filter(pk=certification.pk).update(
                created_by=actor, updated_by=actor
            )
        parts.append(
            _("%(code)s jusqu'au %(day)s")
            % {"code": cert_type.code, "day": f"{certification.expires_on:%d/%m/%Y}"}
            if certification.expires_on
            else _("%(code)s sans échéance") % {"code": cert_type.code}
        )
    return " ; ".join(parts)


@transaction.atomic
def validate(
    participation: TrainingParticipation, *, actor=None, result: str, evaluation=None, comment=""
) -> TrainingParticipation:
    TrainingParticipation.objects.select_for_update().filter(pk=participation.pk).exists()
    participation.refresh_from_db()
    training = participation.training
    _check(actor, "people.validate_trainingparticipation", training.site_id)
    if participation.validated_at is not None:
        raise BusinessRuleError(
            _("Cette participation est déjà validée."), code="participation_validated"
        )
    if training.status != TrainingStatus.DONE:
        raise BusinessRuleError(
            _("Déclarez d'abord la formation réalisée."), code="training_not_done"
        )
    errors: dict[str, list[str]] = {}
    if result not in (TrainingResult.PASSED, TrainingResult.FAILED, TrainingResult.ATTENDED):
        errors["result"] = [_("Résultat inconnu.")]
    if evaluation is not None and not 1 <= int(evaluation) <= 5:
        errors["evaluation"] = [_("L'évaluation va de 1 à 5.")]
    if errors:
        raise ValidationError(errors)
    participation.result = result
    participation.evaluation = evaluation
    participation.comment = (comment or "").strip()
    participation.validated_by = actor
    participation.validated_at = timezone.now()
    participation.applied = (
        _apply_rule_20(participation, actor) if result == TrainingResult.PASSED else ""
    )
    _stamp(participation, actor)
    participation.save()
    return participation


def plan(*, site_ids, year: int, people) -> dict:
    """Plan de formation d'une année : besoins (écarts de la matrice des personnes reçues),
    formations de l'année, budget et engagé (prévues + réalisées)."""
    trainings = Training.objects.filter(site_id__in=site_ids, plan_year=year)
    covered = set(
        TrainingParticipation.objects.filter(
            training__in=trainings.filter(status=TrainingStatus.PLANNED, skill__isnull=False)
        ).values_list("employee_id", "training__skill_id")
    )
    people = [person for person in people if person.status == EmployeeStatus.ACTIVE]
    needs = [
        {
            "employee": person,
            "skill": skill,
            "level": level,
            "target": target,
            "covered": (person.pk, skill.pk) in covered,
        }
        for person, missing in skills.skill_gaps(people)
        for skill, level, target in missing
    ]
    budget = TrainingBudget.objects.filter(site_id__in=site_ids, year=year).aggregate(
        total=Sum("amount")
    )["total"]
    committed = trainings.exclude(status=TrainingStatus.CANCELLED).aggregate(total=Sum("cost"))[
        "total"
    ] or Decimal("0.000")
    return {
        "year": year,
        "budget": budget,
        "committed": committed,
        "remaining": None if budget is None else budget - committed,
        "needs": needs,
        "trainings": trainings,
    }
