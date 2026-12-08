"""Organigramme (SPEC 9.2) : arbre des personnes par responsable hiérarchique."""

from apps.people.models import Employee


def _sort_key(employee: Employee) -> tuple[str, str]:
    title = employee.job_title.name if employee.job_title_id else ""
    return (title, employee.full_name)


def _node(employee: Employee, reports: list[dict]) -> dict:
    return {
        "id": employee.pk,
        "full_name": employee.full_name,
        "job_title_name": employee.job_title.name if employee.job_title_id else "",
        "team_name": employee.team.name if employee.team_id else "",
        "site_code": employee.site.code,
        "status": employee.status,
        "is_external": employee.is_external,
        "reports": reports,
    }


def org_chart(employees) -> list[dict]:
    """Racines = personnes sans responsable dans l'ensemble donné ; une boucle (impossible par
    les services) est coupée au premier nœud déjà placé."""
    rows = sorted(employees.select_related("job_title", "team", "site"), key=_sort_key)
    by_id = {row.pk: row for row in rows}
    children: dict = {}
    for row in rows:
        if row.manager_id in by_id:
            children.setdefault(row.manager_id, []).append(row)
    placed: set = set()

    def build(employee: Employee) -> dict:
        placed.add(employee.pk)
        reports = [
            build(child) for child in children.get(employee.pk, []) if child.pk not in placed
        ]
        return _node(employee, reports)

    roots = [build(row) for row in rows if row.manager_id not in by_id]
    for row in rows:  # boucles : un nœud non placé devient racine
        if row.pk not in placed:
            roots.append(build(row))
    return roots
