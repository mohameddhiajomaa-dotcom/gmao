"""Journal d'audit : enregistrement automatique des créations, modifications et suppressions.

Chaque modèle suivi est déclaré par `register()`. L'auteur et l'adresse IP viennent de la
requête en cours (voir `apps.core.middleware.AuditContextMiddleware`) ; hors requête (tâche,
commande), ils restent vides. Les mises à jour en masse (`QuerySet.update()`) ne passent pas
par les signaux et ne sont donc pas journalisées.
"""

from collections.abc import Iterable
from contextvars import ContextVar
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from django.contrib.contenttypes.models import ContentType
from django.db.models import Model, QuerySet
from django.db.models.signals import post_delete, post_save, pre_save

from apps.core.models.audit import AuditAction, AuditLogEntry

current_request: ContextVar = ContextVar("audit_current_request", default=None)

ALWAYS_EXCLUDED = frozenset(
    {"id", "created_at", "updated_at", "created_by", "updated_by", "deleted_by"}
)

_registry: dict[type[Model], dict] = {}


def _tracked_fields(model: type[Model], exclude: Iterable[str]):
    excluded = ALWAYS_EXCLUDED | set(exclude)
    return [
        field
        for field in model._meta.concrete_fields
        if field.name not in excluded and not getattr(field, "generated", False)
    ]


def _jsonable(value):
    if value is None or isinstance(value, bool | int | float | str):
        return value
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, Decimal | UUID):
        return str(value)
    if isinstance(value, list | tuple):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    return str(value)


def _snapshot(instance: Model, fields) -> dict:
    return {field.name: _jsonable(getattr(instance, field.attname)) for field in fields}


def _resolve(instance: Model, path: str):
    value = instance
    for part in path.split("."):
        if value is None:
            return None
        value = getattr(value, part)
    return value


def _actor_and_address() -> tuple:
    request = current_request.get()
    if request is None:
        return None, None
    user = getattr(request, "user", None)
    # Une requête authentifiée par clé d'API (lot 24.3) n'a pas de compte : pas d'auteur.
    from apps.core.models import User

    actor = user if isinstance(user, User) and user.is_authenticated else None
    return actor, request.META.get("REMOTE_ADDR") or None


def _write(instance: Model, action: str, changes: dict) -> AuditLogEntry:
    config = _registry[type(instance)]
    actor, address = _actor_and_address()
    return AuditLogEntry.objects.create(
        organisation_id=_resolve(instance, config["organisation"]),
        content_type=ContentType.objects.get_for_model(type(instance)),
        object_pk=str(instance.pk),
        object_repr=str(instance)[:200],
        action=action,
        changes=changes,
        actor=actor,
        remote_addr=address,
    )


def _before_save(sender, instance, raw=False, **kwargs) -> None:
    if raw or instance._state.adding or instance.pk is None:
        instance._audit_old = None
        return
    fields = _registry[sender]["fields"]
    row = (
        sender._base_manager.filter(pk=instance.pk)
        .values(*(field.attname for field in fields))
        .first()
    )
    instance._audit_old = (
        None if row is None else {field.name: _jsonable(row[field.attname]) for field in fields}
    )


def _after_save(sender, instance, created, raw=False, **kwargs) -> None:
    if raw:
        return
    new = _snapshot(instance, _registry[sender]["fields"])
    old = getattr(instance, "_audit_old", None)
    if created or old is None:
        changes = {
            name: [None, value] for name, value in new.items() if value not in (None, "", [])
        }
        _write(instance, AuditAction.CREATE, changes)
        return
    changes = {name: [old[name], value] for name, value in new.items() if old.get(name) != value}
    if not changes:
        return
    if "deleted_at" in changes and old.get("deleted_at") is None:
        _write(instance, AuditAction.DELETE, {"deleted_at": changes["deleted_at"]})
        return
    _write(instance, AuditAction.UPDATE, changes)


def _after_delete(sender, instance, **kwargs) -> None:
    _write(instance, AuditAction.DELETE, {})


def register(model: type[Model], *, organisation: str, exclude: Iterable[str] = ()) -> None:
    """Journalise `model`. `organisation` : chemin pointé vers l'id de l'organisation."""
    _registry[model] = {"organisation": organisation, "fields": _tracked_fields(model, exclude)}
    uid = f"audit.{model._meta.label_lower}"
    pre_save.connect(_before_save, sender=model, dispatch_uid=f"{uid}.pre_save", weak=False)
    post_save.connect(_after_save, sender=model, dispatch_uid=f"{uid}.post_save", weak=False)
    post_delete.connect(_after_delete, sender=model, dispatch_uid=f"{uid}.post_delete", weak=False)


def log(instance: Model, action: str, changes: dict) -> AuditLogEntry:
    """Entrée explicite, ex. permissions d'un rôle (ManyToMany, hors des signaux)."""
    return _write(instance, action, _jsonable(changes))


def history_for(instance: Model) -> QuerySet[AuditLogEntry]:
    return AuditLogEntry.objects.filter(
        content_type=ContentType.objects.get_for_model(type(instance)),
        object_pk=str(instance.pk),
    ).select_related("actor", "content_type")
