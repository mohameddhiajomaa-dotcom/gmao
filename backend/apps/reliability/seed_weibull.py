"""Jeu de démonstration du lot 29.2 (E85) : analyses de Weibull.

Les machines qui ont le plus de pannes dans l'historique (PR-250, RS-03, CP-01) et le type
« Robot de soudure » sur le site qui en compte le plus ; une cible sans assez de temps entre
défaillances est ignorée. Rejouable (repère)."""

from collections import Counter

from django.db import transaction

from apps.assets.models import Asset, AssetClass, AssetStatus, NodeType
from apps.common.exceptions import BusinessRuleError
from apps.core.models import Organisation, User
from apps.reliability.services import weibull

FLAG = "demo_weibull"
MACHINES = ("PR-250", "RS-03", "CP-01")
CLASS_NAME = "Robot de soudure"
MANAGER = "responsable@demo.gmao"


def seed_weibull(org: Organisation) -> str:
    if (org.settings or {}).get(FLAG):
        return "Weibull : déjà en place"
    user = User.objects.filter(organisation=org, email=MANAGER).first()
    done = []
    with transaction.atomic():
        for machine in Asset.objects.filter(
            site__organisation=org, node_type=NodeType.MACHINE, code__in=MACHINES
        ).select_related("site"):
            done += _analyse(user, machine.site, machine.code, asset=machine)
        robots = AssetClass.objects.filter(organisation=org, name=CLASS_NAME).first()
        if robots is not None:
            sites = Counter(
                Asset.objects.filter(asset_class=robots, node_type=NodeType.MACHINE)
                .exclude(status=AssetStatus.DECOMMISSIONED)
                .values_list("site", flat=True)
            )
            if sites:
                site = robots.organisation.sites.get(pk=sites.most_common(1)[0][0])
                done += _analyse(user, site, CLASS_NAME, asset_class=robots)
        org.settings = {**(org.settings or {}), FLAG: True}
        org.save(update_fields=["settings"])
    count = len(done)
    return f"Weibull : {count} analyse{'s' if count > 1 else ''}" + (
        f" ({', '.join(done)})" if done else ""
    )


def _analyse(user, site, label, **target) -> list[str]:
    try:
        analysis = weibull.analyse(user=user, site=site, **target)
    except BusinessRuleError:
        return []
    return [f"{label} β {analysis.beta:.2f} {analysis.get_interpretation_display().lower()}"]
