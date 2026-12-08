from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel


class BaseState(models.TextChoices):
    """Les 9 états système de SPEC 6 : les règles (LOTO, clôture…) s'y attachent (D4)."""

    DRAFT = "DRAFT", _("Brouillon")
    WAITING_APPROVAL = "WAITING_APPROVAL", _("En attente d'approbation")
    APPROVED = "APPROVED", _("Approuvé")
    PLANNED = "PLANNED", _("Planifié")
    WAITING_PARTS = "WAITING_PARTS", _("En attente de pièces")
    IN_PROGRESS = "IN_PROGRESS", _("En cours")
    COMPLETED = "COMPLETED", _("Terminé")
    CLOSED = "CLOSED", _("Clôturé")
    CANCELLED = "CANCELLED", _("Annulé")


FINAL_STATES = frozenset({BaseState.CLOSED, BaseState.CANCELLED})
OPEN_STATES = frozenset(set(BaseState.values) - FINAL_STATES)


class WorkOrderStatus(BaseModel):
    """Statut libre (libellé, couleur, ordre), rattaché à un état système (D4)."""

    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.CASCADE,
        related_name="work_order_statuses",
    )
    code = models.CharField(_("code"), max_length=30)
    label_fr = models.CharField(_("libellé (français)"), max_length=60)
    label_en = models.CharField(_("libellé (anglais)"), max_length=60, blank=True)
    base_state = models.CharField(_("état système"), max_length=20, choices=BaseState.choices)
    color = models.CharField(_("couleur"), max_length=7, blank=True)
    rank = models.PositiveSmallIntegerField(_("rang"), default=0)
    is_initial = models.BooleanField(_("statut initial"), default=False)
    is_active = models.BooleanField(_("actif"), default=True)

    class Meta:
        verbose_name = _("statut d'OT")
        verbose_name_plural = _("statuts d'OT")
        ordering = ["rank", "label_fr"]
        constraints = [
            models.UniqueConstraint(fields=["organisation", "code"], name="work_status_code_uniq"),
            models.UniqueConstraint(
                fields=["organisation"],
                condition=Q(is_initial=True),
                name="work_status_one_initial",
            ),
        ]

    def __str__(self) -> str:
        return self.label_fr

    def label_for(self, language: str | None) -> str:
        if language and language.startswith("en") and self.label_en:
            return self.label_en
        return self.label_fr


class WorkOrderTransition(BaseModel):
    """Passage autorisé d'un statut à un autre, avec la permission qu'il exige."""

    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.CASCADE,
        related_name="work_order_transitions",
    )
    from_status = models.ForeignKey(
        WorkOrderStatus,
        verbose_name=_("de"),
        on_delete=models.CASCADE,
        related_name="outgoing_transitions",
    )
    to_status = models.ForeignKey(
        WorkOrderStatus,
        verbose_name=_("vers"),
        on_delete=models.CASCADE,
        related_name="incoming_transitions",
    )
    required_permission = models.CharField(_("permission exigée"), max_length=100)
    comment_required = models.BooleanField(_("commentaire obligatoire"), default=False)
    wo_type_categories = ArrayField(
        models.CharField(max_length=30),
        verbose_name=_("types d'OT concernés"),
        default=list,
        blank=True,
        help_text=_("Vide : tous les types."),
    )

    class Meta:
        verbose_name = _("transition d'OT")
        verbose_name_plural = _("transitions d'OT")
        ordering = ["from_status__rank", "to_status__rank"]
        constraints = [
            models.UniqueConstraint(
                fields=["from_status", "to_status"], name="work_transition_pair_uniq"
            )
        ]

    def __str__(self) -> str:
        return f"{self.from_status} → {self.to_status}"
