"""Droits sur un OT qui dépendent de l'OT (E32) : le technicien exécute les siens
(`execute_own_workorder`), le chef d'équipe ceux de son équipe (`execute_team_workorder`) ;
les autres permissions valent par site (règle 18)."""

from apps.core.rbac import has_site_perm

EXECUTE = "work.execute_workorder"
EXECUTE_OWN = "work.execute_own_workorder"
EXECUTE_TEAM = "work.execute_team_workorder"
CHANGE = "work.change_workorder"
PLAN = "work.plan_workorder"


def employee_of(user):
    """Fiche du personnel liée au compte (mise en cache sur l'utilisateur)."""
    if not getattr(user, "is_authenticated", False):
        return None
    cache = user.__dict__.setdefault("_work_employee", {})
    if "employee" not in cache:
        from apps.people.models import Employee

        cache["employee"] = Employee.objects.filter(user=user).first()
    return cache["employee"]


def led_team_ids(user) -> set:
    employee = employee_of(user)
    if employee is None:
        return set()
    from apps.people.models import Team

    return set(Team.objects.filter(leader=employee).values_list("pk", flat=True))


def involved_employee_ids(work_order) -> set:
    """Personnes de l'OT : son responsable et ses intervenants prévus."""
    ids = {work_order.lead_employee_id} - {None}
    assignments = getattr(work_order, "assignments", None)
    if assignments is not None:
        ids |= set(assignments.exclude(employee__isnull=True).values_list("employee_id", flat=True))
    return ids


def is_own(user, work_order) -> bool:
    employee = employee_of(user)
    return employee is not None and employee.pk in involved_employee_ids(work_order)


def is_team(user, work_order) -> bool:
    teams = led_team_ids(user)
    if not teams:
        return False
    if work_order.team_id in teams:
        return True
    from apps.people.models import Employee

    return Employee.objects.filter(
        pk__in=involved_employee_ids(work_order), team_id__in=teams
    ).exists()


def has_wo_perm(user, perm: str, work_order) -> bool:
    site_id = work_order.site_id
    if has_site_perm(user, perm, site_id):
        return True
    if perm != EXECUTE:
        return False
    if has_site_perm(user, EXECUTE_OWN, site_id) and is_own(user, work_order):
        return True
    return has_site_perm(user, EXECUTE_TEAM, site_id) and is_team(user, work_order)


def can_change(user, work_order) -> bool:
    return has_site_perm(user, CHANGE, work_order.site_id)


def can_execute(user, work_order) -> bool:
    return has_wo_perm(user, EXECUTE, work_order)


def can_assign(user, work_order) -> bool:
    """Prévoir ou réaffecter la main d'œuvre : planificateur, ou chef de l'équipe de l'OT."""
    site_id = work_order.site_id
    if has_site_perm(user, PLAN, site_id) or has_site_perm(user, CHANGE, site_id):
        return True
    return has_site_perm(user, EXECUTE_TEAM, site_id) and is_team(user, work_order)
