"""Approbation des DA par niveaux successifs (Q6, choix du 2026-11-10) : une DA passe par tous
les niveaux dont le seuil est dépassé, dans l'ordre ; le demandeur n'approuve pas sa propre DA."""

from decimal import Decimal

from django.db import transaction
from django.db.models import Q

from apps.core.models import Role, SiteMembership
from apps.purchasing.models import ApprovalRule

DEFAULT_RULES = (
    (1, Decimal("0"), "maintenance_manager"),
    (2, Decimal("5000"), "admin"),
)


@transaction.atomic
def ensure_default_rules(organisation) -> None:
    if ApprovalRule.objects.filter(organisation=organisation).exists():
        return
    for level, minimum, role_code in DEFAULT_RULES:
        role = Role.objects.filter(code=role_code, organisation__isnull=True).first()
        if role is not None:
            ApprovalRule.objects.create(
                organisation=organisation, level=level, min_amount=minimum, role=role
            )


def ensure_rules_on_create(sender, instance, created, raw=False, **kwargs) -> None:
    if created and not raw:
        ensure_default_rules(instance)


def ensure_all_rules(**kwargs) -> None:
    from apps.core.models import Organisation

    for organisation in Organisation.objects.all():
        ensure_default_rules(organisation)


def rules_for(organisation) -> list[ApprovalRule]:
    return list(
        ApprovalRule.objects.filter(organisation=organisation)
        .select_related("role")
        .order_by("level")
    )


def required_levels(request) -> list[ApprovalRule]:
    """Le premier niveau toujours, puis ceux dont le seuil est dépassé (strictement) ; tous les
    niveaux si une ligne n'est pas chiffrée (montant réel inconnu, bloc 5.2, E65)."""
    rules = rules_for(request.organisation_id)
    # `lines.all()` profite du préchargement des listes (pas de requête par DA).
    if request.pk and any(line.estimated_unit_price is None for line in request.lines.all()):
        return list(rules)
    return [
        rule
        for index, rule in enumerate(rules)
        if index == 0 or request.estimated_total > rule.min_amount
    ]


def current_rule(request) -> ApprovalRule | None:
    return next(
        (rule for rule in required_levels(request) if rule.level == request.current_level), None
    )


def holders(rule: ApprovalRule, site_id):
    """Comptes qui ont le rôle du niveau sur le site (ou sur tous les sites)."""
    from apps.core.models import User

    memberships = SiteMembership.objects.filter(role=rule.role).filter(
        Q(site__isnull=True) | Q(site_id=site_id)
    )
    return User.objects.filter(
        pk__in=memberships.values("user_id"), is_active=True, organisation_id=rule.organisation_id
    )


def can_approve(user, request) -> bool:
    if request.status != "SUBMITTED" or request.requested_by_id == getattr(user, "pk", None):
        return False
    rule = current_rule(request)
    return rule is not None and holders(rule, request.site_id).filter(pk=user.pk).exists()
