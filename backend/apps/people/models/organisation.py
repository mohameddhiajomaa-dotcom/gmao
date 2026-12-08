from django.db import models
from django.db.models import Q
from django.db.models.functions import Upper
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel, SoftDeleteModel


class EmployeeCategory(models.TextChoices):
    """Catégorie d'emploi : avec le métier, elle fixe le coût horaire standard (D25)."""

    OPERATOR = "OPERATOR", _("Opérateur")
    TECHNICIAN = "TECHNICIAN", _("Technicien")
    SUPERVISOR = "SUPERVISOR", _("Agent de maîtrise")
    EXECUTIVE = "EXECUTIVE", _("Cadre")


def _code_unique(name: str):
    return models.UniqueConstraint(
        Upper("code"), "organisation", condition=Q(deleted_at__isnull=True), name=name
    )


class Department(BaseModel, SoftDeleteModel):
    """Service (organigramme) : direction technique, maintenance d'un site, magasin…"""

    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.PROTECT,
        related_name="departments",
    )
    site = models.ForeignKey(
        "core.Site",
        verbose_name=_("site"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="departments",
        help_text=_("Vide : service commun aux sites."),
    )
    parent = models.ForeignKey(
        "self",
        verbose_name=_("service parent"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="children",
    )
    code = models.CharField(_("code"), max_length=20)
    name = models.CharField(_("nom"), max_length=150)
    head = models.ForeignKey(
        "people.Employee",
        verbose_name=_("responsable du service"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="headed_departments",
    )

    class Meta:
        verbose_name = _("service")
        verbose_name_plural = _("services")
        ordering = ["code"]
        constraints = [_code_unique("people_department_code_uniq")]

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"


class JobTitle(BaseModel, SoftDeleteModel):
    """Fonction ou poste : responsable, méthodes, chef d'équipe, technicien, magasinier."""

    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.PROTECT,
        related_name="job_titles",
    )
    code = models.CharField(_("code"), max_length=20)
    name = models.CharField(_("nom"), max_length=150)
    default_category = models.CharField(
        _("catégorie par défaut"),
        max_length=12,
        choices=EmployeeCategory.choices,
        default=EmployeeCategory.TECHNICIAN,
    )

    class Meta:
        verbose_name = _("fonction")
        verbose_name_plural = _("fonctions")
        ordering = ["code"]
        constraints = [_code_unique("people_jobtitle_code_uniq")]

    def __str__(self) -> str:
        return self.name


class Trade(BaseModel, SoftDeleteModel):
    """Métier : mécanique, électricité, automatisme, utilités…"""

    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.PROTECT,
        related_name="trades",
    )
    code = models.CharField(_("code"), max_length=20)
    name = models.CharField(_("nom"), max_length=150)

    class Meta:
        verbose_name = _("métier")
        verbose_name_plural = _("métiers")
        ordering = ["code"]
        constraints = [_code_unique("people_trade_code_uniq")]

    def __str__(self) -> str:
        return self.name
