from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _
from django_countries.fields import CountryField

from apps.common.models import BaseModel, SoftDeleteModel

TUNISIA = "TN"


class Governorate(models.TextChoices):
    """Gouvernorats de Tunisie (codes ISO 3166-2:TN). Noms propres : non traduits."""

    TUNIS = "TN-11", "Tunis"
    ARIANA = "TN-12", "Ariana"
    BEN_AROUS = "TN-13", "Ben Arous"
    MANOUBA = "TN-14", "La Manouba"
    NABEUL = "TN-21", "Nabeul"
    ZAGHOUAN = "TN-22", "Zaghouan"
    BIZERTE = "TN-23", "Bizerte"
    BEJA = "TN-31", "Béja"
    JENDOUBA = "TN-32", "Jendouba"
    KEF = "TN-33", "Le Kef"
    SILIANA = "TN-34", "Siliana"
    KAIROUAN = "TN-41", "Kairouan"
    KASSERINE = "TN-42", "Kasserine"
    SIDI_BOUZID = "TN-43", "Sidi Bouzid"
    SOUSSE = "TN-51", "Sousse"
    MONASTIR = "TN-52", "Monastir"
    MAHDIA = "TN-53", "Mahdia"
    SFAX = "TN-61", "Sfax"
    GAFSA = "TN-71", "Gafsa"
    TOZEUR = "TN-72", "Tozeur"
    KEBILI = "TN-73", "Kébili"
    GABES = "TN-81", "Gabès"
    MEDENINE = "TN-82", "Médenine"
    TATAOUINE = "TN-83", "Tataouine"


class SiteType(models.TextChoices):
    """Nature du site entier ; une zone de stockage dans une usine est un emplacement (lot 3)."""

    PLANT = "PLANT", _("Usine")
    WAREHOUSE = "WAREHOUSE", _("Entrepôt ou zone de stockage")
    HEADQUARTERS = "HEADQUARTERS", _("Siège ou centre administratif")
    MAINTENANCE_CENTER = "MAINTENANCE_CENTER", _("Centre de maintenance")
    OTHER = "OTHER", _("Autre")


class Organisation(BaseModel, SoftDeleteModel):
    code = models.CharField(_("code"), max_length=30)
    name = models.CharField(_("nom"), max_length=200)
    country = models.CharField(_("pays"), max_length=2, default="TN")
    currency = models.CharField(_("devise"), max_length=3, default="TND")
    timezone = models.CharField(_("fuseau horaire"), max_length=64, default="Africa/Tunis")
    default_language = models.CharField(_("langue par défaut"), max_length=5, default="fr")
    settings = models.JSONField(_("paramètres"), default=dict, blank=True)

    class Meta:
        verbose_name = _("organisation")
        verbose_name_plural = _("organisations")
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(
                fields=["code"],
                condition=Q(deleted_at__isnull=True),
                name="core_org_code_uniq_alive",
            )
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"


class Site(BaseModel, SoftDeleteModel):
    organisation = models.ForeignKey(
        Organisation,
        verbose_name=_("organisation"),
        on_delete=models.PROTECT,
        related_name="sites",
    )
    code = models.CharField(_("code"), max_length=30)
    name = models.CharField(_("nom"), max_length=200)
    site_type = models.CharField(
        _("type de site"), max_length=30, choices=SiteType.choices, default=SiteType.PLANT
    )
    address = models.TextField(_("adresse"), blank=True)
    country = CountryField(_("pays"), default=TUNISIA)
    governorate = models.CharField(
        _("gouvernorat"), max_length=5, choices=Governorate.choices, blank=True
    )
    latitude = models.DecimalField(
        _("latitude"), max_digits=9, decimal_places=6, null=True, blank=True
    )
    longitude = models.DecimalField(
        _("longitude"), max_digits=9, decimal_places=6, null=True, blank=True
    )
    timezone = models.CharField(_("fuseau horaire"), max_length=64, default="Africa/Tunis")
    is_active = models.BooleanField(_("actif"), default=True)

    class Meta:
        verbose_name = _("site")
        verbose_name_plural = _("sites")
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(
                fields=["organisation", "code"],
                condition=Q(deleted_at__isnull=True),
                name="core_site_code_uniq_alive",
            ),
            models.CheckConstraint(
                condition=Q(governorate="") | Q(country=TUNISIA),
                name="core_site_governorate_tunisia_only",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"
