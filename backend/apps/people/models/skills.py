"""Compétences et formation machine (lot 14.1, SPEC 9.4) : référentiel par métier, niveau 1 à 4
par personne, niveau cible par fonction, personnes formées ou autorisées sur chaque machine."""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Upper
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel, SoftDeleteModel


class SkillLevel(models.IntegerChoices):
    NOTIONS = 1, _("Notions")
    ASSISTED = 2, _("Autonome avec aide")
    AUTONOMOUS = 3, _("Autonome")
    EXPERT = 4, _("Expert / formateur")


LEVEL_VALIDATORS = [MinValueValidator(1), MaxValueValidator(4)]


class Skill(BaseModel, SoftDeleteModel):
    """Compétence du référentiel (hydraulique, soudure, variateurs…), rattachée à un métier."""

    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.PROTECT,
        related_name="skills",
    )
    trade = models.ForeignKey(
        "people.Trade",
        verbose_name=_("métier"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="skills",
    )
    code = models.CharField(_("code"), max_length=20)
    name = models.CharField(_("nom"), max_length=150)
    is_critical = models.BooleanField(_("critique"), default=False)

    class Meta:
        verbose_name = _("compétence")
        verbose_name_plural = _("compétences")
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(
                Upper("code"),
                "organisation",
                condition=Q(deleted_at__isnull=True),
                name="people_skill_code_uniq",
            )
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"


class EmployeeSkill(BaseModel):
    """Niveau d'une personne sur une compétence (un seul, daté, avec son évaluateur)."""

    employee = models.ForeignKey(
        "people.Employee",
        verbose_name=_("personne"),
        on_delete=models.CASCADE,
        related_name="skills",
    )
    skill = models.ForeignKey(
        Skill, verbose_name=_("compétence"), on_delete=models.PROTECT, related_name="levels"
    )
    level = models.PositiveSmallIntegerField(
        _("niveau"), choices=SkillLevel.choices, validators=LEVEL_VALIDATORS
    )
    assessed_on = models.DateField(_("évalué le"))
    assessed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("évalué par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        verbose_name = _("niveau de compétence")
        verbose_name_plural = _("niveaux de compétence")
        ordering = ["skill__code"]
        permissions = [("manage_team_skill", _("Évaluer les compétences de son équipe"))]
        constraints = [
            models.UniqueConstraint(fields=["employee", "skill"], name="people_employeeskill_uniq"),
            models.CheckConstraint(
                condition=Q(level__gte=1) & Q(level__lte=4), name="people_employeeskill_level"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.employee_id} · {self.skill_id} · {self.level}"


class TargetSkillLevel(BaseModel):
    """Niveau visé pour une fonction : l'écart devient un besoin de formation."""

    job_title = models.ForeignKey(
        "people.JobTitle",
        verbose_name=_("fonction"),
        on_delete=models.CASCADE,
        related_name="target_skills",
    )
    skill = models.ForeignKey(
        Skill, verbose_name=_("compétence"), on_delete=models.CASCADE, related_name="targets"
    )
    target_level = models.PositiveSmallIntegerField(
        _("niveau cible"), choices=SkillLevel.choices, validators=LEVEL_VALIDATORS
    )

    class Meta:
        verbose_name = _("niveau cible")
        verbose_name_plural = _("niveaux cibles")
        ordering = ["skill__code"]
        constraints = [
            models.UniqueConstraint(fields=["job_title", "skill"], name="people_targetskill_uniq")
        ]

    def __str__(self) -> str:
        return f"{self.job_title_id} · {self.skill_id} · {self.target_level}"


class QualificationLevel(models.TextChoices):
    TRAINED = "TRAINED", _("Formé")
    AUTHORIZED = "AUTHORIZED", _("Autorisé")


class MachineQualification(BaseModel):
    """Personne formée ou autorisée à intervenir sur une machine (SPEC 9.4)."""

    employee = models.ForeignKey(
        "people.Employee",
        verbose_name=_("personne"),
        on_delete=models.CASCADE,
        related_name="machine_qualifications",
    )
    asset = models.ForeignKey(
        "assets.Asset",
        verbose_name=_("machine"),
        on_delete=models.CASCADE,
        related_name="qualifications",
    )
    level = models.CharField(_("niveau"), max_length=10, choices=QualificationLevel.choices)
    trained_on = models.DateField(_("formé le"))
    authorized_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("autorisé par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    valid_until = models.DateField(_("valable jusqu'au"), null=True, blank=True)

    class Meta:
        verbose_name = _("formation machine")
        verbose_name_plural = _("formations machine")
        ordering = ["asset__code"]
        permissions = [
            ("manage_team_qualification", _("Gérer les formations machine de son équipe"))
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["employee", "asset"], name="people_machinequalification_uniq"
            )
        ]

    def __str__(self) -> str:
        return f"{self.employee_id} · {self.asset_id} · {self.level}"
