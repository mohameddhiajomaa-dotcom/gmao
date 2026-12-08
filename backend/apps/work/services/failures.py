"""Codes de défaillance (SPEC 6, E33) : arbre Classe → Problème → Cause → Remède ; une classe
peut être limitée à des familles de machines."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import get_language
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.work.failure_library import flatten
from apps.work.models import FailureCode, FailureLevel
from apps.work.models.failures import LEVEL_ORDER
from apps.work.selectors import machine_of


@transaction.atomic
def clean_synonyms(values) -> list[str]:
    """Synonymes sans vide ni doublon (casse ignorée), dans l'ordre saisi."""
    seen, result = set(), []
    for value in values or []:
        text = " ".join(str(value).split())
        if text and text.casefold() not in seen:
            seen.add(text.casefold())
            result.append(text)
    return result


def save_failure_code(
    code: FailureCode, *, user=None, asset_classes=None, synonyms=None
) -> FailureCode:
    errors: dict[str, list[str]] = {}
    if synonyms is not None:
        code.synonyms = clean_synonyms(synonyms)
    code.code = (code.code or "").strip().upper()
    code.label_fr = (code.label_fr or "").strip()
    parent = code.parent
    if parent is None:
        code.level = FailureLevel.CLASS
    elif parent.organisation_id != code.organisation_id:
        errors["parent"] = [_("Code parent inconnu.")]
    elif parent.level == FailureLevel.REMEDY:
        errors["parent"] = [_("Un remède n'a pas de sous-code.")]
    else:
        code.level = LEVEL_ORDER[LEVEL_ORDER.index(parent.level) + 1]
    if code.pk and parent is not None:
        ancestor = parent
        while ancestor is not None:
            if ancestor.pk == code.pk:
                errors["parent"] = [_("Un code ne peut pas être placé sous lui-même.")]
                break
            ancestor = ancestor.parent
    if not code.code:
        errors["code"] = [_("Ce champ est obligatoire.")]
    elif (
        FailureCode.objects.filter(organisation=code.organisation_id, code__iexact=code.code)
        .exclude(pk=code.pk)
        .exists()
    ):
        errors["code"] = [_("Ce code existe déjà.")]
    if not code.label_fr:
        errors["label_fr"] = [_("Ce champ est obligatoire.")]
    if errors:
        raise ValidationError(errors)
    if user is not None:
        if code._state.adding:
            code.created_by = user
        code.updated_by = user
    code.save()
    if asset_classes is not None:
        code.asset_classes.set(asset_classes if code.level == FailureLevel.CLASS else [])
    return code


def delete_failure_code(code: FailureCode, *, user=None) -> None:
    if code.children.exists():
        raise BusinessRuleError(_("Supprimez d'abord les sous-codes."), code="has_children")
    from apps.work.models import WorkOrder

    field = {
        FailureLevel.CLASS: "failure_class",
        FailureLevel.PROBLEM: "failure_problem",
        FailureLevel.CAUSE: "failure_cause",
        FailureLevel.REMEDY: "failure_remedy",
    }[code.level]
    if hasattr(WorkOrder, field) and WorkOrder.all_objects.filter(**{field: code}).exists():
        raise BusinessRuleError(_("Ce code figure sur des OT : désactivez-le."), code="in_use")
    code.delete(user=user)


@transaction.atomic
def ensure_failure_codes(organisation) -> None:
    """Bibliothèque par défaut (idempotente : un code existant, même supprimé, n'est pas recréé)."""
    existing = {row.code: row for row in FailureCode.all_objects.filter(organisation=organisation)}
    for value, parent_code, label_fr, label_en in flatten():
        if value in existing:
            continue
        parent = existing.get(parent_code) if parent_code else None
        if parent_code and (parent is None or parent.deleted_at is not None):
            continue
        level = LEVEL_ORDER[LEVEL_ORDER.index(parent.level) + 1] if parent else FailureLevel.CLASS
        existing[value] = FailureCode.objects.create(
            organisation=organisation,
            parent=parent,
            level=level,
            code=value,
            label_fr=label_fr,
            label_en=label_en,
        )


def ensure_failure_codes_on_create(sender, instance, created, raw=False, **kwargs) -> None:
    if created and not raw:
        ensure_failure_codes(instance)


def ensure_all_failure_codes(**kwargs) -> None:
    from apps.core.models import Organisation

    for organisation in Organisation.objects.all():
        ensure_failure_codes(organisation)


def _applies(code: FailureCode, family_id) -> bool:
    families = {row.pk for row in code.asset_classes.all()}
    return not families or family_id in families


def tree_for(organisation, asset=None) -> list[dict]:
    """Classes actives qui s'appliquent à la famille de la machine, avec leurs descendants
    actifs : `[{id, code, label, level, children}]`."""
    language = get_language()
    rows = list(
        FailureCode.objects.filter(organisation=organisation, is_active=True)
        .prefetch_related("asset_classes")
        .order_by("code")
    )
    machine = machine_of(asset)
    family_id = machine.asset_class_id if machine is not None else None
    by_parent: dict = {}
    for row in rows:
        by_parent.setdefault(row.parent_id, []).append(row)

    def node(row):
        return {
            "id": row.pk,
            "code": row.code,
            "label": row.label_for(language),
            "level": row.level,
            "synonyms": list(row.synonyms or []),
            "children": [node(child) for child in by_parent.get(row.pk, [])],
        }

    return [
        node(row) for row in by_parent.get(None, []) if asset is None or _applies(row, family_id)
    ]


def check_chain(failure_class, problem, cause, remedy, asset) -> dict[str, list[str]]:
    """Erreurs par champ si les quatre codes ne forment pas une chaîne cohérente."""
    errors: dict[str, list[str]] = {}
    expected = (
        ("failure_class", failure_class, FailureLevel.CLASS),
        ("failure_problem", problem, FailureLevel.PROBLEM),
        ("failure_cause", cause, FailureLevel.CAUSE),
        ("failure_remedy", remedy, FailureLevel.REMEDY),
    )
    for field, code, level in expected:
        if code is not None and code.level != level:
            errors[field] = [_("Code de niveau inattendu.")]
    if failure_class is not None and "failure_class" not in errors:
        machine = machine_of(asset)
        if machine is not None and not _applies(failure_class, machine.asset_class_id):
            errors["failure_class"] = [_("Cette classe ne s'applique pas à cette machine.")]
    pairs = (
        (
            "failure_problem",
            problem,
            failure_class,
            _("Ce problème n'appartient pas à la classe choisie."),
        ),
        ("failure_cause", cause, problem, _("Cette cause n'appartient pas au problème choisi.")),
        ("failure_remedy", remedy, cause, _("Ce remède n'appartient pas à la cause choisie.")),
    )
    for field, child, parent, message in pairs:
        if child is not None and parent is not None and field not in errors:
            if child.parent_id != parent.pk:
                errors[field] = [message]
    return errors
