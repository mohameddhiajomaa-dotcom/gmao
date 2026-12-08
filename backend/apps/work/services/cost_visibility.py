"""Montants de main-d'œuvre (E56) : visibles avec `work.view_labor_cost` sur le site de l'OT ;
une portée de plusieurs sites exige la permission sur chacun (sinon un total révélerait le coût
d'un site non autorisé). Les heures restent visibles de tous les lecteurs."""

from apps.core.rbac import has_site_perm

PERM = "work.view_labor_cost"
LABOR_FIELDS = ("labor_cost", "estimated_cost", "total_cost")


def can_see_labor(user, site_ids) -> bool:
    site_ids = [site_id for site_id in site_ids if site_id is not None]
    return bool(site_ids) and all(has_site_perm(user, PERM, site_id) for site_id in site_ids)


def mask_block(block: dict) -> dict:
    """Bloc de coûts {labor, parts, services, total} sans la main-d'œuvre ni le total."""
    return {**block, "labor": None, "total": None}
