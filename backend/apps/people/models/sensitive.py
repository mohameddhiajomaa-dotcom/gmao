from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel


class EmergencyContact(BaseModel):
    """Contact d'urgence (SPEC 9.1) : visible du responsable et des RH seulement. Hors du journal
    d'audit général : sa trace est le journal d'accès aux données personnelles (E31)."""

    employee = models.OneToOneField(
        "people.Employee",
        verbose_name=_("personne"),
        on_delete=models.CASCADE,
        related_name="emergency_contact",
    )
    full_name = models.CharField(_("nom complet"), max_length=150)
    relationship = models.CharField(_("lien"), max_length=50, blank=True)
    phone = models.CharField(_("téléphone"), max_length=30)

    class Meta:
        verbose_name = _("contact d'urgence")
        verbose_name_plural = _("contacts d'urgence")

    def __str__(self) -> str:
        return self.full_name


class AccessAction(models.TextChoices):
    VIEW = "VIEW", _("Consultation")
    UPDATE = "UPDATE", _("Modification")
    EXPORT = "EXPORT", _("Export")
    ANONYMIZE = "ANONYMIZE", _("Anonymisation")


class PersonalDataAccessLog(models.Model):
    """Qui a consulté ou modifié les données sensibles d'une personne (SPEC 9.12) : les champs
    concernés, jamais leurs valeurs. Immuable."""

    id = models.BigAutoField(primary_key=True)
    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.CASCADE,
        related_name="+",
    )
    viewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("utilisateur"),
        on_delete=models.SET_NULL,
        null=True,
        related_name="+",
    )
    employee = models.ForeignKey(
        "people.Employee",
        verbose_name=_("personne"),
        on_delete=models.CASCADE,
        related_name="access_logs",
    )
    action = models.CharField(_("action"), max_length=10, choices=AccessAction.choices)
    fields = ArrayField(models.CharField(max_length=50), verbose_name=_("champs"), default=list)
    remote_addr = models.GenericIPAddressField(_("adresse IP"), null=True, blank=True)
    at = models.DateTimeField(_("le"), auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = _("accès aux données personnelles")
        verbose_name_plural = _("accès aux données personnelles")
        ordering = ["-at", "-id"]
        default_permissions = ("view",)

    def __str__(self) -> str:
        return f"{self.get_action_display()} · {self.employee_id} · {self.at:%Y-%m-%d %H:%M}"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValueError("Le journal des accès ne se modifie pas.")
        super().save(*args, **kwargs)
