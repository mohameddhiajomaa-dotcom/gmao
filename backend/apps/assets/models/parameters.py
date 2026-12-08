"""Paramétrage machine (lot 18, SPEC 2.3, règle 4) : paramètres nominaux, produits et recettes,
gestion des modifications (MOC), relevés réels et programmes automates.

Conception v0.5 : `02-modele-de-donnees.md` § 7. `ParameterChange` et `ParameterReading` sont
immuables une fois enregistrés (une erreur se corrige par une nouvelle écriture)."""

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.db.models.functions import Upper
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel, SoftDeleteModel

VALUE = {"max_digits": 14, "decimal_places": 4}


class ParameterCategory(models.TextChoices):
    MECHANICAL = "MECHANICAL", _("Mécanique")
    ELECTRICAL = "ELECTRICAL", _("Électrique")
    PROCESS = "PROCESS", _("Process")
    SAFETY = "SAFETY", _("Sécurité")


class DeviationAction(models.TextChoices):
    ALERT = "ALERT", _("Alerte")
    ALERT_AND_WR = "ALERT_AND_WR", _("Alerte et DI")


class Product(BaseModel, SoftDeleteModel):
    """Référence fabriquée : les recettes donnent ses réglages sur chaque machine."""

    organisation = models.ForeignKey(
        "core.Organisation", verbose_name=_("organisation"), on_delete=models.PROTECT
    )
    code = models.CharField(_("code"), max_length=30)
    name = models.CharField(_("désignation"), max_length=200)
    is_active = models.BooleanField(_("actif"), default=True)

    class Meta:
        verbose_name = _("produit")
        verbose_name_plural = _("produits")
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(
                Upper("code"),
                "organisation",
                condition=Q(deleted_at__isnull=True),
                name="assets_product_code_uniq",
            )
        ]

    def __str__(self) -> str:
        return f"{self.code} · {self.name}"


class MachineParameter(BaseModel, SoftDeleteModel):
    """Réglage d'une machine ou d'un composant : valeur nominale et tolérances."""

    asset = models.ForeignKey(
        "assets.Asset",
        verbose_name=_("machine ou composant"),
        on_delete=models.PROTECT,
        related_name="parameters",
    )
    code = models.CharField(_("code"), max_length=30)
    name = models.CharField(_("nom"), max_length=150)
    category = models.CharField(_("catégorie"), max_length=15, choices=ParameterCategory.choices)
    unit = models.ForeignKey(
        "core.UnitOfMeasure",
        verbose_name=_("unité"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    nominal_value = models.DecimalField(_("valeur nominale"), **VALUE)
    min_value = models.DecimalField(_("minimum"), null=True, blank=True, **VALUE)
    max_value = models.DecimalField(_("maximum"), null=True, blank=True, **VALUE)
    is_critical = models.BooleanField(_("paramètre critique"), default=False)
    deviation_action = models.CharField(
        _("en cas d'écart"),
        max_length=15,
        choices=DeviationAction.choices,
        default=DeviationAction.ALERT,
    )
    rank = models.PositiveIntegerField(_("ordre"), default=0)
    version = models.PositiveIntegerField(_("version"), default=1, editable=False)

    class Meta:
        verbose_name = _("paramètre machine")
        verbose_name_plural = _("paramètres machine")
        ordering = ["rank", "code"]
        constraints = [
            models.UniqueConstraint(
                Upper("code"),
                "asset",
                condition=Q(deleted_at__isnull=True),
                name="assets_parameter_code_uniq",
            )
        ]
        permissions = [
            ("request_parameterchange", _("Demander la modification d'un paramètre")),
            ("approve_parameterchange", _("Approuver la modification d'un paramètre critique")),
        ]

    def __str__(self) -> str:
        return f"{self.code} · {self.name}"


class RecipeStatus(models.TextChoices):
    DRAFT = "DRAFT", _("Brouillon")
    ACTIVE = "ACTIVE", _("Active")
    ARCHIVED = "ARCHIVED", _("Archivée")


class Recipe(BaseModel):
    """Réglages d'une machine pour un produit, en révisions (une seule active)."""

    asset = models.ForeignKey(
        "assets.Asset", verbose_name=_("machine"), on_delete=models.CASCADE, related_name="recipes"
    )
    product = models.ForeignKey(
        Product, verbose_name=_("produit"), on_delete=models.PROTECT, related_name="recipes"
    )
    revision = models.PositiveIntegerField(_("révision"), default=1)
    status = models.CharField(
        _("statut"), max_length=10, choices=RecipeStatus.choices, default=RecipeStatus.DRAFT
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("activée par"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    approved_at = models.DateTimeField(_("activée le"), null=True, blank=True)

    class Meta:
        verbose_name = _("recette")
        verbose_name_plural = _("recettes")
        ordering = ["product__code", "-revision"]
        constraints = [
            models.UniqueConstraint(
                fields=["asset", "product", "revision"], name="assets_recipe_revision_uniq"
            ),
            models.UniqueConstraint(
                fields=["asset", "product"],
                condition=Q(status="ACTIVE"),
                name="assets_recipe_one_active",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.product_id} rév. {self.revision}"


class RecipeValue(BaseModel):
    recipe = models.ForeignKey(
        Recipe, verbose_name=_("recette"), on_delete=models.CASCADE, related_name="values"
    )
    parameter = models.ForeignKey(
        MachineParameter,
        verbose_name=_("paramètre"),
        on_delete=models.CASCADE,
        related_name="recipe_values",
    )
    nominal_value = models.DecimalField(_("valeur nominale"), **VALUE)
    min_value = models.DecimalField(_("minimum"), null=True, blank=True, **VALUE)
    max_value = models.DecimalField(_("maximum"), null=True, blank=True, **VALUE)

    class Meta:
        verbose_name = _("valeur de recette")
        verbose_name_plural = _("valeurs de recette")
        constraints = [
            models.UniqueConstraint(fields=["recipe", "parameter"], name="assets_recipe_value_uniq")
        ]


class ChangeField(models.TextChoices):
    NOMINAL = "NOMINAL", _("Valeur nominale")
    MIN = "MIN", _("Minimum")
    MAX = "MAX", _("Maximum")


class ChangeStatus(models.TextChoices):
    PENDING_APPROVAL = "PENDING_APPROVAL", _("En attente d'approbation")
    APPLIED = "APPLIED", _("Appliquée")
    REJECTED = "REJECTED", _("Refusée")


class ParameterChange(BaseModel):
    """Modification d'un paramètre (règle 4) : qui, quand, ancienne et nouvelle valeur, motif,
    OT lié ; approbation pour un paramètre critique."""

    parameter = models.ForeignKey(
        MachineParameter,
        verbose_name=_("paramètre"),
        on_delete=models.CASCADE,
        related_name="changes",
    )
    recipe = models.ForeignKey(
        Recipe,
        verbose_name=_("recette"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="changes",
    )
    field = models.CharField(_("champ"), max_length=10, choices=ChangeField.choices)
    old_value = models.DecimalField(_("ancienne valeur"), null=True, blank=True, **VALUE)
    new_value = models.DecimalField(_("nouvelle valeur"), null=True, blank=True, **VALUE)
    reason = models.TextField(_("motif"))
    work_order = models.ForeignKey(
        "work.WorkOrder",
        verbose_name=_("OT lié"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="parameter_changes",
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("demandée par"),
        on_delete=models.PROTECT,
        related_name="+",
    )
    requested_at = models.DateTimeField(_("demandée le"))
    status = models.CharField(_("statut"), max_length=20, choices=ChangeStatus.choices)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("décidée par"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    decided_at = models.DateTimeField(_("décidée le"), null=True, blank=True)
    decision_comment = models.TextField(_("commentaire de décision"), blank=True)

    class Meta:
        verbose_name = _("modification de paramètre")
        verbose_name_plural = _("modifications de paramètres")
        ordering = ["-requested_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["parameter", "recipe", "field"],
                condition=Q(status="PENDING_APPROVAL"),
                nulls_distinct=False,
                name="assets_parameter_change_one_pending",
            )
        ]


class ReadingStatus(models.TextChoices):
    IN_TOLERANCE = "IN_TOLERANCE", _("Dans la tolérance")
    OUT_OF_TOLERANCE = "OUT_OF_TOLERANCE", _("Hors tolérance")


class ParameterReadingSource(models.TextChoices):
    MANUAL = "MANUAL", _("Saisie")
    CSV = "CSV", _("Import CSV")
    API = "API", _("API")


class ParameterReading(BaseModel):
    """Relevé réel d'un paramètre, comparé à sa référence (recette active, sinon base)."""

    parameter = models.ForeignKey(
        MachineParameter,
        verbose_name=_("paramètre"),
        on_delete=models.CASCADE,
        related_name="readings",
    )
    recipe = models.ForeignKey(
        Recipe,
        verbose_name=_("recette"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="readings",
    )
    value = models.DecimalField(_("valeur"), **VALUE)
    reference_value = models.DecimalField(_("valeur de référence"), **VALUE)
    min_value = models.DecimalField(_("minimum"), null=True, blank=True, **VALUE)
    max_value = models.DecimalField(_("maximum"), null=True, blank=True, **VALUE)
    read_at = models.DateTimeField(_("relevé le"))
    source = models.CharField(
        _("source"),
        max_length=10,
        choices=ParameterReadingSource.choices,
        default=ParameterReadingSource.MANUAL,
    )
    status = models.CharField(_("état"), max_length=20, choices=ReadingStatus.choices)
    work_request = models.ForeignKey(
        "work.WorkRequest",
        verbose_name=_("DI créée"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    read_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("relevé par"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        verbose_name = _("relevé de paramètre")
        verbose_name_plural = _("relevés de paramètres")
        ordering = ["-read_at"]


class ProgramType(models.TextChoices):
    PLC = "PLC", _("Automate")
    HMI = "HMI", _("IHM")
    ROBOT = "ROBOT", _("Robot")
    CNC = "CNC", _("Commande numérique")
    DRIVE = "DRIVE", _("Variateur")
    FIRMWARE = "FIRMWARE", _("Firmware")
    OTHER = "OTHER", _("Autre")


class ControllerProgram(BaseModel):
    """Version d'un programme automate, IHM, robot ou firmware, avec sa sauvegarde datée."""

    asset = models.ForeignKey(
        "assets.Asset", verbose_name=_("machine"), on_delete=models.CASCADE, related_name="programs"
    )
    program_type = models.CharField(_("type"), max_length=10, choices=ProgramType.choices)
    device = models.CharField(_("appareil"), max_length=120)
    version_label = models.CharField(_("version"), max_length=60)
    backup_document = models.ForeignKey(
        "core.Document",
        verbose_name=_("fichier de sauvegarde"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    checksum_sha256 = models.CharField(_("empreinte SHA-256"), max_length=64, blank=True)
    backed_up_at = models.DateTimeField(_("sauvegardé le"))
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("auteur"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    change_note = models.TextField(_("note de modification"), blank=True)
    work_order = models.ForeignKey(
        "work.WorkOrder",
        verbose_name=_("OT lié"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    is_current = models.BooleanField(_("en service"), default=True)

    class Meta:
        verbose_name = _("programme automate")
        verbose_name_plural = _("programmes automates")
        ordering = ["program_type", "device", "-backed_up_at"]


class TemplateParameter(BaseModel):
    """Paramètre d'un modèle de machine, copié sur chaque machine créée depuis le modèle."""

    template = models.ForeignKey(
        "assets.MachineTemplate",
        verbose_name=_("modèle"),
        on_delete=models.CASCADE,
        related_name="parameters",
    )
    node = models.ForeignKey(
        "assets.TemplateNode",
        verbose_name=_("composant du modèle"),
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="parameters",
    )
    code = models.CharField(_("code"), max_length=30)
    name = models.CharField(_("nom"), max_length=150)
    category = models.CharField(_("catégorie"), max_length=15, choices=ParameterCategory.choices)
    unit = models.ForeignKey(
        "core.UnitOfMeasure",
        verbose_name=_("unité"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    nominal_value = models.DecimalField(_("valeur nominale"), **VALUE)
    min_value = models.DecimalField(_("minimum"), null=True, blank=True, **VALUE)
    max_value = models.DecimalField(_("maximum"), null=True, blank=True, **VALUE)
    is_critical = models.BooleanField(_("paramètre critique"), default=False)

    class Meta:
        verbose_name = _("paramètre de modèle")
        verbose_name_plural = _("paramètres de modèle")
        ordering = ["code"]
