"""Routes, plans des modèles et 18 mois d'OT préventifs de démonstration (lot 16.2).

Une route hebdomadaire par site (quatre machines, gamme « Ronde d'inspection ») ; des plans sur
les modèles de robot, de centre d'usinage, de convoyeur et de four ; l'historique des plans
calendaires (mensuels à annuels, et les 12 dernières semaines des routes) jusqu'à environ 300 OT
au total. Les OT d'historique sont écrits directement (comme la génération) : environ 7 %
annulés (échéance sautée), quelques-uns réalisés en retard, et trois échéances récentes encore
ouvertes. Pointage du personnel du site (coûts), tâches « OK », sans pièces. Idempotent ; aucun
e-mail."""

import random
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.assets.models import Asset, MachineTemplate
from apps.core.models import LookupValue, Organisation, Site, User
from apps.core.services.notifications import suppressed
from apps.locations.models import Location
from apps.people.models import Employee, Team
from apps.preventive.models import (
    InspectionRoute,
    JobPlan,
    PMPlan,
    PMPlanStatus,
    TemplatePmPlan,
    TriggerType,
)
from apps.preventive.services import generation, job_plans, plans, routes, schedule
from apps.preventive.services import templates as pm_templates
from apps.work.models import BaseState, WorkOrder, WorkOrderStatus, WorkOrderStatusHistory

HISTORY_DAYS = 548
TARGET_TOTAL = 300
ROUTE_WEEKS = 12
D = Decimal
INSTRUCTIONS = (
    "Écouter les bruits anormaux",
    "Rechercher les fuites d'huile et d'air",
    "Contrôler les protecteurs",
    "Relever la température du moteur",
)
# Modèle → (gamme, déclencheur, intervalle, unité)
TEMPLATE_PLANS = {
    "ROB-KR210": (("GM-ROB-T", "TIME", 3, "MONTH"), ("GM-ROB-A", "TIME", 1, "YEAR")),
    "CNC-DMU50": (("GM-USI", "TIME", 1, "MONTH"), ("GM-BRO", "METER", 2000, "")),
    "CNV-RLX": (("GM-CNV", "TIME", 1, "MONTH"),),
    "FOU-TT": (("GM-FOU", "TIME", 3, "MONTH"),),
}


def _summary(org) -> str:
    route_count = InspectionRoute.objects.filter(site__organisation=org).count()
    template_count = TemplatePmPlan.objects.filter(template__organisation=org).count()
    history = WorkOrder.objects.filter(
        organisation=org, pm_plan__isnull=False, base_state__in=["CLOSED", "CANCELLED"]
    ).count()
    total = WorkOrder.objects.filter(organisation=org).count()
    return (
        f"préventif (historique) : {route_count} routes, {template_count} plans de modèles, "
        f"{history} OT préventifs terminés ou sautés ; {total} OT au total"
    )


def _aware(day: date, hour: float) -> datetime:
    moment = datetime.combine(day, time(0)) + timedelta(hours=hour)
    return timezone.make_aware(moment)


def _preventive_type(org) -> LookupValue:
    return (
        LookupValue.objects.filter(
            organisation=org, domain="wo_type", system_category="PREVENTIVE_TIME"
        )
        .order_by("rank")
        .first()
    )


def _routes(org, today: date) -> list[PMPlan]:
    gamme = job_plans.save_job_plan(
        JobPlan(
            organisation=org,
            code="GM-RONDE",
            name="Ronde d'inspection",
            description="Tour des machines : sens en éveil, sans démontage.",
        ),
        tasks=[
            {
                "description": "Contrôle visuel : fuites, bruits, vibrations",
                "duration_hours": D("0.25"),
                "result_type": "CHECK",
            },
            {
                "description": "Relever la température du moteur (°C)",
                "duration_hours": D("0.1"),
                "result_type": "MEASURE",
            },
        ],
        parts=[],
        skills=[],
    )
    gamme = job_plans.activate(gamme)
    wo_type = _preventive_type(org)
    created = []
    monday = today + timedelta(days=(7 - today.weekday()) % 7 or 7)
    for index, site in enumerate(Site.objects.filter(organisation=org).order_by("code")):
        machines = list(
            Asset.objects.filter(site=site, node_type="MACHINE", status="IN_SERVICE").order_by(
                "code"
            )
        )
        if not machines:
            continue
        step = max(1, len(machines) // 4)
        stops = machines[::step][:4]
        zone = stops[0].location or Location.objects.filter(site=site).order_by("path").first()
        route = routes.save_route(
            InspectionRoute(
                site=site,
                code=f"RT-{site.code}-01",
                name=f"Ronde hebdomadaire {site.code}",
                description="Une fois par semaine, le lundi matin.",
                location=zone,
            ),
            stops=[
                {"asset": machine, "instructions": INSTRUCTIONS[rank % len(INSTRUCTIONS)]}
                for rank, machine in enumerate(stops)
            ],
        )
        created.append(
            plans.save_plan(
                PMPlan(
                    site=site,
                    code=f"PM-RT-{site.code}",
                    name=f"Ronde hebdomadaire · {site.code}",
                    job_plan=gamme,
                    route=route,
                    wo_type=wo_type,
                    team=Team.objects.filter(site=site).order_by("code").first(),
                    lead_time_days=2,
                ),
                triggers=[
                    {
                        "trigger_type": TriggerType.TIME,
                        "interval_value": 1,
                        "interval_unit": "WEEK",
                        "schedule_mode": "FIXED",
                        "anchor_date": monday + timedelta(days=index),
                    }
                ],
            )
        )
    return created


def _template_plans(org) -> None:
    gammes = {gamme.code: gamme for gamme in JobPlan.objects.filter(organisation=org)}
    for code, rows in TEMPLATE_PLANS.items():
        template = (
            MachineTemplate.objects.filter(
                organisation=org, code=code, status__in=["ACTIVE", "DRAFT"]
            )
            .order_by("-version")
            .first()
        )
        if template is None:
            continue
        for gamme_code, kind, value, unit in rows:
            if gamme_code not in gammes:
                continue
            fields = {
                "job_plan": gammes[gamme_code],
                "trigger_type": kind,
                "interval_value": value if kind == "TIME" else None,
                "interval_unit": unit,
                "meter_interval": D(value) if kind == "METER" else None,
            }
            if template.status == "DRAFT":
                pm_templates.add_template_plan(template, **fields)
            else:  # jeu de démonstration : plans posés sur la version active
                TemplatePmPlan.objects.create(template=template, **fields)


def _past_dues(plan: PMPlan, today: date) -> list[date]:
    trigger = plan.triggers.first()
    if trigger is None or trigger.trigger_type != TriggerType.TIME:
        return []
    anchor = trigger.anchor_date
    if plan.route_id:
        horizon = ROUTE_WEEKS
        dues = [anchor - timedelta(weeks=k) for k in range(1, horizon + 1)]
    elif trigger.interval_unit in ("MONTH", "YEAR"):
        dues, k = [], 1
        limit = today - timedelta(days=HISTORY_DAYS)
        while True:
            day = schedule.shift(
                anchor, -k * trigger.interval_value, trigger.interval_unit, keep_day=anchor.day
            )
            if day < limit:
                break
            dues.append(day)
            k += 1
    else:
        return []
    return sorted(day for day in dues if day < today)


def _status(org, state) -> WorkOrderStatus:
    return (
        WorkOrderStatus.objects.filter(organisation=org, base_state=state).order_by("rank").first()
    )


def _history_order(plan, due, outcome, *, delay, hour, ctx) -> WorkOrder:
    from apps.work.models import WorkOrderTask
    from apps.work.services import labor, orders

    job_plan = plan.job_plan
    created_at = _aware(due - timedelta(days=plan.lead_time_days), 6)
    work_order = orders.create_work_order(
        user=ctx["manager"],
        title=plan.name,
        wo_type=plan.wo_type,
        asset=plan.asset,
        location=plan.route.location if plan.route_id else plan.location,
        priority=plan.priority,
        team=plan.team,
        description="\n\n".join(
            p for p in (job_plan.description, job_plan.safety_instructions) if p
        ),
        due_date=_aware(due, 16),
        estimated_hours=job_plan.estimated_hours,
        requires_loto=job_plan.requires_loto,
        pm_plan=plan,
        pm_due_date=due,
    )
    stops = generation.copy_tasks(work_order, plan)
    statuses = ctx["statuses"]
    steps = [
        (
            work_order.status,
            statuses[BaseState.APPROVED],
            created_at,
            f"Généré par le plan {plan.code} (échéance du {due:%d/%m/%Y}).",
        )
    ]
    fields: dict = {"created_at": created_at}
    if outcome == "CANCELLED":
        steps.append(
            (
                statuses[BaseState.APPROVED],
                statuses[BaseState.CANCELLED],
                _aware(due + timedelta(days=2), 9),
                "Machine réservée par la production : échéance sautée.",
            )
        )
        fields.update(status=statuses[BaseState.CANCELLED], base_state=BaseState.CANCELLED)
    elif outcome == "OPEN":
        fields.update(status=statuses[BaseState.APPROVED], base_state=BaseState.APPROVED)
    else:
        start = _aware(due + timedelta(days=delay), hour)
        hours = max(D("0.5"), (job_plan.estimated_hours or D(1)) * len(stops)).quantize(D("0.01"))
        end = start + timedelta(hours=float(hours))
        WorkOrder.objects.filter(pk=work_order.pk).update(
            status=statuses[BaseState.IN_PROGRESS],
            base_state=BaseState.IN_PROGRESS,
            actual_start=start,
        )
        work_order.refresh_from_db()
        crew = ctx["crews"].get(plan.site_id) or []
        if crew:
            labor.add_time_entry(
                work_order,
                user=ctx["admin"],
                employee=crew[ctx["turn"] % len(crew)],
                started_at=start,
                hours=hours,
            )
            ctx["turn"] += 1
        WorkOrderTask.objects.filter(work_order=work_order).update(result="OK", done_at=end)
        steps += [
            (statuses[BaseState.APPROVED], statuses[BaseState.IN_PROGRESS], start, ""),
            (statuses[BaseState.IN_PROGRESS], statuses[BaseState.COMPLETED], end, ""),
            (
                statuses[BaseState.COMPLETED],
                statuses[BaseState.CLOSED],
                end + timedelta(hours=20),
                "",
            ),
        ]
        fields.update(
            status=statuses[BaseState.CLOSED], base_state=BaseState.CLOSED, actual_end=end
        )
    for from_status, to_status, moment, comment in steps:
        row = WorkOrderStatusHistory.objects.create(
            work_order=work_order,
            from_status=from_status,
            to_status=to_status,
            changed_by=ctx["manager"],
            comment=comment,
        )
        WorkOrderStatusHistory.objects.filter(pk=row.pk).update(changed_at=moment)
    WorkOrder.objects.filter(pk=work_order.pk).update(**fields)
    return work_order


def _history(org, today: date, rng, route_plans: list[PMPlan]) -> None:
    users = {user.email: user for user in User.objects.filter(organisation=org)}
    crews: dict = {}
    for employee in (
        Employee.objects.filter(
            organisation=org, job_title__code__in=["TECH", "CHEF"], status="ACTIVE"
        )
        .exclude(contract_type="SUBCONTRACTOR")
        .order_by("employee_number")
    ):
        crews.setdefault(employee.site_id, []).append(employee)
    ctx = {
        "manager": users["responsable@demo.gmao"],
        "admin": users["admin@demo.gmao"],
        "crews": crews,
        "turn": 0,
        "statuses": {
            state: _status(org, state)
            for state in (
                BaseState.APPROVED,
                BaseState.IN_PROGRESS,
                BaseState.COMPLETED,
                BaseState.CLOSED,
                BaseState.CANCELLED,
            )
        },
    }
    budget = max(0, TARGET_TOTAL - WorkOrder.objects.filter(organisation=org).count())
    machine_plans = (
        PMPlan.objects.filter(
            site__organisation=org, route__isnull=True, status=PMPlanStatus.ACTIVE
        )
        .select_related("job_plan", "asset", "location", "site", "wo_type", "team")
        .order_by("code")
    )
    selected: list[tuple[PMPlan, list[date]]] = []
    count = 0
    for plan in [*route_plans, *machine_plans]:
        if count >= budget:
            break
        dues = _past_dues(plan, today)
        if dues:
            selected.append((plan, dues))
            count += len(dues)
    left_open = 0
    for index, (plan, dues) in enumerate(selected):
        for rank, due in enumerate(dues):
            last = rank == len(dues) - 1
            roll = rng.random()
            if last and index % 9 == 4 and (today - due).days <= 35 and left_open < 3:
                outcome, delay = "OPEN", 0
                left_open += 1
            elif roll < 0.07:
                outcome, delay = "CANCELLED", 0
            elif roll < 0.14:
                outcome, delay = "DONE", rng.randint(9, 24)  # réalisé en retard
            else:
                outcome, delay = "DONE", rng.randint(-2, 4)
            if outcome == "DONE" and due + timedelta(days=delay) >= today:
                delay = max(-2, (today - due).days - 1)
            _history_order(plan, due, outcome, delay=delay, hour=rng.uniform(7, 14), ctx=ctx)
        done = (
            plan.work_orders.filter(base_state=BaseState.CLOSED)
            .exclude(actual_end__isnull=True)
            .order_by("-actual_end")
            .first()
        )
        if done is not None:
            plan.last_completed_on = timezone.localdate(done.actual_end)
            plan.save(update_fields=["last_completed_on", "updated_at"])
        plans.refresh(plan)


@transaction.atomic
def seed_preventive_history(org: Organisation) -> str:
    if InspectionRoute.all_objects.filter(site__organisation=org).exists():
        return _summary(org)
    rng = random.Random(1602)  # noqa: S311 - jeu de démonstration reproductible
    today = timezone.localdate()
    with suppressed():
        route_plans = _routes(org, today)
        _template_plans(org)
        _history(org, today, rng, route_plans)
        generation.generate_due(today, plans=route_plans)
    return _summary(org)
