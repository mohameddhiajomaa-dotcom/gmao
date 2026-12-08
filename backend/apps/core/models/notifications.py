from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel


class EventType(models.TextChoices):
    """Événements notifiés (SPEC § 1) ; chaque lot branche ses producteurs."""

    WO_ASSIGNED = "WO_ASSIGNED", _("OT affecté")
    WR_STATUS = "WR_STATUS", _("Suivi de mes demandes")
    APPROVAL_REQUIRED = "APPROVAL_REQUIRED", _("Approbation requise")
    LOW_STOCK = "LOW_STOCK", _("Stock bas")
    PM_OVERDUE = "PM_OVERDUE", _("Préventif en retard")
    CERT_EXPIRING = "CERT_EXPIRING", _("Habilitation à renouveler")
    SAFETY_EXPIRING = "SAFETY_EXPIRING", _("EPI ou accueil sécurité à renouveler")
    PO_LATE = "PO_LATE", _("Commande en retard")
    ON_CALL_URGENT_WR = "ON_CALL_URGENT_WR", _("DI urgente (astreinte)")
    ALERT_RAISED = "ALERT_RAISED", _("Alerte")
    ACCESS_GRANTED = "ACCESS_GRANTED", _("Accès attribué")
    CONTRACT_EXPIRING = "CONTRACT_EXPIRING", _("Contrat à échéance")
    PART_RECEIVED = "PART_RECEIVED", _("Pièce reçue")
    NONCONFORMITY = "NONCONFORMITY", _("Non-conformité à la réception")
    SAFETY_STOCK = "SAFETY_STOCK", _("Pièce vitale sous son stock de sécurité")
    ABSENCE_REASSIGN = "ABSENCE_REASSIGN", _("Affectation à revoir (absence)")
    COMPONENT_LIFE = "COMPONENT_LIFE", _("Composant en fin de vie")
    REPORT_READY = "REPORT_READY", _("Rapport prêt")  # lot 25.2


class Notification(BaseModel):
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("destinataire"),
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    event_type = models.CharField(_("événement"), max_length=30, choices=EventType.choices)
    title = models.CharField(_("titre"), max_length=200)
    body = models.TextField(_("message"), blank=True)
    link = models.CharField(_("lien"), max_length=300, blank=True)
    in_app = models.BooleanField(_("dans l'application"), default=True)
    email = models.BooleanField(_("par e-mail"), default=True)
    read_at = models.DateTimeField(_("lue le"), null=True, blank=True)
    emailed_at = models.DateTimeField(_("envoyée par e-mail le"), null=True, blank=True)

    class Meta:
        verbose_name = _("notification")
        verbose_name_plural = _("notifications")
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["recipient", "read_at"], name="core_notif_unread_idx")]

    def __str__(self) -> str:
        return self.title


class NotificationPreference(BaseModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("utilisateur"),
        on_delete=models.CASCADE,
        related_name="notification_preferences",
    )
    event_type = models.CharField(_("événement"), max_length=30, choices=EventType.choices)
    in_app = models.BooleanField(_("dans l'application"), default=True)
    email = models.BooleanField(_("par e-mail"), default=True)

    class Meta:
        verbose_name = _("préférence de notification")
        verbose_name_plural = _("préférences de notification")
        constraints = [
            models.UniqueConstraint(fields=["user", "event_type"], name="core_notif_pref_uniq")
        ]
