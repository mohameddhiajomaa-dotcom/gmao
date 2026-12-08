"""Lot 21.1 (E76) : modèles des demandes de prix et droits."""

from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction

from apps.core.rbac import has_perm_somewhere
from apps.purchasing.models import Quote, QuoteLine, Rfq, RfqLine, RfqSupplier

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def rfq(org, site, buyer):
    return Rfq.objects.create(organisation=org, site=site, code="DP-2026-00001", buyer=buyer)


@pytest.fixture
def line(rfq, bearing):
    return RfqLine.objects.create(rfq=rfq, position=1, item=bearing, quantity=D(10))


@pytest.fixture
def quote(rfq, local):
    row = RfqSupplier.objects.create(rfq=rfq, supplier=local)
    return Quote.objects.create(rfq=rfq, rfq_supplier=row, currency="TND")


def test_rfq_code_unique_per_organisation(rfq, org, site, buyer):
    with pytest.raises(IntegrityError), transaction.atomic():
        Rfq.objects.create(organisation=org, site=site, code=rfq.code, buyer=buyer)


def test_supplier_consulted_once(rfq, local):
    RfqSupplier.objects.create(rfq=rfq, supplier=local)
    with pytest.raises(IntegrityError), transaction.atomic():
        RfqSupplier.objects.create(rfq=rfq, supplier=local)


def test_one_quote_line_per_rfq_line(quote, line):
    QuoteLine.objects.create(quote=quote, rfq_line=line, unit_price=D("18"))
    with pytest.raises(IntegrityError), transaction.atomic():
        QuoteLine.objects.create(quote=quote, rfq_line=line, unit_price=D("17"))


def test_rfq_line_awarded_once(rfq, quote, line, importer):
    QuoteLine.objects.create(quote=quote, rfq_line=line, unit_price=D("18"), awarded=True)
    other = Quote.objects.create(
        rfq=rfq, rfq_supplier=RfqSupplier.objects.create(rfq=rfq, supplier=importer), currency="EUR"
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        QuoteLine.objects.create(quote=other, rfq_line=line, unit_price=D("5"), awarded=True)


def test_quote_supplier_is_the_consulted_one(quote, local):
    assert quote.supplier == local


def test_rfq_permissions_by_role(buyer, manager, storekeeper):
    assert has_perm_somewhere(buyer, "purchasing.add_rfq")
    assert has_perm_somewhere(buyer, "purchasing.change_rfq")
    assert has_perm_somewhere(manager, "purchasing.view_rfq")
    assert not has_perm_somewhere(manager, "purchasing.add_rfq")
    assert not has_perm_somewhere(storekeeper, "purchasing.view_rfq")
