"""Jeu de démonstration des achats (lot 9).

Conditions d'achat : 1 à 3 fournisseurs par article stocké selon sa famille technique (un
principal), prix autour du coût de référence (en EUR pour les fournisseurs à l'import, au taux de
démonstration), historique sur 18 mois ; contrats et garanties ; demandes d'achat à tous les états
du circuit et bons de commande. Aucun e-mail : les BC « envoyés » le sont sans message."""

import random
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone

from apps.assets.models import Asset
from apps.core.models import Company, Organisation, Site, User
from apps.core.services.notifications import suppressed
from apps.inventory.models import Item, StockPolicy
from apps.purchasing.models import (
    Contract,
    PurchaseOrder,
    PurchaseRequest,
    PurchaseRequestStatus,
    SupplierItem,
)
from apps.purchasing.services import approvals, contracts, orders
from apps.purchasing.services import requests as pr
from apps.purchasing.services.conditions import save_supplier_item
from apps.work.models import BaseState, WorkOrder, WorkOrderPart
from apps.work.services.resources import save_part

D = Decimal
RATE = D("3.385000")  # 1 EUR en TND (taux de démonstration)
HISTORY_DAYS = 540
# Fournisseurs par famille technique, du principal au moins bien classé.
SUPPLIERS = {
    "MECHANICAL": ("SKF Tunisie", "Usinage de Précision Monastir", "Bosch Rexroth"),
    "HYDRAULIC": ("Bosch Rexroth", "Hydraulique Sfax Services"),
    "PNEUMATIC": ("Festo Tunisie", "Bosch Rexroth"),
    "ELECTRICAL": ("Schneider Electric Tunisie", "Siemens"),
    "ELECTRONIC": ("Siemens", "Schneider Electric Tunisie", "Fanuc Europe"),
    "CONSUMABLE": ("SKF Tunisie", "Lubrifiants du Centre"),
    "TOOLING": ("Festo Tunisie", "SKF Tunisie"),
}


def _family(item) -> str:
    category = item.category
    return (category.parent or category).technical_family or "MECHANICAL"


def _price(value) -> Decimal:
    return D(value).quantize(D("0.0001"), rounding=ROUND_HALF_UP)


def _summary(org) -> str:
    conditions = SupplierItem.objects.filter(item__organisation=org).count()
    contract_count = Contract.objects.filter(site__organisation=org).count()
    requests = PurchaseRequest.objects.filter(organisation=org).count()
    order_count = PurchaseOrder.objects.filter(organisation=org).count()
    return (
        f"{conditions} conditions d'achat, {contract_count} contrats, "
        f"{requests} demandes d'achat, {order_count} bons de commande"
    )


def _conditions(org, buyer, companies, rng) -> None:
    today = timezone.localdate()
    items = (
        Item.objects.filter(organisation=org, stock_policy=StockPolicy.STOCKED)
        .select_related("category__parent")
        .order_by("code")
    )
    for item in items:
        names = [
            name
            for name in SUPPLIERS.get(_family(item), SUPPLIERS["MECHANICAL"])
            if name in companies
        ]
        if not names:
            continue
        count = 1 + (rng.random() < 0.6) + (len(names) > 2 and rng.random() < 0.3)
        base = item.reference_cost or D("10")
        for rank, name in enumerate(names[:count], start=1):
            supplier = companies[name]
            foreign = supplier.currency != org.currency
            current = base * D(str(round(rng.uniform(0.94, 1.12), 3))) / (RATE if foreign else 1)
            points = rng.randint(3, 6)
            step = HISTORY_DAYS // (points - 1)
            row = SupplierItem(
                item=item,
                supplier=supplier,
                supplier_reference=f"{supplier.code[:4]}-{item.code[-5:]}",
                unit_price=_price(current / D("1.02") ** (points - 1)),
                pack_quantity=D(1),
                min_order_qty=D(rng.choice((1, 2, 5, 10))),
                price_valid_until=today + timedelta(days=rng.choice((90, 180, 365))),
                preference_rank=rank,
            )
            # Prix en légère hausse sur 18 mois, une ligne d'historique par changement.
            for index in range(points):
                row.unit_price = _price(current / D("1.02") ** (points - 1 - index))
                on = today - timedelta(days=HISTORY_DAYS - index * step)
                row = save_supplier_item(row, user=buyer, on=min(on, today))


def _contracts(org, buyer, companies) -> None:
    today = timezone.localdate()
    sites = {site.code: site for site in Site.objects.filter(organisation=org)}
    machines = {
        code: list(Asset.objects.filter(site=site, node_type="MACHINE").order_by("code")[:6])
        for code, site in sites.items()
    }

    def add(site, company, code, kind, title, start, end, amount=None, notice=30, assets=()):
        contracts.save_contract(
            Contract(
                site=sites[site],
                company=companies[company],
                code=code,
                contract_type=kind,
                title=title,
                starts_on=today + timedelta(days=start),
                ends_on=today + timedelta(days=end),
                amount=amount,
                notice_days=notice,
            ),
            user=buyer,
            assets=list(assets),
        )

    sfx, sou = machines.get("SFX", []), machines.get("SOU", [])
    add(
        "SFX",
        "Atlas Copco",
        "CT-2025-ATC-014",
        "MAINTENANCE",
        "Maintenance préventive des compresseurs",
        -345,
        20,
        D("18400.000"),
        45,
        sfx[:2],
    )
    add(
        "SOU",
        "KUKA Deutschland GmbH",
        "CT-2026-KUK-003",
        "MAINTENANCE",
        "Maintenance des robots de soudure",
        -160,
        205,
        D("26500.000"),
        60,
        sou[:2],
    )
    add(
        "SFX",
        "Hydraulique Sfax Services",
        "ST-2026-HSS-007",
        "SUBCONTRACTING",
        "Réparation des vérins et centrales hydrauliques",
        -90,
        120,
        D("9600.000"),
        30,
        sfx[2:4],
    )
    for index, (site, company, machine_list) in enumerate(
        (
            ("SFX", "Schuler Pressen GmbH", sfx),
            ("SOU", "KUKA Deutschland GmbH", sou),
            ("SFX", "Atlas Copco", sfx[2:]),
        )
    ):
        assets = machine_list[index : index + 1] or machine_list[:1]
        add(
            site,
            company,
            f"GAR-{company[:3].upper()}-{index + 1:03d}",
            "WARRANTY",
            f"Garantie constructeur {assets[0].code if assets else ''}".strip(),
            -200 + index * 60,
            300 + index * 90,
            None,
            60,
            assets,
        )


def _items(org, family: str, supplier=None):
    rows = Item.objects.filter(organisation=org, stock_policy=StockPolicy.STOCKED).select_related(
        "category__parent"
    )
    if supplier is not None:
        rows = rows.filter(
            supplier_items__supplier=supplier,
            supplier_items__preference_rank=1,
            supplier_items__is_active=True,
        )
    return [item for item in rows.order_by("code") if _family(item) == family]


def _approve(request, approvers):
    for user in approvers:
        if request.status == PurchaseRequestStatus.SUBMITTED and approvals.can_approve(
            user, request
        ):
            request = pr.approve(request, user=user, comment="")
    return request


def _requests_and_orders(org, users, companies) -> None:
    sites = {site.code: site for site in Site.objects.filter(organisation=org)}
    chef, storekeeper, planner = users["chef"], users["magasinier"], users["methodes"]
    manager, admin, buyer = users["responsable"], users["admin"], users["acheteur"]
    approvers = (manager, admin)
    mech = _items(org, "MECHANICAL", companies["SKF Tunisie"])
    hyd = _items(org, "HYDRAULIC", companies["Bosch Rexroth"])
    elec = _items(org, "ELECTRICAL", companies["Schneider Electric Tunisie"])
    pneu = _items(org, "PNEUMATIC", companies["Festo Tunisie"])
    electronic = _items(org, "ELECTRONIC")
    consumable = _items(org, "CONSUMABLE")

    def line(item, quantity, price=None):
        row = {"item": item, "quantity": D(quantity)}
        if price is not None:
            row["estimated_unit_price"] = D(price)
        return row

    def create(user, site, lines, **fields):
        return pr.create_request(user=user, site=sites[site], lines=lines, **fields)

    # Brouillons.
    create(
        chef,
        "SFX",
        [line(mech[0], 4), line(mech[1], 2)],
        justification="Remplacement préventif sur la ligne de presses.",
    )
    create(storekeeper, "SFX", [line(consumable[0], 20)])
    # Soumise au niveau 1, et soumise de 8 200 TND approuvée au niveau 1 (attend l'administrateur).
    waiting = create(planner, "SFX", [line(electronic[0], 3)], priority="URGENT")
    pr.submit(waiting, user=planner)
    big = create(
        chef,
        "SFX",
        [line(electronic[1], 2, "4100")],
        justification="Variateur de rechange pour la presse PR-400 (arrêt en cours).",
    )
    pr.submit(big, user=chef)
    pr.approve(big, user=manager, comment="Urgent : production arrêtée.")
    # Rejetée.
    rejected = create(chef, "SFX", [line(pneu[0], 6)])
    pr.submit(rejected, user=chef)
    pr.reject(
        rejected, user=manager, comment="Stock suffisant au magasin de Sousse : faire un transfert."
    )

    def approved(user, site, lines, **fields):
        request = create(user, site, lines, **fields)
        pr.submit(request, user=user)
        return _approve(request, approvers)

    # BC envoyé en TND (DA commandée).
    first = approved(storekeeper, "SFX", [line(mech[2], 10), line(mech[3], 6)])
    order = orders.from_request_lines(
        list(first.lines.all()), supplier=companies["SKF Tunisie"], user=buyer
    )
    orders.send(order, user=buyer, notify_supplier=False)
    # BC envoyé en EUR, avec son taux (DA commandée).
    second = approved(planner, "SFX", [line(hyd[0], 2), line(hyd[1], 4)])
    order = orders.from_request_lines(
        list(second.lines.all()), supplier=companies["Bosch Rexroth"], user=buyer
    )
    orders.update_order(order, user=buyer, exchange_rate=RATE, incoterm="CIP")
    orders.send(order, user=buyer, notify_supplier=False)
    # BC brouillon pour une partie d'une DA (elle reste approuvée).
    partial = approved(planner, "SOU", [line(elec[0], 5), line(pneu[1], 3)])
    elec_line = partial.lines.get(item=elec[0])
    orders.from_request_lines(
        [elec_line], supplier=companies["Schneider Electric Tunisie"], user=buyer
    )
    # BC envoyé puis annulé (la DA redevient approuvée, de nouveau commandable).
    third = approved(storekeeper, "SFX", [line(pneu[2], 8)])
    order = orders.from_request_lines(
        list(third.lines.all()), supplier=companies["Festo Tunisie"], user=buyer
    )
    orders.send(order, user=buyer, notify_supplier=False)
    orders.cancel(order, user=buyer, reason="Le fournisseur ne livre pas avant six semaines.")
    # DA depuis un OT : pièce hors catalogue ajoutée à un OT planifié de Sfax.
    work_order = (
        WorkOrder.objects.filter(
            organisation=org,
            site=sites["SFX"],
            base_state__in=[BaseState.APPROVED, BaseState.PLANNED],
        )
        .order_by("code")
        .first()
    )
    if work_order is not None:
        part = save_part(
            WorkOrderPart(
                work_order=work_order,
                description="Kit de joints spécial vérin Ø 80 (hors catalogue)",
                quantity_planned=D(2),
                unit_cost=D("185.000"),
            ),
            user=chef,
        )
        request = pr.from_work_order_part(part, user=chef)
        pr.submit(request, user=chef)
        _approve(request, approvers)


@transaction.atomic
def seed_purchasing(org: Organisation) -> str:
    """Idempotent : ne fait rien si l'organisation a déjà des conditions d'achat ou des DA."""
    if (
        SupplierItem.objects.filter(item__organisation=org).exists()
        or PurchaseRequest.objects.filter(organisation=org).exists()
    ):
        return _summary(org)
    approvals.ensure_default_rules(org)
    # Les fournisseurs à l'import facturent en euros.
    Company.objects.filter(organisation=org, is_import=True, currency=org.currency).update(
        currency="EUR"
    )
    companies = {row.name: row for row in Company.objects.filter(organisation=org)}
    users = {
        user.email.split("@")[0].split(".")[0]: user
        for user in User.objects.filter(organisation=org, email__endswith="@demo.gmao")
    }
    rng = random.Random(9)  # noqa: S311 (jeu de démonstration)
    with suppressed():
        _conditions(org, users["acheteur"], companies, rng)
        _contracts(org, users["acheteur"], companies)
        _requests_and_orders(org, users, companies)
    return _summary(org)
