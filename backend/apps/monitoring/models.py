"""Surveillance d'état (lot 27, E82 ; SPEC 13, conception 02 § 16) : points de mesure des
machines, relevés (table à fort volume, immuable) et alertes de dépassement de seuil."""

from django.conf import settings
from django.contrib.postgres.indexes import BrinIndex
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel, SoftDeleteModel

VALUE = {"max_digits": 14, "decimal_places": 4}


class PointStatus(models.TextChoices):
    NORMAL = "NORMAL", _("Normal")
    WARNING = "WARNING", _("Alerte")
    ALARM = "ALARM", _("Alarme")


class AlarmAction(models.TextChoices):
    ALERT = "ALERT", _("Alerte")
    ALERT_AND_WR = "ALERT_AND_WR", _("Alerte et DI")


class MeasurementSource(models.TextChoices):
    MANUAL = "MANUAL", _("Saisie")
    ROUND = "ROUND", _("Tournée")
    CSV = "CSV", _("Import CSV")
    API = "API", _("Capteur (API)")


class AlertLevel(models.TextChoices):
    WARNING = "WARNING", _("Alerte")
    ALARM = "ALARM", _("Alarme")


class AlertStatus(models.TextChoices):
    OPEN = "OPEN", _("Ouverte")
    ACKNOWLEDGED = "ACKNOWLEDGED", _("Acquittée")
    CLOSED = "CLOSED", _("Close")


class MeasurementPoint(BaseModel, SoftDeleteModel):
    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.CASCADE,
        related_name="+",
    )
    site = models.ForeignKey(
        "core.Site", verbose_name=_("site"), on_delete=models.PROTECT, related_name="+"
    )
    asset = models.ForeignKey(
        "assets.Asset",
        verbose_name=_("équipement"),
        on_delete=models.PROTECT,
        related_name="measurement_points",
    )
    code = models.CharField(_("code"), max_length=30)
    name = models.CharField(_("nom"), max_length=150)
    measure_type = models.ForeignKey(
        "core.LookupValue",
        verbose_name=_("type de mesure"),
        on_delete=models.PROTECT,
        related_name="+",
    )
    unit = models.ForeignKey(
        "core.UnitOfMeasure",
        verbose_name=_("unité"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    alarm_low = models.DecimalField(_("seuil d'alarme bas"), null=True, blank=True, **VALUE)
    warning_low = models.DecimalField(_("seuil d'alerte bas"), null=True, blank=True, **VALUE)
    warning_high = models.DecimalField(_("seuil d'alerte haut"), null=True, blank=True, **VALUE)
    alarm_high = models.DecimalField(_("seuil d'alarme haut"), null=True, blank=True, **VALUE)
    alarm_action = models.CharField(
        _("action en alarme"),
        max_length=12,
        choices=AlarmAction.choices,
        default=AlarmAction.ALERT,
    )
    external_tag = models.CharField(_("identifiant du capteur"), max_length=100, blank=True)
    is_active = models.BooleanField(_("actif"), default=True)
    last_value = models.DecimalField(_("dernière valeur"), null=True, blank=True, **VALUE)
    last_status = models.CharField(
        _("dernier état"), max_length=8, choices=PointStatus.choices, blank=True
    )
    last_measured_at = models.DateTimeField(_("dernier relevé"), null=True, blank=True)

    class Meta:
        verbose_name = _("point de mesure")
        verbose_name_plural = _("points de mesure")
        ordering = ["asset__code", "code"]
        constraints = [
            models.UniqueConstraint(
                fields=["asset", "code"],
                condition=Q(deleted_at__isnull=True),
                name="monitoring_point_code_uniq",
            ),
            models.UniqueConstraint(
                fields=["organisation", "external_tag"],
                condition=Q(deleted_at__isnull=True) & ~Q(external_tag=""),
                name="monitoring_point_tag_uniq",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.code} · {self.name}"


class Measurement(models.Model):
    """Relevé d'un point : immuable ; un seul par point et par instant (rejeu sans doublon)."""

    id = models.BigAutoField(primary_key=True)
    point = models.ForeignKey(
        MeasurementPoint,
        verbose_name=_("point de mesure"),
        on_delete=models.CASCADE,
        related_name="measurements",
    )
    value = models.DecimalField(_("valeur"), **VALUE)
    measured_at = models.DateTimeField(_("relevé le"))
    source = models.CharField(
        _("source"),
        max_length=8,
        choices=MeasurementSource.choices,
        default=MeasurementSource.MANUAL,
    )
    status = models.CharField(_("état"), max_length=8, choices=PointStatus.choices)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("relevé par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    created_at = models.DateTimeField(_("reçu le"), auto_now_add=True)

    class Meta:
        verbose_name = _("relevé")
        verbose_name_plural = _("relevés")
        ordering = ["-measured_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["point", "measured_at"], name="monitoring_measurement_instant_uniq"
            )
        ]
        indexes = [
            models.Index(fields=["point", "-measured_at"], name="monitoring_measurement_pt_idx"),
            BrinIndex(fields=["measured_at"], name="monitoring_measurement_brin"),
        ]

    def __str__(self) -> str:
        return f"{self.point_id} {self.measured_at:%Y-%m-%d %H:%M} {self.value}"


class MeasurementAlert(BaseModel):
    """Dépassement de seuil d'un point : une seule alerte non close par point."""

    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.CASCADE,
        related_name="+",
    )
    site = models.ForeignKey(
        "core.Site", verbose_name=_("site"), on_delete=models.PROTECT, related_name="+"
    )
    point = models.ForeignKey(
        MeasurementPoint,
        verbose_name=_("point de mesure"),
        on_delete=models.CASCADE,
        related_name="alerts",
    )
    level = models.CharField(_("niveau"), max_length=8, choices=AlertLevel.choices)
    status = models.CharField(
        _("statut"), max_length=12, choices=AlertStatus.choices, default=AlertStatus.OPEN
    )
    raised_at = models.DateTimeField(_("déclenchée le"))
    raised_value = models.DecimalField(_("valeur au déclenchement"), **VALUE)
    peak_value = models.DecimalField(_("valeur la plus forte"), **VALUE)
    last_value = models.DecimalField(_("dernière valeur"), **VALUE)
    escalated_at = models.DateTimeField(_("passée en alarme le"), null=True, blank=True)
    cleared_at = models.DateTimeField(_("revenue à la normale le"), null=True, blank=True)
    work_request = models.ForeignKey(
        "work.WorkRequest",
        verbose_name=_("DI créée"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    request_note = models.CharField(_("note sur la DI"), max_length=200, blank=True)
    acknowledged_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("acquittée par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    acknowledged_at = models.DateTimeField(_("acquittée le"), null=True, blank=True)
    closed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("close par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    closed_at = models.DateTimeField(_("close le"), null=True, blank=True)
    close_comment = models.TextField(_("commentaire de clôture"), blank=True)

    class Meta:
        verbose_name = _("alerte de mesure")
        verbose_name_plural = _("alertes de mesure")
        ordering = ["-raised_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["point"],
                condition=~Q(status="CLOSED"),
                name="monitoring_alert_one_open_per_point",
            )
        ]

    def __str__(self) -> str:
        return f"{self.point} {self.level} {self.status}"


class TemplateMeasurementPoint(BaseModel):
    """Point de mesure d'un modèle de machine (lot 27.2, E14) : recopié sur chaque machine
    créée depuis le modèle et sur chaque nouvelle version du modèle."""

    template = models.ForeignKey(
        "assets.MachineTemplate",
        verbose_name=_("modèle"),
        on_delete=models.CASCADE,
        related_name="measurement_points",
    )
    code = models.CharField(_("code"), max_length=30)
    name = models.CharField(_("nom"), max_length=150)
    measure_type = models.ForeignKey(
        "core.LookupValue",
        verbose_name=_("type de mesure"),
        on_delete=models.PROTECT,
        related_name="+",
    )
    unit = models.ForeignKey(
        "core.UnitOfMeasure",
        verbose_name=_("unité"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    alarm_low = models.DecimalField(_("seuil d'alarme bas"), null=True, blank=True, **VALUE)
    warning_low = models.DecimalField(_("seuil d'alerte bas"), null=True, blank=True, **VALUE)
    warning_high = models.DecimalField(_("seuil d'alerte haut"), null=True, blank=True, **VALUE)
    alarm_high = models.DecimalField(_("seuil d'alarme haut"), null=True, blank=True, **VALUE)
    alarm_action = models.CharField(
        _("action en alarme"),
        max_length=12,
        choices=AlarmAction.choices,
        default=AlarmAction.ALERT,
    )

    class Meta:
        verbose_name = _("point de mesure du modèle")
        verbose_name_plural = _("points de mesure du modèle")
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(fields=["template", "code"], name="monitoring_tpl_point_uniq")
        ]

    def __str__(self) -> str:
        return f"{self.code} · {self.name}"


class AssetHealthSnapshot(models.Model):
    """Score de santé d'une machine un jour donné (lot 28, E83) : tendance de l'onglet Santé."""

    id = models.BigAutoField(primary_key=True)
    asset = models.ForeignKey(
        "assets.Asset",
        verbose_name=_("machine"),
        on_delete=models.CASCADE,
        related_name="health_snapshots",
    )
    day = models.DateField(_("jour"))
    score = models.PositiveSmallIntegerField(_("score"))
    components = models.JSONField(_("composantes"), default=dict)
    method_version = models.CharField(_("version de la méthode"), max_length=10)
    computed_at = models.DateTimeField(_("calculé le"), auto_now=True)

    class Meta:
        verbose_name = _("santé d'une machine")
        verbose_name_plural = _("santé des machines")
        ordering = ["-day"]
        constraints = [
            models.UniqueConstraint(fields=["asset", "day"], name="monitoring_health_day_uniq")
        ]

    def __str__(self) -> str:
        return f"{self.asset_id} {self.day} {self.score}"


class ModelType(models.TextChoices):
    ISOLATION_FOREST = "ISOLATION_FOREST", _("Isolation Forest (anomalies)")
    RUL = "RUL", _("Durée de vie résiduelle")


class MlModel(BaseModel):
    """Modèle prédictif d'un point de mesure (lot 29.1, E85) : un par point et par type,
    ré-entraîné à chaque passage (pas de fichier : `artifact_path` reste vide)."""

    organisation = models.ForeignKey(
        "core.Organisation", verbose_name=_("organisation"), on_delete=models.CASCADE
    )
    point = models.ForeignKey(
        MeasurementPoint,
        verbose_name=_("point de mesure"),
        on_delete=models.CASCADE,
        related_name="ml_models",
    )
    asset = models.ForeignKey(
        "assets.Asset", verbose_name=_("actif"), on_delete=models.CASCADE, related_name="+"
    )
    model_type = models.CharField(_("type"), max_length=20, choices=ModelType.choices)
    version = models.PositiveIntegerField(_("version"), default=0)
    features = models.JSONField(_("variables"), default=list)
    params = models.JSONField(_("paramètres"), default=dict)
    metrics = models.JSONField(_("métriques"), default=dict)
    artifact_path = models.CharField(_("fichier du modèle"), max_length=255, blank=True)
    trained_at = models.DateTimeField(_("entraîné le"), null=True, blank=True)
    is_active = models.BooleanField(_("actif"), default=True)

    class Meta:
        verbose_name = _("modèle prédictif")
        verbose_name_plural = _("modèles prédictifs")
        ordering = ["point", "model_type"]
        constraints = [
            models.UniqueConstraint(
                fields=["point", "model_type"], name="monitoring_mlmodel_point_type_uniq"
            )
        ]

    def __str__(self) -> str:
        return f"{self.point_id} {self.model_type} v{self.version}"


class Prediction(models.Model):
    """Résultat d'un modèle pour un jour (lot 29.1, E85) : score d'anomalie du jour noté, ou
    durée de vie résiduelle estimée ce jour-là. Réécrit au passage suivant."""

    id = models.BigAutoField(primary_key=True)
    model = models.ForeignKey(
        MlModel, verbose_name=_("modèle"), on_delete=models.CASCADE, related_name="predictions"
    )
    point = models.ForeignKey(
        MeasurementPoint,
        verbose_name=_("point de mesure"),
        on_delete=models.CASCADE,
        related_name="predictions",
    )
    asset = models.ForeignKey(
        "assets.Asset", verbose_name=_("actif"), on_delete=models.CASCADE, related_name="+"
    )
    day = models.DateField(_("jour"))
    computed_at = models.DateTimeField(_("calculé le"), auto_now=True)
    value_mean = models.FloatField(_("moyenne du jour"), null=True, blank=True)
    anomaly_score = models.FloatField(_("score d'anomalie"), null=True, blank=True)
    is_anomaly = models.BooleanField(_("anormal"), null=True, blank=True)
    rul_days = models.FloatField(_("durée de vie résiduelle (jours)"), null=True, blank=True)
    rul_low = models.FloatField(_("au plus tôt (jours)"), null=True, blank=True)
    rul_high = models.FloatField(_("au plus tard (jours)"), null=True, blank=True)
    details = models.JSONField(_("détails"), default=dict)

    class Meta:
        verbose_name = _("prédiction")
        verbose_name_plural = _("prédictions")
        ordering = ["model", "day"]
        constraints = [
            models.UniqueConstraint(fields=["model", "day"], name="monitoring_prediction_day_uniq")
        ]

    def __str__(self) -> str:
        return f"{self.model_id} {self.day}"
