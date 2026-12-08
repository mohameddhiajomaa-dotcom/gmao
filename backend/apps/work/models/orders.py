from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel, SoftDeleteModel, VersionedModel

from .workflow import BaseState, WorkOrderStatus


def _cost(label, *, default=None):
    if default is None:
        return models.DecimalField(label, max_digits=14, decimal_places=3, null=True, blank=True)
    return models.DecimalField(label, max_digits=14, decimal_places=3, default=default)


class WorkOrder(BaseModel, SoftDeleteModel, VersionedModel):
    """Ordre de travail (SPEC 6) : cible, priorité, workflow, ressources, temps d'arrêt, coûts."""

    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.PROTECT,
        related_name="work_orders",
    )
    site = models.ForeignKey(
        "core.Site", verbose_name=_("site"), on_delete=models.PROTECT, related_name="work_orders"
    )
    code = models.CharField(_("code"), max_length=30)
    title = models.CharField(_("titre"), max_length=200)
    description = models.TextField(_("description"), blank=True)
    wo_type = models.ForeignKey(
        "core.LookupValue",
        verbose_name=_("type"),
        on_delete=models.PROTECT,
        related_name="+",
        limit_choices_to={"domain": "wo_type"},
    )
    priority = models.PositiveSmallIntegerField(
        _("priorité"), default=3, validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    asset = models.ForeignKey(
        "assets.Asset",
        verbose_name=_("machine ou composant"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="work_orders",
    )
    location = models.ForeignKey(
        "locations.Location",
        verbose_name=_("emplacement"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="work_orders",
    )
    parent = models.ForeignKey(
        "self",
        verbose_name=_("OT parent"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="children",
    )
    status = models.ForeignKey(
        WorkOrderStatus,
        verbose_name=_("statut"),
        on_delete=models.PROTECT,
        related_name="work_orders",
    )
    base_state = models.CharField(
        _("état système"), max_length=20, choices=BaseState.choices, db_index=True
    )
    team = models.ForeignKey(
        "people.Team",
        verbose_name=_("équipe"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="work_orders",
    )
    lead_employee = models.ForeignKey(
        "people.Employee",
        verbose_name=_("responsable de l'intervention"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="led_work_orders",
    )
    planned_start = models.DateTimeField(_("début prévu"), null=True, blank=True)
    planned_end = models.DateTimeField(_("fin prévue"), null=True, blank=True)
    due_date = models.DateTimeField(_("échéance"), null=True, blank=True)
    estimated_hours = models.DecimalField(
        _("heures estimées"), max_digits=7, decimal_places=2, null=True, blank=True
    )
    actual_start = models.DateTimeField(_("début réel"), null=True, blank=True)
    actual_end = models.DateTimeField(_("fin réelle"), null=True, blank=True)
    production_stopped = models.BooleanField(_("arrêt de production"), default=False)
    # Bloc 1 : symptôme repris de la DI ; défaillance « à classer » avec le constat du technicien.
    symptom = models.ForeignKey(
        "core.LookupValue",
        verbose_name=_("symptôme"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    failure_to_classify = models.BooleanField(_("défaillance à classer"), default=False)
    failure_observed = models.TextField(_("constat du technicien"), blank=True)
    downtime_start = models.DateTimeField(_("début de l'arrêt"), null=True, blank=True)
    downtime_end = models.DateTimeField(_("fin de l'arrêt"), null=True, blank=True)
    estimated_cost = _cost(_("coût prévu"))
    labor_cost = _cost(_("coût de main d'œuvre"), default=0)
    parts_cost = _cost(_("coût des pièces"), default=0)
    service_cost = _cost(_("coût de sous-traitance"), default=0)
    total_cost = _cost(_("coût total"), default=0)
    production_loss = _cost(_("perte de production"))
    labor_cost_incomplete = models.BooleanField(_("coût de main d'œuvre incomplet"), default=False)
    # Sécurité de l'intervention (lot 6.2).
    requires_loto = models.BooleanField(_("consignation exigée"), default=False)
    requires_permit = models.BooleanField(_("permis de travail exigé"), default=False)
    # Bloc 3.3 (E59) : centre de coût de la machine, recopié à la création (imputation).
    cost_center = models.ForeignKey(
        "core.CostCenter",
        verbose_name=_("centre de coût"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="work_orders",
    )
    # Bloc 3.1 (E57) : sécurité recopiée de la fiche machine à la création.
    safety_from_machine = models.BooleanField(_("sécurité reprise de la machine"), default=False)
    ppe = models.ManyToManyField(
        "core.LookupValue",
        verbose_name=_("EPI requis"),
        blank=True,
        related_name="+",
        limit_choices_to={"domain": "ppe"},
    )
    # Exigences (lot 14.2, règle 13) : habilitations, formation sur la machine.
    required_certifications = models.ManyToManyField(
        "people.CertificationType",
        verbose_name=_("habilitations requises"),
        blank=True,
        related_name="+",
    )
    requires_machine_qualification = models.BooleanField(
        _("formation machine requise"), default=False
    )
    # Préventif (lot 16.1) : plan d'origine et échéance (anti-doublon).
    pm_plan = models.ForeignKey(
        "preventive.PMPlan",
        verbose_name=_("plan préventif"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="work_orders",
    )
    pm_due_date = models.DateField(_("échéance préventive"), null=True, blank=True)
    # Clôture (lot 6.2) : codes de défaillance, composant défaillant, rapport, signature.
    failure_class = models.ForeignKey(
        "work.FailureCode",
        verbose_name=_("classe de défaillance"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    failure_problem = models.ForeignKey(
        "work.FailureCode",
        verbose_name=_("problème"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    failure_cause = models.ForeignKey(
        "work.FailureCode",
        verbose_name=_("cause"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    failure_remedy = models.ForeignKey(
        "work.FailureCode",
        verbose_name=_("remède"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    failed_component = models.ForeignKey(
        "assets.Asset",
        verbose_name=_("composant défaillant"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="failed_in_work_orders",
    )
    completion_report = models.TextField(_("rapport d'intervention"), blank=True)
    signed_by_name = models.CharField(_("signé par"), max_length=150, blank=True)
    signed_at = models.DateTimeField(_("signé le"), null=True, blank=True)
    signature_document = models.ForeignKey(
        "core.Document",
        verbose_name=_("signature"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        verbose_name = _("ordre de travail")
        verbose_name_plural = _("ordres de travail")
        ordering = ["-created_at"]
        permissions = [
            ("approve_workorder", _("Approuver un OT")),
            ("plan_workorder", _("Planifier un OT")),
            ("execute_workorder", _("Exécuter un OT")),
            ("execute_own_workorder", _("Exécuter ses OT")),
            ("execute_team_workorder", _("Exécuter les OT de son équipe")),
            ("close_workorder", _("Clôturer un OT")),
            ("cancel_workorder", _("Annuler un OT")),
            ("view_labor_cost", _("Voir les coûts de main-d'œuvre")),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["organisation", "code"],
                condition=Q(deleted_at__isnull=True),
                name="work_order_code_uniq_alive",
            ),
            models.CheckConstraint(
                condition=Q(priority__gte=1) & Q(priority__lte=5), name="work_order_priority_1_5"
            ),
            # Lot 16.1 : un seul OT par plan préventif et par échéance.
            models.UniqueConstraint(
                fields=["pm_plan", "pm_due_date"],
                condition=Q(pm_plan__isnull=False, deleted_at__isnull=True),
                name="work_order_pm_due_uniq",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.title}"

    @property
    def is_locked(self) -> bool:
        return self.base_state in {BaseState.CLOSED, BaseState.CANCELLED}

    @property
    def downtime_hours(self):
        if self.downtime_start is None or self.downtime_end is None:
            return None
        return (self.downtime_end - self.downtime_start).total_seconds() / 3600


class WorkOrderStatusHistory(models.Model):
    """Chaque changement de statut (SPEC 6) : de, vers, qui, quand, commentaire. Immuable."""

    id = models.BigAutoField(primary_key=True)
    work_order = models.ForeignKey(
        WorkOrder,
        verbose_name=_("OT"),
        on_delete=models.CASCADE,
        related_name="status_history",
    )
    from_status = models.ForeignKey(
        WorkOrderStatus,
        verbose_name=_("de"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    to_status = models.ForeignKey(
        WorkOrderStatus, verbose_name=_("vers"), on_delete=models.PROTECT, related_name="+"
    )
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    changed_at = models.DateTimeField(_("le"), auto_now_add=True, db_index=True)
    comment = models.TextField(_("commentaire"), blank=True)

    class Meta:
        verbose_name = _("historique de statut d'OT")
        verbose_name_plural = _("historique des statuts d'OT")
        ordering = ["changed_at", "id"]
        default_permissions = ("view",)

    def __str__(self) -> str:
        return f"{self.work_order_id} → {self.to_status_id}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("L'historique des statuts est immuable.")
        super().save(*args, **kwargs)


class WorkOrderScheduleChange(models.Model):
    """Déplacement du planning confirmé (bloc 6.2, E61) : préventif sorti de sa semaine
    d'échéance ou OT passé d'une équipe à une autre. Immuable."""

    id = models.BigAutoField(primary_key=True)
    work_order = models.ForeignKey(
        WorkOrder,
        verbose_name=_("OT"),
        on_delete=models.CASCADE,
        related_name="schedule_changes",
    )
    assignment = models.ForeignKey(
        "work.WorkOrderAssignment",
        verbose_name=_("affectation"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    from_employee = models.ForeignKey(
        "people.Employee",
        verbose_name=_("personne avant"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    to_employee = models.ForeignKey(
        "people.Employee",
        verbose_name=_("personne après"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    from_team = models.ForeignKey(
        "people.Team",
        verbose_name=_("équipe avant"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    to_team = models.ForeignKey(
        "people.Team",
        verbose_name=_("équipe après"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    from_start = models.DateTimeField(_("début avant"), null=True, blank=True)
    from_end = models.DateTimeField(_("fin avant"), null=True, blank=True)
    to_start = models.DateTimeField(_("début après"), null=True, blank=True)
    to_end = models.DateTimeField(_("fin après"), null=True, blank=True)
    due_date = models.DateField(_("échéance préventive"), null=True, blank=True)
    out_of_week = models.BooleanField(_("hors semaine d'échéance"), default=False)
    team_changed = models.BooleanField(_("changement d'équipe"), default=False)
    reason = models.TextField(_("motif"), blank=True)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    changed_at = models.DateTimeField(_("le"), auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = _("déplacement du planning")
        verbose_name_plural = _("déplacements du planning")
        ordering = ["changed_at", "id"]
        default_permissions = ("view",)

    def __str__(self) -> str:
        return f"{self.work_order_id} @ {self.changed_at}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("Les déplacements du planning sont immuables.")
        super().save(*args, **kwargs)
