"""Clôture d'un OT (SPEC 6, règle 1, E33) : codes de défaillance, composant défaillant, rapport et
signature dessinée. Un correctif ne se clôture qu'une fois tout renseigné."""

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.utils.translation import gettext as _

from apps.common import clock
from apps.common.exceptions import BusinessRuleError, StaleVersionError
from apps.core.models import DocumentKind
from apps.core.services import documents
from apps.work.models import BaseState, WorkOrder
from apps.work.selectors import machine_of
from apps.work.services.failures import check_chain
from apps.work.services.orders import ensure_editable

CODE_FIELDS = ("failure_class", "failure_problem", "failure_cause", "failure_remedy")
CLOSURE_FIELDS = set(CODE_FIELDS) | {
    "failed_component",
    "completion_report",
    "failure_to_classify",
    "failure_observed",
}
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
MAX_SIGNATURE_BYTES = 200 * 1024


def is_corrective(work_order) -> bool:
    return work_order.wo_type.system_category == "CORRECTIVE"


def _clear_signature(work_order) -> None:
    document = work_order.signature_document
    work_order.signed_by_name = ""
    work_order.signed_at = None
    work_order.signature_document = None
    if document is not None:
        document.delete()


@transaction.atomic
def save_closure(work_order, *, user, expected_version: int, **fields):
    """Enregistre la clôture ; renvoie `(OT, signature effacée)`. Modifier le rapport ou un code
    après la signature efface la signature (elle porte sur ce qui a été signé)."""
    unknown = set(fields) - CLOSURE_FIELDS
    if unknown:
        raise ValueError(f"Champs non modifiables : {sorted(unknown)}")
    current = WorkOrder.objects.select_for_update().get(pk=work_order.pk)
    ensure_editable(current)
    if current.version != expected_version:
        raise StaleVersionError()
    changed = False
    for field, value in fields.items():
        if field in ("completion_report", "failure_observed"):
            value = (value or "").strip()
        if getattr(current, field) != value:
            changed = changed or field != "failed_component"
            setattr(current, field, value)
    if current.failure_to_classify:
        # « Autre — à classer » : seule la classe est connue ; le classement viendra (bloc 1).
        current.failure_problem = current.failure_cause = current.failure_remedy = None
    errors = check_chain(*(getattr(current, field) for field in CODE_FIELDS), current.asset)
    for field in CODE_FIELDS:
        code = getattr(current, field)
        if code is not None and code.organisation_id != current.organisation_id:
            errors[field] = [_("Code inconnu.")]
    component = current.failed_component
    if component is not None:
        machine = machine_of(current.asset)
        if machine is None or not component.path.startswith(machine.path):
            errors["failed_component"] = [_("Ce composant n'appartient pas à la machine de l'OT.")]
    if errors:
        raise ValidationError(errors)
    cleared = bool(changed and current.signed_at is not None)
    if cleared:
        _clear_signature(current)
    current.version += 1
    current.updated_by = user
    current.save()
    return current, cleared


@transaction.atomic
def sign(work_order, *, user, name: str, image: bytes):
    """Signature dessinée du rapport (OT « Terminé ») : document « Signature » de l'OT."""
    current = WorkOrder.objects.select_for_update().get(pk=work_order.pk)
    ensure_editable(current)
    if current.base_state != BaseState.COMPLETED:
        raise BusinessRuleError(_("Terminez l'OT avant de signer."), code="not_completed")
    errors: dict[str, list[str]] = {}
    name = (name or "").strip()
    if not name:
        errors["name"] = [_("Indiquez le nom du signataire.")]
    if not image or not image.startswith(PNG_SIGNATURE):
        errors["image"] = [_("Signature attendue au format PNG.")]
    elif len(image) > MAX_SIGNATURE_BYTES:
        errors["image"] = [_("Signature trop volumineuse.")]
    if errors:
        raise ValidationError(errors)
    previous = current.signature_document
    upload = SimpleUploadedFile(f"signature-{current.code}.png", image, content_type="image/png")
    document = documents.attach(
        target=current,
        upload=upload,
        kind=DocumentKind.SIGNATURE,
        title=_("Signature de %(name)s") % {"name": name},
        user=user,
    )
    if previous is not None:
        previous.delete()
    current.signature_document = document
    current.signed_by_name = name
    current.signed_at = clock.now()
    current.updated_by = user
    current.save()
    return current


LABELS = {
    "codes": lambda: _("Codes de défaillance (classe, problème, cause, remède)"),
    "hours": lambda: _("Heures réelles (au moins un pointage terminé)"),
    "downtime": lambda: _("Temps d'arrêt (début et fin)"),
    "report": lambda: _("Rapport d'intervention"),
    "signature": lambda: _("Signature"),
}


def closure_check(work_order) -> list[dict]:
    """Conditions de clôture d'un correctif (règle 1) ; vide pour les autres types."""
    if not is_corrective(work_order):
        return []
    codes = [getattr(work_order, field) for field in CODE_FIELDS]
    to_classify = bool(
        work_order.failure_to_classify
        and work_order.failure_class_id
        and (work_order.failure_observed or "").strip()
    )
    checks = [
        ("codes", to_classify or (all(codes) and not check_chain(*codes, work_order.asset))),
        ("hours", work_order.time_entries.filter(ended_at__isnull=False).exists()),
    ]
    if work_order.production_stopped:
        checks.append(
            (
                "downtime",
                work_order.downtime_start is not None and work_order.downtime_end is not None,
            )
        )
    checks += [
        ("report", bool((work_order.completion_report or "").strip())),
        ("signature", work_order.signed_at is not None),
    ]
    return [{"key": key, "label": str(LABELS[key]()), "ok": ok} for key, ok in checks]


def rule_01_guard(work_order, from_state) -> list[str]:
    """Règle 1 : un correctif ne se clôture qu'une fois codes, heures, arrêt, rapport et
    signature renseignés."""
    return [row["label"] for row in closure_check(work_order) if not row["ok"]]
