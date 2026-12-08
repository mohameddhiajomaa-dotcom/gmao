"""Lot 21.1 (E76) : demandes de prix de démonstration, à la fin du jeu existant.

- brouillon : consultation directe sur une pièce vitale à source unique (un second fournisseur
  proposé), lancée depuis la page des risques ;
- envoyée, en retard de réponse : roulements pour Sfax, aucune offre reçue ;
- envoyée avec trois offres à comparer : contacteurs pour Sfax — le fournisseur principal en TND,
  un fournisseur à l'import en EUR, « Électro-Maintenance du Sahel » (en évaluation) 7 % moins
  cher mais sans offre sur une ligne ;
- close : roulements pour Sousse, l'offre la moins chère retenue → BC brouillon.

Les DA consultées sont créées, soumises et approuvées ici. Envois sans e-mail. Rejouable : rien
n'est refait s'il existe déjà une demande de prix."""

from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from apps.core.models import Company, CompanyStatus, Organisation, Site, User
from apps.inventory.models import Item
from apps.purchasing.models import (
    PurchaseRequestStatus,
    Rfq,
    RfqSupplier,
    SupplierItem,
)
from apps.purchasing.services import approvals, rfq_comparison, rfqs
from apps.purchasing.services import requests as pr_services
from apps.purchasing.services.ranking import exchange_rate

D = Decimal
NEW_SUPPLIER = "Électro-Maintenance du Sahel"


def _user(org, email):
    return User.objects.filter(organisation=org, email=email).first()


def _conditions(item):
    return list(
        SupplierItem.objects.filter(item=item, is_active=True)
        .exclude(supplier__status=CompanyStatus.BLOCKED)
        .select_related("supplier")
        .order_by("preference_rank", "supplier__name")
    )


def _approved_request(org, site, rows, *, requester, approvers, justification):
    """DA soumise puis approuvée niveau par niveau (lignes : (article, quantité))."""
    request = pr_services.create_request(
        user=requester,
        site=site,
        lines=[{"item": item, "quantity": D(quantity)} for item, quantity in rows],
        justification=justification,
        needed_by=timezone.localdate() + timedelta(days=21),
    )
    pr_services.submit(request, user=requester)
    for _attempt in range(3):
        request.refresh_from_db()
        if request.status != PurchaseRequestStatus.SUBMITTED:
            break
        for approver in approvers:
            if approvals.can_approve(approver, request):
                pr_services.approve(request, user=approver)
                break
    request.refresh_from_db()
    return request if request.status == PurchaseRequestStatus.APPROVED else None


def _backdate(rfq, *, sent_days_ago, due_in_days):
    now = timezone.now()
    sent = now - timedelta(days=sent_days_ago)
    Rfq.objects.filter(pk=rfq.pk).update(
        sent_at=sent, response_due_on=timezone.localdate() + timedelta(days=due_in_days)
    )
    RfqSupplier.objects.filter(rfq=rfq).update(sent_at=sent, last_sent_at=sent)
    rfq.refresh_from_db()


def _quote(rfq, supplier, prices, *, buyer, received_days_ago, **header):
    """Offre de `supplier` : `prices` = {ligne de demande: prix} (lignes absentes = non cotées)."""
    row = rfq.suppliers.get(supplier=supplier)
    return rfqs.record_quote(
        row,
        user=buyer,
        received_on=timezone.localdate() - timedelta(days=received_days_ago),
        lines=[{"rfq_line": line, "unit_price": price} for line, price in prices.items()],
        **header,
    )


def _price(value, factor=1) -> Decimal:
    return (D(value) * D(factor)).quantize(D("0.001"), rounding=ROUND_HALF_UP)


def seed_rfqs(org: Organisation) -> str:
    if Rfq.objects.filter(organisation=org).exists():
        return "demandes de prix : déjà présentes"
    with transaction.atomic():
        return _seed(org)


def _seed(org: Organisation) -> str:
    buyer = _user(org, "acheteur@demo.gmao")
    requester = _user(org, "magasinier@demo.gmao") or _user(org, "chef.equipe@demo.gmao")
    approvers = [
        user
        for user in (_user(org, "responsable@demo.gmao"), _user(org, "admin@demo.gmao"))
        if user
    ]
    sfx = Site.objects.filter(organisation=org, code="SFX").first()
    sou = Site.objects.filter(organisation=org, code="SOU").first() or sfx
    if buyer is None or requester is None or sfx is None:
        return "demandes de prix : comptes ou sites absents"
    items = {item.code: item for item in Item.objects.filter(organisation=org)}
    today = timezone.localdate()
    done = []

    # 1. Trois offres à comparer : contacteurs pour Sfax.
    contactors = [
        items[code]
        for code in ("ELE-CON-00001", "ELE-CON-00002", "ELE-CON-00003", "ELE-CON-00004")
        if code in items
    ]
    main = next(iter(_conditions(contactors[0])), None) if contactors else None
    newcomer = Company.objects.filter(organisation=org, name=NEW_SUPPLIER).first()
    importer = (
        Company.objects.filter(organisation=org, is_import=True, status=CompanyStatus.APPROVED)
        .exclude(currency=org.currency)
        .filter(supplied_items__item__in=contactors)
        .distinct()
        .order_by("name")
        .first()
    )
    if len(contactors) == 4 and main and newcomer and importer:
        request = _approved_request(
            org,
            sfx,
            list(zip(contactors, ("6", "4", "4", "2"), strict=True)),
            requester=requester,
            approvers=approvers,
            justification="Recomplètement des contacteurs des armoires de la ligne de presses.",
        )
        if request is not None:
            rfq = rfqs.create(
                site=sfx,
                user=buyer,
                request_lines=list(request.lines.all()),
                suppliers=[main.supplier, importer, newcomer],
                notes="Merci d'indiquer la marque et la référence constructeur proposées.",
            )
            rfqs.send(rfq, user=buyer, notify=False)
            _backdate(rfq, sent_days_ago=6, due_in_days=2)
            lines = list(rfq.lines.order_by("position"))
            base = {}
            for line in lines:
                own = SupplierItem.objects.filter(item=line.item, supplier=main.supplier).first()
                base[line] = own.unit_price if own else line.item.reference_cost
            rate = exchange_rate(org, importer.currency) or D("3.35")
            _quote(
                rfq,
                main.supplier,
                {line: _price(base[line]) for line in lines},
                buyer=buyer,
                received_days_ago=4,
                reference="SE-OFF-26-1184",
                valid_until=today + timedelta(days=30),
                lead_time_days=6,
                shipping_fee=D("25"),
                incoterm="DAP",
                payment_terms="60 jours fin de mois",
            )
            _quote(
                rfq,
                importer,
                {line: _price(base[line] / rate, "0.96") for line in lines},
                buyer=buyer,
                received_days_ago=2,
                reference="Q-TN-2611-207",
                valid_until=today + timedelta(days=60),
                exchange_rate=rate,
                lead_time_days=35,
                shipping_fee=D("120"),
                incoterm="CIP",
                payment_terms="30 jours date de facture",
            )
            _quote(
                rfq,
                newcomer,
                {
                    line: _price(base[line], "0.93")
                    for index, line in enumerate(lines)
                    if index != 2
                },
                buyer=buyer,
                received_days_ago=1,
                reference="EMS-DV-0412",
                valid_until=today + timedelta(days=15),
                lead_time_days=8,
                payment_terms="45 jours",
            )
            done.append(rfq.code)

    # 2. En retard de réponse : roulements pour Sfax, aucune offre.
    late_item = items.get("MEC-ROU-00011")
    late_sources = _conditions(late_item)[:2] if late_item else []
    if late_sources:
        request = _approved_request(
            org,
            sfx,
            [(late_item, "12")],
            requester=requester,
            approvers=approvers,
            justification="Roulements des convoyeurs de la zone d'emboutissage.",
        )
        if request is not None:
            rfq = rfqs.create(
                site=sfx,
                user=buyer,
                request_lines=list(request.lines.all()),
                suppliers=[condition.supplier for condition in late_sources],
            )
            rfqs.send(rfq, user=buyer, notify=False)
            _backdate(rfq, sent_days_ago=10, due_in_days=-3)
            done.append(rfq.code)

    # 3. Close : roulements pour Sousse, l'offre la moins chère retenue → BC brouillon.
    closed_item = items.get("MEC-ROU-00008")
    closed_sources = _conditions(closed_item)[:2] if closed_item else []
    if len(closed_sources) == 2:
        request = _approved_request(
            org,
            sou,
            [(closed_item, "20")],
            requester=_user(org, "chef.equipe@demo.gmao") or requester,
            approvers=approvers,
            justification="Stock de roulements de l'atelier de Sousse.",
        )
        if request is not None:
            rfq = rfqs.create(
                site=sou,
                user=buyer,
                request_lines=list(request.lines.all()),
                suppliers=[condition.supplier for condition in closed_sources],
            )
            rfqs.send(rfq, user=buyer, notify=False)
            _backdate(rfq, sent_days_ago=12, due_in_days=-5)
            (line,) = rfq.lines.all()
            for index, condition in enumerate(closed_sources):
                rate = (
                    D(1)
                    if condition.currency == org.currency
                    else exchange_rate(org, condition.currency) or D("3.35")
                )
                _quote(
                    rfq,
                    condition.supplier,
                    {line: _price(condition.unit_price, "0.95" if index else "1.02")},
                    buyer=buyer,
                    received_days_ago=8 - index,
                    currency=condition.currency,
                    exchange_rate=rate,
                    lead_time_days=condition.lead_time_days or 7,
                    valid_until=today + timedelta(days=30),
                )
            comparison = rfq_comparison.compare(rfq)
            best = min(
                (column for column in comparison["suppliers"] if column["total_tnd"] is not None),
                key=lambda column: column["total_tnd"],
            )
            quote = rfq.quotes.get(pk=best["quote"]["id"])
            rfqs.select(quote, user=buyer)
            done.append(rfq.code)

    # 4. Brouillon : pièce vitale à source unique, un second fournisseur proposé.
    single = (
        Item.objects.filter(organisation=org, criticality="VITAL")
        .annotate(
            sources=Count(
                "supplier_items",
                filter=Q(supplier_items__is_active=True),
                distinct=True,
            )
        )
        .filter(sources=1)
        .order_by("code")
        .first()
    )
    if single is not None:
        source = _conditions(single)
        other = (
            Company.objects.filter(
                organisation=org,
                status=CompanyStatus.APPROVED,
                supplied_items__item__category=single.category,
            )
            .exclude(pk__in=[row.supplier_id for row in source])
            .distinct()
            .order_by("name")
            .first()
        )
        suppliers = [row.supplier for row in source] + ([other] if other else [])
        if suppliers:
            rfq = rfqs.create(
                site=sfx,
                user=buyer,
                items=[{"item": single, "quantity": D(1)}],
                suppliers=suppliers,
                notes="Consultation d'une seconde source (pièce vitale à source unique).",
            )
            done.append(rfq.code)
    return f"demandes de prix : {len(done)} ({', '.join(sorted(done))})"
