from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel
from apps.people.models.rates import RateBasis


class TaskResultType(models.TextChoices):
    CHECK = "CHECK", _("Contrôle (OK/NOK)")
    MEASURE = "MEASURE", _("Mesure")
    TEXT = "TEXT", _("Observation")


class TaskResult(models.TextChoices):
    OK = "OK", _("OK")
    NOK = "NOK", _("NOK")
    NA = "NA", _("Sans objet")


class WorkOrderTask(BaseModel):
    """Ligne de la checklist d'un OT (SPEC 6) : résultat OK, NOK ou valeur mesurée."""

    work_order = models.ForeignKey(
        "work.WorkOrder", verbose_name=_("OT"), on_delete=models.CASCADE, related_name="tasks"
    )
    sequence = models.PositiveIntegerField(_("ordre"))
    description = models.TextField(_("description"))
    # Lot 16.2 : machine de l'arrêt quand l'OT vient d'une route d'inspection.
    asset = models.ForeignKey(
        "assets.Asset",
        verbose_name=_("machine"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    result_type = models.CharField(
        _("type de résultat"),
        max_length=10,
        choices=TaskResultType.choices,
        default=TaskResultType.CHECK,
    )
    unit = models.ForeignKey(
        "core.UnitOfMeasure",
        verbose_name=_("unité"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    expected_min = models.DecimalField(
        _("minimum attendu"), max_digits=14, decimal_places=4, null=True, blank=True
    )
    expected_max = models.DecimalField(
        _("maximum attendu"), max_digits=14, decimal_places=4, null=True, blank=True
    )
    result = models.CharField(_("résultat"), max_length=5, choices=TaskResult.choices, blank=True)
    measured_value = models.DecimalField(
        _("valeur mesurée"), max_digits=14, decimal_places=4, null=True, blank=True
    )
    comment = models.TextField(_("commentaire"), blank=True)
    done_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("fait par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    done_at = models.DateTimeField(_("fait le"), null=True, blank=True)

    class Meta:
        verbose_name = _("tâche d'OT")
        verbose_name_plural = _("tâches d'OT")
        ordering = ["sequence"]

    def __str__(self) -> str:
        return f"{self.sequence}. {self.description[:60]}"

    @property
    def is_out_of_range(self) -> bool:
        value = self.measured_value
        if value is None:
            return False
        too_low = self.expected_min is not None and value < self.expected_min
        too_high = self.expected_max is not None and value > self.expected_max
        return too_low or too_high


class CheckResult(models.TextChoices):
    OK = "OK", _("Conforme")
    WARNING = "WARNING", _("Avertissement")
    OVERRIDDEN = "OVERRIDDEN", _("Forcé")


class WorkOrderRequiredSkill(BaseModel):
    """Compétence exigée par un OT, avec son niveau minimum (lot 14.2)."""

    work_order = models.ForeignKey(
        "work.WorkOrder",
        verbose_name=_("OT"),
        on_delete=models.CASCADE,
        related_name="required_skills",
    )
    skill = models.ForeignKey(
        "people.Skill", verbose_name=_("compétence"), on_delete=models.PROTECT, related_name="+"
    )
    min_level = models.PositiveSmallIntegerField(_("niveau minimum"))

    class Meta:
        verbose_name = _("compétence requise")
        verbose_name_plural = _("compétences requises")
        constraints = [
            models.UniqueConstraint(fields=["work_order", "skill"], name="work_requiredskill_uniq"),
            models.CheckConstraint(
                condition=models.Q(min_level__gte=1) & models.Q(min_level__lte=4),
                name="work_requiredskill_level",
            ),
        ]


class WorkOrderAssignment(BaseModel):
    """Main d'œuvre prévue (SPEC 6) : métier, intervenant (vide tant que non affecté), heures."""

    work_order = models.ForeignKey(
        "work.WorkOrder",
        verbose_name=_("OT"),
        on_delete=models.CASCADE,
        related_name="assignments",
    )
    trade = models.ForeignKey(
        "people.Trade", verbose_name=_("métier"), on_delete=models.PROTECT, related_name="+"
    )
    employee = models.ForeignKey(
        "people.Employee",
        verbose_name=_("intervenant"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="work_assignments",
    )
    planned_hours = models.DecimalField(_("heures prévues"), max_digits=7, decimal_places=2)
    headcount = models.PositiveSmallIntegerField(_("effectif"), default=1)
    scheduled_start = models.DateTimeField(_("début du créneau"), null=True, blank=True)
    scheduled_end = models.DateTimeField(_("fin du créneau"), null=True, blank=True)
    # Règle 15 : intervenant absent sur le créneau (marque effacée quand il change).
    to_reassign = models.BooleanField(_("à réaffecter"), default=False)
    to_reassign_reason = models.CharField(_("motif"), max_length=200, blank=True)
    # Règle 13 (lot 14.2) : contrôle des exigences de l'OT à l'affectation, forçage historisé.
    checks = models.JSONField(_("manques constatés"), default=list, blank=True)
    check_result = models.CharField(
        _("contrôle"), max_length=10, choices=CheckResult.choices, default=CheckResult.OK
    )
    override_reason = models.TextField(_("motif du forçage"), blank=True)
    overridden_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("forcé par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        verbose_name = _("main d'œuvre prévue")
        verbose_name_plural = _("main d'œuvre prévue")
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.work_order_id} · {self.trade_id} · {self.planned_hours} h"


class TimeOrigin(models.TextChoices):
    MANUAL = "MANUAL", _("Saisie")
    TIMER = "TIMER", _("Chronomètre")


class TimeEntry(BaseModel):
    """Main d'œuvre réelle (SPEC 9.10) : un pointage, valorisé au taux individuel du jour, sinon
    au coût standard du métier (E56).
    Sans `ended_at`, c'est un chronomètre en cours (un seul par personne)."""

    work_order = models.ForeignKey(
        "work.WorkOrder",
        verbose_name=_("OT"),
        on_delete=models.CASCADE,
        related_name="time_entries",
    )
    employee = models.ForeignKey(
        "people.Employee",
        verbose_name=_("personne"),
        on_delete=models.PROTECT,
        related_name="time_entries",
    )
    started_at = models.DateTimeField(_("début"))
    ended_at = models.DateTimeField(_("fin"), null=True, blank=True)
    hours = models.DecimalField(_("heures"), max_digits=7, decimal_places=2, null=True, blank=True)
    hourly_rate = models.DecimalField(
        _("coût horaire appliqué"), max_digits=14, decimal_places=3, null=True, blank=True
    )
    rate_basis = models.CharField(
        _("base du taux"), max_length=10, choices=RateBasis.choices, default=RateBasis.NONE
    )
    cost = models.DecimalField(_("coût"), max_digits=14, decimal_places=3, null=True, blank=True)
    origin = models.CharField(
        _("origine"), max_length=10, choices=TimeOrigin.choices, default=TimeOrigin.MANUAL
    )
    comment = models.CharField(_("commentaire"), max_length=200, blank=True)

    class Meta:
        verbose_name = _("pointage")
        verbose_name_plural = _("pointages")
        ordering = ["-started_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["employee"],
                condition=models.Q(ended_at__isnull=True),
                name="work_one_running_timer_per_employee",
            )
        ]

    def __str__(self) -> str:
        return f"{self.employee_id} · {self.started_at:%Y-%m-%d} · {self.hours} h"

    @property
    def is_running(self) -> bool:
        return self.ended_at is None


def _amount(label):
    return models.DecimalField(label, max_digits=14, decimal_places=3, null=True, blank=True)


class WorkOrderPart(BaseModel):
    """Pièce prévue et utilisée sur un OT. Article stocké : quantité utilisée et coût viennent des
    sorties et retours du magasin (règle 8, E36) ; sinon quantité déclarée au coût de référence
    (Q4, E32)."""

    work_order = models.ForeignKey(
        "work.WorkOrder", verbose_name=_("OT"), on_delete=models.CASCADE, related_name="parts"
    )
    item = models.ForeignKey(
        "inventory.Item",
        verbose_name=_("article"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="work_order_parts",
    )
    description = models.CharField(_("désignation"), max_length=250, blank=True)
    warehouse = models.ForeignKey(
        "inventory.Warehouse",
        verbose_name=_("magasin"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="work_order_parts",
    )
    quantity_planned = models.DecimalField(
        _("quantité prévue"), max_digits=12, decimal_places=3, default=0
    )
    quantity_used = models.DecimalField(
        _("quantité utilisée"), max_digits=12, decimal_places=3, default=0
    )
    unit_cost = _amount(_("coût unitaire"))
    cost = _amount(_("coût"))

    class Meta:
        verbose_name = _("pièce d'OT")
        verbose_name_plural = _("pièces d'OT")
        ordering = ["created_at"]

    def __str__(self) -> str:
        return self.item.name if self.item_id else self.description


class WorkOrderTool(BaseModel):
    work_order = models.ForeignKey(
        "work.WorkOrder", verbose_name=_("OT"), on_delete=models.CASCADE, related_name="tools"
    )
    tool = models.ForeignKey(
        "core.LookupValue",
        verbose_name=_("outil"),
        on_delete=models.PROTECT,
        related_name="+",
        limit_choices_to={"domain": "tool"},
    )
    quantity = models.PositiveSmallIntegerField(_("quantité"), default=1)

    class Meta:
        verbose_name = _("outillage d'OT")
        verbose_name_plural = _("outillage d'OT")
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.tool_id} × {self.quantity}"


class WorkOrderService(BaseModel):
    """Sous-traitance d'un OT : prestataire, coût estimé et réel."""

    work_order = models.ForeignKey(
        "work.WorkOrder", verbose_name=_("OT"), on_delete=models.CASCADE, related_name="services"
    )
    company = models.ForeignKey(
        "core.Company", verbose_name=_("prestataire"), on_delete=models.PROTECT, related_name="+"
    )
    description = models.TextField(_("prestation"))
    estimated_cost = _amount(_("coût estimé"))
    actual_cost = _amount(_("coût réel"))

    class Meta:
        verbose_name = _("sous-traitance d'OT")
        verbose_name_plural = _("sous-traitances d'OT")
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.company_id} · {self.description[:40]}"
