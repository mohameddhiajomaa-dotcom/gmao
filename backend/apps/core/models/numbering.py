from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel

from .organisation import Organisation, Site


class ObjectType(models.TextChoices):
    WO = "WO", _("Ordre de travail")
    WR = "WR", _("Demande d'intervention")
    PR = "PR", _("Demande d'achat")
    PO = "PO", _("Bon de commande")
    RFQ = "RFQ", _("Demande de prix")
    RCPT = "RCPT", _("Réception")
    NC = "NC", _("Non-conformité")
    ITEM = "ITEM", _("Article")
    PM = "PM", _("Plan préventif")
    COMPANY = "COMPANY", _("Tiers")
    COUNT = "COUNT", _("Inventaire")
    REPAIR = "REPAIR", _("Réparation de pièce")
    FMEA = "FMEA", _("AMDEC")
    INCIDENT = "INCIDENT", _("Incident de sécurité")


class ResetPolicy(models.TextChoices):
    NEVER = "NEVER", _("Jamais")
    YEARLY = "YEARLY", _("Chaque année")


class NumberingSequence(BaseModel):
    """Compteur d'un type d'objet (ex. OT-{YYYY}-{SEQ:5}), voir `services.numbering`."""

    organisation = models.ForeignKey(
        Organisation,
        verbose_name=_("organisation"),
        on_delete=models.CASCADE,
        related_name="numbering_sequences",
    )
    site = models.ForeignKey(
        Site,
        verbose_name=_("site"),
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="numbering_sequences",
        help_text=_("Vide = toute l'organisation."),
    )
    object_type = models.CharField(_("type d'objet"), max_length=20, choices=ObjectType.choices)
    scope_key = models.CharField(
        _("portée"), max_length=50, blank=True, help_text=_("Ex. sous-famille d'article.")
    )
    pattern = models.CharField(_("modèle"), max_length=100)
    reset_policy = models.CharField(
        _("remise à zéro"), max_length=10, choices=ResetPolicy.choices, default=ResetPolicy.NEVER
    )
    current_period = models.PositiveIntegerField(_("période en cours"), null=True, blank=True)
    next_value = models.PositiveIntegerField(_("prochain numéro"), default=1)

    class Meta:
        verbose_name = _("séquence de numérotation")
        verbose_name_plural = _("numérotation")
        ordering = ["object_type", "scope_key"]
        constraints = [
            models.UniqueConstraint(
                fields=["organisation", "site", "object_type", "scope_key"],
                nulls_distinct=False,
                name="core_numbering_uniq",
            )
        ]

    def __str__(self) -> str:
        scope = f" [{self.scope_key}]" if self.scope_key else ""
        return f"{self.get_object_type_display()}{scope} — {self.pattern}"
