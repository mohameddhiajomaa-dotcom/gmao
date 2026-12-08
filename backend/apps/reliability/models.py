"""AMDEC (SPEC 12, lot 22, E77) : grille de l'organisation, AMDEC d'un équipement ou générique
d'un type, lignes notées C = G × F × D avec le suivi des actions."""

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel, SoftDeleteModel


def _scale(*rows: tuple[str, str]) -> list[dict]:
    return [
        {"level": level, "label": label, "description": description}
        for level, (label, description) in enumerate(rows, start=1)
    ]


# Échelles par défaut de 1 à 4 (AMDEC moyens de production) : C de 1 à 64.
DEFAULT_SEVERITY = _scale(
    ("Mineure", "Arrêt < 1 h, sans conséquence sur la qualité ni la sécurité"),
    ("Moyenne", "Arrêt de 1 à 8 h ou reprise de quelques pièces"),
    ("Importante", "Arrêt de 8 h à 2 jours, pièces rebutées ou risque pour l'environnement"),
    ("Grave", "Arrêt > 2 jours, risque pour la sécurité des personnes"),
)
DEFAULT_OCCURRENCE = _scale(
    ("Très rare", "Moins d'une fois en 5 ans"),
    ("Rare", "Une fois en 1 à 5 ans"),
    ("Occasionnelle", "Plusieurs fois par an"),
    ("Fréquente", "Plus d'une fois par mois"),
)
DEFAULT_DETECTION = _scale(
    ("Évidente", "Détectée à coup sûr avant la panne (alarme, contrôle systématique)"),
    ("Possible", "Détectable par l'opérateur ou une ronde"),
    ("Difficile", "Détectable seulement par un contrôle spécialisé"),
    ("Indétectable", "Aucun signe avant la défaillance"),
)
DEFAULT_ACCEPTABLE = 12
DEFAULT_CRITICAL = 27


def default_severity() -> list[dict]:
    return [dict(row) for row in DEFAULT_SEVERITY]


def default_occurrence() -> list[dict]:
    return [dict(row) for row in DEFAULT_OCCURRENCE]


def default_detection() -> list[dict]:
    return [dict(row) for row in DEFAULT_DETECTION]


class FmeaGrid(BaseModel):
    """Grille de cotation de l'organisation (une seule) : trois échelles et deux seuils sur C."""

    organisation = models.OneToOneField(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.CASCADE,
        related_name="fmea_grid",
    )
    severity_scale = models.JSONField(_("gravité (G)"), default=default_severity)
    occurrence_scale = models.JSONField(_("fréquence (F)"), default=default_occurrence)
    detection_scale = models.JSONField(_("non-détection (D)"), default=default_detection)
    acceptable_threshold = models.PositiveIntegerField(
        _("seuil d'action"), default=DEFAULT_ACCEPTABLE
    )
    critical_threshold = models.PositiveIntegerField(_("seuil critique"), default=DEFAULT_CRITICAL)

    class Meta:
        verbose_name = _("grille AMDEC")
        verbose_name_plural = _("grilles AMDEC")
        default_permissions = ("view", "change")

    def __str__(self) -> str:
        return str(self._meta.verbose_name)


class FmeaStatus(models.TextChoices):
    DRAFT = "DRAFT", _("Brouillon")
    VALIDATED = "VALIDATED", _("Validée")
    ARCHIVED = "ARCHIVED", _("Archivée")


class Fmea(BaseModel, SoftDeleteModel):
    """AMDEC d'une machine ou d'un composant (site de l'équipement), ou générique d'un type
    (famille de machines ou type de composant, sans site)."""

    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.CASCADE,
        related_name="fmeas",
    )
    site = models.ForeignKey(
        "core.Site",
        verbose_name=_("site"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="fmeas",
    )
    asset = models.ForeignKey(
        "assets.Asset",
        verbose_name=_("équipement"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="fmeas",
    )
    asset_class = models.ForeignKey(
        "assets.AssetClass",
        verbose_name=_("type"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="fmeas",
    )
    code = models.CharField(_("code"), max_length=30)
    title = models.CharField(_("titre"), max_length=200)
    revision = models.PositiveSmallIntegerField(_("révision"), default=1)
    status = models.CharField(
        _("statut"), max_length=10, choices=FmeaStatus.choices, default=FmeaStatus.DRAFT
    )
    analysed_on = models.DateField(_("analysée le"), null=True, blank=True)
    team = models.TextField(_("équipe"), blank=True)
    notes = models.TextField(_("notes"), blank=True)
    validated_at = models.DateTimeField(_("validée le"), null=True, blank=True)
    validated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("validée par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        verbose_name = _("AMDEC")
        verbose_name_plural = _("AMDEC")
        ordering = ["code", "-revision"]
        constraints = [
            models.CheckConstraint(
                condition=(Q(asset__isnull=False) & Q(asset_class__isnull=True))
                | (Q(asset__isnull=True) & Q(asset_class__isnull=False)),
                name="reliability_fmea_one_target",
            ),
            models.UniqueConstraint(
                fields=["organisation", "code", "revision"],
                condition=Q(deleted_at__isnull=True),
                name="reliability_fmea_code_revision_uniq",
            ),
            *[
                models.UniqueConstraint(
                    fields=[target, "status"],
                    condition=Q(status=state, deleted_at__isnull=True),
                    name=f"reliability_fmea_one_{state.lower()}_per_{target}",
                )
                for target in ("asset", "asset_class")
                for state in ("DRAFT", "VALIDATED")
            ],
        ]

    def __str__(self) -> str:
        return f"{self.code} rév. {self.revision}"


class ActionStatus(models.TextChoices):
    TODO = "TODO", _("À faire")
    IN_PROGRESS = "IN_PROGRESS", _("En cours")
    DONE = "DONE", _("Faite")


class FmeaLine(BaseModel):
    fmea = models.ForeignKey(
        Fmea, verbose_name=_("AMDEC"), on_delete=models.CASCADE, related_name="lines"
    )
    sequence = models.PositiveSmallIntegerField(_("rang"), default=1)
    function = models.TextField(_("fonction"), blank=True)
    failure_code = models.ForeignKey(
        "work.FailureCode",
        verbose_name=_("mode de défaillance (code)"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="fmea_lines",
    )
    failure_mode = models.TextField(_("mode de défaillance"), blank=True)
    effect = models.TextField(_("effet"), blank=True)
    cause = models.TextField(_("cause"), blank=True)
    detection_means = models.TextField(_("moyen de détection"), blank=True)
    severity = models.PositiveSmallIntegerField(_("gravité (G)"), null=True, blank=True)
    occurrence = models.PositiveSmallIntegerField(_("fréquence (F)"), null=True, blank=True)
    detection = models.PositiveSmallIntegerField(_("non-détection (D)"), null=True, blank=True)
    criticality = models.PositiveIntegerField(_("criticité (C)"), null=True, blank=True)
    recommended_action = models.TextField(_("action préconisée"), blank=True)
    action_owner = models.ForeignKey(
        "people.Employee",
        verbose_name=_("responsable de l'action"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="fmea_actions",
    )
    action_due_on = models.DateField(_("échéance"), null=True, blank=True)
    action_status = models.CharField(
        _("état de l'action"),
        max_length=12,
        choices=ActionStatus.choices,
        default=ActionStatus.TODO,
    )
    pm_plan = models.ForeignKey(
        "preventive.PMPlan",
        verbose_name=_("plan préventif"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="fmea_lines",
    )
    severity_after = models.PositiveSmallIntegerField(_("G après"), null=True, blank=True)
    occurrence_after = models.PositiveSmallIntegerField(_("F après"), null=True, blank=True)
    detection_after = models.PositiveSmallIntegerField(_("D après"), null=True, blank=True)
    criticality_after = models.PositiveIntegerField(_("C après"), null=True, blank=True)

    class Meta:
        verbose_name = _("ligne d'AMDEC")
        verbose_name_plural = _("lignes d'AMDEC")
        ordering = ["sequence", "created_at"]


class WeibullMethod(models.TextChoices):
    MLE = "MLE", _("Maximum de vraisemblance")
    RANK_REGRESSION = "RANK_REGRESSION", _("Régression sur les rangs")


class WeibullInterpretation(models.TextChoices):
    INFANT = "INFANT", _("Défaillances de jeunesse")
    RANDOM = "RANDOM", _("Défaillances aléatoires")
    WEAR_OUT = "WEAR_OUT", _("Usure")


class WeibullAnalysis(BaseModel):
    """Loi de Weibull ajustée sur les temps entre défaillances d'une machine ou d'un type de
    machine sur un site (lot 29.2, E85 ; SPEC 12). Temps en heures de fonctionnement."""

    organisation = models.ForeignKey(
        "core.Organisation", verbose_name=_("organisation"), on_delete=models.CASCADE
    )
    site = models.ForeignKey("core.Site", verbose_name=_("site"), on_delete=models.CASCADE)
    asset = models.ForeignKey(
        "assets.Asset",
        verbose_name=_("machine"),
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="weibull_analyses",
    )
    asset_class = models.ForeignKey(
        "assets.AssetClass",
        verbose_name=_("type de machine"),
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="weibull_analyses",
    )
    period_start = models.DateField(_("début de la période"))
    period_end = models.DateField(_("fin de la période"))
    observed_from = models.DateField(_("début d'observation"))
    method = models.CharField(_("méthode"), max_length=20, choices=WeibullMethod.choices)
    failure_count = models.PositiveIntegerField(_("temps entre défaillances"))
    suspension_count = models.PositiveIntegerField(_("suspensions"))
    beta = models.FloatField(_("β (forme)"))
    eta_hours = models.FloatField(_("η (échelle, heures)"))
    r_squared = models.FloatField(_("R²"), null=True, blank=True)
    target_reliability = models.FloatField(_("fiabilité cible"))
    recommended_interval_hours = models.FloatField(
        _("intervalle recommandé (heures)"), null=True, blank=True
    )
    interval_days = models.FloatField(_("intervalle recommandé (jours)"), null=True, blank=True)
    interpretation = models.CharField(
        _("interprétation"), max_length=10, choices=WeibullInterpretation.choices
    )
    mtbf_hours = models.FloatField(_("MTBF de la loi (heures)"))
    observed_mtbf_hours = models.FloatField(_("MTBF observé (heures)"), null=True, blank=True)
    data = models.JSONField(_("données"), default=dict)
    computed_at = models.DateTimeField(_("calculée le"), auto_now_add=True)

    class Meta:
        verbose_name = _("analyse de Weibull")
        verbose_name_plural = _("analyses de Weibull")
        ordering = ["-computed_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(asset__isnull=False, asset_class__isnull=True)
                | Q(asset__isnull=True, asset_class__isnull=False),
                name="reliability_weibull_one_target",
            )
        ]

    def __str__(self) -> str:
        return f"Weibull {self.asset_id or self.asset_class_id} β={self.beta:.2f}"
