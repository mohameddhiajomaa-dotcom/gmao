"""Objets auxquels on peut attacher des documents et des commentaires.

Chaque type d'objet déclare ses droits de lecture et d'écriture et le chemin vers son site
(ou `None` s'il est commun à l'organisation). Une cible s'écrit `app.modèle:uuid`.
"""

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from django.contrib.contenttypes.models import ContentType
from django.db.models import Model
from django.http import Http404
from django.utils.translation import gettext as _
from rest_framework.exceptions import PermissionDenied

from apps.core.rbac import has_perm_somewhere, has_site_perm, site_access


@dataclass(frozen=True)
class Target:
    model: type[Model]
    view_perm: str
    change_perm: str
    site: str | None
    organisation: str
    # Droit qui dépend de l'objet (ex. le demandeur et sa DI) : `access(user, instance, write)`
    # remplace le contrôle par site quand il est fourni.
    access: Callable[[object, Model, bool], bool] | None = None


_registry: dict[str, Target] = {}


def _key(model: type[Model]) -> str:
    return model._meta.label_lower


def register(
    model: type[Model],
    *,
    view_perm: str,
    change_perm: str,
    site: str | None,
    organisation: str,
    access: Callable[[object, Model, bool], bool] | None = None,
) -> None:
    _registry[_key(model)] = Target(model, view_perm, change_perm, site, organisation, access)


def _resolve_path(instance: Model, path: str):
    value = instance
    for part in path.split("."):
        if value is None:
            return None
        value = getattr(value, part)
    return value


def key_for(instance: Model) -> str:
    return f"{_key(type(instance))}:{instance.pk}"


def config_for(instance: Model) -> Target:
    return _registry[_key(type(instance))]


def site_id_of(instance: Model):
    target = config_for(instance)
    return _resolve_path(instance, target.site) if target.site else None


def organisation_id_of(instance: Model):
    return _resolve_path(instance, config_for(instance).organisation)


def _can(user, target: Target, instance: Model, perm: str, *, write: bool) -> bool:
    if target.access is not None:
        return target.access(user, instance, write)
    if target.site:
        return has_site_perm(user, perm, _resolve_path(instance, target.site))
    # Objet commun à l'organisation : lire avec un rôle sur un site, écrire avec un rôle sur tous.
    return site_access(user, perm).all_sites if write else has_perm_somewhere(user, perm)


def resolve(user, target: str, *, write: bool = False) -> Model:
    """Objet désigné par `target`, si l'utilisateur peut le lire (et le modifier si `write`)."""
    label, _sep, raw_pk = (target or "").partition(":")
    config = _registry.get(label)
    try:
        pk = UUID(raw_pk)
    except ValueError:
        pk = None
    instance = config.model._default_manager.filter(pk=pk).first() if config and pk else None
    if instance is None:
        raise Http404
    same_organisation = user.is_superuser and user.organisation_id is None
    if (
        not same_organisation
        and _resolve_path(instance, config.organisation) != user.organisation_id
    ):
        raise Http404
    if not _can(user, config, instance, config.view_perm, write=False):
        raise Http404
    if write and not _can(user, config, instance, config.change_perm, write=True):
        raise PermissionDenied(_("Vous n'avez pas les droits pour modifier cet objet."))
    return instance


def content_type_of(instance: Model) -> ContentType:
    return ContentType.objects.get_for_model(type(instance))
