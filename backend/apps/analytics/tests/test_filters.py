"""Filtre d'une carte de l'accueil : lecture, droits, périmètre, périodes, titres (E43, tâche 1)."""

import pytest
from django.core.exceptions import ValidationError
from django.http import QueryDict

from apps.analytics.services import filters
from apps.analytics.services.filters import FIELDS, WidgetFilters
from apps.analytics.services.scope import Scope, machines, root_key, work_orders
from apps.assets.models import Asset
from apps.assets.services import classes

from .conftest import at

pytestmark = pytest.mark.django_db
NOW = at(2026, 11, 10, 12)


@pytest.fixture
def ovens(org):
    return classes.create_class(organisation=org, kind="MACHINE_FAMILY", code="FOU", name="Four")


@pytest.fixture
def compressors(org):
    return classes.create_class(
        organisation=org, kind="MACHINE_FAMILY", code="CMP", name="Compresseur"
    )


def _in_family(machine, family):
    Asset.objects.filter(pk=machine.pk).update(asset_class=family)
    machine.refresh_from_db()
    return machine


def test_parse_reads_query_params_and_dicts(admin, site, family):
    query = QueryDict(mutable=True)
    query.setlist("site", [str(site.pk)])
    query.setlist("family", [str(family.pk)])
    query["period"] = "last_3_months"
    from_query = filters.parse(query, fields=FIELDS, user=admin)
    from_dict = filters.parse(
        {"sites": [str(site.pk)], "families": [str(family.pk)], "period": "last_3_months"},
        fields=FIELDS,
        user=admin,
    )
    assert from_query == from_dict
    assert from_query.count == 3
    assert from_query.as_dict() == {
        "sites": [str(site.pk)],
        "families": [str(family.pk)],
        "machines": [],
        "period": "last_3_months",
        "from": None,
        "to": None,
    }
    assert filters.parse({}, fields=FIELDS, user=admin).is_empty


def test_unreadable_site_is_refused(make_member, site, other_site):
    technician = make_member("technician", site)
    with pytest.raises(ValidationError) as error:
        filters.parse({"sites": [str(other_site.pk)]}, fields=FIELDS, user=technician)
    assert "site" in error.value.message_dict
    with pytest.raises(ValidationError):
        filters.parse({"sites": ["not-a-uuid"]}, fields=FIELDS, user=technician)


def test_field_outside_the_card_is_refused(admin, site):
    with pytest.raises(ValidationError) as error:
        filters.parse({"period": "this_month"}, fields=("site",), user=admin)
    assert "period" in error.value.message_dict
    assert filters.parse({"sites": [str(site.pk)]}, fields=("site",), user=admin).count == 1


def test_custom_period_needs_ordered_dates(admin):
    for wrong in (
        {"period": "custom", "from": "2026-09-01"},
        {"period": "custom", "from": "2026-09-30", "to": "2026-09-01"},
        {"period": "decade"},
    ):
        with pytest.raises(ValidationError) as error:
            filters.parse(wrong, fields=FIELDS, user=admin)
        assert {"period", "from"} & set(error.value.message_dict)
    chosen = filters.parse(
        {"period": "custom", "from": "2026-09-01", "to": "2026-09-30"}, fields=FIELDS, user=admin
    )
    assert (chosen.start.isoformat(), chosen.end.isoformat()) == ("2026-09-01", "2026-09-30")


def test_sanitize_drops_stale_values(make_member, site, other_site, make_machine):
    technician = make_member("technician", site)
    kept, gone = make_machine("M1"), make_machine("M2")
    gone.delete(user=None)
    clean = filters.sanitize(
        {
            "sites": [str(site.pk), str(other_site.pk)],
            "machines": [str(kept.pk), str(gone.pk)],
            "period": "bogus",
        },
        fields=FIELDS,
        user=technician,
    )
    assert clean == WidgetFilters(sites=(site.pk,), machines=(kept.pk,))


def test_machine_keys_intersect_families_and_machines(family, ovens, make_machine):
    first, second = make_machine("M1"), make_machine("M2")
    oven = _in_family(make_machine("F1"), ovens)
    both = WidgetFilters(families=(family.pk,), machines=(first.pk, oven.pk))
    assert filters.machine_keys(both) == frozenset({root_key(first.path)})
    assert filters.machine_keys(WidgetFilters(families=(family.pk,))) == frozenset(
        {root_key(first.path), root_key(second.path)}
    )
    assert filters.machine_keys(WidgetFilters(machines=(oven.pk,))) == frozenset(
        {root_key(oven.path)}
    )
    assert filters.machine_keys(WidgetFilters()) is None


def test_bounds_and_previous_bounds():
    from .conftest import TZ

    def both(**fields):
        chosen = WidgetFilters(**fields)
        return (
            filters.bounds(chosen, tz=TZ, now=NOW),
            filters.previous_bounds(chosen, tz=TZ, now=NOW),
        )

    assert both(period="last_3_months") == (
        (at(2026, 9, 1), NOW),
        (at(2026, 6, 1), at(2026, 9, 1)),
    )
    assert both(period="this_month") == ((at(2026, 11, 1), NOW), (at(2026, 10, 1), at(2026, 11, 1)))
    assert both(period="last_month") == (
        (at(2026, 10, 1), at(2026, 11, 1)),
        (at(2026, 9, 1), at(2026, 10, 1)),
    )
    assert both(period="last_12_months") == (
        (at(2025, 12, 1), NOW),
        (at(2024, 12, 1), at(2025, 12, 1)),
    )
    assert both(period="this_year") == (
        (at(2026, 1, 1), NOW),
        (at(2025, 1, 1), at(2025, 11, 10, 12)),
    )
    from datetime import date

    assert both(period="custom", start=date(2026, 9, 1), end=date(2026, 9, 30)) == (
        (at(2026, 9, 1), at(2026, 10, 1)),
        (at(2026, 8, 2), at(2026, 9, 1)),
    )
    assert both() == (None, None)


def test_title_follows_the_filter(admin, site, family, ovens, compressors, make_machine):
    from datetime import date

    base, short = "Indicateurs du site", "Indicateurs"
    chosen = WidgetFilters(sites=(site.pk,), families=(family.pk,), period="last_3_months")
    assert filters.title(base, short, chosen, user=admin) == (
        f"Indicateurs — {site.name} · Presse · 3 derniers mois"
    )
    three = WidgetFilters(families=(family.pk, ovens.pk, compressors.pk))
    assert filters.title(base, short, three, user=admin) == "Indicateurs — 3 familles"
    machine = make_machine("M1")
    one = WidgetFilters(
        machines=(machine.pk,), period="custom", start=date(2026, 9, 1), end=date(2026, 9, 30)
    )
    assert filters.title(base, short, one, user=admin) == (
        "Indicateurs — M1 · du 01/09/2026 au 30/09/2026"
    )
    assert filters.title(base, short, WidgetFilters(), user=admin) == base
    assert filters.period_label(WidgetFilters(period="this_year")) == "année en cours"


def test_options_are_limited_to_readable_sites(make_member, site, other_site, ovens, make_machine):
    technician = make_member("technician", site)
    local = make_machine("M1")
    _in_family(make_machine("S1", site=other_site, location=None), ovens)
    options = filters.options(FIELDS, user=technician)
    assert options["sites"] == [{"id": site.pk, "label": site.name}]
    assert [row["id"] for row in options["machines"]] == [local.pk]
    assert options["machines"][0]["site"] == site.pk
    assert [row["label"] for row in options["families"]] == ["Presse"]
    assert [row["code"] for row in options["periods"]] == list(filters.PERIODS)
    narrow = filters.options(("site",), user=technician)
    assert narrow["families"] == narrow["machines"] == narrow["periods"] == []


def test_scope_machine_keys_restrict_work_orders(site, make_machine, make_work_order):
    first, second = make_machine("M1"), make_machine("M2")
    kept = make_work_order(first)
    make_work_order(second)
    scope = Scope(
        site_ids=(site.pk,),
        start=at(2026, 1, 1),
        end=NOW,
        machine_keys=frozenset({root_key(first.path)}),
    )
    assert list(work_orders(scope)) == [kept]
    assert list(machines(scope)) == [first]
