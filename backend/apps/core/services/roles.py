"""Rôles : catalogue des permissions, permissions d'un rôle, duplication."""

from collections.abc import Iterable

from django.apps import apps
from django.contrib.auth.models import Permission
from django.db import transaction

from apps.core.models import Organisation, Role
from apps.core.models.audit import AuditAction
from apps.core.services import audit
from apps.core.system_roles import MANAGED_APPS

STANDARD_ACTIONS = ("view", "add", "change", "delete")


def _code(permission: Permission) -> str:
    return f"{permission.content_type.app_label}.{permission.codename}"


def _managed_permissions():
    return Permission.objects.filter(content_type__app_label__in=MANAGED_APPS).select_related(
        "content_type"
    )


def _action(permission: Permission) -> str:
    model = permission.content_type.model
    for verb in STANDARD_ACTIONS:
        if permission.codename == f"{verb}_{model}":
            return verb
    return permission.codename


def permission_catalog() -> list[dict]:
    """Permissions distribuables, groupées par module puis par modèle."""
    modules: dict[str, dict] = {}
    for permission in _managed_permissions():
        content_type = permission.content_type
        model_class = content_type.model_class()
        if model_class is None:
            continue
        module = modules.setdefault(
            content_type.app_label,
            {
                "app_label": content_type.app_label,
                "app_name": str(apps.get_app_config(content_type.app_label).verbose_name),
                "models": {},
            },
        )
        entry = module["models"].setdefault(
            content_type.model,
            {
                "model": content_type.model,
                "name": str(model_class._meta.verbose_name_plural),
                "permissions": [],
            },
        )
        entry["permissions"].append(
            {"code": _code(permission), "action": _action(permission), "name": permission.name}
        )
    order = {verb: index for index, verb in enumerate(STANDARD_ACTIONS)}
    catalog = []
    for module in sorted(modules.values(), key=lambda m: m["app_label"]):
        models = sorted(module["models"].values(), key=lambda m: m["name"])
        for model in models:
            model["permissions"].sort(key=lambda p: (order.get(p["action"], 99), p["code"]))
        catalog.append({**module, "models": models})
    return catalog


def resolve_codes(codes: Iterable[str]) -> list[Permission]:
    """Permissions correspondant à `codes` ; `ValueError` pour un code hors catalogue."""
    by_code = {_code(permission): permission for permission in _managed_permissions()}
    resolved = []
    for code in dict.fromkeys(codes):
        if code not in by_code:
            raise ValueError(code)
        resolved.append(by_code[code])
    return resolved


def role_codes(role: Role) -> list[str]:
    return sorted(_code(p) for p in role.permissions.select_related("content_type"))


@transaction.atomic
def set_role_permissions(role: Role, codes: Iterable[str]) -> None:
    permissions = resolve_codes(codes)
    before = role_codes(role)
    role.permissions.set(permissions)
    after = sorted(_code(p) for p in permissions)
    if before != after:
        audit.log(role, AuditAction.UPDATE, {"permissions": [before, after]})


@transaction.atomic
def duplicate_role(role: Role, *, organisation: Organisation, code: str, name: str) -> Role:
    copy = Role.objects.create(organisation=organisation, code=code, name=name, is_system=False)
    copy.permissions.set(role.permissions.all())
    return copy
