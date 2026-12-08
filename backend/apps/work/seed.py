"""Jeu de démonstration des interventions (lot 6.1) : l'état du jour — 10 demandes (4 à trier,
1 rejetée, 1 fusionnée, 4 converties) et 8 OT à différents états, dont un OT en cours sur la
presse PR-630 avec la checklist, un pointage et une pièce. Le lot 6.2 ajoute 18 mois
d'historique. Ne fait rien si l'organisation a déjà des DI ou des OT."""

from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.assets.models import Asset
from apps.core.models import LookupValue, Organisation, User
from apps.core.rbac import has_site_perm
from apps.inventory.models import Item
from apps.people.models import Employee, Team, Trade
from apps.work.models import (
    BaseState,
    WorkOrder,
    WorkOrderAssignment,
    WorkOrderPart,
    WorkOrderStatus,
    WorkRequest,
)
from apps.work.services import labor, orders, requests, resources, tasks, workflow

S = BaseState

# (clé, compte du demandeur, machine, titre, urgence, arrêt, il y a (heures))
REQUESTS = (
    ("cp01", "chef.equipe@demo.gmao", "CP-01", "Pression d'air instable", "URGENT", False, 0.7),
    (
        "rs05",
        "demandeur@demo.gmao",
        "RS-05",
        "La torche crache pendant la soudure",
        "NORMAL",
        False,
        3,
    ),
    (
        "cv01",
        "technicien@demo.gmao",
        "CV-01",
        "Bruit de roulement sur le convoyeur",
        "LOW",
        False,
        26,
    ),
    ("cu02", "magasinier@demo.gmao", "CU-02", "Fuite de liquide de coupe", "NORMAL", False, 5),
    ("pr250", "demandeur@demo.gmao", "PR-250", "Voyant d'huile allumé", "NORMAL", False, 30),
    (
        "cp01b",
        "demandeur@demo.gmao",
        "CP-01",
        "Le compresseur ne monte pas en pression",
        "NORMAL",
        False,
        0.5,
    ),
    ("pr630", "chef.equipe@demo.gmao", "PR-630", "Fuite sur le vérin principal", "URGENT", True, 4),
    ("pr400", "technicien@demo.gmao", "PR-400", "Fuite d'huile vérin coussin", "NORMAL", False, 50),
    ("cu01", "chef.equipe@demo.gmao", "CU-01", "La broche chauffe", "NORMAL", False, 20),
    ("cv02", "demandeur@demo.gmao", "CV-02", "La bande patine au démarrage", "LOW", False, 70),
)


def _status(org, state) -> WorkOrderStatus:
    return (
        WorkOrderStatus.objects.filter(organisation=org, base_state=state).order_by("rank").first()
    )


def _move(work_order, user, *states, comment=""):
    for state in states:
        work_order = workflow.apply_transition(
            work_order,
            to_status=_status(work_order.organisation, state),
            user=user,
            comment=comment,
        )
    return work_order


def _need(work_order, user, trade, *, employee=None, hours="4", headcount=1):
    labor.save_assignment(
        WorkOrderAssignment(
            work_order=work_order,
            trade=trade,
            employee=employee,
            planned_hours=Decimal(hours),
            headcount=headcount,
        ),
        user=user,
    )


@transaction.atomic
def seed_work(org: Organisation) -> str:
    """DI et OT en cours (lot 6.1)."""
    if (
        WorkRequest.all_objects.filter(organisation=org).exists()
        or WorkOrder.all_objects.filter(organisation=org).exists()
    ):
        _seed_parts_to_prepare(org)
        return _summary(org)
    users = {user.email: user for user in User.objects.filter(organisation=org)}
    manager = users["responsable@demo.gmao"]
    planner = users["methodes@demo.gmao"]
    machines = {
        asset.code: asset
        for asset in Asset.objects.filter(site__organisation=org, node_type="MACHINE")
    }
    trades = {trade.code: trade for trade in Trade.objects.filter(organisation=org)}
    staff = {row.employee_number: row for row in Employee.objects.filter(organisation=org)}
    teams = {team.code: team for team in Team.objects.filter(site__organisation=org)}
    corrective = LookupValue.objects.get(organisation=org, domain="wo_type", code="CORR")
    now = timezone.now()

    created: dict[str, WorkRequest] = {}
    for key, email, code, title, urgency, stopped, hours_ago in REQUESTS:
        request = requests.create_request(
            user=users[email],
            asset=machines[code],
            title=title,
            urgency=urgency,
            production_stopped=stopped,
        )
        WorkRequest.objects.filter(pk=request.pk).update(
            requested_at=now - timedelta(hours=hours_ago)
        )
        request.refresh_from_db()
        created[key] = request

    requests.reject_request(
        created["pr250"], user=manager, reason="Doublon de la demande précédente"
    )
    requests.merge_request(created["cp01b"], into=created["cp01"], user=manager)

    # OT nés des DI converties par le responsable (directement « Approuvé »).
    press = requests.convert_request(
        created["pr630"], user=manager, team=teams["EQ-MEC"], lead_employee=staff["M0003"]
    )
    cushion = requests.convert_request(created["pr400"], user=manager, team=teams["EQ-MEC"])
    spindle = requests.convert_request(created["cu01"], user=manager, team=teams["EQ-ELA"])
    belt = requests.convert_request(created["cv02"], user=manager, team=teams["EQ-MEC"])

    # OT saisis directement.
    guard = orders.create_work_order(
        user=planner,
        title="Contrôle du capot de protection",
        wo_type=corrective,
        asset=machines["PM-160"],
        priority=4,
    )
    harness = orders.create_work_order(
        user=planner,
        title="Remplacement du faisceau de l'axe 3",
        wo_type=corrective,
        asset=machines["RS-02"],
        priority=3,
        team=teams["EQ-ELA"],
    )
    hose = orders.create_work_order(
        user=manager,
        title="Remplacement du flexible haute pression",
        wo_type=corrective,
        asset=machines["PR-250"],
        priority=2,
        team=teams["EQ-MEC"],
        due_date=now + timedelta(days=2),
    )
    torch = orders.create_work_order(
        user=manager,
        title="Remplacement de la torche",
        wo_type=corrective,
        asset=machines["RS-04"],
        priority=2,
        team=teams["EQ-ELA"],
        lead_employee=staff["M0011"],
    )

    for work_order, trade, hours in (
        (press, "MEC", "6"),
        (cushion, "HYD", "3"),
        (spindle, "ELE", "4"),
        (belt, "MEC", "2"),
        (guard, "MEC", "1"),
        (harness, "ELE", "5"),
        (hose, "HYD", "2"),
        (torch, "AUT", "3"),
    ):
        _need(work_order, manager, trades[trade], hours=hours)
    _need(press, manager, trades["MEC"], employee=staff["M0006"], hours="6")
    _need(torch, manager, trades["ELE"], employee=staff["M0011"], hours="3")

    _move(harness, planner, S.WAITING_APPROVAL)
    _move(hose, manager, S.APPROVED)
    _move(belt, manager, S.PLANNED)
    _move(cushion, manager, S.WAITING_PARTS, comment="Joint de vérin commandé")
    _move(torch, manager, S.APPROVED, S.IN_PROGRESS)

    # La presse PR-630 : en cours, checklist, pointage, pièce utilisée.
    technician = users["technicien@demo.gmao"]
    press = _move(press, manager, S.IN_PROGRESS)
    lockout = tasks.add_task(
        press, user=manager, description="Consigner la presse (sectionneur Q1)"
    )
    tasks.add_task(press, user=manager, description="Remplacer les joints du vérin principal")
    tasks.add_task(
        press,
        user=manager,
        description="Mesurer la pression de service",
        result_type="MEASURE",
        expected_min=Decimal("180"),
        expected_max=Decimal("220"),
    )
    tasks.record_result(lockout, user=technician, result="OK")
    labor.add_time_entry(
        press,
        user=technician,
        employee=staff["M0006"],
        started_at=now - timedelta(hours=2),
        hours=Decimal("1.5"),
    )
    seal = (
        Item.objects.filter(organisation=org, reference_cost__isnull=False, name__icontains="joint")
        .order_by("code")
        .first()
    )
    part = (
        WorkOrderPart(work_order=press, item=seal, quantity_planned=Decimal("2"))
        if seal is not None
        else WorkOrderPart(
            work_order=press,
            description="Jeu de joints de vérin Ø80",
            quantity_planned=Decimal("1"),
            unit_cost=Decimal("45.000"),
        )
    )
    part.quantity_used = part.quantity_planned
    resources.save_part(part, user=technician)
    _seed_parts_to_prepare(org)
    return _summary(org)


def _seed_parts_to_prepare(org: Organisation) -> None:
    """Pièces prévues, pas encore sorties, sur les OT approuvés ou planifiés du jeu (widget
    « Pièces à préparer » du magasinier, lot 7.2) : deux articles de la nomenclature de chaque
    machine. Idempotent, y compris sur une base déjà remplie."""
    from apps.assets.models import BomLine

    targets = WorkOrder.objects.filter(
        organisation=org, base_state__in=[S.APPROVED, S.PLANNED], asset__isnull=False
    ).order_by("code")
    if WorkOrderPart.objects.filter(work_order__in=targets).exists():
        return
    manager = User.objects.filter(organisation=org, email="responsable@demo.gmao").first()
    for work_order in targets[:3]:
        lines = (
            BomLine.objects.filter(asset__path__startswith=work_order.asset.path)
            .select_related("item")
            .order_by("item__code")[:2]
        )
        for line in lines:
            resources.save_part(
                WorkOrderPart(
                    work_order=work_order, item=line.item, quantity_planned=line.installed_quantity
                ),
                user=manager,
            )


def _summary(org) -> str:
    request_count = WorkRequest.objects.filter(organisation=org).count()
    open_orders = WorkOrder.objects.filter(organisation=org).exclude(
        base_state__in=[S.CLOSED, S.CANCELLED]
    )
    return f"{request_count} demandes, {open_orders.count()} ordres de travail en cours"


# Historique (lot 6.2, E33) : 18 mois d'interventions clôturées pour la démonstration et les
# indicateurs du lot 7. Déterministe, sans notification, horodatages réécrits après coup.

# Classes de défaillance plausibles par famille de machines.
FAILURE_CLASSES = {
    "PRS-H": ("HYD", "MEC"),
    "PRS-M": ("MEC", "ELE"),
    "CMP": ("UTI", "MEC"),
    "ROB": ("AUT", "ELE"),
    "CNC": ("MEC", "ELE", "AUT"),
    "CNV": ("MEC", "ELE"),
    "FOU": ("UTI", "ELE"),
    "PNT": ("UTI", "AUT"),
}
ADD_REQUEST = "work.add_workrequest"
FREQUENT = ("PR-250", "CP-01", "RS-03")  # pannes répétées : 6 OT chacune au moins
HISTORY_DAYS = 548  # environ 18 mois


def _signature_png() -> bytes:
    import io

    from PIL import Image, ImageDraw

    image = Image.new("RGB", (300, 90), "white")
    draw = ImageDraw.Draw(image)
    points = [(15 + x * 9, 50 + (12 if x % 4 < 2 else -14) + (x % 3) * 3) for x in range(30)]
    draw.line(points, fill="#111827", width=3)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _history_present(org) -> bool:
    limit = timezone.now() - timedelta(days=30)
    return WorkOrder.all_objects.filter(
        organisation=org, base_state=S.CLOSED, actual_end__lt=limit
    ).exists()


def _codes_for(org, machine, rng):
    from apps.work.models import FailureCode

    family = machine.asset_class.code if machine.asset_class_id else ""
    choices = FAILURE_CLASSES.get(family, ("MEC", "ELE"))
    cls = FailureCode.objects.get(organisation=org, code=rng.choice(choices))
    problem = rng.choice(list(cls.children.order_by("code")))
    cause = rng.choice(list(problem.children.order_by("code")))
    remedy = rng.choice(list(cause.children.order_by("code")))
    return cls, problem, cause, remedy


def _rewrite_history(work_order, moments) -> None:
    """Horodatages de l'historique des statuts, dans l'ordre des lignes."""
    from apps.work.models import WorkOrderStatusHistory

    rows = list(work_order.status_history.order_by("changed_at", "id"))
    for row, moment in zip(rows, moments, strict=False):
        WorkOrderStatusHistory.objects.filter(pk=row.pk).update(changed_at=moment)


@transaction.atomic
def seed_work_history(org: Organisation) -> str:
    """18 mois d'interventions (lot 6.2)."""
    import random

    from apps.assets.models import BomLine
    from apps.core.services.notifications import suppressed
    from apps.work.services import closure

    if _history_present(org):
        return _history_summary(org)
    rng = random.Random(2026)  # noqa: S311 - jeu de démonstration reproductible
    users = {user.email: user for user in User.objects.filter(organisation=org)}
    admin = users["admin@demo.gmao"]
    manager = users["responsable@demo.gmao"]
    requesters = [
        users[email]
        for email in (
            "chef.equipe@demo.gmao",
            "technicien@demo.gmao",
            "demandeur@demo.gmao",
            "magasinier@demo.gmao",
        )
    ]
    machines = list(
        Asset.objects.filter(site__organisation=org, node_type="MACHINE", status="IN_SERVICE")
        .exclude(code__in=["PR-400"])
        .select_related("asset_class", "site")
        .order_by("code")
    )
    by_code = {machine.code: machine for machine in machines}
    technicians = {}
    for employee in Employee.objects.filter(
        organisation=org, job_title__code__in=["TECH", "CHEF"], status="ACTIVE"
    ).exclude(contract_type="SUBCONTRACTOR"):
        technicians.setdefault(employee.site_id, []).append(employee)
    improvement = LookupValue.objects.get(organisation=org, domain="wo_type", code="AMEL")
    signature = _signature_png()
    now = timezone.now()

    # 40 interventions sur DI : 18 sur les trois machines fréquentes, 22 réparties.
    targets = [by_code[code] for code in FREQUENT for _ in range(6)]
    others = [machine for machine in machines if machine.code not in FREQUENT]
    targets += [rng.choice(others) for _ in range(22)]
    starts = sorted(
        now - timedelta(days=rng.uniform(12, HISTORY_DAYS), hours=rng.uniform(0, 10))
        for _ in targets
    )
    rng.shuffle(targets)
    cancelled_slots = set(rng.sample(range(len(targets)), 4))

    with suppressed():
        for index, (machine, requested_at) in enumerate(zip(targets, starts, strict=True)):
            cls, problem, cause, remedy = _codes_for(org, machine, rng)
            stopped = rng.random() < 0.6
            urgent = stopped or rng.random() < 0.3
            allowed = [
                user for user in requesters if has_site_perm(user, ADD_REQUEST, machine.site_id)
            ] or [manager]
            request = requests.create_request(
                user=rng.choice(allowed),
                asset=machine,
                title=f"{problem.label_fr} ({machine.code})",
                urgency="URGENT" if urgent else rng.choice(["NORMAL", "LOW"]),
                production_stopped=stopped,
            )
            WorkRequest.objects.filter(pk=request.pk).update(
                requested_at=requested_at, created_at=requested_at
            )
            request.refresh_from_db()
            # Un doublon fusionné pour quatre d'entre elles.
            if index % 10 == 3:
                duplicate = requests.create_request(
                    user=rng.choice(allowed),
                    asset=machine,
                    title=f"{machine.code} : même problème",
                    urgency="NORMAL",
                )
                WorkRequest.objects.filter(pk=duplicate.pk).update(
                    requested_at=requested_at + timedelta(minutes=40),
                    created_at=requested_at + timedelta(minutes=40),
                )
                requests.merge_request(duplicate, into=request, user=manager)
                WorkRequest.objects.filter(pk=duplicate.pk).update(
                    triaged_at=requested_at + timedelta(hours=1)
                )
            team = (
                Team.objects.filter(site=machine.site).order_by("code").first()
                if machine.site_id
                else None
            )
            work_order = requests.convert_request(request, user=manager, team=team)
            triaged_at = requested_at + timedelta(minutes=rng.randint(10, 180))
            WorkRequest.objects.filter(pk=request.pk).update(triaged_at=triaged_at)
            WorkOrder.objects.filter(pk=work_order.pk).update(created_at=triaged_at)
            if index in cancelled_slots:
                workflow.apply_transition(
                    work_order,
                    to_status=_status(org, S.CANCELLED),
                    user=manager,
                    comment="Remise en route par l'opérateur, intervention sans objet",
                )
                _rewrite_history(
                    work_order, [triaged_at, triaged_at, triaged_at + timedelta(hours=2)]
                )
                continue
            started_at = triaged_at + timedelta(minutes=rng.randint(15, 600))
            duration = timedelta(hours=rng.uniform(0.75, 8))
            work_order = _move(work_order, manager, S.IN_PROGRESS)
            WorkOrder.objects.filter(pk=work_order.pk).update(actual_start=started_at)
            work_order.refresh_from_db()
            crew = technicians.get(machine.site_id) or [
                staff for staffs in technicians.values() for staff in staffs
            ]
            for person in rng.sample(crew, k=min(len(crew), rng.randint(1, 3))):
                labor.add_time_entry(
                    work_order,
                    user=admin,
                    employee=person,
                    started_at=started_at,
                    hours=Decimal(str(round(duration.total_seconds() / 3600, 2))),
                )
            bom = list(
                BomLine.objects.filter(asset__path__startswith=machine.path).select_related("item")[
                    :20
                ]
            )
            for line in rng.sample(bom, k=min(len(bom), rng.randint(0, 3))):
                resources.save_part(
                    WorkOrderPart(
                        work_order=work_order,
                        item=line.item,
                        quantity_planned=Decimal("1"),
                        quantity_used=Decimal("1"),
                    ),
                    user=admin,
                )
            if stopped:
                orders.update_downtime(
                    work_order,
                    user=admin,
                    production_stopped=True,
                    downtime_start=requested_at,
                    downtime_end=started_at + duration + timedelta(minutes=rng.randint(5, 90)),
                )
            ended_at = started_at + duration
            work_order = _move(work_order, admin, S.COMPLETED)
            WorkOrder.objects.filter(pk=work_order.pk).update(actual_end=ended_at)
            work_order.refresh_from_db()
            work_order, _cleared = closure.save_closure(
                work_order,
                user=admin,
                expected_version=work_order.version,
                failure_class=cls,
                failure_problem=problem,
                failure_cause=cause,
                failure_remedy=remedy,
                completion_report=(
                    f"{cause.label_fr} : {remedy.label_fr.lower()}. "
                    "Essai de bon fonctionnement réalisé."
                ),
            )
            signer = work_order.time_entries.first().employee.full_name
            work_order = closure.sign(work_order, user=admin, name=signer, image=signature)
            closed_at = ended_at + timedelta(hours=rng.uniform(1, 48))
            work_order = _move(work_order, manager, S.CLOSED)
            WorkOrder.objects.filter(pk=work_order.pk).update(
                signed_at=ended_at + timedelta(minutes=10)
            )
            WorkRequest.objects.filter(work_order=work_order).update(updated_at=closed_at)
            _rewrite_history(work_order, [triaged_at, triaged_at, started_at, ended_at, closed_at])

        # 2 OT d'amélioration saisis directement et clôturés (pas de règle 1).
        for code, title in (
            ("CV-01", "Pose d'un capot de protection"),
            ("CU-01", "Ajout d'un graisseur centralisé"),
        ):
            machine = by_code.get(code) or machines[0]
            start = now - timedelta(days=rng.uniform(60, 300))
            work_order = orders.create_work_order(
                user=manager, title=title, wo_type=improvement, asset=machine, priority=4
            )
            work_order = _move(work_order, manager, S.APPROVED, S.IN_PROGRESS)
            WorkOrder.objects.filter(pk=work_order.pk).update(actual_start=start, created_at=start)
            work_order.refresh_from_db()
            crew = technicians.get(machine.site_id) or []
            if crew:
                labor.add_time_entry(
                    work_order, user=admin, employee=crew[0], started_at=start, hours=Decimal("3")
                )
            work_order = _move(work_order, manager, S.COMPLETED, S.CLOSED)
            WorkOrder.objects.filter(pk=work_order.pk).update(actual_end=start + timedelta(hours=3))
            _rewrite_history(
                work_order,
                [
                    start - timedelta(days=2),
                    start - timedelta(days=1),
                    start,
                    start + timedelta(hours=3),
                    start + timedelta(hours=5),
                ],
            )

        # 5 DI rejetées.
        for offset, (code, title) in enumerate(
            (
                ("CV-01", "Le convoyeur fait du bruit"),
                ("CU-03", "Écran de la commande illisible"),
                ("RS-01", "Le robot s'arrête parfois"),
                ("CP-02", "Fuite d'air sur un raccord"),
                ("PM-110", "Le voyant reste allumé"),
            )
        ):
            machine = by_code.get(code) or machines[offset]
            moment = now - timedelta(days=30 + offset * 47)
            allowed = [
                user for user in requesters if has_site_perm(user, ADD_REQUEST, machine.site_id)
            ] or [manager]
            rejected = requests.create_request(
                user=allowed[offset % len(allowed)], asset=machine, title=title, urgency="LOW"
            )
            requests.reject_request(
                rejected, user=manager, reason="Fonctionnement normal constaté sur place"
            )
            WorkRequest.objects.filter(pk=rejected.pk).update(
                requested_at=moment, created_at=moment, triaged_at=moment + timedelta(hours=3)
            )

    # La DI urgente du jour : la presse PR-400 est arrêtée (règle 2, la machine passe en panne).
    # Sans notification (jeu de démonstration) ; la règle 16 retient quand même qui est prévenu.
    press = Asset.objects.get(site__organisation=org, code="PR-400")
    with suppressed():
        requests.create_request(
            user=users["chef.equipe@demo.gmao"],
            asset=press,
            title="Fuite importante sur le vérin coussin : presse arrêtée",
            urgency="URGENT",
            production_stopped=True,
        )
    return _history_summary(org)


def _history_summary(org) -> str:
    history_requests = WorkRequest.objects.filter(organisation=org).count() - 10
    history_orders = WorkOrder.objects.filter(
        organisation=org, base_state__in=[S.CLOSED, S.CANCELLED]
    ).count()
    return (
        f"{history_requests} DI et {history_orders} OT d'historique sur 18 mois ; "
        f"{WorkRequest.objects.filter(organisation=org).count()} DI et "
        f"{WorkOrder.objects.filter(organisation=org).count()} OT au total"
    )
