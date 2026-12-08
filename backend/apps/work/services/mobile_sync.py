"""Synchronisation de l'application terrain (lot 26.1, E81 ; conception D10, 01 § 6).

Le téléphone envoie ses saisies dans l'ordre où elles ont été faites. Chacune porte une clé
d'idempotence, son type, l'heure de saisie et sa charge utile. Pour chacune :

- clé déjà connue de cet utilisateur → le résultat gardé, sans rien rejouer ;
- une saisie précédente du même OT (ou de la même DI) n'est pas passée → `HELD` : elle reste dans
  la file du téléphone, l'ordre des saisies d'un OT est toujours respecté ;
- sinon elle s'exécute dans son propre point de sauvegarde, à l'heure de saisie (`clock.at`), avec
  exactement les contrôles de l'écran correspondant ; son résultat (`APPLIED`, `CONFLICT`,
  `REJECTED`) est gardé avec la clé.

Les conflits sont détectés champ par champ (valeur connue au dernier passage contre valeur
actuelle), jamais sur le numéro de version : les changements faits par le téléphone lui-même ne
créent pas de faux conflit."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from types import SimpleNamespace

from django.core.exceptions import ObjectDoesNotExist
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.http import Http404
from django.utils import timezone
from django.utils.translation import gettext as _
from rest_framework.exceptions import NotFound
from rest_framework.exceptions import PermissionDenied as DrfPermissionDenied
from rest_framework.exceptions import ValidationError as DrfValidationError

from apps.common import clock
from apps.common.exceptions import BusinessRuleError
from apps.core.rbac import has_site_perm
from apps.inventory.models import Item, ItemStock, Tracking, Warehouse
from apps.work.models import (
    BaseState,
    FailureCode,
    LotoStep,
    RequestSource,
    SyncOperation,
    SyncStatus,
    WorkOrder,
    WorkOrderPart,
    WorkOrderTask,
    WorkOrderTransition,
)
from apps.work.permissions import can_change, can_execute, has_wo_perm

HELD = "HELD"
MAX_AGE = timedelta(days=7)
MAX_BATCH = 50
VIEW = "work.view_workorder"
ISSUE_STOCK = "inventory.issue_stock"
KINDS = (
    "work_order.start",
    "work_order.complete",
    "timer.start",
    "timer.stop",
    "loto.complete",
    "task.result",
    "part.issue",
    "closure.save",
    "closure.sign",
    "request.create",
)


class SyncOutcomeError(Exception):
    """Fin d'une saisie autre qu'« appliquée » (conflit ou refus), avec son détail."""

    def __init__(self, status: str, code: str, message: str, *, errors=None, detail=None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.errors = errors or {}
        self.detail = detail or {}


# --- Accès et utilitaires ---------------------------------------------------------------------


def _uuid(value) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError, AttributeError):
        return None


def _not_found(message: str | None = None) -> SyncOutcomeError:
    return SyncOutcomeError(SyncStatus.REJECTED, "not_found", message or _("OT inconnu."))


def _work_order(user, payload, *, lock: bool = False) -> WorkOrder:
    """L'OT de la saisie, s'il est visible (organisation et site) ; sinon « OT inconnu »."""
    pk = _uuid(payload.get("work_order"))
    rows = WorkOrder.objects.select_related("site", "status", "asset", "wo_type")
    if lock:
        rows = rows.select_for_update(of=("self",))
    work_order = rows.filter(pk=pk).first() if pk else None
    if work_order is None:
        raise _not_found()
    same_organisation = (
        user.is_superuser and user.organisation_id is None
    ) or work_order.organisation_id == user.organisation_id
    if not same_organisation or not has_site_perm(user, VIEW, work_order.site_id):
        raise _not_found()
    return work_order


def _require(allowed: bool) -> None:
    if not allowed:
        raise DrfPermissionDenied()


def _can_close_out(user, work_order) -> bool:
    return can_change(user, work_order) or can_execute(user, work_order)


def find_transition(work_order, user, base_state: str, *, from_status=None):
    """Transition du workflow vers un statut de l'état système `base_state`, permise à `user`,
    depuis le statut actuel (ou `from_status`) ; celles sans commentaire obligatoire d'abord."""
    from apps.work.services.workflow import _applies

    outgoing = (
        WorkOrderTransition.objects.filter(
            from_status=from_status or work_order.status,
            to_status__base_state=base_state,
            to_status__is_active=True,
        )
        .select_related("to_status")
        .order_by("comment_required", "to_status__rank")
    )
    for transition in outgoing:
        if _applies(transition, work_order) and has_wo_perm(
            user, transition.required_permission, work_order
        ):
            return transition
    return None


def _show(value) -> str:
    """Valeur lisible d'un champ pour l'écran Synchro (« Votre saisie » / « Sur le serveur »)."""
    if value is None or value == "":
        return ""
    if isinstance(value, bool):
        return _("Oui") if value else _("Non")
    if isinstance(value, FailureCode):
        return f"{value.code} — {value.label_fr}"
    if hasattr(value, "code") and hasattr(value, "name"):
        return f"{value.code} — {value.name}"
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    return str(value)


def _norm(value):
    if hasattr(value, "pk"):
        return str(value.pk)
    if value is None:
        return ""
    if isinstance(value, bool):
        return value
    if isinstance(value, Decimal | int | float):
        return Decimal(str(value)).normalize()
    text = str(value).strip()
    try:
        return Decimal(text).normalize() if text else text
    except InvalidOperation:
        return text


def _same(left, right) -> bool:
    return _norm(left) == _norm(right)


def _conflicts(model, current: dict, original: dict, new: dict) -> list[dict]:
    """Champs changés sur le serveur depuis le dernier passage, et autrement que par la saisie."""
    rows = []
    for field, value in new.items():
        if field not in original:
            continue
        server = current.get(field)
        if _same(server, original[field]) or _same(server, value):
            continue
        label = str(model._meta.get_field(field).verbose_name)
        rows.append(
            {
                "field": field,
                "label": label[:1].upper() + label[1:],
                "mine": _show(value),
                "server": _show(server),
            }
        )
    return rows


def _check_conflicts(model, current, original, new, payload) -> None:
    if payload.get("force"):
        return
    rows = _conflicts(model, current, original, new)
    if rows:
        raise SyncOutcomeError(
            SyncStatus.CONFLICT,
            "changed",
            _("Modifié entre-temps sur le serveur."),
            detail={"fields": rows},
        )


def _quantity(value) -> Decimal:
    try:
        quantity = Decimal(str(value))
    except (InvalidOperation, TypeError):
        quantity = Decimal(0)
    if quantity <= 0:
        raise DjangoValidationError({"quantity": [_("Saisissez une quantité positive.")]})
    return quantity


# --- Gestionnaires par type de saisie ---------------------------------------------------------


def _move(user, payload, base_state: str) -> dict:
    from apps.work.services import workflow

    work_order = _work_order(user, payload)
    if work_order.base_state == base_state:
        return {"already": True, "base_state": base_state}
    transition = find_transition(work_order, user, base_state)
    if transition is None:
        raise BusinessRuleError(
            _("Ce changement de statut n'est pas prévu par le workflow."),
            code="invalid_transition",
        )
    work_order = workflow.apply_transition(
        work_order,
        to_status=transition.to_status,
        user=user,
        comment=_("Saisi sur l'application terrain."),
    )
    return {"already": False, "base_state": work_order.base_state}


def _start(user, payload) -> dict:
    return _move(user, payload, BaseState.IN_PROGRESS)


def _complete(user, payload) -> dict:
    return _move(user, payload, BaseState.COMPLETED)


def _timer(user, payload, *, start: bool) -> dict:
    from apps.work.services import labor

    work_order = _work_order(user, payload)
    _require(can_execute(user, work_order))
    entry = (labor.start_timer if start else labor.stop_timer)(work_order, user=user)
    return {"time_entry": str(entry.pk), "hours": None if entry.hours is None else str(entry.hours)}


def _timer_start(user, payload) -> dict:
    return _timer(user, payload, start=True)


def _timer_stop(user, payload) -> dict:
    return _timer(user, payload, start=False)


def _loto(user, payload) -> dict:
    from apps.work.services import safety

    work_order = _work_order(user, payload)
    _require(_can_close_out(user, work_order))
    step = LotoStep.objects.get(pk=_uuid(payload.get("step")), work_order=work_order)
    step = safety.complete_loto_step(step, user=user)
    return {"step": str(step.pk), "done_at": step.done_at.isoformat()}


def _task(user, payload) -> dict:
    from apps.work.services import tasks

    work_order = _work_order(user, payload)
    _require(can_execute(user, work_order))
    task = WorkOrderTask.objects.select_for_update().get(
        pk=_uuid(payload.get("task")), work_order=work_order
    )
    measured = payload.get("measured_value")
    try:
        measured = None if measured in (None, "") else Decimal(str(measured))
    except InvalidOperation:
        raise DjangoValidationError({"measured_value": [_("Valeur invalide.")]}) from None
    new = {
        "result": payload.get("result") or "",
        "measured_value": measured,
        "comment": (payload.get("comment") or "").strip(),
    }
    current = {
        "result": task.result,
        "measured_value": task.measured_value,
        "comment": task.comment,
    }
    _check_conflicts(WorkOrderTask, current, payload.get("original") or {}, new, payload)
    task = tasks.record_result(
        task,
        user=user,
        result=new["result"] or None,
        measured_value=new["measured_value"],
        comment=new["comment"],
    )
    return {"task": str(task.pk), "result": task.result}


def _available(part: WorkOrderPart, warehouse) -> Decimal:
    from apps.work.services import parts_stock

    line = ItemStock.objects.filter(item=part.item, warehouse=warehouse).first()
    available = line.qty_available if line is not None else Decimal(0)
    reservation = parts_stock._active(part) if part.pk else None
    if reservation is not None and reservation.item_stock.warehouse_id == warehouse.pk:
        available += reservation.quantity
    return max(available, Decimal(0))


def _issue(user, payload) -> dict:
    from apps.work.services import parts_stock, resources

    work_order = _work_order(user, payload)
    _require(has_site_perm(user, ISSUE_STOCK, work_order.site_id) or can_execute(user, work_order))
    quantity = _quantity(payload.get("quantity"))
    warehouse = None
    if payload.get("warehouse"):
        warehouse = Warehouse.objects.get(
            pk=_uuid(payload.get("warehouse")), site_id=work_order.site_id
        )
    part_id = _uuid(payload.get("part") or payload.get("new_part"))
    part = WorkOrderPart.objects.select_related("item").filter(pk=part_id).first()
    if part is not None and part.work_order_id != work_order.pk:
        raise _not_found(_("Pièce inconnue."))
    if part is None:
        if not payload.get("new_part"):
            raise _not_found(_("Pièce inconnue."))
        item = Item.objects.get(
            pk=_uuid(payload.get("item")), organisation_id=work_order.organisation_id
        )
        part = WorkOrderPart(
            id=part_id, work_order=work_order, item=item, quantity_planned=quantity
        )
    if part.item is not None and part.item.tracking == Tracking.SERIAL:
        raise SyncOutcomeError(
            SyncStatus.REJECTED,
            "serialized_online",
            _("Pièce suivie par numéro de série : sortez-la en ligne depuis la fiche de l'OT."),
        )
    source = warehouse or (parts_stock.source_warehouse(part) if part.item_id else None)
    if source is not None and not payload.get("allow_partial"):
        available = _available(part, source)
        if available < quantity:
            raise SyncOutcomeError(
                SyncStatus.CONFLICT,
                "stock_short",
                _("Stock insuffisant : %(available)s disponible(s) au magasin %(store)s.")
                % {"available": _show(available), "store": source.code},
                detail={"available": f"{available:.3f}", "requested": f"{quantity:.3f}"},
            )
    if part._state.adding:
        part = resources.save_part(part, user=user)
    result = parts_stock.issue_part(part, user=user, quantity=quantity, warehouse=source)
    return {
        "part": str(part.pk),
        "served": f"{result.served:.3f}",
        "shortfall": f"{result.shortfall:.3f}",
    }


def _closure(user, payload) -> dict:
    from apps.work.api.closure import ClosureSerializer
    from apps.work.services import closure

    work_order = _work_order(user, payload)
    _require(_can_close_out(user, work_order))
    current = WorkOrder.objects.select_for_update(of=("self",)).get(pk=work_order.pk)
    fields = dict(payload.get("fields") or {})
    serializer = ClosureSerializer(
        data={**fields, "version": current.version}, context={"work_order": current}
    )
    serializer.is_valid(raise_exception=True)
    data = dict(serializer.validated_data)
    data.pop("version")
    values = {field: getattr(current, field) for field in data}
    _check_conflicts(WorkOrder, values, payload.get("original") or {}, data, payload)
    current, cleared = closure.save_closure(
        current, user=user, expected_version=current.version, **data
    )
    return {"version": current.version, "signature_cleared": cleared}


def _sign(user, payload) -> dict:
    from apps.work.api.closure import SignatureSerializer
    from apps.work.services import closure

    work_order = _work_order(user, payload)
    _require(_can_close_out(user, work_order))
    serializer = SignatureSerializer(
        data={"name": payload.get("name"), "image": payload.get("image")}
    )
    serializer.is_valid(raise_exception=True)
    work_order = closure.sign(
        work_order,
        user=user,
        name=serializer.validated_data["name"],
        image=serializer.validated_data["image"],
    )
    return {"signed_at": work_order.signed_at.isoformat()}


REQUEST_FIELDS = (
    "asset",
    "location",
    "title",
    "description",
    "urgency",
    "production_stopped",
    "symptom",
)


def _request(user, payload) -> dict:
    from apps.work.api.requests import WorkRequestSerializer
    from apps.work.services import requests

    pk = _uuid(payload.get("id"))
    if pk is None:
        raise DjangoValidationError({"id": [_("Identifiant manquant.")]})
    data = {field: payload[field] for field in REQUEST_FIELDS if field in payload}
    serializer = WorkRequestSerializer(data=data, context={"request": SimpleNamespace(user=user)})
    serializer.is_valid(raise_exception=True)
    values = {key: value for key, value in serializer.validated_data.items() if key != "source"}
    request = requests.create_request(user=user, pk=pk, source=RequestSource.MOBILE, **values)
    return {"id": str(request.pk), "code": request.code}


HANDLERS: dict[str, Callable[[object, dict], dict]] = {
    "work_order.start": _start,
    "work_order.complete": _complete,
    "timer.start": _timer_start,
    "timer.stop": _timer_stop,
    "loto.complete": _loto,
    "task.result": _task,
    "part.issue": _issue,
    "closure.save": _closure,
    "closure.sign": _sign,
    "request.create": _request,
}


# --- Moteur ----------------------------------------------------------------------------------


def _entity(kind: str, payload: dict) -> str:
    value = payload.get("id") if kind == "request.create" else payload.get("work_order")
    return str(value or "")


def _result(key, status, entity="", *, code="", message="", errors=None, detail=None, result=None):
    return {
        "key": str(key),
        "status": status,
        "entity": entity or None,
        "code": code,
        "message": message,
        "errors": errors or {},
        "detail": detail or {},
        "result": result or {},
    }


def _stored(row: SyncOperation) -> dict:
    return _result(
        row.key,
        row.status,
        str(row.entity) if row.entity else "",
        code=row.code,
        message=row.message,
        errors=row.errors,
        detail=row.detail,
        result=row.result,
    )


def _plain(errors) -> dict:
    """Erreurs DRF ou Django en dictionnaire de listes de textes (JSON)."""
    if isinstance(errors, dict):
        return {str(key): _flat(value) for key, value in errors.items()}
    return {"non_field_errors": _flat(errors)}


def _flat(value) -> list[str]:
    if isinstance(value, list | tuple):
        out: list[str] = []
        for item in value:
            out.extend(_flat(item))
        return out
    if isinstance(value, dict):
        return [f"{key} : {text}" for key, inner in value.items() for text in _flat(inner)]
    return [str(value)]


def _execute(call: Callable[[], dict], at) -> dict:
    """Exécute la saisie dans son point de sauvegarde, à l'heure de saisie ; toute fin autre
    qu'« appliquée » annule ses effets et devient une `SyncOutcomeError`."""
    try:
        with transaction.atomic(), clock.at(at):
            return call()
    except SyncOutcomeError:
        raise
    except BusinessRuleError as error:
        raise SyncOutcomeError(
            SyncStatus.REJECTED, error.code, str(error.message), errors=_plain(error.errors)
        ) from None
    except DjangoValidationError as error:
        errors = error.message_dict if hasattr(error, "error_dict") else error.messages
        raise SyncOutcomeError(
            SyncStatus.REJECTED, "validation", _("Saisie invalide."), errors=_plain(errors)
        ) from None
    except DrfValidationError as error:
        raise SyncOutcomeError(
            SyncStatus.REJECTED, "validation", _("Saisie invalide."), errors=_plain(error.detail)
        ) from None
    except (DrfPermissionDenied, DjangoPermissionDenied):
        raise SyncOutcomeError(
            SyncStatus.REJECTED, "forbidden", _("Vous n'avez pas les droits pour cette saisie.")
        ) from None
    except (ObjectDoesNotExist, Http404, NotFound):
        raise _not_found(_("Élément inconnu.")) from None
    except IntegrityError:
        raise SyncOutcomeError(
            SyncStatus.REJECTED, "integrity", _("Saisie impossible dans l'état actuel.")
        ) from None


def record(user, *, key, kind: str, entity: str, at, call: Callable[[], dict]) -> SyncOperation:
    """Exécute une saisie une seule fois par (utilisateur, clé) et garde son résultat ; une clé
    déjà connue rend le résultat gardé sans rien rejouer (aussi pour les photos)."""
    stored = SyncOperation.objects.filter(user=user, key=key).first()
    if stored is not None:
        return stored
    now = timezone.now()
    at = at or now
    try:
        with transaction.atomic():
            row = SyncOperation.objects.create(
                organisation_id=user.organisation_id,
                user=user,
                key=key,
                kind=kind,
                entity=_uuid(entity),
                status=SyncStatus.APPLIED,
                client_at=at,
            )
            try:
                if at < now - MAX_AGE:
                    raise SyncOutcomeError(
                        SyncStatus.REJECTED,
                        "too_old",
                        _("Saisie de plus de 7 jours : à ressaisir au bureau."),
                    )
                row.result = _execute(call, min(at, now))
            except SyncOutcomeError as outcome:
                row.status = outcome.status
                row.code = outcome.code
                row.message = outcome.message
                row.errors = outcome.errors
                row.detail = outcome.detail
            row.save()
    except IntegrityError:
        # Même clé reçue en même temps par une autre requête : son résultat fait foi.
        return SyncOperation.objects.get(user=user, key=key)
    return row


def _run(user, operation: dict, blocked: set[str]) -> dict:
    key = operation["key"]
    kind = operation["kind"]
    payload = operation.get("payload") or {}
    entity = _entity(kind, payload)
    if entity in blocked and not SyncOperation.objects.filter(user=user, key=key).exists():
        return _result(
            key,
            HELD,
            entity,
            code="held",
            message=_("En attente : une saisie précédente de cet OT n'est pas passée."),
        )
    handler = HANDLERS.get(kind)

    def call() -> dict:
        if handler is None:
            raise SyncOutcomeError(
                SyncStatus.REJECTED, "unknown_kind", _("Type de saisie inconnu.")
            )
        return handler(user, payload)

    row = record(user, key=key, kind=kind, entity=entity, at=operation.get("at"), call=call)
    if row.status != SyncStatus.APPLIED:
        blocked.add(entity)
    return _stored(row)


def apply_batch(user, operations: list[dict]) -> list[dict]:
    """Applique les saisies dans l'ordre reçu ; un résultat par saisie (voir le module)."""
    blocked: set[str] = set()
    return [_run(user, operation, blocked) for operation in operations]


def purge(days: int = 30) -> int:
    """Efface les résultats gardés de plus de `days` jours (tâche de nuit)."""
    limit = timezone.now() - timedelta(days=days)
    deleted, _rows = SyncOperation.objects.filter(created_at__lt=limit).delete()
    return deleted
