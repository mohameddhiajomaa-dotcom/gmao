"""EPI, accueils sécurité et profils des intervenants externes (SPEC 9.7, 9.8, lot 23.1, E78)."""

from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel


class PpeIssue(BaseModel):
    """Dotation d'un EPI à une personne ; « Renouveler » la clôt et en crée une nouvelle."""

    employee = models.ForeignKey(
        "people.Employee",
        verbose_name=_("personne"),
        on_delete=models.CASCADE,
        related_name="ppe_issues",
    )
    ppe_type = models.ForeignKey(
        "core.LookupValue",
        verbose_name=_("type d'EPI"),
        on_delete=models.PROTECT,
        related_name="+",
    )
    size = models.CharField(_("taille"), max_length=20, blank=True)
    quantity = models.PositiveSmallIntegerField(_("quantité"), default=1)
    issued_on = models.DateField(_("remis le"))
    renewal_due_on = models.DateField(_("à renouveler le"), null=True, blank=True)
    returned_on = models.DateField(_("rendu ou remplacé le"), null=True, blank=True)
    replaced_by = models.OneToOneField(
        "self",
        verbose_name=_("remplacé par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="replaces",
    )
    notes = models.TextField(_("remarques"), blank=True)
    alerts_sent = models.JSONField(_("alertes envoyées"), default=list, blank=True)

    class Meta:
        verbose_name = _("dotation EPI")
        verbose_name_plural = _("dotations EPI")
        ordering = ["-issued_on", "created_at"]


class SafetyInduction(BaseModel):
    """Accueil sécurité d'une personne sur un site, valable jusqu'à une date."""

    employee = models.ForeignKey(
        "people.Employee",
        verbose_name=_("personne"),
        on_delete=models.CASCADE,
        related_name="safety_inductions",
    )
    site = models.ForeignKey(
        "core.Site", verbose_name=_("site"), on_delete=models.PROTECT, related_name="+"
    )
    completed_on = models.DateField(_("fait le"))
    valid_until = models.DateField(_("valable jusqu'au"))
    conducted_by = models.ForeignKey(
        "people.Employee",
        verbose_name=_("animé par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    notes = models.TextField(_("remarques"), blank=True)
    alerts_sent = models.JSONField(_("alertes envoyées"), default=list, blank=True)

    class Meta:
        verbose_name = _("accueil sécurité")
        verbose_name_plural = _("accueils sécurité")
        ordering = ["-completed_on", "created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(valid_until__gte=models.F("completed_on")),
                name="people_induction_valid_after_done",
            )
        ]


class ExternalWorkerProfile(BaseModel):
    """Profil d'un intervenant externe (sous-traitant) : plan de prévention, période, badge."""

    employee = models.OneToOneField(
        "people.Employee",
        verbose_name=_("personne"),
        on_delete=models.CASCADE,
        related_name="external_profile",
    )
    prevention_plan_ref = models.CharField(_("plan de prévention"), max_length=60, blank=True)
    prevention_plan_valid_until = models.DateField(
        _("plan valable jusqu'au"), null=True, blank=True
    )
    intervention_start = models.DateField(_("début d'intervention"), null=True, blank=True)
    intervention_end = models.DateField(_("fin d'intervention"), null=True, blank=True)
    access_badge = models.CharField(_("badge d'accès"), max_length=40, blank=True)
    notes = models.TextField(_("remarques"), blank=True)

    class Meta:
        verbose_name = _("profil d'intervenant externe")
        verbose_name_plural = _("profils d'intervenants externes")
