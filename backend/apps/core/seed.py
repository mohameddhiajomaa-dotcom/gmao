from collections.abc import Callable
from decimal import Decimal

from django.db import transaction

from apps.core.models import (
    Company,
    CompanyContact,
    CostCenter,
    EventType,
    Governorate,
    Notification,
    Organisation,
    Role,
    Site,
    SiteMembership,
    User,
)
from apps.core.services.companies import change_status, create_company, save_contact
from apps.core.services.notifications import notify
from apps.core.services.reference_data import ensure_reference_data

DEMO_ORGANISATION = {"code": "DEMO", "name": "Équipementier Démo SA"}

# Jeux de démonstration des autres apps (emplacements, machines…), enregistrés au démarrage
# dans l'ordre des INSTALLED_APPS : core n'importe aucune app métier. Chacun est idempotent
# et renvoie un résumé (« 26 emplacements »).
Seeder = Callable[[Organisation], str]
_seeders: list[Seeder] = []


def register_seeder(seeder: Seeder) -> None:
    if seeder not in _seeders:
        _seeders.append(seeder)


def run_seeders(org: Organisation) -> list[str]:
    return [seeder(org) for seeder in _seeders]


DEMO_SITES = (
    {
        "code": "SFX",
        "name": "Usine de Sfax",
        "address": "Zone industrielle de la Poudrière, Sfax",
        "governorate": Governorate.SFAX,
        "latitude": Decimal("34.740600"),
        "longitude": Decimal("10.760300"),
    },
    {
        "code": "SOU",
        "name": "Usine de Sousse",
        "address": "Zone industrielle Sidi Abdelhamid, Sousse",
        "governorate": Governorate.SOUSSE,
        "latitude": Decimal("35.825600"),
        "longitude": Decimal("10.636000"),
    },
)

# (e-mail, prénom, nom, rôle, code du site ou None pour tous les sites)
DEMO_USERS = (
    ("admin@demo.gmao", "Nadia", "Ben Salah", "admin", None),
    ("responsable@demo.gmao", "Karim", "Trabelsi", "maintenance_manager", None),
    ("methodes@demo.gmao", "Sonia", "Gharbi", "planner", None),
    ("chef.equipe@demo.gmao", "Hichem", "Jlassi", "team_leader", "SFX"),
    ("technicien@demo.gmao", "Amine", "Mansour", "technician", "SFX"),
    ("magasinier@demo.gmao", "Rim", "Ayari", "storekeeper", "SFX"),
    ("acheteur@demo.gmao", "Walid", "Khelifi", "buyer", None),
    ("rh@demo.gmao", "Ines", "Hammami", "hr", None),
    ("demandeur@demo.gmao", "Youssef", "Ben Ali", "requester", "SFX"),
    ("direction@demo.gmao", "Leila", "Bouaziz", "management", None),
    ("hse@demo.gmao", "Salma", "Mejri", "hse", None),
)


DEMO_COST_CENTERS = (
    ("CC-PROD", "Production"),
    ("CC-MAINT", "Maintenance"),
    ("CC-UTIL", "Utilités"),
)

# (raison sociale, types, pays, statut, motif, (fabrication, transport, douane), contact)
# Contacts fictifs ; adresses e-mail en .example (domaine réservé, jamais réel).
DEMO_COMPANIES = (
    (
        "Schuler Pressen GmbH",
        ["MACHINE_BUILDER"],
        "DE",
        "APPROVED",
        "",
        (90, 12, 7),
        ("Jürgen Weber", "AFTER_SALES", "+49 7161 000 101", "sav@schuler.example"),
    ),
    (
        "KUKA Deutschland GmbH",
        ["MACHINE_BUILDER"],
        "DE",
        "APPROVED",
        "",
        (60, 12, 7),
        ("Anna Keller", "TECHNICAL", "+49 821 000 102", "service@kuka.example"),
    ),
    (
        "Atlas Copco",
        ["MACHINE_BUILDER", "SERVICE_PROVIDER"],
        "SE",
        "APPROVED",
        "",
        (45, 14, 7),
        ("Erik Lindqvist", "AFTER_SALES", "+46 8 000 103", "service@atlascopco.example"),
    ),
    (
        "Fanuc Europe",
        ["COMPONENT_MANUFACTURER"],
        "LU",
        "APPROVED",
        "",
        (30, 10, 7),
        ("Marc Schmit", "COMMERCIAL", "+352 000 104", "ventes@fanuc.example"),
    ),
    (
        "Bosch Rexroth",
        ["COMPONENT_MANUFACTURER"],
        "DE",
        "APPROVED",
        "",
        (30, 12, 7),
        ("Lukas Braun", "TECHNICAL", "+49 9352 000 105", "hydraulique@rexroth.example"),
    ),
    (
        "Siemens",
        ["COMPONENT_MANUFACTURER", "DISTRIBUTOR"],
        "DE",
        "APPROVED",
        "",
        (21, 12, 7),
        ("Sabine Hofmann", "COMMERCIAL", "+49 89 000 106", "automation@siemens.example"),
    ),
    (
        "SKF Tunisie",
        ["DISTRIBUTOR"],
        "TN",
        "APPROVED",
        "",
        (0, 2, 0),
        ("Sami Trabelsi", "COMMERCIAL", "+216 71 000 107", "ventes@skf-tn.example"),
    ),
    (
        "Festo Tunisie",
        ["DISTRIBUTOR"],
        "TN",
        "APPROVED",
        "",
        (0, 2, 0),
        ("Olfa Jaziri", "COMMERCIAL", "+216 71 000 108", "contact@festo-tn.example"),
    ),
    (
        "Schneider Electric Tunisie",
        ["DISTRIBUTOR"],
        "TN",
        "APPROVED",
        "",
        (0, 3, 0),
        ("Karim Lahmar", "TECHNICAL", "+216 71 000 109", "support@se-tn.example"),
    ),
    (
        "Lubrifiants du Centre",
        ["DISTRIBUTOR"],
        "TN",
        "BLOCKED",
        "Livraisons non conformes répétées (3 en 2026).",
        (0, 2, 0),
        ("Nabil Haddad", "COMMERCIAL", "+216 73 000 110", "commandes@lubcentre.example"),
    ),
    (
        "Hydraulique Sfax Services",
        ["REPAIRER"],
        "TN",
        "APPROVED",
        "",
        (5, 1, 0),
        ("Mourad Kallel", "TECHNICAL", "+216 74 000 111", "atelier@hss.example"),
    ),
    (
        "Usinage de Précision Monastir",
        ["REPAIRER"],
        "TN",
        "UNDER_EVALUATION",
        "",
        (10, 1, 0),
        ("Hatem Bouzid", "TECHNICAL", "+216 73 000 112", "devis@upm.example"),
    ),
    (
        "Électro-Maintenance du Sahel",
        ["SERVICE_PROVIDER", "REPAIRER"],
        "TN",
        "UNDER_EVALUATION",
        "",
        (3, 1, 0),
        ("Sonia Mejri", "AFTER_SALES", "+216 73 000 113", "sav@ems.example"),
    ),
    (
        "Transports Ben Ammar",
        ["CARRIER"],
        "TN",
        "APPROVED",
        "",
        (0, 2, 0),
        ("Ridha Ben Ammar", "COMMERCIAL", "+216 74 000 114", "exploitation@tba.example"),
    ),
    (
        "Transit Méditerranée",
        ["FORWARDER"],
        "TN",
        "APPROVED",
        "",
        (0, 1, 3),
        ("Amel Chaabane", "COMMERCIAL", "+216 71 000 115", "dedouanement@transmed.example"),
    ),
)


def _seed_cost_centers(sites: dict[str, Site]) -> None:
    for site in sites.values():
        for code, name in DEMO_COST_CENTERS:
            CostCenter.objects.get_or_create(site=site, code=code, defaults={"name": name})


def _seed_companies(org: Organisation) -> None:
    for name, types, country, status, reason, delays, contact in DEMO_COMPANIES:
        if Company.objects.filter(organisation=org, name=name).exists():
            continue
        manufacturing, transport, customs = delays
        company = create_company(
            organisation=org,
            data={
                "name": name,
                "types": types,
                "country": country,
                "manufacturing_days": manufacturing,
                "transport_days": transport,
                "customs_days": customs,
            },
        )
        if status != company.status:
            change_status(company, status, reason=reason)
        full_name, role, phone, email = contact
        save_contact(
            CompanyContact(
                company=company,
                full_name=full_name,
                role=role,
                phone=phone,
                email=email,
                is_primary=True,
            )
        )


@transaction.atomic
def seed_core(password: str) -> Organisation:
    """Organisation, sites et comptes de démonstration (idempotent)."""
    org, _ = Organisation.objects.update_or_create(
        code=DEMO_ORGANISATION["code"], defaults={"name": DEMO_ORGANISATION["name"]}
    )
    sites: dict[str, Site] = {}
    for data in DEMO_SITES:
        fields = {key: value for key, value in data.items() if key != "code"}
        site, _ = Site.objects.update_or_create(
            organisation=org, code=data["code"], defaults=fields
        )
        sites[site.code] = site

    ensure_reference_data(org)
    _seed_cost_centers(sites)
    _seed_companies(org)

    for email, first_name, last_name, role_code, site_code in DEMO_USERS:
        site = sites.get(site_code) if site_code else None
        user, created = User.objects.get_or_create(
            email=email,
            defaults={
                "organisation": org,
                "first_name": first_name,
                "last_name": last_name,
                "default_site": site or sites["SFX"],
            },
        )
        if created:
            user.set_password(password)
            user.save(update_fields=["password"])
        role = Role.objects.get(code=role_code, organisation__isnull=True)
        SiteMembership.objects.get_or_create(user=user, role=role, site=site)
    _seed_notifications(org)
    return org


WELCOME = "Bienvenue dans GMAO Project"


def _seed_notifications(org: Organisation) -> None:
    admin = User.objects.get(email="admin@demo.gmao")
    if not Notification.objects.filter(recipient=admin, title=WELCOME).exists():
        notify(
            [admin],
            EventType.ACCESS_GRANTED,
            title=WELCOME,
            body="Le jeu de démonstration est prêt : tiers, référentiels et comptes par rôle.",
            link="/companies",
        )
