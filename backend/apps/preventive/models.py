"""Maintenance préventive (lot 16.1, SPEC 7) : gammes, plans préventifs et déclencheurs.

Une gamme décrit le travail (tâches, kit de pièces, compétences) ; un plan l'applique à une
machine ou un emplacement selon un ou plusieurs déclencheurs (calendrier ou compteur). Les OT
générés portent `pm_plan` et `pm_due_date` (unicité : anti-doublon)."""

from django.db import models
from django.db.models import Q
from django.db.models.functions import Upper
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel, SoftDeleteModel


class JobPlanStatus(models.TextChoices):
    DRAFT = "DRAFT", _("Brouillon")
    ACTIVE = "ACTIVE", _("Active")
    OBSOLETE = "OBSOLETE", _("Obsolète")


class JobPlan(BaseModel, SoftDeleteModel):
    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.PROTECT,
        related_name="job_plans",
    )
    code = models.CharField(_("code"), max_length=30)
    name = models.CharField(_("nom"), max_length=200)
    description = models.TextField(_("description"), blank=True)
    asset_class = models.ForeignKey(
        "assets.AssetClass",
        verbose_name=_("famille de machines"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="job_plans",
    )
    estimated_hours = models.DecimalField(
        _("durée estimée (h)"), max_digits=7, decimal_places=2, default=0
    )
    safety_instructions = models.TextField(_("consignes de sécurité"), blank=True)
    requires_loto = models.BooleanField(_("consignation requise"), default=False)
    status = models.CharField(
        _("statut"), max_length=10, choices=JobPlanStatus.choices, default=JobPlanStatus.DRAFT
    )

    class Meta:
        verbose_name = _("gamme")
        verbose_name_plural = _("gammes")
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(
                Upper("code"),
                "organisation",
                condition=Q(deleted_at__isnull=True),
                name="preventive_jobplan_code_uniq",
            )
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"


class JobPlanTask(BaseModel):
    job_plan = models.ForeignKey(
        JobPlan, verbose_name=_("gamme"), on_delete=models.CASCADE, related_name="tasks"
    )
    sequence = models.PositiveIntegerField(_("ordre"))
    description = models.TextField(_("description"))
    duration_hours = models.DecimalField(_("durée (h)"), max_digits=6, decimal_places=2, default=0)
    trade = models.ForeignKey(
        "people.Trade",
        verbose_name=_("métier"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    headcount = models.PositiveSmallIntegerField(_("effectif"), default=1)
    result_type = models.CharField(_("type de résultat"), max_length=10, default="CHECK")
    unit = models.ForeignKey(
        "core.UnitOfMeasure",
        verbose_name=_("unité"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    expected_min = models.DecimalField(
        _("minimum"), max_digits=12, decimal_places=3, null=True, blank=True
    )
    expected_max = models.DecimalField(
        _("maximum"), max_digits=12, decimal_places=3, null=True, blank=True
    )
    # Bloc 3.2 (E58) : outillage et priorité de l'action.
    tool = models.ForeignKey(
        "core.LookupValue",
        verbose_name=_("outillage"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        limit_choices_to={"domain": "tool"},
    )
    priority = models.PositiveSmallIntegerField(_("priorité"), null=True, blank=True)

    class Meta:
        verbose_name = _("tâche de gamme")
        verbose_name_plural = _("tâches de gamme")
        ordering = ["sequence"]


class JobPlanPart(BaseModel):
    """Kit de pièces : réservé à la génération de l'OT."""

    job_plan = models.ForeignKey(
        JobPlan, verbose_name=_("gamme"), on_delete=models.CASCADE, related_name="parts"
    )
    item = models.ForeignKey(
        "inventory.Item", verbose_name=_("article"), on_delete=models.PROTECT, related_name="+"
    )
    quantity = models.DecimalField(_("quantité"), max_digits=12, decimal_places=3)

    class Meta:
        verbose_name = _("pièce du kit")
        verbose_name_plural = _("kit de pièces")
        constraints = [
            models.UniqueConstraint(fields=["job_plan", "item"], name="preventive_kit_item_uniq")
        ]


class JobPlanSkill(BaseModel):
    job_plan = models.ForeignKey(
        JobPlan, verbose_name=_("gamme"), on_delete=models.CASCADE, related_name="skills"
    )
    skill = models.ForeignKey(
        "people.Skill", verbose_name=_("compétence"), on_delete=models.PROTECT, related_name="+"
    )
    min_level = models.PositiveSmallIntegerField(_("niveau minimum"))

    class Meta:
        verbose_name = _("compétence requise")
        verbose_name_plural = _("compétences requises")
        constraints = [
            models.UniqueConstraint(fields=["job_plan", "skill"], name="preventive_skill_uniq")
        ]


class InspectionRoute(BaseModel, SoftDeleteModel):
    """Route d'inspection (lot 16.2) : machines visitées dans l'ordre, dans une zone du site."""

    site = models.ForeignKey(
        "core.Site",
        verbose_name=_("site"),
        on_delete=models.PROTECT,
        related_name="inspection_routes",
    )
    code = models.CharField(_("code"), max_length=30)
    name = models.CharField(_("nom"), max_length=200)
    description = models.TextField(_("description"), blank=True)
    location = models.ForeignKey(
        "locations.Location",
        verbose_name=_("zone"),
        on_delete=models.PROTECT,
        related_name="inspection_routes",
    )

    class Meta:
        verbose_name = _("route d'inspection")
        verbose_name_plural = _("routes d'inspection")
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(
                Upper("code"),
                "site",
                condition=Q(deleted_at__isnull=True),
                name="preventive_route_code_uniq",
            )
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"


class RouteStop(BaseModel):
    route = models.ForeignKey(
        InspectionRoute, verbose_name=_("route"), on_delete=models.CASCADE, related_name="stops"
    )
    sequence = models.PositiveIntegerField(_("ordre"))
    asset = models.ForeignKey(
        "assets.Asset",
        verbose_name=_("machine"),
        on_delete=models.PROTECT,
        related_name="route_stops",
    )
    instructions = models.TextField(_("consigne"), blank=True)

    class Meta:
        verbose_name = _("arrêt")
        verbose_name_plural = _("arrêts")
        ordering = ["sequence"]
        constraints = [
            models.UniqueConstraint(fields=["route", "sequence"], name="preventive_stop_seq_uniq")
        ]


class PMPlanStatus(models.TextChoices):
    ACTIVE = "ACTIVE", _("Actif")
    SUSPENDED = "SUSPENDED", _("Suspendu")


class PMPlan(BaseModel, SoftDeleteModel):
    """Plan préventif : une gamme appliquée à une cible selon des déclencheurs."""

    site = models.ForeignKey(
        "core.Site", verbose_name=_("site"), on_delete=models.PROTECT, related_name="pm_plans"
    )
    code = models.CharField(_("code"), max_length=30)
    name = models.CharField(_("nom"), max_length=200)
    job_plan = models.ForeignKey(
        JobPlan, verbose_name=_("gamme"), on_delete=models.PROTECT, related_name="pm_plans"
    )
    asset = models.ForeignKey(
        "assets.Asset",
        verbose_name=_("machine"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="pm_plans",
    )
    location = models.ForeignKey(
        "locations.Location",
        verbose_name=_("emplacement"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="pm_plans",
    )
    route = models.ForeignKey(
        InspectionRoute,
        verbose_name=_("route"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="pm_plans",
    )
    wo_type = models.ForeignKey(
        "core.LookupValue",
        verbose_name=_("type d'OT"),
        on_delete=models.PROTECT,
        related_name="+",
    )
    priority = models.PositiveSmallIntegerField(_("priorité"), default=3)
    team = models.ForeignKey(
        "people.Team",
        verbose_name=_("équipe"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="pm_plans",
    )
    lead_time_days = models.PositiveSmallIntegerField(_("anticipation (jours)"), default=7)
    skip_if_open = models.BooleanField(
        _("pas de nouvel OT si le précédent est ouvert"), default=True
    )
    status = models.CharField(
        _("statut"), max_length=10, choices=PMPlanStatus.choices, default=PMPlanStatus.ACTIVE
    )
    last_completed_on = models.DateField(_("dernière réalisation"), null=True, blank=True)
    next_due_date = models.DateField(_("prochaine échéance"), null=True, blank=True)
    # Bloc 3.2 (E58) : marge avant l'échéance (fenêtre d'opportunité), saisie par l'utilisateur ;
    # vide = pas de fenêtre. En jours (calendrier) ou dans l'unité du compteur.
    opportunity_days = models.PositiveSmallIntegerField(
        _("marge avant échéance (jours)"), null=True, blank=True
    )
    opportunity_meter = models.DecimalField(
        _("marge avant échéance (compteur)"), max_digits=14, decimal_places=1, null=True, blank=True
    )

    class Meta:
        verbose_name = _("plan préventif")
        verbose_name_plural = _("plans préventifs")
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(
                Upper("code"),
                "site",
                condition=Q(deleted_at__isnull=True),
                name="preventive_pmplan_code_uniq",
            ),
            models.CheckConstraint(
                condition=(
                    Q(asset__isnull=False) & Q(location__isnull=True) & Q(route__isnull=True)
                )
                | (Q(asset__isnull=True) & Q(location__isnull=False) & Q(route__isnull=True))
                | (Q(asset__isnull=True) & Q(location__isnull=True) & Q(route__isnull=False)),
                name="preventive_pmplan_one_target",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"


class TriggerType(models.TextChoices):
    TIME = "TIME", _("Calendrier")
    METER = "METER", _("Compteur")
    CONDITION = "CONDITION", _("Condition")  # lot 27.2 : alerte d'un point de mesure


class ConditionLevel(models.TextChoices):
    WARNING = "WARNING", _("Alerte")
    ALARM = "ALARM", _("Alarme")


class IntervalUnit(models.TextChoices):
    DAY = "DAY", _("Jours")
    WEEK = "WEEK", _("Semaines")
    MONTH = "MONTH", _("Mois")
    YEAR = "YEAR", _("Ans")


class ScheduleMode(models.TextChoices):
    FIXED = "FIXED", _("Date fixe")
    FLOATING = "FLOATING", _("Depuis la dernière réalisation")


class PMTrigger(BaseModel):
    pm_plan = models.ForeignKey(
        PMPlan, verbose_name=_("plan"), on_delete=models.CASCADE, related_name="triggers"
    )
    trigger_type = models.CharField(_("type"), max_length=10, choices=TriggerType.choices)
    interval_value = models.PositiveIntegerField(_("intervalle"), null=True, blank=True)
    interval_unit = models.CharField(
        _("unité"), max_length=5, choices=IntervalUnit.choices, blank=True
    )
    schedule_mode = models.CharField(
        _("mode"), max_length=8, choices=ScheduleMode.choices, default=ScheduleMode.FIXED
    )
    anchor_date = models.DateField(_("date de départ"), null=True, blank=True)
    meter = models.ForeignKey(
        "assets.Meter",
        verbose_name=_("compteur"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="pm_triggers",
    )
    meter_interval = models.DecimalField(
        _("tous les (compteur)"), max_digits=14, decimal_places=1, null=True, blank=True
    )
    last_meter_value = models.DecimalField(
        _("valeur au réarmement"), max_digits=14, decimal_places=1, null=True, blank=True
    )
    # Préventif conditionnel (lot 27.2, E82) : une alerte du point atteint le niveau.
    measurement_point = models.ForeignKey(
        "monitoring.MeasurementPoint",
        verbose_name=_("point de mesure"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="pm_triggers",
    )
    condition_level = models.CharField(
        _("niveau"), max_length=8, choices=ConditionLevel.choices, blank=True
    )

    class Meta:
        verbose_name = _("déclencheur")
        verbose_name_plural = _("déclencheurs")
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(trigger_type="TIME")
                    & Q(interval_value__isnull=False)
                    & Q(anchor_date__isnull=False)
                )
                | (Q(trigger_type="METER") & Q(meter__isnull=False) & Q(meter_interval__gt=0))
                | (
                    Q(trigger_type="CONDITION")
                    & Q(measurement_point__isnull=False)
                    & ~Q(condition_level="")
                ),
                name="preventive_trigger_complete",
            )
        ]


class TemplatePmPlan(BaseModel):
    """Plan préventif d'un modèle de machine (lot 16.2) : recopié sur chaque machine créée
    depuis le modèle. Un déclencheur à plat : calendrier ou heures de marche."""

    template = models.ForeignKey(
        "assets.MachineTemplate",
        verbose_name=_("modèle"),
        on_delete=models.CASCADE,
        related_name="pm_plans",
    )
    job_plan = models.ForeignKey(
        JobPlan, verbose_name=_("gamme"), on_delete=models.PROTECT, related_name="template_plans"
    )
    wo_type = models.ForeignKey(
        "core.LookupValue",
        verbose_name=_("type d'OT"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    trigger_type = models.CharField(_("type"), max_length=10, choices=TriggerType.choices)
    interval_value = models.PositiveIntegerField(_("intervalle"), null=True, blank=True)
    interval_unit = models.CharField(
        _("unité"), max_length=5, choices=IntervalUnit.choices, blank=True
    )
    meter_interval = models.DecimalField(
        _("toutes les (heures)"), max_digits=14, decimal_places=1, null=True, blank=True
    )
    lead_time_days = models.PositiveSmallIntegerField(_("anticipation (jours)"), default=7)

    class Meta:
        verbose_name = _("plan préventif du modèle")
        verbose_name_plural = _("plans préventifs du modèle")
        ordering = ["created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(trigger_type="TIME") & Q(interval_value__isnull=False) & ~Q(interval_unit="")
                )
                | (Q(trigger_type="METER") & Q(meter_interval__gt=0)),
                name="preventive_template_plan_complete",
            )
        ]


__all__ = [
    "TemplatePmPlan",
    "InspectionRoute",
    "RouteStop",
    "IntervalUnit",
    "JobPlan",
    "JobPlanPart",
    "JobPlanSkill",
    "JobPlanStatus",
    "JobPlanTask",
    "PMPlan",
    "PMPlanStatus",
    "PMTrigger",
    "ScheduleMode",
    "TriggerType",
]


class PMOpportunity(BaseModel):
    """Bloc 3.2 (E58) : échéance préventive réalisée pendant un OT correctif (fenêtre
    d'opportunité). Acceptée, elle compte comme traitée (pas de second OT pour l'échéance) ;
    appliquée à la clôture du correctif (ancrage gardé ou recalé)."""

    work_order = models.ForeignKey(
        "work.WorkOrder",
        verbose_name=_("OT correctif"),
        on_delete=models.CASCADE,
        related_name="pm_opportunities",
    )
    pm_plan = models.ForeignKey(
        PMPlan, verbose_name=_("plan"), on_delete=models.CASCADE, related_name="opportunities"
    )
    due_date = models.DateField(_("échéance"))
    keep_anchor = models.BooleanField(_("ancrage gardé"), default=True)
    accepted_at = models.DateTimeField(_("acceptée le"), auto_now_add=True)
    applied_at = models.DateTimeField(_("appliquée le"), null=True, blank=True)

    class Meta:
        verbose_name = _("opportunité préventive")
        verbose_name_plural = _("opportunités préventives")
        constraints = [
            models.UniqueConstraint(
                fields=["pm_plan", "due_date"], name="preventive_opportunity_due_uniq"
            )
        ]
