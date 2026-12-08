"""Paramétrage machine (lot 18, E70) : paramètres, gestion des modifications (règle 4), recettes,
paramètres des modèles.

Règle 4 : toute modification d'une valeur porte un motif et est historisée
(`ParameterChange`) ; celle d'un paramètre critique attend l'approbation d'un autre utilisateur
qui détient `assets.approve_parameterchange` sur le site ; la valeur ne change qu'à l'approbation.
"""

from __future__ import annotations

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import F, Max
from django.utils import timezone
from django.utils.translation import gettext as _
from rest_framework.exceptions import PermissionDenied

from apps.assets.models import (
    ChangeField,
    ChangeStatus,
    MachineParameter,
    ParameterChange,
    Recipe,
    RecipeStatus,
    RecipeValue,
    TemplateParameter,
)
from apps.common.exceptions import BusinessRuleError
from apps.core.rbac import has_site_perm, users_with_perm

APPROVE = "assets.approve_parameterchange"
FIELDS = {
    ChangeField.NOMINAL: "nominal_value",
    ChangeField.MIN: "min_value",
    ChangeField.MAX: "max_value",
}


def check_tolerances(nominal, minimum, maximum) -> None:
    """min ≤ nominale ≤ max (les bornes absentes ne contraignent pas)."""
    errors = {}
    if minimum is not None and nominal is not None and Decimal(minimum) > Decimal(nominal):
        errors["min_value"] = [_("Le minimum dépasse la valeur nominale.")]
    if maximum is not None and nominal is not None and Decimal(maximum) < Decimal(nominal):
        errors["max_value"] = [_("Le maximum est sous la valeur nominale.")]
    if errors:
        raise ValidationError(errors)


def _target(parameter: MachineParameter, recipe: Recipe | None):
    """Objet qui porte la valeur : le paramètre (valeur de base) ou sa valeur dans la recette."""
    if recipe is None:
        return parameter
    value = RecipeValue.objects.filter(recipe=recipe, parameter=parameter).first()
    if value is None:
        raise ValidationError({"recipe": [_("Ce paramètre n'a pas de valeur dans la recette.")]})
    return value


def _apply(change: ParameterChange) -> None:
    target = _target(change.parameter, change.recipe)
    attribute = FIELDS[change.field]
    setattr(target, attribute, change.new_value)
    check_tolerances(target.nominal_value, target.min_value, target.max_value)
    target.save(update_fields=[attribute, "updated_at"])
    if change.recipe is None:
        MachineParameter.objects.filter(pk=change.parameter_id).update(version=F("version") + 1)


@transaction.atomic
def request_change(
    parameter: MachineParameter,
    *,
    field: str,
    new_value,
    reason: str,
    user,
    recipe: Recipe | None = None,
    work_order=None,
) -> ParameterChange:
    """Demande de modification : appliquée aussitôt pour un paramètre non critique, en attente
    d'approbation pour un paramètre critique (règle 4)."""
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError({"reason": [_("Le motif est obligatoire.")]})
    if field not in FIELDS:
        raise ValidationError({"field": [_("Champ inconnu.")]})
    if recipe is not None and (recipe.asset_id != parameter.asset_id):
        raise ValidationError({"recipe": [_("Recette d'une autre machine.")]})
    if recipe is not None and recipe.status == RecipeStatus.DRAFT:
        raise ValidationError(
            {"recipe": [_("Une recette en brouillon se modifie directement, sans demande.")]}
        )
    target = _target(parameter, recipe)
    old_value = getattr(target, FIELDS[field])
    if field == ChangeField.NOMINAL and new_value is None:
        raise ValidationError({"new_value": [_("La valeur nominale est obligatoire.")]})
    if old_value is not None and new_value is not None and Decimal(old_value) == Decimal(new_value):
        raise ValidationError({"new_value": [_("La nouvelle valeur est identique.")]})
    # Contrôle des tolérances avant même l'approbation.
    trial = {name: getattr(target, name) for name in FIELDS.values()}
    trial[FIELDS[field]] = new_value
    check_tolerances(trial["nominal_value"], trial["min_value"], trial["max_value"])
    now = timezone.now()
    change = ParameterChange(
        parameter=parameter,
        recipe=recipe,
        field=field,
        old_value=old_value,
        new_value=new_value,
        reason=reason,
        work_order=work_order,
        requested_by=user,
        requested_at=now,
        status=ChangeStatus.PENDING_APPROVAL if parameter.is_critical else ChangeStatus.APPLIED,
        created_by=user,
        updated_by=user,
    )
    if not parameter.is_critical:
        change.decided_by = user
        change.decided_at = now
    try:
        with transaction.atomic():
            change.save()
    except IntegrityError:
        raise BusinessRuleError(
            _("Une modification de ce champ attend déjà une approbation."),
            code="change_pending",
        ) from None
    if parameter.is_critical:
        _notify_approvers(change)
    else:
        _apply(change)
    return change


def _notify_approvers(change: ParameterChange) -> None:
    from apps.core.services.notifications import notify

    asset = change.parameter.asset
    recipients = users_with_perm(APPROVE, asset.site_id, asset.site.organisation_id).exclude(
        pk=change.requested_by_id
    )
    notify(
        recipients,
        "APPROVAL_REQUIRED",
        title=_("Paramètre critique à approuver : %(code)s · %(name)s")
        % {"code": asset.code, "name": change.parameter.name},
        body=change.reason,
        link="/assets/parameter-changes",
    )


def _decide(change: ParameterChange, user, *, approved: bool, comment: str) -> ParameterChange:
    change = (
        ParameterChange.objects.select_for_update()
        .select_related("parameter__asset")
        .get(pk=change.pk)
    )
    if change.status != ChangeStatus.PENDING_APPROVAL:
        raise BusinessRuleError(_("Cette modification est déjà décidée."), code="decided")
    if not has_site_perm(user, APPROVE, change.parameter.asset.site_id):
        raise PermissionDenied
    if change.requested_by_id == user.pk:
        raise BusinessRuleError(
            _("Celui qui demande la modification ne peut pas l'approuver."), code="own_change"
        )
    if not approved and not (comment or "").strip():
        raise ValidationError({"comment": [_("Expliquez le refus.")]})
    change.status = ChangeStatus.APPLIED if approved else ChangeStatus.REJECTED
    change.decided_by = user
    change.decided_at = timezone.now()
    change.decision_comment = (comment or "").strip()
    change.updated_by = user
    change.save()
    if approved:
        _apply(change)
    return change


@transaction.atomic
def approve(change: ParameterChange, *, user, comment: str = "") -> ParameterChange:
    return _decide(change, user, approved=True, comment=comment)


@transaction.atomic
def reject(change: ParameterChange, *, user, comment: str) -> ParameterChange:
    return _decide(change, user, approved=False, comment=comment)


# Recettes ---------------------------------------------------------------------------------


@transaction.atomic
def create_recipe(asset, product, *, user) -> Recipe:
    """Premier brouillon (ou révision suivante) : valeurs reprises des valeurs de base."""
    if product.organisation_id != asset.site.organisation_id:
        raise ValidationError({"product": [_("Produit inconnu.")]})
    if Recipe.objects.filter(asset=asset, product=product, status=RecipeStatus.DRAFT).exists():
        raise BusinessRuleError(
            _("Un brouillon de recette existe déjà pour ce produit."), code="draft_exists"
        )
    active = Recipe.objects.filter(asset=asset, product=product, status=RecipeStatus.ACTIVE).first()
    top = Recipe.objects.filter(asset=asset, product=product).aggregate(top=Max("revision"))
    recipe = Recipe.objects.create(
        asset=asset,
        product=product,
        revision=(top["top"] or 0) + 1,
        status=RecipeStatus.DRAFT,
        created_by=user,
        updated_by=user,
    )
    source = {value.parameter_id: value for value in active.values.all()} if active else {}
    for parameter in MachineParameter.objects.filter(asset=asset):
        base = source.get(parameter.pk, parameter)
        RecipeValue.objects.create(
            recipe=recipe,
            parameter=parameter,
            nominal_value=base.nominal_value,
            min_value=base.min_value,
            max_value=base.max_value,
        )
    return recipe


def set_recipe_value(recipe: Recipe, parameter: MachineParameter, *, nominal, minimum, maximum):
    if recipe.status != RecipeStatus.DRAFT:
        raise BusinessRuleError(
            _("Seule une recette en brouillon se modifie directement."), code="not_draft"
        )
    if parameter.asset_id != recipe.asset_id:
        raise ValidationError({"parameter": [_("Paramètre d'une autre machine.")]})
    check_tolerances(nominal, minimum, maximum)
    value, _created = RecipeValue.objects.update_or_create(
        recipe=recipe,
        parameter=parameter,
        defaults={"nominal_value": nominal, "min_value": minimum, "max_value": maximum},
    )
    return value


@transaction.atomic
def activate_recipe(recipe: Recipe, *, user, reason: str = "") -> Recipe:
    """La révision devient active, l'ancienne est archivée ; chaque valeur changée est historisée.
    Toucher un paramètre critique demande le droit d'approbation et un motif (règle 4)."""
    recipe = Recipe.objects.select_for_update().select_related("asset").get(pk=recipe.pk)
    if recipe.status != RecipeStatus.DRAFT:
        raise BusinessRuleError(_("Seul un brouillon s'active."), code="not_draft")
    previous = Recipe.objects.filter(
        asset=recipe.asset, product=recipe.product, status=RecipeStatus.ACTIVE
    ).first()
    before = {value.parameter_id: value for value in previous.values.all()} if previous else {}
    changes = []
    for value in recipe.values.select_related("parameter"):
        reference = before.get(value.parameter_id, value.parameter)
        for field, attribute in FIELDS.items():
            old, new = getattr(reference, attribute), getattr(value, attribute)
            if old != new:
                changes.append((value.parameter, field, old, new))
    critical = any(parameter.is_critical for parameter, *_rest in changes)
    reason = (reason or "").strip()
    if critical and not has_site_perm(user, APPROVE, recipe.asset.site_id):
        raise PermissionDenied(
            _(
                "Cette révision touche un paramètre critique : elle doit être activée par un "
                "approbateur."
            )
        )
    if changes and not reason:
        raise ValidationError({"reason": [_("Le motif est obligatoire.")]})
    now = timezone.now()
    if previous is not None:
        previous.status = RecipeStatus.ARCHIVED
        previous.save(update_fields=["status", "updated_at"])
    recipe.status = RecipeStatus.ACTIVE
    recipe.approved_by = user
    recipe.approved_at = now
    recipe.save(update_fields=["status", "approved_by", "approved_at", "updated_at"])
    ParameterChange.objects.bulk_create(
        ParameterChange(
            parameter=parameter,
            recipe=recipe,
            field=field,
            old_value=old,
            new_value=new,
            reason=reason,
            requested_by=user,
            requested_at=now,
            status=ChangeStatus.APPLIED,
            decided_by=user,
            decided_at=now,
            created_by=user,
            updated_by=user,
        )
        for parameter, field, old, new in changes
    )
    return recipe


# Modèles de machine -----------------------------------------------------------------------


def instantiate_parameters(template, machine, created: dict) -> None:
    """Copie les paramètres du modèle sur la machine et ses composants (SPEC 2.2)."""
    for row in TemplateParameter.objects.filter(template=template):
        MachineParameter.objects.create(
            asset=machine if row.node_id is None else created[row.node_id],
            code=row.code,
            name=row.name,
            category=row.category,
            unit=row.unit,
            nominal_value=row.nominal_value,
            min_value=row.min_value,
            max_value=row.max_value,
            is_critical=row.is_critical,
        )


def copy_template_parameters(source, copy) -> None:
    """Nouvelle version d'un modèle : les paramètres suivent leurs nœuds (même suffixe)."""
    nodes = {node.code_suffix: node for node in copy.nodes.all()}
    for row in TemplateParameter.objects.filter(template=source).select_related("node"):
        TemplateParameter.objects.create(
            template=copy,
            node=nodes.get(row.node.code_suffix) if row.node_id else None,
            code=row.code,
            name=row.name,
            category=row.category,
            unit=row.unit,
            nominal_value=row.nominal_value,
            min_value=row.min_value,
            max_value=row.max_value,
            is_critical=row.is_critical,
        )
