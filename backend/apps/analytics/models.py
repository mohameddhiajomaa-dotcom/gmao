from django.conf import settings
from django.db import models
from django.db.models.functions import Lower
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel


class DashboardLayout(BaseModel):
    """Disposition personnelle de l'accueil (E35) : ordre des widgets et widgets masqués.
    Sans disposition, l'accueil suit les modèles des rôles de l'utilisateur."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        verbose_name=_("utilisateur"),
        on_delete=models.CASCADE,
        related_name="dashboard_layout",
    )
    widgets = models.JSONField(_("widgets"), default=list, help_text=_("[{code, visible}]"))
    # Vue nommée choisie en dernier (E43) ; vide : « Vue par défaut » (cette disposition).
    active_view = models.ForeignKey(
        "analytics.DashboardView",
        verbose_name=_("vue active"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    # Bloc 4.2 (E68) : la « vue de mon rôle » peut être retirée de la liste des vues.
    hide_role_view = models.BooleanField(_("vue de mon rôle masquée"), default=False)

    class Meta:
        verbose_name = _("disposition de l'accueil")
        verbose_name_plural = _("dispositions de l'accueil")

    def __str__(self) -> str:
        return str(self.user)


class DashboardView(BaseModel):
    """Vue nommée de l'accueil (E43) : ordre des cartes, cartes masquées et filtre de chacune."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("utilisateur"),
        on_delete=models.CASCADE,
        related_name="dashboard_views",
    )
    name = models.CharField(_("nom"), max_length=80)
    widgets = models.JSONField(_("cartes"), default=list, help_text=_("[{code, visible, filters}]"))
    # Bloc 4.2 (E68) : vue ouverte à l'arrivée (une seule par utilisateur).
    is_home = models.BooleanField(_("vue d'arrivée"), default=False)

    class Meta:
        verbose_name = _("vue de l'accueil")
        verbose_name_plural = _("vues de l'accueil")
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(Lower("name"), "user", name="analytics_view_name_uniq")
        ]

    def __str__(self) -> str:
        return self.name


class CustomWidget(BaseModel):
    """Widget sur mesure (bloc 4.1, E67) : une source, un filtre sur mesure (E62) et un affichage.
    Il calcule avec les droits de celui qui le regarde ; partagé, il est visible de toute
    l'organisation, seul l'auteur le modifie."""

    class Resource(models.TextChoices):
        WORK_ORDERS = "work_orders", _("Ordres de travail")
        WORK_REQUESTS = "work_requests", _("Demandes d'intervention")
        ASSETS = "assets", _("Machines")
        ITEMS = "items", _("Articles")
        STOCK = "stock", _("Stock")
        PM_PLANS = "pm_plans", _("Plans préventifs")

    class Display(models.TextChoices):
        COUNT = "COUNT", _("Nombre")
        BREAKDOWN = "BREAKDOWN", _("Répartition")
        TREND = "TREND", _("Évolution")
        LIST = "LIST", _("Liste")

    class Measure(models.TextChoices):
        COUNT = "COUNT", _("Nombre de lignes")
        SUM = "SUM", _("Somme")
        AVG = "AVG", _("Moyenne")

    organisation = models.ForeignKey(
        "core.Organisation", verbose_name=_("organisation"), on_delete=models.CASCADE
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("auteur"),
        on_delete=models.CASCADE,
        related_name="custom_widgets",
    )
    name = models.CharField(_("nom"), max_length=80)
    resource = models.CharField(_("source"), max_length=30, choices=Resource.choices)
    where = models.JSONField(_("filtre"), default=dict, blank=True)
    display = models.CharField(_("affichage"), max_length=20, choices=Display.choices)
    group_by = models.CharField(_("regrouper par"), max_length=60, blank=True)
    date_field = models.CharField(_("champ date"), max_length=60, blank=True)
    months = models.PositiveSmallIntegerField(_("mois"), default=12)
    measure = models.CharField(
        _("mesure"), max_length=10, choices=Measure.choices, default=Measure.COUNT
    )
    measure_field = models.CharField(_("champ mesuré"), max_length=60, blank=True)
    is_shared = models.BooleanField(_("partagé"), default=False)
    on_home = models.BooleanField(_("sur l'accueil"), default=True)
    on_indicators = models.BooleanField(_("dans les indicateurs"), default=True)

    class Meta:
        verbose_name = _("widget sur mesure")
        verbose_name_plural = _("widgets sur mesure")
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name
