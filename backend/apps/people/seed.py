"""Jeu de démonstration du personnel (lot 5.1) : 4 services, 5 fonctions, 5 métiers, 3 équipes et
25 fiches (M0001…M0025), dont 2 sous-traitants et 1 technicien parti. Idempotent : une fiche est
repérée par son matricule, un service, une fonction ou un métier par son code, une équipe par son
site et son code. Les cinq comptes de démonstration du personnel sont liés à leur fiche.

Lot 5.2 (`seed_rates`) : coûts horaires standard 2025 et 2026, trois taux individuels et onze
contacts d'urgence. Le jeu n'écrit aucune ligne au journal des accès (ce n'est pas une
consultation).
"""

import unicodedata
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction

from apps.core.models import Company, Organisation, Site, User
from apps.people.models import (
    ContractType,
    Department,
    EmergencyContact,
    Employee,
    EmployeeCategory,
    EmployeeRate,
    EmployeeStatus,
    JobTitle,
    LaborRate,
    RateSource,
    Team,
    Trade,
)
from apps.people.services import employees as employee_services
from apps.people.services import organisation as organisation_services
from apps.people.services import rates as rate_services
from apps.people.services import teams as team_services

# (code, nom, site, service parent)
DEPARTMENTS = (
    ("DT", "Direction technique", None, None),
    ("MAINT-SFX", "Maintenance Sfax", "SFX", "DT"),
    ("MAINT-SOU", "Maintenance Sousse", "SOU", "DT"),
    ("MAG", "Magasin pièces de rechange", None, "DT"),
)
# Responsable de chaque service (matricule).
DEPARTMENT_HEADS = {"DT": "M0001", "MAINT-SFX": "M0003", "MAINT-SOU": "M0005", "MAG": "M0021"}

JOB_TITLES = (
    ("RESP", "Responsable maintenance", EmployeeCategory.EXECUTIVE),
    ("METH", "Méthodes / planification", EmployeeCategory.EXECUTIVE),
    ("CHEF", "Chef d'équipe", EmployeeCategory.SUPERVISOR),
    ("TECH", "Technicien de maintenance", EmployeeCategory.TECHNICIAN),
    ("MAGA", "Magasinier", EmployeeCategory.OPERATOR),
)

TRADES = (
    ("MEC", "Mécanique"),
    ("ELE", "Électricité"),
    ("AUT", "Automatisme"),
    ("HYD", "Hydraulique"),
    ("UTI", "Utilités"),
)

# (site, code, nom, spécialité, chef d'équipe)
TEAMS = (
    ("SFX", "EQ-MEC", "Équipe mécanique", "MEC", "M0003"),
    ("SFX", "EQ-ELA", "Équipe électricité-automatisme", "ELE", "M0004"),
    ("SOU", "EQ-SOU", "Équipe polyvalente Sousse", "MEC", "M0005"),
)

PERMANENT = ContractType.PERMANENT
SUBCONTRACTOR = ContractType.SUBCONTRACTOR

# (matricule, prénom, nom, site, fonction, service, responsable, équipe, embauche, contrat,
#  métiers (le premier est le principal), compte lié, société du sous-traitant)
# fmt: off
STAFF = (
    ("M0001", "Karim", "Trabelsi", "SFX", "RESP", "DT", None, None, date(2008, 9, 1),
     PERMANENT, ("MEC", "ELE"), "responsable@demo.gmao", None),
    ("M0002", "Sonia", "Gharbi", "SFX", "METH", "DT", "M0001", None, date(2012, 2, 15),
     PERMANENT, ("MEC", "AUT"), "methodes@demo.gmao", None),
    ("M0003", "Hichem", "Jlassi", "SFX", "CHEF", "MAINT-SFX", "M0001", "EQ-MEC",
     date(2010, 5, 3), PERMANENT, ("MEC", "HYD"), "chef.equipe@demo.gmao", None),
    ("M0004", "Mehdi", "Chaouch", "SFX", "CHEF", "MAINT-SFX", "M0001", "EQ-ELA",
     date(2011, 10, 17), PERMANENT, ("ELE", "AUT"), None, None),
    ("M0005", "Slim", "Ben Romdhane", "SOU", "CHEF", "MAINT-SOU", "M0001", "EQ-SOU",
     date(2009, 4, 6), PERMANENT, ("MEC", "UTI"), None, None),
    ("M0006", "Amine", "Mansour", "SFX", "TECH", "MAINT-SFX", "M0003", "EQ-MEC",
     date(2016, 3, 14), PERMANENT, ("MEC", "HYD"), "technicien@demo.gmao", None),
    ("M0007", "Bilel", "Haddad", "SFX", "TECH", "MAINT-SFX", "M0003", "EQ-MEC",
     date(2018, 9, 3), PERMANENT, ("MEC",), None, None),
    ("M0008", "Fares", "Zouari", "SFX", "TECH", "MAINT-SFX", "M0003", "EQ-MEC",
     date(2013, 1, 7), PERMANENT, ("HYD", "MEC"), None, None),
    ("M0009", "Oussama", "Mejri", "SFX", "TECH", "MAINT-SFX", "M0003", "EQ-MEC",
     date(2021, 6, 21), PERMANENT, ("MEC", "UTI"), None, None),
    ("M0010", "Nizar", "Sghaier", "SFX", "TECH", "MAINT-SFX", "M0003", "EQ-MEC",
     date(2014, 11, 3), PERMANENT, ("MEC",), None, None),
    ("M0011", "Rania", "Ferchichi", "SFX", "TECH", "MAINT-SFX", "M0004", "EQ-ELA",
     date(2017, 2, 1), PERMANENT, ("AUT", "ELE"), None, None),
    ("M0012", "Ahmed", "Kammoun", "SFX", "TECH", "MAINT-SFX", "M0004", "EQ-ELA",
     date(2012, 9, 10), PERMANENT, ("ELE",), None, None),
    ("M0013", "Yassine", "Ben Amor", "SFX", "TECH", "MAINT-SFX", "M0004", "EQ-ELA",
     date(2019, 4, 15), PERMANENT, ("ELE", "AUT"), None, None),
    ("M0014", "Aymen", "Dridi", "SFX", "TECH", "MAINT-SFX", "M0004", "EQ-ELA",
     date(2024, 1, 8), ContractType.FIXED_TERM, ("ELE",), None, None),
    ("M0015", "Khaled", "Masmoudi", "SFX", "TECH", "MAINT-SFX", "M0004", "EQ-ELA",
     date(2015, 7, 6), PERMANENT, ("UTI", "ELE"), None, None),
    ("M0016", "Hamza", "Chebbi", "SOU", "TECH", "MAINT-SOU", "M0005", "EQ-SOU",
     date(2016, 10, 3), PERMANENT, ("MEC", "ELE"), None, None),
    ("M0017", "Marwen", "Toumi", "SOU", "TECH", "MAINT-SOU", "M0005", "EQ-SOU",
     date(2020, 3, 2), PERMANENT, ("ELE", "AUT"), None, None),
    ("M0018", "Sami", "Gharsallah", "SOU", "TECH", "MAINT-SOU", "M0005", "EQ-SOU",
     date(2011, 5, 16), PERMANENT, ("HYD", "MEC"), None, None),
    ("M0019", "Lotfi", "Bouzid", "SOU", "TECH", "MAINT-SOU", "M0005", "EQ-SOU",
     date(2025, 2, 3), ContractType.TEMPORARY, ("MEC",), None, None),
    ("M0020", "Imen", "Saidi", "SOU", "TECH", "MAINT-SOU", "M0005", "EQ-SOU",
     date(2022, 9, 12), PERMANENT, ("UTI", "ELE"), None, None),
    ("M0021", "Rim", "Ayari", "SFX", "MAGA", "MAG", "M0001", None, date(2014, 3, 3),
     PERMANENT, (), "magasinier@demo.gmao", None),
    ("M0022", "Mourad", "Hamdi", "SFX", "MAGA", "MAG", "M0021", None, date(2019, 11, 4),
     PERMANENT, (), None, None),
    ("M0023", "Najet", "Belhaj", "SOU", "MAGA", "MAG", "M0021", None, date(2018, 6, 11),
     PERMANENT, (), None, None),
    ("M0024", "Tarek", "Jaziri", "SFX", "TECH", None, "M0003", None, date(2023, 5, 2),
     SUBCONTRACTOR, ("HYD",), None, "Hydraulique Sfax Services"),
    ("M0025", "Chokri", "Mabrouk", "SOU", "TECH", None, "M0005", None, date(2024, 9, 16),
     SUBCONTRACTOR, ("ELE", "AUT"), None, "Électro-Maintenance du Sahel"),
)
# fmt: on
# Technicien parti : sa fiche reste, désactivée (règle 17).
DEPARTED = "M0010"

PHONE_PREFIX = {"SFX": "74", "SOU": "73"}


def _slug(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return ascii_text.lower().replace(" ", "")


def _by_code(model, org: Organisation, code: str):
    return model.objects.filter(organisation=org, code=code).first()


def _referentials(org: Organisation, admin) -> tuple[dict, dict, dict]:
    sites = {site.code: site for site in Site.objects.filter(organisation=org)}
    departments: dict[str, Department] = {}
    for code, name, site, parent in DEPARTMENTS:
        department = _by_code(Department, org, code) or organisation_services.save_department(
            Department(
                organisation=org,
                code=code,
                name=name,
                site=sites[site] if site else None,
                parent=departments[parent] if parent else None,
            ),
            actor=admin,
        )
        departments[code] = department
    titles = {
        code: _by_code(JobTitle, org, code)
        or organisation_services.save_job_title(
            JobTitle(organisation=org, code=code, name=name, default_category=category),
            actor=admin,
        )
        for code, name, category in JOB_TITLES
    }
    trades = {
        code: _by_code(Trade, org, code)
        or organisation_services.save_trade(
            Trade(organisation=org, code=code, name=name), actor=admin
        )
        for code, name in TRADES
    }
    return departments, titles, trades


def _teams(org: Organisation, trades: dict, admin) -> dict[str, Team]:
    teams: dict[str, Team] = {}
    for site_code, code, name, specialty, _leader in TEAMS:
        site = Site.objects.get(organisation=org, code=site_code)
        team = Team.objects.filter(site=site, code=code).first() or team_services.save_team(
            Team(site=site, code=code, name=name, specialty=trades[specialty]), actor=admin
        )
        teams[code] = team
    return teams


@transaction.atomic
def seed_people(org: Organisation) -> str:
    """Personnel de démonstration (lot 5.1)."""
    admin = User.objects.filter(organisation=org, email="admin@demo.gmao").first()
    departments, titles, trades = _referentials(org, admin)
    teams = _teams(org, trades, admin)
    sites = {site.code: site for site in Site.objects.filter(organisation=org)}
    companies = {company.name: company for company in Company.objects.filter(organisation=org)}
    accounts = {account.email: account for account in User.objects.filter(organisation=org)}
    staff: dict[str, Employee] = {}
    created: set[str] = set()

    for index, row in enumerate(STAFF, start=1):
        (
            number,
            first,
            last,
            site,
            title,
            department,
            manager,
            team,
            hired,
            contract,
            trade_codes,
            account,
            company,
        ) = row
        employee = Employee.objects.filter(organisation=org, employee_number=number).first()
        if employee is None:
            email = account or ("" if company else f"{_slug(first)}.{_slug(last)}@demo.tn")
            employee = employee_services.create_employee(
                site=sites[site],
                employee_number=number,
                first_name=first,
                last_name=last,
                job_title=titles[title],
                department=departments[department] if department else None,
                manager=staff.get(manager),
                team=teams[team] if team else None,
                hire_date=hired,
                contract_type=contract,
                employer_company=companies.get(company) if company else None,
                work_phone=f"+216 {PHONE_PREFIX[site]} {400 + index:03d} {100 + 7 * index:03d}",
                work_email=email,
                trades=[trades[code] for code in trade_codes],
                actor=admin,
            )
            created.add(number)
        staff[number] = employee
        user = accounts.get(account) if account else None
        if (
            user is not None
            and employee.user_id is None
            and not Employee.all_objects.filter(user=user).exists()
        ):
            employee_services.link_user(employee, user, actor=admin)

    for _site, code, _name, _specialty, leader in TEAMS:
        team = teams[code]
        if team.leader_id is None:
            team.leader = staff[leader]
            team_services.save_team(team, actor=admin)
    for code, head in DEPARTMENT_HEADS.items():
        department = departments[code]
        if department.head_id is None:
            department.head = staff[head]
            organisation_services.save_department(department, actor=admin)
    departed = staff[DEPARTED]
    if DEPARTED in created and departed.status == EmployeeStatus.ACTIVE:
        employee_services.deactivate(departed, actor=admin)

    people = Employee.objects.filter(organisation=org)
    return (
        f"{people.count()} personnes "
        f"({Department.objects.filter(organisation=org).count()} services, "
        f"{Team.objects.filter(site__organisation=org).count()} équipes, "
        f"{people.filter(contract_type=SUBCONTRACTOR).count()} sous-traitants)"
    )


# Coût standard 2026 par catégorie (TND/h), majoré pour l'automatisme et l'électricité ; 2025 vaut
# 93 % de 2026, arrondi au millième. Source : contrat de travail (grille salariale).
BASE_COST_2026 = {
    EmployeeCategory.OPERATOR: Decimal("12.500"),
    EmployeeCategory.TECHNICIAN: Decimal("18.500"),
    EmployeeCategory.SUPERVISOR: Decimal("24.000"),
    EmployeeCategory.EXECUTIVE: Decimal("38.000"),
}
PREMIUM_TRADES = {"AUT": Decimal("1.000"), "ELE": Decimal("1.000")}
RATE_2025, RATE_2026 = date(2025, 1, 1), date(2026, 1, 1)
RATIO_2025 = Decimal("0.93")

# (matricule, coût horaire, référence de paie) : taux individuels repris de l'ERP.
EMPLOYEE_RATES = (
    ("M0003", Decimal("26.800"), "PAIE-M0003"),
    ("M0006", Decimal("20.350"), "PAIE-M0006"),
    ("M0011", Decimal("21.400"), "PAIE-M0011"),
)

# (matricule, nom du contact, lien, téléphone) : 11 des 23 internes.
EMERGENCY_CONTACTS = (
    ("M0001", "Leila Trabelsi", "Épouse", "+216 98 210 401"),
    ("M0002", "Walid Gharbi", "Époux", "+216 97 315 602"),
    ("M0003", "Nadia Jlassi", "Épouse", "+216 22 418 703"),
    ("M0004", "Fatma Chaouch", "Mère", "+216 55 120 804"),
    ("M0005", "Amel Ben Romdhane", "Épouse", "+216 98 633 905"),
    ("M0006", "Salma Mansour", "Épouse", "+216 29 741 006"),
    ("M0008", "Mohamed Zouari", "Père", "+216 50 852 107"),
    ("M0011", "Sami Ferchichi", "Frère", "+216 23 963 208"),
    ("M0012", "Hela Kammoun", "Épouse", "+216 96 174 309"),
    ("M0016", "Rym Chebbi", "Sœur", "+216 54 285 410"),
    ("M0021", "Houssem Ayari", "Époux", "+216 92 396 511"),
)


def _standard_costs(trade_code: str, category: str) -> tuple[Decimal, Decimal]:
    cost_2026 = BASE_COST_2026[category] + PREMIUM_TRADES.get(trade_code, Decimal("0"))
    cost_2025 = (cost_2026 * RATIO_2025).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    return cost_2025, cost_2026


def _contract_factor(employee_number: str) -> Decimal:
    """Écart du taux individuel au coût standard, de 0,92 à 1,12 selon le matricule."""
    digits = int("".join(char for char in employee_number if char.isdigit()) or 0)
    return Decimal("0.92") + Decimal((digits * 7) % 21) / 100


@transaction.atomic
def seed_rates(org: Organisation) -> str:
    """Coûts horaires et données sensibles de démonstration (lot 5.2). Un métier × catégorie,
    une personne ou un contact qui a déjà des données n'est pas touché."""
    admin = User.objects.filter(organisation=org, email="admin@demo.gmao").first()
    for trade_code, _name in TRADES:
        trade = _by_code(Trade, org, trade_code)
        if trade is None:
            continue
        for category in EmployeeCategory.values:
            if LaborRate.objects.filter(trade=trade, category=category).exists():
                continue
            # Le taux 2026 ferme la période 2025 au 31 décembre 2025.
            for valid_from, cost in zip(
                (RATE_2025, RATE_2026), _standard_costs(trade_code, category), strict=True
            ):
                rate_services.add_labor_rate(
                    organisation=org,
                    trade=trade,
                    category=category,
                    hourly_cost=cost,
                    valid_from=valid_from,
                    source=RateSource.CONTRACT,
                    actor=admin,
                )

    staff = {
        employee.employee_number: employee for employee in Employee.objects.filter(organisation=org)
    }
    for number, cost, reference in EMPLOYEE_RATES:
        employee = staff.get(number)
        if employee is not None and not EmployeeRate.objects.filter(employee=employee).exists():
            rate_services.add_employee_rate(
                employee,
                hourly_cost=cost,
                valid_from=RATE_2026,
                source=RateSource.ERP,
                external_ref=reference,
                actor=admin,
            )
    # Bloc 2 (E56) : un taux individuel pour chaque interne, 92 % à 112 % du coût standard de
    # son métier (déterministe par matricule), 2025 puis 2026, pour valoriser tout l'historique.
    internal = Employee.objects.filter(organisation=org).exclude(
        contract_type=ContractType.SUBCONTRACTOR
    )
    for employee in internal.prefetch_related("trades").order_by("employee_number"):
        if EmployeeRate.objects.filter(employee=employee).exists():
            continue
        factor = _contract_factor(employee.employee_number)
        for valid_from in (RATE_2025, RATE_2026):
            standard = rate_services.standard_cost(employee, valid_from)
            if standard is None:
                continue
            rate_services.add_employee_rate(
                employee,
                hourly_cost=(standard * factor).quantize(Decimal("0.001"), ROUND_HALF_UP),
                valid_from=valid_from,
                source=RateSource.CONTRACT,
                actor=admin,
            )
    # Écrits directement : `update_emergency_contact` journalise une modification.
    for number, full_name, relationship, phone in EMERGENCY_CONTACTS:
        employee = staff.get(number)
        if employee is not None and not EmergencyContact.objects.filter(employee=employee).exists():
            EmergencyContact.objects.create(
                employee=employee,
                full_name=full_name,
                relationship=relationship,
                phone=phone,
                created_by=admin,
                updated_by=admin,
            )

    rated = EmployeeRate.objects.filter(employee__organisation=org).values("employee").distinct()
    return (
        f"{LaborRate.objects.filter(organisation=org).count()} coûts standard, "
        f"{rated.count()} taux individuels, "
        f"{EmergencyContact.objects.filter(employee__organisation=org).count()} contacts d'urgence"
    )
