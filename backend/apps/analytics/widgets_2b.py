"""Widgets d'accueil de la phase 2B (lot 19.2, E73), au format commun des widgets
(`analytics.widgets`) : `{code, total, items, values}`.

Types d'éléments : `asset` (fiche machine), `work_order` (OT), `employee` (fiche de la
personne). Les fonctions utilisent les aides du registre par le module (`base.…`) : le registre
importe ce module."""

from datetime import timedelta
from decimal import Decimal

from django.db.models import OuterRef, Subquery
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.analytics import widgets as base

APPROVE_CHANGE = "assets.approve_parameterchange"
VIEW_READING = "assets.view_parameterreading"
PLAN = "work.plan_workorder"
VIEW_SKILL = "people.view_employeeskill"
ALERT_DAYS = 7
# Seuils du Planning (bloc 6.1, E60) : au-delà de 75 % d'occupation, la personne est en rouge.
OVERLOAD = Decimal("0.75")


def _qty(value) -> str:
    return f"{value.normalize():f}" if value is not None else "—"


def _item(id, kind, code, title, detail, *, color="", date=None, overdue=False) -> dict:
    return {
        "id": id,
        "kind": kind,
        "code": code,
        "title": title,
        "detail": detail,
        "state": "",
        "state_label": "",
        "color": color,
        "date": date,
        "overdue": overdue,
    }


def _machine(asset):
    """Machine racine d'un actif (paramètre d'un composant : la fiche de sa machine)."""
    from apps.work.selectors import machine_of

    return machine_of(asset)


def parameter_approvals(user, filters) -> dict:
    """Modifications de paramètres critiques en attente d'approbation (règle 4, lot 18.1)."""
    from apps.assets.models import ChangeStatus, ParameterChange

    rows = (
        ParameterChange.objects.filter(
            status=ChangeStatus.PENDING_APPROVAL,
            parameter__asset__site_id__in=base._site_ids(user, APPROVE_CHANGE, filters),
        )
        .select_related("parameter", "parameter__asset", "requested_by")
        .order_by("requested_at")
    )
    rows = base._restrict(rows, filters, "parameter__asset__path")
    items = []
    for change in rows[: base.LIMIT]:
        machine = _machine(change.parameter.asset)
        items.append(
            _item(
                machine.pk,
                "asset",
                machine.code,
                change.parameter.name,
                _("%(old)s → %(new)s · %(who)s · %(reason)s")
                % {
                    "old": _qty(change.old_value),
                    "new": _qty(change.new_value),
                    "who": change.requested_by.full_name,
                    "reason": change.reason[:80],
                },
                color="amber",
                date=change.requested_at,
            )
        )
    return base._result("parameter_approvals", rows.count(), items)


def parameter_alerts(user, filters) -> dict:
    """Paramètres hors tolérance : dernier relevé de chaque paramètre, s'il est hors tolérance
    et date de moins de 7 jours (lot 18.2)."""
    from apps.assets.models import ParameterReading, ReadingStatus

    since = timezone.now() - timedelta(days=ALERT_DAYS)
    latest = ParameterReading.objects.filter(parameter=OuterRef("parameter")).order_by(
        "-read_at", "-created_at"
    )
    rows = (
        ParameterReading.objects.filter(
            read_at__gte=since,
            parameter__asset__site_id__in=base._site_ids(user, VIEW_READING, filters),
            parameter__asset__deleted_at__isnull=True,
        )
        .annotate(latest_id=Subquery(latest.values("pk")[:1]))
        .filter(status=ReadingStatus.OUT_OF_TOLERANCE)
        .select_related("parameter", "parameter__asset", "parameter__unit")
        .order_by("-read_at")
    )
    rows = [
        row
        for row in base._restrict(rows, filters, "parameter__asset__path")
        if row.pk == row.latest_id
    ]
    items = []
    for reading in rows[: base.LIMIT]:
        parameter = reading.parameter
        machine = _machine(parameter.asset)
        unit = f" {parameter.unit.code}" if parameter.unit_id else ""
        items.append(
            _item(
                machine.pk,
                "asset",
                machine.code,
                parameter.name,
                _("%(value)s%(unit)s (tolérance %(min)s – %(max)s)")
                % {
                    "value": _qty(reading.value),
                    "unit": unit,
                    "min": _qty(reading.min_value),
                    "max": _qty(reading.max_value),
                },
                color="red",
                date=reading.read_at,
                overdue=True,
            )
        )
    return base._result("parameter_alerts", len(rows), items)


def assignments_to_reassign(user, filters) -> dict:
    """Affectations à réaffecter (absence de l'intervenant, règle 15, lot 13.1)."""
    from apps.work.models import WorkOrder
    from apps.work.services import planning

    rows = []
    for site_id in base._site_ids(user, PLAN, filters):
        rows.extend(planning.to_reassign(user, site_id=site_id))
    rows.sort(key=lambda row: row.get("start") or timezone.now())
    orders = WorkOrder.objects.in_bulk([row["work_order"] for row in rows if row.get("work_order")])
    items = []
    for row in rows[: base.LIMIT]:
        order = orders.get(row.get("work_order"))
        items.append(
            _item(
                row.get("work_order"),
                "work_order",
                order.code if order else row.get("code", ""),
                order.title if order else row.get("title", ""),
                " · ".join(filter(None, [row.get("employee_name", ""), row.get("reason", "")])),
                color="amber",
                date=row.get("start"),
            )
        )
    return base._result("assignments_to_reassign", len(rows), items)


def week_load(user, filters) -> dict:
    """Charge de la semaine : heures planifiées, capacité et taux par site ; personnes au-delà
    de 75 % d'occupation (seuils du Planning)."""
    from apps.people.models import Employee
    from apps.work.services import planning

    today = timezone.now().astimezone(base._tz(user)).date()
    monday = today - timedelta(days=today.weekday())
    sunday = monday + timedelta(days=6)
    load = capacity = Decimal(0)
    per_person: dict = {}
    for site_id in base._site_ids(user, PLAN, filters):
        data = planning.events(user, site_id=site_id, start=monday, end=sunday)
        for row in data["loads"]:
            entry = per_person.setdefault(row["employee"], [Decimal(0), Decimal(0)])
            entry[0] += row["load"]
            entry[1] += row["capacity"]
            load += row["load"]
            capacity += row["capacity"]
    busy = sorted(
        (
            (person, hours, available)
            for person, (hours, available) in per_person.items()
            if available > 0 and hours / available > OVERLOAD
        ),
        key=lambda row: row[1] / row[2],
        reverse=True,
    )
    names = Employee.objects.in_bulk([row[0] for row in busy])
    items = [
        _item(
            person,
            "employee",
            names[person].employee_number if person in names else "",
            names[person].full_name if person in names else "",
            _("%(load)s h / %(capacity)s h (%(rate)s %%)")
            % {
                "load": _qty(hours.quantize(Decimal("0.1"))),
                "capacity": _qty(available.quantize(Decimal("0.1"))),
                "rate": int(hours / available * 100),
            },
            color="red",
        )
        for person, hours, available in busy[: base.LIMIT]
    ]
    values = [
        base._value("load", _("Heures planifiées"), load, "h"),
        base._value("capacity", _("Capacité"), capacity, "h"),
        base._value("rate", _("Taux de charge"), load / capacity if capacity else None, "%"),
    ]
    return base._result("week_load", len(busy), items, values)


def training_needs(user, filters) -> dict:
    """Besoins de formation : personnes actives sous le niveau cible de leur fonction (lot 14.1)."""
    from apps.people.models import Employee
    from apps.people.services.skills import skill_gaps

    people = (
        Employee.objects.filter(
            site_id__in=base._site_ids(user, VIEW_SKILL, filters),
            status="ACTIVE",
            job_title__isnull=False,
        )
        .select_related("job_title")
        .order_by("last_name", "first_name")
    )
    gaps = skill_gaps(list(people))
    gaps.sort(key=lambda row: -len(row[1]))
    items = [
        _item(
            person.pk,
            "employee",
            person.employee_number,
            person.full_name,
            " · ".join(f"{skill.name} {level}/{target}" for skill, level, target in missing[:3])
            + (f" (+{len(missing) - 3})" if len(missing) > 3 else ""),
            color="amber",
        )
        for person, missing in gaps[: base.LIMIT]
    ]
    values = [
        base._value("people", _("Personnes concernées"), len(gaps)),
        base._value("gaps", _("Écarts à combler"), sum(len(row[1]) for row in gaps)),
    ]
    return base._result("training_needs", len(gaps), items, values)
