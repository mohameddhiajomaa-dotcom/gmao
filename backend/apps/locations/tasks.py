from celery import shared_task


@shared_task(name="locations.convert_floor_plan")
def convert_floor_plan(plan_id: str) -> str:
    """Convertit en image la première page du PDF d'un plan d'usine (lot 19.1)."""
    from apps.locations.floor_plans import convert_pdf

    return convert_pdf(plan_id).status
