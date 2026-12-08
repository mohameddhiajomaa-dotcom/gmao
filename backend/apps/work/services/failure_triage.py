"""Bloc 1 : file des défaillances « à classer » et classement (responsable maintenance et
méthodes, droit `work.change_failurecode`). Classer ne touche que les codes : l'OT garde son
statut, sa version et ses coûts, même clôturé ; le constat du technicien peut devenir un
synonyme du mode choisi, pour que la recherche le retrouve la prochaine fois."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _
from rest_framework.exceptions import PermissionDenied

from apps.core.rbac import has_site_perm, writable_sites
from apps.work.models import BaseState, WorkOrder
from apps.work.services.failures import check_chain, clean_synonyms

PERM = "work.change_failurecode"


def to_classify(user):
    return (
        WorkOrder.objects.filter(site__in=writable_sites(user, PERM), failure_to_classify=True)
        .exclude(base_state=BaseState.CANCELLED)
        .select_related("site", "asset", "location", "failure_class", "symptom")
        .order_by("-actual_end", "-created_at", "code")
    )


@transaction.atomic
def classify(work_order, *, user, problem, cause, remedy, add_synonym: bool) -> WorkOrder:
    current = WorkOrder.objects.select_for_update().get(pk=work_order.pk)
    if not has_site_perm(user, PERM, current.site_id):
        raise PermissionDenied(_("Vous ne classez pas les défaillances de ce site."))
    errors: dict[str, list[str]] = {}
    for field, value in (
        ("failure_problem", problem),
        ("failure_cause", cause),
        ("failure_remedy", remedy),
    ):
        if value is None:
            errors[field] = [_("Ce champ est obligatoire.")]
        elif value.organisation_id != current.organisation_id:
            errors[field] = [_("Code inconnu.")]
    if errors:
        raise ValidationError(errors)
    failure_class = problem.parent  # le mode choisi fixe la classe
    errors = check_chain(failure_class, problem, cause, remedy, current.asset)
    if errors:
        raise ValidationError(errors)
    current.failure_class = failure_class
    current.failure_problem = problem
    current.failure_cause = cause
    current.failure_remedy = remedy
    current.failure_to_classify = False
    current.updated_by = user
    current.save(
        update_fields=[
            "failure_class",
            "failure_problem",
            "failure_cause",
            "failure_remedy",
            "failure_to_classify",
            "updated_by",
            "updated_at",
        ]
    )
    observed = (current.failure_observed or "").strip()
    if add_synonym and observed:
        problem.synonyms = clean_synonyms([*problem.synonyms, observed])
        problem.save(update_fields=["synonyms", "updated_at"])
    return current
