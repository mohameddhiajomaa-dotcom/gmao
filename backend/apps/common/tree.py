"""Arbres en chemin matérialisé, compatibles avec la suppression logique.

Le chemin d'un nœud est la suite des UUID (forme hexadécimale) de ses ancêtres puis du sien,
chacun suivi de « / ». Les descendants d'un nœud sont les lignes dont le chemin commence par le
sien : une seule requête, servie par un index `varchar_pattern_ops`. Un UUID n'est jamais
réattribué : une ligne supprimée logiquement ne crée pas de collision de chemin (à la différence
de django-treebeard, qui numérote les enfants et tient un compteur que la suppression logique
fausse).
"""

from uuid import UUID

from django.db import models
from django.db.models import Value
from django.db.models.functions import Concat, Substr
from django.utils.translation import gettext_lazy as _

SEPARATOR = "/"


class TreeModel(models.Model):
    parent = models.ForeignKey(
        "self",
        verbose_name=_("parent"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="children",
    )
    path = models.CharField(_("chemin"), max_length=500, editable=False)

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self.path:
            self.path = self.build_path()
        super().save(*args, **kwargs)

    def build_path(self) -> str:
        prefix = self.parent.path if self.parent_id else ""
        return f"{prefix}{self.pk.hex}{SEPARATOR}"

    def descendants(self, *, include_self: bool = False):
        """Descendants vivants (le gestionnaire par défaut masque les lignes supprimées)."""
        rows = type(self)._default_manager.filter(path__startswith=self.path)
        return rows if include_self else rows.exclude(pk=self.pk)

    @property
    def ancestor_ids(self) -> list[UUID]:
        """Identifiants des ancêtres, racine d'abord, sans le nœud lui-même."""
        return [UUID(part) for part in self.path.split(SEPARATOR)[:-2]]

    def is_descendant_of(self, other) -> bool:
        return self.pk != other.pk and self.path.startswith(other.path)


def rebase(node: TreeModel, new_parent: TreeModel | None) -> None:
    """Rattache `node` à `new_parent` et réécrit le chemin de tout son sous-arbre.

    Le nœud est modifié en mémoire (l'appelant le sauvegarde, pour l'audit) ; ses descendants,
    y compris ceux supprimés logiquement, sont réécrits en une requête. À appeler dans une
    transaction.
    """
    old_path = node.path
    node.parent = new_parent
    node.path = node.build_path()
    if node.path == old_path:
        return
    type(node)._base_manager.filter(path__startswith=old_path).exclude(pk=node.pk).update(
        path=Concat(Value(node.path), Substr("path", len(old_path) + 1))
    )
