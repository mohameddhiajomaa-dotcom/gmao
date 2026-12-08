"""Clés d'API des systèmes tiers (lot 24.3, E79) : ERP (coûts horaires), capteurs (phase 4).

Seule l'empreinte SHA-256 de la clé est gardée ; la clé n'est montrée qu'à sa création."""

from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel

from .organisation import Organisation


class IntegrationScope(models.TextChoices):
    ERP_LABOR_RATES = "erp.labor_rates", _("Coûts horaires envoyés par l'ERP")
    IOT_MEASUREMENTS = "iot.measurements", _("Relevés des capteurs")


class IntegrationClient(BaseModel):
    organisation = models.ForeignKey(
        Organisation, verbose_name=_("organisation"), on_delete=models.PROTECT, related_name="+"
    )
    name = models.CharField(_("nom"), max_length=120)
    key_prefix = models.CharField(_("préfixe de la clé"), max_length=16, unique=True)
    key_hash = models.CharField(_("empreinte de la clé"), max_length=64)
    scopes = models.JSONField(_("portées"), default=list, blank=True)
    last_used_at = models.DateTimeField(_("dernière utilisation"), null=True, blank=True)
    is_active = models.BooleanField(_("active"), default=True)
    revoked_at = models.DateTimeField(_("révoquée le"), null=True, blank=True)

    class Meta:
        verbose_name = _("clé d'API")
        verbose_name_plural = _("clés d'API")
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.name} ({self.key_prefix})"
