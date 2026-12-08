"""Importeurs Excel/CSV, un par type de données.

Fournisseurs à ce lot ; machines, articles, personnel aux lots suivants.
"""

from dataclasses import dataclass

from django.utils.translation import gettext as _

from apps.core.rbac import site_access


@dataclass(frozen=True)
class ImportColumn:
    key: str
    header: str
    required: bool = False
    help: str = ""


class RowError(Exception):
    """Erreur d'une ligne, rattachée à une colonne (sa clé)."""

    def __init__(self, column: str, message: str):
        super().__init__(message)
        self.column = column
        self.message = message


class Importer:
    resource: str = ""
    label: str = ""
    # Permission exigée sur tous les sites (les données importées sont communes).
    permission: str = ""
    columns: list[ImportColumn] = []

    def example(self) -> dict[str, str]:
        return {}

    def import_row(self, values: dict[str, str], *, job) -> None:
        raise NotImplementedError


_registry: dict[str, Importer] = {}


def register(importer: Importer) -> None:
    _registry[importer.resource] = importer


def get(resource: str) -> Importer | None:
    return _registry.get(resource)


def can_import(user, importer: Importer) -> bool:
    return site_access(user, importer.permission).all_sites


def require_update(user, perm: str, column: str) -> None:
    """Mettre à jour une ligne existante exige le droit de modification (audit, défauts 31, 38)."""
    if not site_access(user, perm).all_sites:
        raise RowError(column, _("Cette ligne existe déjà : la modifier demande un autre droit."))


def available(user) -> list[Importer]:
    return [importer for importer in _registry.values() if can_import(user, importer)]
