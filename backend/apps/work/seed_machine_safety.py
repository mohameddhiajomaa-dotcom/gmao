"""Bloc 3.1 (E57) : sécurité de six machines de démonstration (risques, EPI, consignation,
habilitations, permis). Inscrit en fin de jeu : les OT d'historique ne sont pas touchés, les
nouveaux OT de ces machines reprennent leur sécurité. Idempotent (une fiche existante est
laissée telle quelle)."""

from django.db import transaction

from apps.assets.models import Asset
from apps.core.models import LookupValue, Organisation, User
from apps.people.models import CertificationType
from apps.work.models import MachineSafetyProfile
from apps.work.services import machine_safety

E, H, P, M, T = "ELECTRICAL", "HYDRAULIC", "PNEUMATIC", "MECHANICAL", "THERMAL"

# Machine : (risques, EPI, habilitations, permis, points (énergie, point, consigne)).
PROFILES = {
    "PR-400": (
        ("ECRASEMENT", "ELECTRIQUE", "PROJECTION", "BRUIT"),
        ("CASQUE", "GANTS", "LUNETTES", "AUDITIF"),
        ("B1V",),
        "",
        (
            (E, "Sectionneur Q1 armoire A12", "Cadenas personnel, vérifier l'absence de tension"),
            (H, "Vanne V3 + purge accumulateur", "Manomètre à 0 bar avant intervention"),
            (P, "Vanne générale 6 bar", ""),
        ),
    ),
    "PR-630": (
        ("ECRASEMENT", "ELECTRIQUE", "PROJECTION", "BRUIT"),
        ("CASQUE", "GANTS", "LUNETTES", "AUDITIF"),
        ("B1V",),
        "",
        (
            (E, "Sectionneur Q1 armoire A14", ""),
            (H, "Vanne V1 + purge accumulateur", "Manomètre à 0 bar"),
            (M, "Cales de sécurité du coulisseau", "Poser les deux cales"),
        ),
    ),
    "PR-250": (
        ("ECRASEMENT", "ELECTRIQUE"),
        ("GANTS", "LUNETTES", "CHAUSSURES"),
        ("B1V",),
        "",
        ((E, "Sectionneur Q2 armoire A11", ""), (P, "Vanne générale 6 bar", "")),
    ),
    "RS-03": (
        ("ELECTRIQUE", "BRULURE", "PROJECTION", "HAPPEMENT"),
        ("GANTS", "LUNETTES", "CHAUSSURES"),
        ("B1V",),
        "",
        (
            (E, "Sectionneur robot, armoire R03", "Robot en position de repos"),
            (P, "Vanne pince 6 bar", ""),
        ),
    ),
    "CU-01": (
        ("COUPURE", "PROJECTION", "HAPPEMENT", "CHIMIQUE"),
        ("GANTS", "LUNETTES", "CHAUSSURES"),
        (),
        "",
        ((E, "Interrupteur général du centre", ""), (P, "Vanne d'air de la broche", "")),
    ),
    "FO-02": (
        ("BRULURE", "ELECTRIQUE", "CHUTE"),
        ("GANTS", "LUNETTES", "CASQUE", "CHAUSSURES"),
        ("B1V", "HAUTEUR"),
        "HOT_WORK",
        (
            (E, "Sectionneur four, armoire F02", ""),
            (T, "Vanne gaz du brûleur", "Attendre une température inférieure à 50 °C"),
            (E, "Disjoncteur des résistances", ""),
        ),
    ),
}


@transaction.atomic
def seed_machine_safety(org: Organisation) -> str:
    admin = User.objects.filter(organisation=org, email="hse@demo.gmao").first()
    lookups = LookupValue.objects.filter(organisation=org)
    certifications = CertificationType.objects.filter(organisation=org)
    for code, (hazards, ppe, certs, permit, points) in PROFILES.items():
        machine = Asset.objects.filter(site__organisation=org, code=code).first()
        if machine is None or MachineSafetyProfile.objects.filter(asset=machine).exists():
            continue
        machine_safety.save_profile(
            machine,
            user=admin,
            hazards=list(lookups.filter(domain="hazard", code__in=hazards)),
            hazard_notes="",
            ppe=list(lookups.filter(domain="ppe", code__in=ppe)),
            certifications=list(certifications.filter(code__in=certs)),
            requires_permit=bool(permit),
            permit_type=permit,
            points=[
                {"energy_type": energy, "isolation_point": place, "instruction": instruction}
                for energy, place, instruction in points
            ],
        )
    count = MachineSafetyProfile.objects.filter(asset__site__organisation=org).count()
    return f"sécurité des machines : {count} fiches"
