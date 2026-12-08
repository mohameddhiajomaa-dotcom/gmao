"""Jeu de démonstration : arbre des emplacements des usines de Sfax et de Sousse (3 bâtiments)."""

from django.db import transaction

from apps.core.models import Organisation, Site
from apps.locations import services
from apps.locations.models import Location

# (site, code, désignation, type, code du parent, n° d'étage), parents avant enfants.
DEMO_LOCATIONS = (
    ("SFX", "BAT-A", "Bâtiment A — Emboutissage", "BUILDING", None, None),
    ("SFX", "A-N0", "Rez-de-chaussée", "FLOOR", "BAT-A", 0),
    ("SFX", "A-EMB", "Atelier emboutissage", "ZONE", "A-N0", None),
    ("SFX", "A-E1", "Ligne E1 — Presses lourdes", "LINE", "A-EMB", None),
    ("SFX", "A-E1-P1", "Poste P1 — Presse 400 t", "POSITION", "A-E1", None),
    ("SFX", "A-E1-P2", "Poste P2 — Presse 630 t", "POSITION", "A-E1", None),
    ("SFX", "A-E1-P3", "Poste P3 — Presse 250 t", "POSITION", "A-E1", None),
    ("SFX", "A-E2", "Ligne E2 — Presses légères", "LINE", "A-EMB", None),
    ("SFX", "A-UTL", "Local utilités", "ZONE", "A-N0", None),
    ("SFX", "A-N1", "Mezzanine", "FLOOR", "BAT-A", 1),
    ("SFX", "A-MTH", "Bureau des méthodes", "ZONE", "A-N1", None),
    ("SFX", "BAT-B", "Bâtiment B — Soudure et usinage", "BUILDING", None, None),
    ("SFX", "B-N0", "Rez-de-chaussée", "FLOOR", "BAT-B", 0),
    ("SFX", "B-SOU", "Atelier soudure", "ZONE", "B-N0", None),
    ("SFX", "B-S1", "Ligne S1 — Soudure longerons", "LINE", "B-SOU", None),
    ("SFX", "B-S2", "Ligne S2 — Soudure traverses", "LINE", "B-SOU", None),
    ("SFX", "B-USI", "Atelier usinage", "ZONE", "B-N0", None),
    ("SFX", "B-U1", "Îlot U1", "LINE", "B-USI", None),
    ("SOU", "BAT-C", "Bâtiment C — Traitement et assemblage", "BUILDING", None, None),
    ("SOU", "C-N0", "Rez-de-chaussée", "FLOOR", "BAT-C", 0),
    ("SOU", "C-TTH", "Traitement thermique", "ZONE", "C-N0", None),
    ("SOU", "C-PEI", "Peinture", "ZONE", "C-N0", None),
    ("SOU", "C-ASM", "Assemblage", "ZONE", "C-N0", None),
    ("SOU", "C-A1", "Ligne A1 — Assemblage berceaux", "LINE", "C-ASM", None),
    ("SOU", "C-UTL", "Utilités", "ZONE", "C-N0", None),
    ("SOU", "C-N-1", "Sous-sol technique", "FLOOR", "BAT-C", -1),
)


@transaction.atomic
def seed_locations(org: Organisation) -> str:
    """Crée les emplacements manquants (idempotent) et renvoie le résumé."""
    sites = {site.code: site for site in Site.objects.filter(organisation=org)}
    for site_code, code, name, location_type, parent_code, floor in DEMO_LOCATIONS:
        site = sites.get(site_code)
        if site is None or Location.objects.filter(site=site, code=code).exists():
            continue
        parent = Location.objects.get(site=site, code=parent_code) if parent_code else None
        services.create_location(
            site=site,
            parent=parent,
            code=code,
            name=name,
            location_type=location_type,
            floor_number=floor,
        )
    count = Location.objects.filter(site__organisation=org).count()
    return f"{count} emplacements"
