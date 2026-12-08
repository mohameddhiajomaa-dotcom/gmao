"""Paramétrage machine de démonstration (lot 18) : produits, paramètres des presses et d'un four,
recettes actives, une modification critique en attente, relevés des 10 derniers jours (dont un
hors tolérance) et programmes automates. Idempotent : rien si des produits existent déjà."""

from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.assets.models import (
    Asset,
    ControllerProgram,
    MachineParameter,
    ParameterChange,
    ParameterReading,
    Product,
)
from apps.assets.services import parameters as services
from apps.assets.services import readings
from apps.core.models import Organisation, UnitOfMeasure, User

D = Decimal
PRODUCTS = (
    ("P-CAPOT", "Capot avant"),
    ("P-PORTE", "Porte arrière"),
    ("P-RENF", "Renfort de pied milieu"),
)
# machine, code, nom, catégorie, unité, nominale, min, max, critique
PARAMETERS = (
    ("PR-400", "PRESS", "Pression hydraulique", "PROCESS", "bar", 180, 175, 185, True),
    ("PR-400", "T-HUILE", "Température d'huile", "MECHANICAL", "°C", 45, 35, 55, False),
    ("PR-400", "CADENCE", "Cadence", "PROCESS", "cycle", 12, 10, 14, False),
    ("PR-400", "ARRET-URG", "Temps d'arrêt d'urgence (ms)", "SAFETY", None, 180, None, 200, True),
    ("PR-250", "PRESS", "Pression hydraulique", "PROCESS", "bar", 120, 116, 124, True),
    ("PR-250", "T-HUILE", "Température d'huile", "MECHANICAL", "°C", 45, 35, 55, False),
    ("FO-02", "T-ZONE1", "Température zone 1", "PROCESS", "°C", 850, 840, 860, True),
    ("FO-02", "T-ZONE2", "Température zone 2", "PROCESS", "°C", 870, 860, 880, True),
)
# machine, produit, {paramètre: (nominale, min, max)}
RECIPES = (
    ("PR-400", "P-CAPOT", {"PRESS": (182, 178, 186), "CADENCE": (11, 10, 12)}),
    ("PR-400", "P-PORTE", {"PRESS": (176, 172, 180), "CADENCE": (13, 12, 14)}),
)


def _summary(org) -> str:
    parameters = MachineParameter.objects.filter(asset__site__organisation=org)
    products = Product.objects.filter(organisation=org).count()
    critical = parameters.filter(is_critical=True).count()
    pending = ParameterChange.objects.filter(
        parameter__in=parameters, status="PENDING_APPROVAL"
    ).count()
    shown = ParameterReading.objects.filter(parameter__in=parameters).count()
    return (
        f"{products} produits, {parameters.count()} paramètres ({critical} critiques), "
        f"{pending} modification(s) en attente, {shown} relevés"
    )


@transaction.atomic
def seed_parameters(org: Organisation) -> str:
    if Product.objects.filter(organisation=org).exists():
        return _summary(org)
    manager = User.objects.filter(organisation=org, email="responsable@demo.gmao").first()
    technician = User.objects.filter(organisation=org, email="technicien@demo.gmao").first()
    machines = {row.code: row for row in Asset.objects.filter(site__organisation=org)}
    units = {row.code: row for row in UnitOfMeasure.objects.filter(organisation=org)}
    products = {
        code: Product.objects.create(organisation=org, code=code, name=name)
        for code, name in PRODUCTS
    }
    created: dict = {}
    for rank, (machine, code, name, category, unit, nominal, low, high, critical) in enumerate(
        PARAMETERS
    ):
        asset = machines.get(machine)
        if asset is None:
            continue
        created[(machine, code)] = MachineParameter.objects.create(
            asset=asset,
            code=code,
            name=name,
            category=category,
            unit=units.get(unit) if unit else None,
            nominal_value=D(nominal),
            min_value=None if low is None else D(low),
            max_value=None if high is None else D(high),
            is_critical=critical,
            rank=rank,
            created_by=manager,
            updated_by=manager,
        )
    if manager is None:
        return _summary(org)
    for machine, product, values in RECIPES:
        asset = machines.get(machine)
        if asset is None:
            continue
        recipe = services.create_recipe(asset, products[product], user=manager)
        for code, (nominal, low, high) in values.items():
            parameter = created.get((machine, code))
            if parameter is not None:
                services.set_recipe_value(
                    recipe, parameter, nominal=D(nominal), minimum=D(low), maximum=D(high)
                )
        services.activate_recipe(recipe, user=manager, reason="Mise en production du produit")
    # Une modification critique en attente d'approbation (règle 4).
    pr250 = created.get(("PR-250", "PRESS"))
    if pr250 is not None and technician is not None:
        services.request_change(
            pr250,
            field="MAX",
            new_value=D(126),
            reason="Tôle plus épaisse sur le lot 47 : marge de pression demandée.",
            user=technician,
        )
    # Relevés des 10 derniers jours : pression de la PR-400 avec la recette du capot.
    press = created.get(("PR-400", "PRESS"))
    oil = created.get(("PR-400", "T-HUILE"))
    now = timezone.now().replace(minute=0, second=0, microsecond=0)
    reader = technician or manager
    if press is not None:
        values = (181, 182, 183, 181, 184, 182, 185, 183, 187.5, 182)
        for days, value in zip(range(10, 0, -1), values, strict=True):
            readings.record_reading(
                press,
                D(str(value)),
                user=reader,
                product=products["P-CAPOT"],
                read_at=now - timedelta(days=days, hours=-8),
            )
    if oil is not None:
        for days, value in zip(
            range(10, 0, -1), (41, 43, 44, 46, 47, 45, 48, 49, 51, 50), strict=True
        ):
            readings.record_reading(oil, D(value), user=reader, read_at=now - timedelta(days=days))
    pr400 = machines.get("PR-400")
    if pr400 is not None:
        for label, age, current in (("V3.1", 220, False), ("V3.2", 35, True)):
            ControllerProgram.objects.create(
                asset=pr400,
                program_type="PLC",
                device="Siemens S7-1500 (CPU 1516-3 PN/DP)",
                version_label=label,
                backed_up_at=now - timedelta(days=age),
                author=manager,
                change_note="Ajout du comptage de cycles"
                if current
                else "Version de mise en service",
                is_current=current,
            )
        ControllerProgram.objects.create(
            asset=pr400,
            program_type="HMI",
            device="Siemens TP1200 Comfort",
            version_label="2.0.4",
            backed_up_at=now - timedelta(days=35),
            author=manager,
            change_note="Écran des recettes",
            is_current=True,
        )
    return _summary(org)
