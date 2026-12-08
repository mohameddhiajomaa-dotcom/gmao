"""Sécurité de l'intervention (SPEC 6, E33) : permis de travail et consignation (LOTO).
Consignation faite avant « En cours », déconsignation avant « Terminé » ; une reprise depuis
« Terminé » exige de consigner à nouveau."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from django.utils.translation import gettext as _
from rest_framework.exceptions import PermissionDenied

from apps.common import clock
from apps.common.exceptions import BusinessRuleError
from apps.core.rbac import has_site_perm
from apps.work.models import BaseState, LotoPhase, LotoStep, PermitStatus, WorkPermit
from apps.work.permissions import can_execute
from apps.work.services.orders import ensure_editable

ISSUE = "work.issue_workpermit"


def _stamp(row, user) -> None:
    if row._state.adding:
        row.created_by = user
    row.updated_by = user


# Permis de travail


@transaction.atomic
def save_permit(permit: WorkPermit, *, user) -> WorkPermit:
    ensure_editable(permit.work_order)
    errors: dict[str, list[str]] = {}
    if permit.valid_from and permit.valid_to and permit.valid_to < permit.valid_from:
        errors["valid_to"] = [_("La fin de validité précède son début.")]
    if permit.status == PermitStatus.CLOSED:
        errors["status"] = [_("Un permis fermé ne se modifie plus.")]
    if errors:
        raise ValidationError(errors)
    _stamp(permit, user)
    permit.save()
    return permit


@transaction.atomic
def issue_permit(permit: WorkPermit, *, user) -> WorkPermit:
    work_order = permit.work_order
    ensure_editable(work_order)
    if not has_site_perm(user, ISSUE, work_order.site_id):
        raise PermissionDenied(_("Vous n'avez pas le droit de délivrer un permis."))
    if permit.status != PermitStatus.DRAFT:
        raise BusinessRuleError(_("Ce permis a déjà été délivré."), code="already_issued")
    errors = {
        field: [_("Ce champ est obligatoire.")]
        for field in ("valid_from", "valid_to")
        if getattr(permit, field) is None
    }
    if errors:
        raise ValidationError(errors)
    permit.status = PermitStatus.ISSUED
    permit.issued_by = user
    permit.issued_at = timezone.now()
    permit.updated_by = user
    permit.save()
    return permit


@transaction.atomic
def close_permit(permit: WorkPermit, *, user) -> WorkPermit:
    work_order = permit.work_order
    ensure_editable(work_order)
    if permit.issued_by_id != getattr(user, "pk", None) and not can_execute(user, work_order):
        raise PermissionDenied
    if permit.status != PermitStatus.ISSUED:
        raise BusinessRuleError(_("Seul un permis délivré se ferme."), code="not_issued")
    permit.status = PermitStatus.CLOSED
    permit.updated_by = user
    permit.save()
    return permit


@transaction.atomic
def delete_permit(permit: WorkPermit, *, user) -> None:
    ensure_editable(permit.work_order)
    if permit.status != PermitStatus.DRAFT:
        raise BusinessRuleError(
            _("Un permis délivré ne se supprime pas : fermez-le."), code="already_issued"
        )
    permit.delete()


# Consignation (LOTO)


@transaction.atomic
def save_loto_step(step: LotoStep, *, user) -> LotoStep:
    ensure_editable(step.work_order)
    step.isolation_point = (step.isolation_point or "").strip()
    if not step.isolation_point:
        raise ValidationError({"isolation_point": [_("Ce champ est obligatoire.")]})
    if step._state.adding and not step.sequence:
        last = step.work_order.loto_steps.filter(phase=step.phase).aggregate(last=Max("sequence"))
        step.sequence = (last["last"] or 0) + 1
    _stamp(step, user)
    step.save()
    return step


@transaction.atomic
def delete_loto_step(step: LotoStep, *, user) -> None:
    ensure_editable(step.work_order)
    if step.done_at is not None:
        raise BusinessRuleError(_("Une étape faite ne se supprime pas."), code="already_done")
    step.delete()


@transaction.atomic
def complete_loto_step(step: LotoStep, *, user) -> LotoStep:
    """Faire (ou refaire, pour une reprise) une étape. La déconsignation exige l'OT « En cours »
    et toutes les consignations faites."""
    work_order = step.work_order
    ensure_editable(work_order)
    if step.phase == LotoPhase.UNLOCK:
        if work_order.base_state != BaseState.IN_PROGRESS:
            raise BusinessRuleError(
                _("La déconsignation se fait pendant l'intervention."), code="not_in_progress"
            )
        if work_order.loto_steps.filter(phase=LotoPhase.LOCK, done_at__isnull=True).exists():
            raise BusinessRuleError(
                _("Faites d'abord toutes les étapes de consignation."), code="lock_first"
            )
    step.done_by = user
    step.done_at = clock.now()
    step.verified_by = None
    step.verified_at = None
    step.updated_by = user
    step.save()
    return step


@transaction.atomic
def verify_loto_step(step: LotoStep, *, user) -> LotoStep:
    ensure_editable(step.work_order)  # audit, défaut 54
    if step.done_at is None:
        raise BusinessRuleError(_("Faites d'abord cette étape."), code="not_done")
    if step.done_by_id == getattr(user, "pk", None):
        raise BusinessRuleError(
            _("La vérification doit être faite par une autre personne."), code="same_person"
        )
    step.verified_by = user
    step.verified_at = timezone.now()
    step.updated_by = user
    step.save()
    return step


def _last_completed_at(work_order):
    row = (
        work_order.status_history.filter(to_status__base_state=BaseState.COMPLETED)
        .order_by("-changed_at", "-id")
        .first()
    )
    return row.changed_at if row else None


def missing_for_start(work_order, from_state) -> list[str]:
    missing: list[str] = []
    if work_order.requires_loto:
        locks = list(work_order.loto_steps.filter(phase=LotoPhase.LOCK).order_by("sequence"))
        if not locks:
            missing.append(_("Ajoutez les étapes de consignation."))
        else:
            todo = [step.isolation_point for step in locks if step.done_at is None]
            if not todo and from_state == BaseState.COMPLETED:
                since = _last_completed_at(work_order)
                if since is not None and any(step.done_at < since for step in locks):
                    missing.append(_("Consignez à nouveau avant de reprendre."))
            if todo:
                missing.append(_("Consignation à faire : %(points)s") % {"points": ", ".join(todo)})
    if work_order.requires_permit and not any(
        permit.is_valid_now for permit in work_order.permits.all()
    ):
        missing.append(_("Un permis de travail délivré et valide est exigé."))
    return missing


def missing_for_completion(work_order, from_state) -> list[str]:
    missing: list[str] = []
    if work_order.requires_loto:
        unlocks = list(work_order.loto_steps.filter(phase=LotoPhase.UNLOCK).order_by("sequence"))
        if not unlocks:
            missing.append(_("Ajoutez les étapes de déconsignation."))
        else:
            todo = [step.isolation_point for step in unlocks if step.done_at is None]
            if todo:
                missing.append(
                    _("Déconsignation à faire : %(points)s") % {"points": ", ".join(todo)}
                )
    if work_order.permits.filter(status=PermitStatus.ISSUED).exists():
        missing.append(_("Fermez les permis de travail."))
    return missing


def on_resume(work_order, user, from_state) -> None:
    """Reprise (Terminé → En cours) : la déconsignation est à refaire avant de terminer."""
    if from_state == BaseState.COMPLETED:
        work_order.loto_steps.filter(phase=LotoPhase.UNLOCK).update(
            done_by=None, done_at=None, verified_by=None, verified_at=None
        )
