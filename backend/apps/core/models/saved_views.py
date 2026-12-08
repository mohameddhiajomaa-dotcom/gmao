from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel

from .organisation import Organisation

# Listes qui acceptent des vues enregistrées ; chaque lot ajoute les siennes.
SAVED_VIEW_RESOURCES = [
    ("companies", _("Tiers")),
    ("users", _("Utilisateurs")),
    ("sites", _("Sites")),
    ("audit_log", _("Journal d'audit")),
    ("assets", _("Machines")),
    ("items", _("Articles")),
    ("employees", _("Personnel")),
    ("work_orders", _("Ordres de travail")),
    ("work_requests", _("Demandes d'intervention")),
    ("planning", _("Planning")),
    ("stock", _("Stock")),
    ("pm_plans", _("Plans préventifs")),
]


class SavedView(BaseModel):
    """Filtres, colonnes et tri d'une liste, enregistrés par un utilisateur."""

    organisation = models.ForeignKey(
        Organisation, verbose_name=_("organisation"), on_delete=models.CASCADE, related_name="+"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("propriétaire"),
        on_delete=models.CASCADE,
        related_name="saved_views",
    )
    resource = models.CharField(_("liste"), max_length=50, choices=SAVED_VIEW_RESOURCES)
    name = models.CharField(_("nom"), max_length=100)
    filters = models.JSONField(_("filtres"), default=dict, blank=True)
    columns = models.JSONField(_("colonnes"), default=list, blank=True)
    ordering = models.CharField(_("tri"), max_length=100, blank=True)
    is_shared = models.BooleanField(_("partagée"), default=False)
    is_default = models.BooleanField(_("par défaut"), default=False)
    is_pinned = models.BooleanField(_("épinglée dans « Mes filtres »"), default=False)

    class Meta:
        verbose_name = _("vue enregistrée")
        verbose_name_plural = _("vues enregistrées")
        ordering = ["-is_default", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "resource", "name"], name="core_saved_view_name_uniq"
            )
        ]

    def __str__(self) -> str:
        return self.name
