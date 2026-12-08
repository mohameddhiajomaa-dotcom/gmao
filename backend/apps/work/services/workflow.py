"""Workflow des OT configurable (D4) : statuts libres rattachés aux états système, transitions
en base avec leur permission. Les règles s'attachent aux états système par des gardes
(conditions manquantes) et des crochets (effets à l'entrée), que chaque lot enregistre."""

import re
from collections.abc import Callable

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.work.models import BaseState, WorkOrderStatus, WorkOrderTransition

# Permissions qu'une transition peut exiger (« exécuter » tient compte de l'OT : `permissions`).
TRANSITION_PERMISSIONS = (
    "work.change_workorder",
    "work.approve_workorder",
    "work.plan_workorder",
    "work.execute_workorder",
    "work.close_workorder",
    "work.cancel_workorder",
)

# (code = état, libellé français, libellé anglais, couleur)
DEFAULT_STATUSES = (
    (BaseState.DRAFT, "Brouillon", "Draft", "#9ca3af"),
    (BaseState.WAITING_APPROVAL, "En attente d'approbation", "Waiting for approval", "#f59e0b"),
    (BaseState.APPROVED, "Approuvé", "Approved", "#3b82f6"),
    (BaseState.PLANNED, "Planifié", "Planned", "#6366f1"),
    (BaseState.WAITING_PARTS, "En attente de pièces", "Waiting for parts", "#f97316"),
    (BaseState.IN_PROGRESS, "En cours", "In progress", "#0ea5e9"),
    (BaseState.COMPLETED, "Terminé", "Completed", "#22c55e"),
    (BaseState.CLOSED, "Clôturé", "Closed", "#15803d"),
    (BaseState.CANCELLED, "Annulé", "Cancelled", "#6b7280"),
)

S = BaseState
# (états de départ, état d'arrivée, permission, commentaire obligatoire)
DEFAULT_TRANSITIONS = (
    ((S.DRAFT,), S.WAITING_APPROVAL, "work.change_workorder", False),
    ((S.DRAFT, S.WAITING_APPROVAL), S.APPROVED, "work.approve_workorder", False),
    ((S.WAITING_APPROVAL,), S.DRAFT, "work.approve_workorder", True),
    ((S.APPROVED, S.WAITING_PARTS), S.PLANNED, "work.plan_workorder", False),
    ((S.APPROVED, S.PLANNED, S.IN_PROGRESS), S.WAITING_PARTS, "work.execute_workorder", True),
    ((S.APPROVED, S.PLANNED, S.WAITING_PARTS), S.IN_PROGRESS, "work.execute_workorder", False),
    ((S.IN_PROGRESS,), S.COMPLETED, "work.execute_workorder", False),
    ((S.COMPLETED,), S.IN_PROGRESS, "work.execute_workorder", True),
    ((S.COMPLETED,), S.CLOSED, "work.close_workorder", False),
    (
        (S.DRAFT, S.WAITING_APPROVAL, S.APPROVED, S.PLANNED, S.WAITING_PARTS),
        S.CANCELLED,
        "work.cancel_workorder",
        True,
    ),
)

Guard = Callable[..., list[str]]
Hook = Callable[..., None]
_guards: dict[str, list[Guard]] = {}
_hooks: dict[str, list[Hook]] = {}


def register_guard(base_state: str, guard: Guard) -> None:
    """`guard(work_order, from_state)` renvoie les conditions manquantes pour entrer dans
    `base_state` (liste vide : rien ne manque)."""
    guards = _guards.setdefault(base_state, [])
    if guard not in guards:
        guards.append(guard)


def register_hook(base_state: str, hook: Hook) -> None:
    """`hook(work_order, user, from_state)` s'exécute à l'entrée dans `base_state`, dans la
    transaction de la transition."""
    hooks = _hooks.setdefault(base_state, [])
    if hook not in hooks:
        hooks.append(hook)


def guards_for(base_state: str) -> list[Guard]:
    return list(_guards.get(base_state, []))


def hooks_for(base_state: str) -> list[Hook]:
    return list(_hooks.get(base_state, []))


@transaction.atomic
def ensure_workflow(organisation) -> None:
    """Statuts et transitions par défaut (idempotent : rien n'est recréé ni écrasé)."""
    statuses = {
        status.code: status for status in WorkOrderStatus.objects.filter(organisation=organisation)
    }
    if not statuses:
        for rank, (state, label_fr, label_en, color) in enumerate(DEFAULT_STATUSES, start=1):
            statuses[state] = WorkOrderStatus.objects.create(
                organisation=organisation,
                code=state,
                label_fr=label_fr,
                label_en=label_en,
                base_state=state,
                color=color,
                rank=rank * 10,
                is_initial=state == BaseState.DRAFT,
            )
    if WorkOrderTransition.objects.filter(organisation=organisation).exists():
        return
    for sources, target, permission, comment_required in DEFAULT_TRANSITIONS:
        for source in sources:
            if source in statuses and target in statuses:
                WorkOrderTransition.objects.create(
                    organisation=organisation,
                    from_status=statuses[source],
                    to_status=statuses[target],
                    required_permission=permission,
                    comment_required=comment_required,
                )


def ensure_workflow_on_create(sender, instance, created, raw=False, **kwargs) -> None:
    if created and not raw:
        ensure_workflow(instance)


def ensure_all_workflows(**kwargs) -> None:
    from apps.core.models import Organisation

    for organisation in Organisation.objects.all():
        ensure_workflow(organisation)


COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


@transaction.atomic
def save_status(status: WorkOrderStatus, *, user=None) -> WorkOrderStatus:
    errors: dict[str, list[str]] = {}
    if status.color and not COLOR.match(status.color):
        errors["color"] = [_("Couleur attendue au format #RRGGBB.")]
    if status.is_initial:
        if status.base_state != BaseState.DRAFT:
            errors["is_initial"] = [_("Le statut initial doit être un brouillon.")]
        elif (
            WorkOrderStatus.objects.filter(organisation=status.organisation_id, is_initial=True)
            .exclude(pk=status.pk)
            .exists()
        ):
            errors["is_initial"] = [_("Il y a déjà un statut initial.")]
    duplicate = (
        WorkOrderStatus.objects.filter(
            organisation=status.organisation_id, code__iexact=status.code
        )
        .exclude(pk=status.pk)
        .exists()
    )
    if duplicate:
        errors["code"] = [_("Ce code existe déjà.")]
    if errors:
        raise ValidationError(errors)
    if user is not None:
        if status._state.adding:
            status.created_by = user
        status.updated_by = user
    status.save()
    return status


def delete_status(status: WorkOrderStatus, *, user=None) -> None:
    if status.is_initial:
        raise BusinessRuleError(_("Le statut initial ne se supprime pas."), code="initial_status")
    from apps.work.models import WorkOrderStatusHistory

    used = (
        status.work_orders.exists()
        or WorkOrderStatusHistory.objects.filter(
            Q(from_status=status) | Q(to_status=status)
        ).exists()
    )
    if used:
        raise BusinessRuleError(_("Des OT ont ce statut : désactivez-le plutôt."), code="in_use")
    status.delete()


@transaction.atomic
def save_transition(transition: WorkOrderTransition, *, user=None) -> WorkOrderTransition:
    errors: dict[str, list[str]] = {}
    if transition.required_permission not in TRANSITION_PERMISSIONS:
        errors["required_permission"] = [_("Permission inconnue.")]
    organisation_id = transition.organisation_id
    for field in ("from_status", "to_status"):
        if getattr(transition, field).organisation_id != organisation_id:
            errors[field] = [_("Statut d'une autre organisation.")]
    if transition.from_status_id == transition.to_status_id:
        errors["to_status"] = [_("Choisissez un autre statut d'arrivée.")]
    duplicate = (
        WorkOrderTransition.objects.filter(
            from_status=transition.from_status_id, to_status=transition.to_status_id
        )
        .exclude(pk=transition.pk)
        .exists()
    )
    if duplicate:
        errors["to_status"] = [_("Cette transition existe déjà.")]
    if errors:
        raise ValidationError(errors)
    if user is not None:
        if transition._state.adding:
            transition.created_by = user
        transition.updated_by = user
    transition.save()
    return transition


def _applies(transition: WorkOrderTransition, work_order) -> bool:
    categories = transition.wo_type_categories
    return not categories or work_order.wo_type.system_category in categories


def missing_conditions(work_order, base_state: str, from_state: str) -> list[str]:
    missing: list[str] = []
    for guard in guards_for(base_state):
        missing.extend(guard(work_order, from_state))
    return missing


def available_transitions(work_order, user) -> list[dict]:
    """Transitions que `user` a le droit de faire depuis le statut courant, avec ce qui manque
    encore pour chacune."""
    from apps.work.permissions import has_wo_perm

    rows = []
    outgoing = WorkOrderTransition.objects.filter(
        from_status=work_order.status_id, to_status__is_active=True
    ).select_related("to_status")
    for transition in outgoing.order_by("to_status__rank"):
        if not _applies(transition, work_order):
            continue
        if not has_wo_perm(user, transition.required_permission, work_order):
            continue
        target = transition.to_status
        rows.append(
            {
                "transition": transition,
                "to_status": target,
                "comment_required": transition.comment_required,
                "missing": missing_conditions(work_order, target.base_state, work_order.base_state),
            }
        )
    return rows


@transaction.atomic
def apply_transition(work_order, *, to_status: WorkOrderStatus, user, comment: str = ""):
    """Change le statut de l'OT : transition du workflow, permission, commentaire exigé,
    conditions de l'état d'arrivée ; historise puis lance les crochets de cet état."""
    from rest_framework.exceptions import PermissionDenied

    from apps.work.models import WorkOrder, WorkOrderStatusHistory
    from apps.work.permissions import has_wo_perm

    work_order = WorkOrder.objects.select_for_update().get(pk=work_order.pk)
    transition = (
        WorkOrderTransition.objects.filter(
            from_status=work_order.status_id, to_status=to_status.pk, to_status__is_active=True
        )
        .select_related("to_status")
        .first()
    )
    if transition is None or not _applies(transition, work_order):
        raise BusinessRuleError(
            _("Ce changement de statut n'est pas prévu par le workflow."),
            code="invalid_transition",
        )
    if not has_wo_perm(user, transition.required_permission, work_order):
        raise PermissionDenied(_("Vous n'avez pas les droits pour ce changement de statut."))
    comment = (comment or "").strip()
    if transition.comment_required and not comment:
        raise ValidationError(
            {"comment": [_("Un commentaire est obligatoire pour ce changement.")]}
        )
    from_status = work_order.status
    from_state = work_order.base_state
    target = transition.to_status
    missing = missing_conditions(work_order, target.base_state, from_state)
    if missing:
        raise BusinessRuleError(
            _("Conditions manquantes pour « %(status)s ».") % {"status": target.label_fr},
            code="conditions_missing",
            errors={"conditions": missing},
        )
    work_order.status = target
    work_order.base_state = target.base_state
    work_order.updated_by = user
    work_order.save(update_fields=["status", "base_state", "updated_by", "updated_at"])
    WorkOrderStatusHistory.objects.create(
        work_order=work_order,
        from_status=from_status,
        to_status=target,
        changed_by=user,
        comment=comment,
    )
    for hook in hooks_for(target.base_state):
        hook(work_order, user, from_state)
    return work_order
