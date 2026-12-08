from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import F, Q
from django.utils.translation import gettext_lazy as _
from django_countries.fields import CountryField

from apps.common.models import BaseModel, SoftDeleteModel

from .organisation import TUNISIA, Organisation


class CompanyType(models.TextChoices):
    MACHINE_BUILDER = "MACHINE_BUILDER", _("Constructeur de machines")
    COMPONENT_MANUFACTURER = "COMPONENT_MANUFACTURER", _("Fabricant de composants")
    DISTRIBUTOR = "DISTRIBUTOR", _("Distributeur")
    REPAIRER = "REPAIRER", _("Réparateur")
    SERVICE_PROVIDER = "SERVICE_PROVIDER", _("Prestataire de services")
    CARRIER = "CARRIER", _("Transporteur")
    FORWARDER = "FORWARDER", _("Transitaire")


class CompanyStatus(models.TextChoices):
    APPROVED = "APPROVED", _("Agréé")
    UNDER_EVALUATION = "UNDER_EVALUATION", _("En évaluation")
    BLOCKED = "BLOCKED", _("Bloqué")


class ContactRole(models.TextChoices):
    COMMERCIAL = "COMMERCIAL", _("Commercial")
    TECHNICAL = "TECHNICAL", _("Technique")
    AFTER_SALES = "AFTER_SALES", _("SAV")
    ACCOUNTING = "ACCOUNTING", _("Comptabilité")
    OTHER = "OTHER", _("Autre")


class Incoterm(models.TextChoices):
    EXW = "EXW", "EXW"
    FCA = "FCA", "FCA"
    FAS = "FAS", "FAS"
    FOB = "FOB", "FOB"
    CFR = "CFR", "CFR"
    CIF = "CIF", "CIF"
    CPT = "CPT", "CPT"
    CIP = "CIP", "CIP"
    DAP = "DAP", "DAP"
    DPU = "DPU", "DPU"
    DDP = "DDP", "DDP"


class Company(BaseModel, SoftDeleteModel):
    """Tiers : fournisseur, constructeur, réparateur, prestataire, transporteur… (SPEC § 11.1)."""

    organisation = models.ForeignKey(
        Organisation,
        verbose_name=_("organisation"),
        on_delete=models.PROTECT,
        related_name="companies",
    )
    code = models.CharField(_("code"), max_length=30)
    name = models.CharField(_("raison sociale"), max_length=200)
    types = ArrayField(
        models.CharField(max_length=30, choices=CompanyType.choices),
        verbose_name=_("types"),
        default=list,
    )
    tax_id = models.CharField(_("identifiant fiscal"), max_length=50, blank=True)
    country = CountryField(_("pays"), default=TUNISIA)
    is_import = models.BooleanField(_("import"), default=False, editable=False)
    address = models.TextField(_("adresse"), blank=True)
    phone = models.CharField(_("téléphone"), max_length=30, blank=True)
    email = models.EmailField(_("adresse e-mail"), blank=True)
    website = models.URLField(_("site web"), blank=True)
    status = models.CharField(
        _("statut"),
        max_length=20,
        choices=CompanyStatus.choices,
        default=CompanyStatus.UNDER_EVALUATION,
    )
    status_reason = models.TextField(_("motif du statut"), blank=True)
    payment_terms = models.CharField(_("conditions de paiement"), max_length=100, blank=True)
    currency = models.CharField(_("devise"), max_length=3, default="TND")
    incoterm = models.CharField(_("incoterm"), max_length=3, choices=Incoterm.choices, blank=True)
    min_order_amount = models.DecimalField(
        _("minimum de commande"), max_digits=14, decimal_places=3, null=True, blank=True
    )
    shipping_fee = models.DecimalField(
        _("frais de port"), max_digits=14, decimal_places=3, null=True, blank=True
    )
    manufacturing_days = models.PositiveSmallIntegerField(_("délai de fabrication (j)"), default=0)
    transport_days = models.PositiveSmallIntegerField(_("délai de transport (j)"), default=0)
    customs_days = models.PositiveSmallIntegerField(_("délai de dédouanement (j)"), default=0)
    total_lead_time_days = models.GeneratedField(
        expression=F("manufacturing_days") + F("transport_days") + F("customs_days"),
        output_field=models.IntegerField(),
        db_persist=True,
        verbose_name=_("délai total (j)"),
    )

    class Meta:
        verbose_name = _("tiers")
        verbose_name_plural = _("tiers")
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["organisation", "code"],
                condition=Q(deleted_at__isnull=True),
                name="core_company_code_uniq_alive",
            )
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"


class CompanyContact(BaseModel):
    company = models.ForeignKey(
        Company, verbose_name=_("tiers"), on_delete=models.CASCADE, related_name="contacts"
    )
    full_name = models.CharField(_("nom complet"), max_length=150)
    role = models.CharField(
        _("rôle"), max_length=20, choices=ContactRole.choices, default=ContactRole.COMMERCIAL
    )
    phone = models.CharField(_("téléphone"), max_length=30, blank=True)
    mobile = models.CharField(_("mobile"), max_length=30, blank=True)
    email = models.EmailField(_("adresse e-mail"), blank=True)
    is_primary = models.BooleanField(_("contact principal"), default=False)

    class Meta:
        verbose_name = _("contact")
        verbose_name_plural = _("contacts")
        ordering = ["-is_primary", "full_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["company"],
                condition=Q(is_primary=True),
                name="core_company_single_primary_contact",
            )
        ]

    def __str__(self) -> str:
        return self.full_name
