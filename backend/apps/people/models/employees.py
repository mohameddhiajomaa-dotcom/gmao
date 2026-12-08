from django.conf import settings
from django.db import models
from django.db.models import Q
from django.db.models.functions import Upper
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel, SoftDeleteModel

from .organisation import EmployeeCategory


class ContractType(models.TextChoices):
    PERMANENT = "PERMANENT", _("CDI")
    FIXED_TERM = "FIXED_TERM", _("CDD")
    TEMPORARY = "TEMPORARY", _("Intérim")
    INTERN = "INTERN", _("Stagiaire")
    SUBCONTRACTOR = "SUBCONTRACTOR", _("Sous-traitant")


class EmployeeStatus(models.TextChoices):
    """« Absent » sera calculé à partir des absences (phase 2B) : il n'est pas stocké."""

    ACTIVE = "ACTIVE", _("Actif")
    INACTIVE = "INACTIVE", _("Inactif")


class Team(BaseModel, SoftDeleteModel):
    """Équipe d'un site, par spécialité (mécanique, électrique, automatisme…)."""

    site = models.ForeignKey(
        "core.Site", verbose_name=_("site"), on_delete=models.PROTECT, related_name="teams"
    )
    code = models.CharField(_("code"), max_length=20)
    name = models.CharField(_("nom"), max_length=150)
    specialty = models.ForeignKey(
        "people.Trade",
        verbose_name=_("spécialité"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="teams",
    )
    leader = models.ForeignKey(
        "people.Employee",
        verbose_name=_("chef d'équipe"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="led_teams",
    )

    class Meta:
        verbose_name = _("équipe")
        verbose_name_plural = _("équipes")
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(
                Upper("code"),
                "site",
                condition=Q(deleted_at__isnull=True),
                name="people_team_code_uniq",
            )
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"


class Employee(BaseModel, SoftDeleteModel):
    """Membre du personnel de maintenance, interne ou intervenant externe (D23)."""

    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.PROTECT,
        related_name="employees",
        editable=False,
    )
    site = models.ForeignKey(
        "core.Site",
        verbose_name=_("site de rattachement"),
        on_delete=models.PROTECT,
        related_name="employees",
    )
    employee_number = models.CharField(_("matricule"), max_length=30)
    first_name = models.CharField(_("prénom"), max_length=100)
    last_name = models.CharField(_("nom"), max_length=100)
    job_title = models.ForeignKey(
        "people.JobTitle",
        verbose_name=_("fonction"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="employees",
    )
    department = models.ForeignKey(
        "people.Department",
        verbose_name=_("service"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="employees",
    )
    manager = models.ForeignKey(
        "self",
        verbose_name=_("responsable hiérarchique"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="reports",
    )
    team = models.ForeignKey(
        Team,
        verbose_name=_("équipe"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="members",
    )
    hire_date = models.DateField(_("date d'embauche"), null=True, blank=True)
    contract_type = models.CharField(
        _("type de contrat"),
        max_length=15,
        choices=ContractType.choices,
        default=ContractType.PERMANENT,
    )
    category = models.CharField(
        _("catégorie"),
        max_length=12,
        choices=EmployeeCategory.choices,
        default=EmployeeCategory.TECHNICIAN,
    )
    status = models.CharField(
        _("statut"), max_length=10, choices=EmployeeStatus.choices, default=EmployeeStatus.ACTIVE
    )
    status_changed_at = models.DateTimeField(_("statut changé le"), null=True, blank=True)
    work_phone = models.CharField(_("téléphone professionnel"), max_length=30, blank=True)
    work_email = models.EmailField(_("e-mail professionnel"), blank=True)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        verbose_name=_("compte utilisateur"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="employee",
    )
    employer_company = models.ForeignKey(
        "core.Company",
        verbose_name=_("société (sous-traitant)"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="employees",
    )
    external_ref = models.CharField(_("référence externe"), max_length=50, blank=True)
    # Lot 24.3 : anonymisation (SPEC 9.12, règle 17), irréversible.
    anonymized_at = models.DateTimeField(_("anonymisée le"), null=True, blank=True)

    class Meta:
        verbose_name = _("membre du personnel")
        verbose_name_plural = _("personnel")
        ordering = ["last_name", "first_name"]
        permissions = [
            ("view_own_employee", _("Voir sa fiche")),
            ("view_team_employee", _("Voir les fiches de son équipe")),
            ("export_employee_data", _("Exporter les données d'une personne")),
            ("anonymize_employee", _("Anonymiser une personne")),
        ]
        constraints = [
            models.UniqueConstraint(
                Upper("employee_number"),
                "organisation",
                condition=Q(deleted_at__isnull=True),
                name="people_employee_number_uniq",
            )
        ]

    def __str__(self) -> str:
        return f"{self.employee_number} — {self.full_name}"

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def is_external(self) -> bool:
        return self.contract_type == ContractType.SUBCONTRACTOR


class EmployeeTrade(BaseModel):
    """Métier d'une personne ; un seul principal (il fixe le coût standard, lot 5.2)."""

    employee = models.ForeignKey(
        Employee, verbose_name=_("personne"), on_delete=models.CASCADE, related_name="trades"
    )
    trade = models.ForeignKey(
        "people.Trade",
        verbose_name=_("métier"),
        on_delete=models.PROTECT,
        related_name="employee_trades",
    )
    is_primary = models.BooleanField(_("métier principal"), default=False)

    class Meta:
        verbose_name = _("métier d'une personne")
        verbose_name_plural = _("métiers des personnes")
        ordering = ["-is_primary", "trade__code"]
        default_permissions = ()  # droits de la fiche
        constraints = [
            models.UniqueConstraint(fields=["employee", "trade"], name="people_employeetrade_uniq")
        ]

    def __str__(self) -> str:
        return f"{self.employee_id} · {self.trade_id}"
