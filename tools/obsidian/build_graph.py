"""Génère le graphe de connaissances du projet dans un coffre Obsidian.

Usage :
    python tools/obsidian/build_graph.py --vault "C:/Users/<toi>/Obsidien/my note"

Le dossier « GMAO Project » du coffre est entièrement régénéré à chaque exécution :
n'y écris pas de notes à la main (crée-les ailleurs dans le coffre et lie-les).

Sources lues :
- docs/SPEC.md : règles métier 1 à 18 ;
- docs/conception/00-synthese.md : décisions (D), écarts (E), questions (Q) ;
- docs/conception/01-architecture.md : apps et matrice des rôles ;
- docs/conception/02-modele-de-donnees.md : correspondance SPEC → code, règles 19 à 22 ;
- backend/apps/*/models : modèles Django réellement implémentés et leurs relations ;
- les données de lots et de phases ci-dessous (à tenir à jour avec CLAUDE.md).
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
APPS_DIR = ROOT / "backend" / "apps"
OUT_NAME = "GMAO Project"

# --------------------------------------------------------------------------- données saisies

PHASES = {
    "Phase 1": ("MVP : socle, emplacements, machines, pièces (catalogue), personnel, DI, OT correctif, tableau de bord", "livrée et validée le 2026-11-10"),
    "Phase 2A": ("Stock, achats, suivi des commandes, réceptions, inventaires, réapprovisionnement, remplacement de composant", "en cours"),
    "Phase 2B": ("Compteurs, paramétrage machine, préventif, planning, personnel (calendriers, habilitations), plan d'usine", "à venir"),
    "Phase 3": ("Rotables, demandes de prix, évaluation fournisseurs, analyses, KPI avancés, AMDEC, carte, PWA hors-ligne, API ERP", "à venir"),
    "Phase 4": ("Mesures et IoT, santé, ML (Isolation Forest, RUL), Weibull, assistant IA", "à venir"),
}

PLANS = "docs/superpowers/plans/"


@dataclass
class Lot:
    code: str
    title: str
    phase: str
    status: str
    plan: str | None
    ecart: str | None
    apps: list[str]
    entities: list[str] = field(default_factory=list)
    rules: list[int] = field(default_factory=list)
    modules: list[int] = field(default_factory=list)
    summary: str = ""


LOTS = [
    Lot("1", "Fondations", "Phase 1", "validé le 2026-11-08", PLANS + "2026-11-07-phase1-lot1-fondations.md", "E23",
        ["common", "core"], ["Organisation", "Site", "User", "Role", "SiteMembership"], [18], [1]),
    Lot("2.1", "Administration et référentiels", "Phase 1", "validé le 2026-11-08", PLANS + "2026-11-08-phase1-lot2-1-administration-referentiels.md", "E24",
        ["core"], ["LookupValue", "UnitOfMeasure", "CostCenter", "NumberingSequence", "Company", "CompanyContact", "AuditLogEntry"], [18], [1, 11]),
    Lot("2.2", "Services transverses", "Phase 1", "validé le 2026-11-08", PLANS + "2026-11-08-phase1-lot2-2-services-transverses.md", "E25",
        ["core"], ["Notification", "NotificationPreference", "Document", "Comment", "SavedView", "ImportJob"], [18], [1]),
    Lot("3.1", "Emplacements et machines", "Phase 1", "validé le 2026-11-08", PLANS + "2026-11-08-phase1-lot3-1-emplacements-machines.md", "E26",
        ["locations", "assets"], ["Location", "AssetClass", "AssetClassAttribute", "Asset", "AssetMovement", "AssetSupplier", "CriticalityGrid", "CriticalityAssessment"], [6], [2, 3, 4]),
    Lot("3.2", "Modèles de machine et imports", "Phase 1", "validé le 2026-11-08", PLANS + "2026-11-08-phase1-lot3-2-modeles-imports.md", "E27",
        ["assets", "core"], ["MachineTemplate", "TemplateNode"], [6], [2]),
    Lot("4.1", "Catalogue d'articles", "Phase 1", "validé le 2026-11-09", PLANS + "2026-11-08-phase1-lot4-1-catalogue.md", "E28",
        ["inventory"], ["ItemCategory", "ItemCategoryAttribute", "Item", "ItemReference", "ItemEquivalence"], [], [10]),
    Lot("4.2", "Nomenclatures et règle 12", "Phase 1", "validé le 2026-11-09", PLANS + "2026-11-08-phase1-lot4-2-nomenclatures.md", "E29",
        ["assets", "inventory"], ["BomLine", "TemplateBomLine"], [12], [10]),
    Lot("5.1", "Organisation du personnel et fiches", "Phase 1", "validé le 2026-11-09", PLANS + "2026-11-09-phase1-lot5-1-personnel.md", "E30",
        ["people"], ["Department", "JobTitle", "Trade", "Team", "Employee", "EmployeeTrade"], [17], [9]),
    Lot("5.2", "Coûts horaires et données sensibles", "Phase 1", "validé le 2026-11-09", PLANS + "2026-11-09-phase1-lot5-2-couts-donnees-sensibles.md", "E31",
        ["people"], ["DatedRate", "EmergencyContact", "PersonalDataAccessLog"], [18], [9]),
    Lot("6.1", "Demandes d'intervention et ordres de travail", "Phase 1", "validé le 2026-11-09", PLANS + "2026-11-09-phase1-lot6-1-di-ot.md", "E32",
        ["work"], ["WorkRequest", "WorkOrder", "WorkOrderStatus", "WorkOrderTransition", "WorkOrderStatusHistory", "WorkOrderTask", "WorkOrderAssignment", "TimeEntry", "WorkOrderPart", "WorkOrderTool", "WorkOrderService"], [], [5, 6]),
    Lot("6.2", "Sécurité, clôture et historique", "Phase 1", "validé le 2026-11-09", PLANS + "2026-11-09-phase1-lot6-2-securite-cloture.md", "E33",
        ["work"], ["FailureCode", "WorkPermit", "LotoStep"], [1, 2], [6]),
    Lot("7.1", "Indicateurs et remontée des coûts", "Phase 1", "validé le 2026-11-10", PLANS + "2026-11-09-phase1-lot7-1-indicateurs.md", "E34",
        ["analytics"], [], [2, 3], [14]),
    Lot("7.2", "Accueil par rôle et livraison de la phase 1", "Phase 1", "validé le 2026-11-10", PLANS + "2026-11-09-phase1-lot7-2-accueil-livraison.md", "E35",
        ["analytics"], ["DashboardLayout"], [], [14]),
    Lot("8", "Magasins, stock et mouvements", "Phase 2A", "validé le 2026-11-10", PLANS + "2026-11-10-phase2a-lot8-stock-mouvements.md", "E36",
        ["inventory", "work"], ["Warehouse", "Bin", "Lot", "ItemStock", "LotStock", "StockMovement", "StockoutEvent", "Reservation"], [7, 8], [10]),
    Lot("9", "Conditions d'achat, DA et BC", "Phase 2A", "validé le 2026-11-10", PLANS + "2026-11-10-phase2a-lot9-achats.md", "E37",
        ["purchasing"], ["SupplierItem", "PriceHistory", "Contract", "PurchaseRequest", "PurchaseRequestLine", "ApprovalRule", "PurchaseApproval", "PurchaseOrder", "PurchaseOrderLine"], [], [11]),
    Lot("10.1", "Suivi des commandes, réceptions et non-conformités", "Phase 2A", "validé le 2026-11-10", PLANS + "2026-11-10-phase2a-lot10-1-suivi-receptions.md", "E38",
        ["purchasing", "inventory"], ["OrderFollowUp", "Shipment", "ShipmentLine", "Receipt", "ReceiptLine", "NonConformity"], [22], [11]),
    Lot("10.2", "Qualité des commandes et classement des fournisseurs", "Phase 2A", "validé le 2026-11-10", PLANS + "2026-11-10-phase2a-lot10-2-qualite-classement.md", "E39",
        ["purchasing", "common"], ["SupplierScoring"], [], [11]),
    Lot("11.1", "Classification multicritère et politiques", "Phase 2A", "exécuté le 2026-11-10, en attente des retours", PLANS + "2026-11-10-phase2a-lot11-1-classification-politiques.md", "E40",
        ["inventory", "common"], ["ItemScoring", "ItemClassification"], [], [10]),
    Lot("Accueil filtres", "Filtre de chaque carte et vues enregistrées", "Phase 2A", "exécuté le 2026-11-10, en attente des retours", PLANS + "2026-11-10-accueil-filtres-vues.md", "E43",
        ["analytics"], ["DashboardView"], [18], [14]),
    Lot("11.2", "Inventaires", "Phase 2A", "validé le 2026-11-15 (« continuer »)", PLANS + "2026-11-10-phase2a-lot11-2-inventaires.md", "E41",
        ["inventory"], ["StockCount", "StockCountLine"], [], [10]),
    Lot("11.3", "Politiques d'approvisionnement, réapprovisionnement et risques", "Phase 2A", "exécuté le 2026-11-15, en attente des retours", PLANS + "2026-11-10-phase2a-lot11-3-approvisionnement.md", "E42",
        ["inventory", "purchasing"], ["ReplenishmentPolicy"], [9, 10, 11], [10, 11]),
    Lot("12.1", "Remplacement de composant (règle 5)", "Phase 2A", "validé avec la phase 2A le 2026-11-16", PLANS + "2026-11-16-phase2a-lot12-1-remplacement-composant.md", "E44",
        ["work", "assets", "inventory"], ["MountingHistory"], [5], [3]),
    Lot("12.2", "Widgets stock et achats, livraison 2A", "Phase 2A", "validé avec la phase 2A le 2026-11-16", PLANS + "2026-11-16-phase2a-lot12-2-widgets-livraison.md", "E45",
        ["analytics", "inventory", "purchasing"], [], [11], [10, 11, 14]),
    Lot("13.1", "Calendriers, absences et capacité", "Phase 2B", "exécuté le 2026-11-17, en attente des retours", PLANS + "2026-11-16-phase2b-lot13-1-calendriers-absences.md", "E46",
        ["people", "work"], ["ShiftType", "WorkCalendar", "CalendarAssignment", "Holiday", "Absence", "Overtime"], [15], [9, 8]),
    Lot("13.2", "Astreintes (règle 16)", "Phase 2B", "exécuté le 2026-11-17, en attente des retours", PLANS + "2026-11-17-phase2b-lot13-2-astreintes.md", "E47",
        ["people", "work", "analytics"], ["OnCallShift"], [16], [9, 5, 14]),
    Lot("14.1", "Compétences et formation machine", "Phase 2B", "exécuté le 2026-11-17, en attente des retours", PLANS + "2026-11-17-phase2b-lot14-1-competences.md", "E48",
        ["people"], ["Skill", "EmployeeSkill", "TargetSkillLevel", "MachineQualification"], [], [9, 2]),
    Lot("14.2", "Habilitations, aptitude et règle 13", "Phase 2B", "exécuté le 2026-11-17, en attente des retours", PLANS + "2026-11-17-phase2b-lot14-2-habilitations.md", "E49",
        ["people", "work", "analytics"], ["CertificationType", "Certification", "MedicalFitness", "WorkOrderRequiredSkill"], [13], [9, 6, 14]),
    Lot("15", "Compteurs et fin de vie des composants", "Phase 2B", "exécuté le 2026-11-17, en attente des retours", PLANS + "2026-11-17-phase2b-lot15-compteurs.md", "E50",
        ["assets", "work", "analytics"], ["Meter", "MeterReading"], [19, 5], [2, 3, 14]),
    Lot("16.1", "Gammes, plans préventifs et génération", "Phase 2B", "exécuté le 2026-11-17, en attente des retours", PLANS + "2026-11-17-phase2b-lot16-1-gammes-plans.md", "E51",
        ["preventive", "work", "assets", "analytics"], ["JobPlan", "JobPlanTask", "JobPlanPart", "PMPlan", "PMTrigger"], [], [7, 6, 14]),
    Lot("16.2", "Prévisionnel, routes, plans des modèles et historique", "Phase 2B", "exécuté le 2026-11-17, en attente des retours", PLANS + "2026-11-17-phase2b-lot16-2-previsionnel-routes.md", "E52",
        ["preventive", "work", "assets"], ["InspectionRoute", "RouteStop", "TemplatePmPlan", "PMPlan"], [], [7, 14]),
    Lot("17.1", "API du planning", "Phase 2B", "exécuté le 2026-11-17, en attente des retours", PLANS + "2026-11-17-phase2b-lot17-1-api-planning.md", "E53",
        ["work", "people"], ["WorkOrderAssignment"], [13, 15], [8, 9]),
    Lot("17.2", "Écran Planning", "Phase 2B", "exécuté le 2026-11-17, en attente des retours", PLANS + "2026-11-17-phase2b-lot17-2-ecran-planning.md", "E53",
        ["work"], ["WorkOrderAssignment"], [13, 15], [8, 9]),
]

MODULES = {
    1: ("Organisation et administration", ["core"], ["Phase 1"]),
    2: ("Machines et paramétrage", ["assets"], ["Phase 1", "Phase 2B"]),
    3: ("Composants", ["assets", "work"], ["Phase 1", "Phase 2A", "Phase 3"]),
    4: ("Emplacements et localisation", ["locations", "assets"], ["Phase 1", "Phase 2B", "Phase 3"]),
    5: ("Demandes d'intervention", ["work"], ["Phase 1"]),
    6: ("Ordres de travail", ["work"], ["Phase 1"]),
    7: ("Maintenance préventive", ["preventive"], ["Phase 2B"]),
    8: ("Planification et ordonnancement", ["work", "people"], ["Phase 2B"]),
    9: ("Personnel", ["people"], ["Phase 1", "Phase 2B", "Phase 3"]),
    10: ("Pièces de rechange et stock", ["inventory"], ["Phase 1", "Phase 2A", "Phase 3"]),
    11: ("Fournisseurs et achats", ["purchasing", "core"], ["Phase 1", "Phase 2A", "Phase 3"]),
    12: ("Fiabilité et AMDEC", ["reliability"], ["Phase 3", "Phase 4"]),
    13: ("Surveillance d'état et prédictif", ["monitoring"], ["Phase 4"]),
    14: ("Tableaux de bord et KPI", ["analytics"], ["Phase 1", "Phase 3"]),
    15: ("Application mobile technicien (PWA)", [], ["Phase 3"]),
    16: ("Assistant IA", [], ["Phase 4"]),
}

RULE_MODULES = {1: 6, 2: 5, 3: 14, 4: 2, 5: 3, 6: 4, 7: 10, 8: 10, 9: 10, 10: 10, 11: 11, 12: 10,
                13: 9, 14: 9, 15: 9, 16: 5, 17: 9, 18: 1, 19: 3, 20: 9, 21: 8, 22: 11}
RULE_PHASE = {1: "Phase 1", 2: "Phase 1", 3: "Phase 1", 4: "Phase 2B", 5: "Phase 2A", 6: "Phase 1",
              7: "Phase 2A", 8: "Phase 2A", 9: "Phase 2A", 10: "Phase 2A", 11: "Phase 3", 12: "Phase 1",
              13: "Phase 2B", 14: "Phase 3", 15: "Phase 2B", 16: "Phase 2B", 17: "Phase 1", 18: "Phase 1",
              19: "Phase 2B", 20: "Phase 3", 21: "Phase 2B", 22: "Phase 2A"}

ROLE_KEYS = ["Administrateur", "Responsable maintenance", "Méthodes et planification", "Chef d'équipe",
             "Technicien", "Magasinier", "Acheteur", "RH", "Demandeur", "Direction"]

STACK = {
    "Backend": ["Django", "Django REST framework", "PostgreSQL", "Celery", "Redis", "SimpleJWT", "drf-spectacular",
                "django-auditlog", "django-filter", "django-celery-beat", "WeasyPrint", "openpyxl", "SciPy", "uv", "pytest", "factory_boy", "ruff"],
    "Frontend": ["React", "TypeScript", "Vite", "Tailwind CSS", "shadcn-ui", "TanStack Query", "TanStack Table", "TanStack Router",
                 "React Hook Form", "Zod", "Recharts", "FullCalendar", "react-leaflet", "Dexie", "MSW", "Vitest", "Testing Library", "eslint", "prettier", "openapi-typescript"],
    "Infrastructure": ["Docker Compose", "Nginx", "Mailpit"],
}
# motif de recherche dans les textes → note de la stack
STACK_PATTERNS = {
    "Django": r"\bDjango\b", "Django REST framework": r"\bDRF\b", "PostgreSQL": r"PostgreSQL", "Celery": r"\bCelery\b",
    "Redis": r"\bRedis\b", "SimpleJWT": r"\bJWT\b", "drf-spectacular": r"drf-spectacular|OpenAPI", "django-auditlog": r"django-auditlog",
    "django-filter": r"django-filter", "django-celery-beat": r"django-celery-beat", "WeasyPrint": r"WeasyPrint", "openpyxl": r"openpyxl",
    "SciPy": r"SciPy", "uv": r"\buv\b", "React": r"\bReact\b", "TypeScript": r"TypeScript", "FullCalendar": r"FullCalendar",
    "react-leaflet": r"react-leaflet|Leaflet", "Dexie": r"Dexie|IndexedDB", "MSW": r"\bMSW\b", "TanStack Router": r"TanStack Router",
    "openapi-typescript": r"openapi-typescript", "Mailpit": r"mailpit", "Nginx": r"Nginx", "Docker Compose": r"Docker",
}

APP_DEPS = {
    "common": [], "core": ["common"], "locations": ["core"], "inventory": ["locations"], "assets": ["inventory", "locations"],
    "people": ["assets"], "work": ["assets", "people", "inventory"], "preventive": ["work"], "purchasing": ["work"],
    "reliability": ["preventive"], "monitoring": ["preventive"], "analytics": ["purchasing", "reliability", "monitoring"],
}

# --------------------------------------------------------------------------- utilitaires


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def table_rows(text: str, prefix_re: str) -> list[list[str]]:
    rows = []
    for line in text.splitlines():
        if re.match(rf"^\|\s*\*?\*?{prefix_re}", line):
            rows.append([c.strip() for c in line.strip().strip("|").split(" | ")])
    return rows


def file_link(rel: str, label: str | None = None) -> str:
    url = (ROOT / rel).resolve().as_uri()
    return f"[{label or rel}]({url})"


def fm(data: dict) -> str:
    lines = ["---"]
    for k, v in data.items():
        if isinstance(v, list):
            lines.append(f"{k}:")
            lines.extend(f"  - {json.dumps(x, ensure_ascii=False)}" for x in v)
        else:
            lines.append(f"{k}: {json.dumps(v, ensure_ascii=False)}")
    lines.append("---")
    return "\n".join(lines) + "\n"


def app_note(app: str) -> str:
    return f"App {app}"


def rule_note(n: int) -> str:
    return f"Règle {n:02d}"


def module_note(n: int) -> str:
    return f"Module {n:02d} — {MODULES[n][0]}"


def lot_note(code: str) -> str:
    return "Lot Accueil filtres et vues" if code == "Accueil filtres" else f"Lot {code}"


# --------------------------------------------------------------------------- modèles Django


@dataclass
class Model:
    name: str
    app: str
    file: str
    doc: str
    verbose: str
    relations: list[tuple[str, str, str]]  # (champ, type, cible)
    abstract: bool = False


REL_KINDS = {"ForeignKey": "→", "OneToOneField": "1–1", "ManyToManyField": "n–n"}


def parse_models() -> dict[str, Model]:
    models: dict[str, Model] = {}
    for path in sorted(APPS_DIR.glob("*/models*")):
        files = [path] if path.is_file() else sorted(path.glob("*.py"))
        app = path.parent.name if path.is_file() else path.parent.name
        for f in files:
            if f.suffix != ".py":
                continue
            tree = ast.parse(f.read_text(encoding="utf-8"))
            for node in tree.body:
                if not isinstance(node, ast.ClassDef):
                    continue
                bases = [ast.unparse(b) for b in node.bases]
                if not any("Model" in b or "AbstractBaseUser" in b for b in bases) or "Manager" in node.name:
                    continue
                rels, verbose, abstract = [], "", False
                for stmt in node.body:
                    if isinstance(stmt, ast.ClassDef) and stmt.name == "Meta":
                        for m in stmt.body:
                            if isinstance(m, ast.Assign) and isinstance(m.targets[0], ast.Name):
                                key = m.targets[0].id
                                if key == "abstract":
                                    abstract = bool(getattr(m.value, "value", False))
                                if key == "verbose_name":
                                    v = m.value
                                    if isinstance(v, ast.Call) and v.args and isinstance(v.args[0], ast.Constant):
                                        verbose = v.args[0].value
                    if isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Call):
                        call = stmt.value
                        fname = ast.unparse(call.func).split(".")[-1]
                        if fname in REL_KINDS and call.args and isinstance(stmt.targets[0], ast.Name):
                            arg = call.args[0]
                            target = arg.value if isinstance(arg, ast.Constant) else ast.unparse(arg)
                            target = str(target).split(".")[-1]
                            if target == "self":
                                target = node.name
                            if target in ("AUTH_USER_MODEL",):
                                target = "User"
                            rels.append((stmt.targets[0].id, REL_KINDS[fname], target))
                models[node.name] = Model(
                    node.name, app, str(f.relative_to(ROOT)).replace("\\", "/"),
                    (ast.get_docstring(node) or "").strip(), verbose, rels, abstract,
                )
    return models


# --------------------------------------------------------------------------- extraction des documents


def parse_synthese():
    text = read("docs/conception/00-synthese.md")
    decisions = {r[0]: r[1:] for r in table_rows(text, r"D\d+ ")}
    ecarts = {r[0]: r[1:] for r in table_rows(text, r"E\d+ ")}
    questions = {r[0]: r[1:] for r in table_rows(text, r"Q\d+ ")}
    return decisions, ecarts, questions


def parse_rules():
    spec = read("docs/SPEC.md")
    rules: dict[int, dict] = {}
    section = ""
    block = spec.split("# RÈGLES MÉTIER CLÉS", 1)[1].split("# UX / UI", 1)[0]
    current = None
    for line in block.splitlines():
        if line.startswith("## "):
            section = line[3:].strip()
            continue
        m = re.match(r"^(\d+)\.\s+(.*)", line)
        if m:
            current = int(m.group(1))
            rules[current] = {"text": m.group(2), "section": section}
        elif current and line.strip().startswith("-"):
            rules[current]["text"] += "\n" + line.strip()
    model_doc = read("docs/conception/02-modele-de-donnees.md")
    sec19 = model_doc.split("## 19. Règles métier", 1)[1].split("## 20.", 1)[0]
    for r in table_rows(sec19, r"\*\*\d+"):
        m = re.match(r"\*\*(\d+)\*\* — (.*)", r[0])
        if not m:
            continue
        n = int(m.group(1))
        rules.setdefault(n, {"text": m.group(2), "section": "Règles de conception"})
        rules[n]["title"] = m.group(2)
        rules[n]["where"] = r[1]
        rules[n]["how"] = r[2]
    return rules


def parse_mapping():
    text = read("docs/conception/02-modele-de-donnees.md")
    sec = text.split("## 2. Correspondance", 1)[1].split("## 3.", 1)[0]
    mapping = []  # (nom SPEC, [modèles], app)
    for line in sec.splitlines():
        if not line.startswith("| ") or line.startswith("| SPEC") or line.startswith("|---"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split(" | ")]
        if len(cells) != 3:
            continue
        mapping.append((cells[0], re.findall(r"`([A-Z][A-Za-z]+)`", cells[1]), cells[2]))
    return mapping


def parse_roles():
    text = read("docs/conception/01-architecture.md")
    sec = text.split("### 3.1 Matrice des rôles", 1)[1].split("\n## ", 1)[0]
    rows = []
    for line in sec.splitlines():
        if line.startswith("| ") and not line.startswith("| Domaine") and not line.startswith("|---"):
            cells = [c.strip() for c in line.strip().strip("|").split(" | ")]
            if len(cells) == 11:
                rows.append(cells)
    return rows


# --------------------------------------------------------------------------- liens automatiques


class Linker:
    def __init__(self, model_names: set[str], ecarts: set[str], decisions: set[str], questions: set[str]):
        self.model_names = model_names
        self.ecarts, self.decisions, self.questions = ecarts, decisions, questions
        self.lot_codes = {lot.code: lot_note(lot.code) for lot in LOTS}

    def links(self, text: str, exclude: str = "") -> list[str]:
        found: list[str] = []

        def add(x: str):
            if x != exclude and x not in found:
                found.append(x)

        for name in re.findall(r"`([A-Z][A-Za-z]+)(?:\.[a-z_]+)?`", text):
            if name in self.model_names:
                add(name)
        for name in re.findall(r"\b([A-Z][a-z]+(?:[A-Z][a-z]+)+)\b", text):
            if name in self.model_names:
                add(name)
        for m in re.finditer(r"[Rr]ègles?\s+((?:\d+(?:\s*(?:,|et|à)\s*)?)+)", text):
            nums = [int(x) for x in re.findall(r"\d+", m.group(1))]
            if "à" in m.group(1) and len(nums) == 2:
                nums = list(range(nums[0], nums[1] + 1))
            for n in nums:
                if 1 <= n <= 22:
                    add(rule_note(n))
        for code in re.findall(r"\b([EDQ]\d+)\b", text):
            pool = {"E": self.ecarts, "D": self.decisions, "Q": self.questions}[code[0]]
            if code in pool:
                add(code)
        for code in re.findall(r"[Ll]ots?\s+(\d+(?:\.\d)?)", text):
            if code in self.lot_codes:
                add(self.lot_codes[code])
        for m in re.findall(r"SPEC (\d+)(?:\.\d+)?", text):
            n = int(m)
            if n in MODULES:
                add(module_note(n))
        for app in APP_DEPS:
            if re.search(rf"`{app}`|apps/{app}\b|\b{app}\.(?:services|selectors|api|workflow)", text):
                add(app_note(app))
        for note, pat in STACK_PATTERNS.items():
            if re.search(pat, text):
                add(note)
        return found


def short_title(cell: str) -> str:
    m = re.match(r"\*\*(.+?)\*\*", cell)
    text = m.group(1) if m else re.split(r"\.\s|\s:\s|\s;\s", re.sub(r"\*\*", "", cell))[0]
    text = text.strip().rstrip(".")
    return text if len(text) <= 90 else text[:87].rsplit(" ", 1)[0] + "…"


def split_spec_names(cell: str, n: int) -> list[str]:
    parts = [re.sub(r"\s*\(.*?\)", "", x).strip() for x in re.split(r",\s*|\s\+\s", cell)]
    return parts if len(parts) == n else [cell] * n


LOT_OF = {}


def link_list(items: list[str]) -> str:
    return "\n".join(f"- [[{x}]]" for x in items) if items else "_Aucun lien détecté._"


# --------------------------------------------------------------------------- génération


class Vault:
    def __init__(self, base: Path):
        self.base = base
        self.count = 0

    def write(self, folder: str, name: str, front: dict, body: str):
        if front.get("type") == "index":
            body += "\n\n← [[GMAO Project]]"
        path = self.base / folder / f"{name}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(fm(front) + "\n" + body.strip() + "\n", encoding="utf-8", newline="\n")
        self.count += 1


def build(vault_root: Path):
    out = vault_root / OUT_NAME
    if out.exists():
        shutil.rmtree(out)
    v = Vault(out)

    models = {k: m for k, m in parse_models().items() if not m.abstract}
    decisions, ecarts, questions = parse_synthese()
    rules = parse_rules()
    mapping = parse_mapping()
    role_rows = parse_roles()

    spec_alias: dict[str, str] = {}
    planned: dict[str, tuple[str, str]] = {}
    for spec_name, names, app in mapping:
        for n, alias in zip(names, split_spec_names(spec_name, len(names))):
            spec_alias.setdefault(n, alias)
            if n not in models:
                planned.setdefault(n, (app, spec_name))
    for lot in LOTS:
        for e in lot.entities:
            if e not in models and e not in planned:
                planned[e] = (lot.apps[0], "")
    all_entities = set(models) | set(planned)
    linker = Linker(all_entities, set(ecarts) | {"E41", "E42"}, set(decisions), set(questions))
    entity_lot = {e: lot for lot in LOTS for e in lot.entities}

    # ---- Accueil
    v.write("", "GMAO Project", {"type": "hub", "tags": ["gmao/hub"]}, f"""
# GMAO Project

GMAO / EAM web pour PME et ETI industrielles multi-sites (Tunisie : TND, `Africa/Tunis`). Projet personnel.

**Sources de vérité :** [[SPEC.md]] fait foi ; la conception est dans [[Synthèse de conception]], [[Architecture]], [[Modèle de données]], [[API]], [[Écrans]]. Lancement et démonstration : [[README]] ; instructions et avancement : [[CLAUDE.md]].

## Cartes du graphe
- [[Phases]] : découpage en phases et lots
- [[Modules SPEC]] : les 16 modules fonctionnels
- [[Apps Django]] : les apps backend et leurs dépendances
- [[Entités]] : modèles de données (implémentés et planifiés)
- [[Règles métier]] : règles 1 à 22
- [[Décisions]] : décisions structurantes D1 à D27
- [[Écarts]] : écarts et ajouts par rapport à SPEC.md
- [[Questions]] : questions tranchées Q1 à Q21
- [[Rôles]] : les 10 rôles système
- [[Stack technique]]

## État
- Phase 1 livrée et validée le 2026-11-10.
- Phase 2A livrée et validée le 2026-11-16.
- Phase 2B en cours (sept lots, 13 à 19) : [[Lot 13.1]], [[Lot 13.2]], [[Lot 14.1]], [[Lot 14.2]], [[Lot 15]], [[Lot 16.1]], [[Lot 16.2]], [[Lot 17.1]] et [[Lot 17.2]] exécutés le 2026-11-17, en attente des retours.

> Ce dossier est régénéré par `tools/obsidian/build_graph.py` : n'y écris pas à la main.
""")

    # ---- Documents
    docs = {
        "SPEC.md": ("docs/SPEC.md", "Spécification fusionnée et définitive : elle fait foi.", [module_note(n) for n in MODULES] + [rule_note(n) for n in range(1, 19)]),
        "Synthèse de conception": ("docs/conception/00-synthese.md", "Décisions, écarts justifiés, questions, phases (v0.5).", ["Décisions", "Écarts", "Questions", "Phases"]),
        "Architecture": ("docs/conception/01-architecture.md", "Services Docker, apps Django, sécurité, matrice des rôles, Celery, frontend, PWA.", ["Apps Django", "Rôles", "Stack technique"]),
        "Modèle de données": ("docs/conception/02-modele-de-donnees.md", "Modèles par app, correspondance SPEC → code, définitions des KPI, règles métier.", ["Entités", "Règles métier"]),
        "API": ("docs/conception/03-api.md", "Liste des endpoints REST.", ["Apps Django"]),
        "Écrans": ("docs/conception/04-ecrans.md", "Description des écrans par module.", ["Modules SPEC"]),
        "README": ("README.md", "Lancement, comptes de démonstration, parcours par rôle, ce qui reste à faire.", ["Rôles", "Phases"]),
        "CLAUDE.md": ("CLAUDE.md", "Instructions du projet et état d'avancement.", ["Phases"]),
    }
    for name, (rel, desc, links) in docs.items():
        v.write("Documents", name, {"type": "document", "tags": ["gmao/document"], "source": rel},
                f"# {name}\n\n{desc}\n\nFichier : {file_link(rel)}\n\n## Liens\n{link_list(links)}")

    # ---- Phases et lots
    phase_body = ["# Phases\n"]
    for ph, (content, status) in PHASES.items():
        lots = [lot for lot in LOTS if lot.phase == ph]
        phase_body.append(f"- [[{ph}]] — {status}")
        rules_here = [rule_note(n) for n, p in RULE_PHASE.items() if p == ph]
        mods = [module_note(n) for n, (_, _, phs) in MODULES.items() if ph in phs]
        body = f"# {ph}\n\n**Statut :** {status}\n\n{content}\n\n"
        if lots:
            body += "## Lots\n" + "\n".join(f"- [[{lot_note(lot.code)}]] — {lot.title} ({lot.status})" for lot in lots) + "\n\n"
        body += "## Modules concernés\n" + link_list(mods) + "\n\n## Règles métier livrées dans cette phase\n" + link_list(rules_here)
        nxt = list(PHASES)
        i = nxt.index(ph)
        if i + 1 < len(nxt):
            body += f"\n\nPhase suivante : [[{nxt[i + 1]}]]"
        v.write("Phases", ph, {"type": "phase", "tags": ["gmao/phase"], "statut": status}, body)
    v.write("Phases", "Phases", {"type": "index", "tags": ["gmao/index"]}, "\n".join(phase_body))

    synth_lots = read("docs/conception/00-synthese.md")
    lot_rows = {r[0].split(" — ")[0]: r[1] for r in table_rows(synth_lots, r"\d+(?:\.\d)? — ")}
    for lot in LOTS:
        summary = lot_rows.get(lot.code, "")
        name = lot_note(lot.code)
        body = f"# {name} — {lot.title}\n\n**Phase :** [[{lot.phase}]] · **Statut :** {lot.status}\n\n"
        if summary:
            body += f"{summary}\n\n"
        if lot.plan:
            body += f"Plan : {file_link(lot.plan, Path(lot.plan).name)}\n\n"
        if lot.ecart:
            body += f"Écart : [[{lot.ecart}]]\n\n"
        body += "## Apps\n" + link_list([app_note(a) for a in lot.apps])
        body += "\n\n## Entités introduites\n" + link_list(lot.entities)
        body += "\n\n## Règles métier\n" + link_list([rule_note(n) for n in lot.rules])
        body += "\n\n## Modules SPEC\n" + link_list([module_note(n) for n in lot.modules])
        v.write("Lots", name, {"type": "lot", "tags": ["gmao/lot", f"gmao/{lot.phase.replace(' ', '-').lower()}"],
                               "phase": lot.phase, "statut": lot.status, "aliases": [f"Lot {lot.code} — {lot.title}"]}, body)

    # ---- Modules
    idx = ["# Modules SPEC\n", "Les 16 modules fonctionnels de [[SPEC.md]].\n"]
    for n, (title, apps, phs) in MODULES.items():
        name = module_note(n)
        idx.append(f"- [[{name}]]")
        lots = [lot_note(lot.code) for lot in LOTS if n in lot.modules]
        rls = [rule_note(r) for r, m in RULE_MODULES.items() if m == n]
        body = (f"# {name}\n\nSection {n} de [[SPEC.md]].\n\n## Apps\n{link_list([app_note(a) for a in apps])}"
                f"\n\n## Phases\n{link_list(phs)}\n\n## Lots\n{link_list(lots)}\n\n## Règles métier\n{link_list(rls)}")
        v.write("Modules SPEC", name, {"type": "module", "tags": ["gmao/module"], "aliases": [title]}, body)
    v.write("Modules SPEC", "Modules SPEC", {"type": "index", "tags": ["gmao/index"]}, "\n".join(idx))

    # ---- Apps
    arch = read("docs/conception/01-architecture.md")
    app_rows = {r[0].strip("`").split("`")[0]: r for r in table_rows(arch, r"`[a-z]+`")}
    idx = ["# Apps Django\n", "Dépendances : une flèche signifie « importe les services de ».\n", "```mermaid\nflowchart BT"]
    idx += [f"  {a} --> {d}" for a, ds in APP_DEPS.items() for d in ds]
    idx.append("```\n")
    for app, deps in APP_DEPS.items():
        name = app_note(app)
        idx.append(f"- [[{name}]]")
        row = app_rows.get(app, ["", "", ""])
        app_models = sorted(m.name for m in models.values() if m.app == app)
        app_planned = sorted(n for n, (a, _) in planned.items() if a == app)
        mods = [module_note(n) for n, (_, apps, _) in MODULES.items() if app in apps]
        body = (f"# {name}\n\n{row[1] if len(row) > 1 else ''}\n\n**Phases :** {row[2] if len(row) > 2 else ''}\n\n"
                f"Code : {file_link(f'backend/apps/{app}')}\n\n## Dépend de\n{link_list([app_note(d) for d in deps])}"
                f"\n\n## Modules SPEC\n{link_list(mods)}\n\n## Modèles implémentés\n{link_list(app_models)}"
                f"\n\n## Modèles planifiés\n{link_list(app_planned)}")
        v.write("Apps", name, {"type": "app", "tags": ["gmao/app"], "aliases": [app]}, body)
    v.write("Apps", "Apps Django", {"type": "index", "tags": ["gmao/index"]}, "\n".join(idx))

    # ---- Entités
    idx = ["# Entités\n", "Modèles Django implémentés (lus dans le code) et modèles planifiés par la conception.\n", "## Implémentées"]
    for m in sorted(models.values(), key=lambda m: (m.app, m.name)):
        idx.append(f"- [[{m.name}]] ({m.app})")
        rels = [(f, k, t) for f, k, t in m.relations if t != "Organisation" and f not in ("created_by", "updated_by")]
        aliases = [x for x in (spec_alias.get(m.name), m.verbose) if x]
        lot = entity_lot.get(m.name)
        body = f"# {m.name}\n\n**App :** [[{app_note(m.app)}]]"
        if lot:
            body += f" · **Lot :** [[{lot_note(lot.code)}]]"
        if m.verbose:
            body += f" · **Nom :** {m.verbose}"
        if spec_alias.get(m.name):
            body += f" · **SPEC :** {spec_alias[m.name]}"
        body += f"\n\nCode : {file_link(m.file)}\n\n"
        if m.doc:
            body += f"> {m.doc.splitlines()[0]}\n\n"
        body += "## Relations\n" + ("\n".join(f"- `{f}` {k} " + (f"[[{t}]]" if t in all_entities else f"`{t}` (Django)") for f, k, t in rels) if rels else "_Aucune relation hors organisation._")
        v.write("Entités", m.name, {"type": "entité", "statut": "implémentée", "app": m.app,
                                    "tags": ["gmao/entite", f"gmao/app/{m.app}"], "aliases": aliases}, body)
    idx.append("\n## Planifiées")
    for n, (app, spec_name) in sorted(planned.items(), key=lambda x: (x[1][0], x[0])):
        idx.append(f"- [[{n}]] ({app})")
        lot = entity_lot.get(n)
        body = f"# {n}\n\n**Statut :** planifiée · **App :** [[{app_note(app)}]]"
        if lot:
            body += f" · **Lot :** [[{lot_note(lot.code)}]]"
        if spec_name:
            body += f" · **SPEC :** {spec_name}"
        body += "\n\nDécrite dans [[Modèle de données]] ; pas encore dans le code."
        v.write("Entités", n, {"type": "entité", "statut": "planifiée", "app": app,
                               "tags": ["gmao/entite", "gmao/planifie", f"gmao/app/{app}"], "aliases": [spec_name] if spec_name else []}, body)
    v.write("Entités", "Entités", {"type": "index", "tags": ["gmao/index"]}, "\n".join(idx))

    # ---- Règles
    idx = ["# Règles métier\n", "Règles 1 à 18 de [[SPEC.md]], 19 à 22 de la conception ([[Modèle de données]] § 19).\n"]
    for n in sorted(rules):
        r = rules[n]
        name = rule_note(n)
        title = r.get("title", r["text"].split("\n")[0][:80])
        idx.append(f"- [[{name}]] — {title}")
        text = f"{r['text']}\n\n**Où :** {r.get('where', '')}\n\n**Mise en œuvre :** {r.get('how', '')}"
        lots = [lot_note(lot.code) for lot in LOTS if n in lot.rules]
        links = [x for x in linker.links(text, exclude=name)]
        body = (f"# {name} — {title}\n\n**Section :** {r['section']} · **Module :** [[{module_note(RULE_MODULES[n])}]] · "
                f"**Phase :** [[{RULE_PHASE[n]}]]\n\n{text}\n\nTests : `test_rule_{n:02d}_…`\n\n## Lots\n{link_list(lots)}\n\n## Liens\n{link_list(links)}")
        v.write("Règles métier", name, {"type": "règle", "tags": ["gmao/regle"], "aliases": [f"Règle {n}", title]}, body)
    v.write("Règles métier", "Règles métier", {"type": "index", "tags": ["gmao/index"]}, "\n".join(idx))

    # ---- Décisions, écarts, questions
    for kind, data, folder, tag, header in (
        ("Décisions", decisions, "Décisions", "gmao/decision", ("Décision", "Alternatives écartées", "Pourquoi")),
        ("Écarts", ecarts, "Écarts", "gmao/ecart", ("Écart ou ajout", "Justification")),
        ("Questions", questions, "Questions", "gmao/question", ("Question", "Décision")),
    ):
        idx = [f"# {kind}\n", f"Source : [[Synthèse de conception]].\n"]
        for code, cells in sorted(data.items(), key=lambda x: int(x[0][1:])):
            short = short_title(cells[0])
            idx.append(f"- [[{code}]] — {short}")
            body = f"# {code} — {short}\n\n"
            for h, c in zip(header, cells):
                body += f"## {h}\n{c}\n\n"
            lot = next((lot for lot in LOTS if lot.ecart == code), None)
            if lot:
                body += f"**Lot :** [[{lot_note(lot.code)}]]\n\n"
            body += "## Liens\n" + link_list(linker.links(" ".join(cells), exclude=code))
            v.write(folder, code, {"type": tag.split("/")[1], "tags": [tag], "aliases": [short]}, body)
        if folder == "Écarts":
            idx += [f"- [[{c}]] — {LOT_OF[c]}, proposé" for c in LOT_OF if c not in ecarts]
        v.write(folder, kind, {"type": "index", "tags": ["gmao/index"]}, "\n".join(idx))
    for code in [c for c in ("E41", "E42") if c not in ecarts]:
        lot = next(lot for lot in LOTS if lot.ecart == code)
        v.write("Écarts", code, {"type": "ecart", "tags": ["gmao/ecart", "gmao/propose"], "statut": "proposé"},
                f"# {code} — écart proposé\n\nÉcart proposé par le plan du [[{lot_note(lot.code)}]] ({lot.title}) ; "
                f"il sera consigné dans la [[Synthèse de conception]] à l'exécution.\n\nPlan : {file_link(lot.plan)}")

    # ---- Rôles
    idx = ["# Rôles\n", "Les 10 rôles système (matrice de [[Architecture]] § 3.1). Droits contrôlés dans l'API ([[Règle 18]]).\n"]
    domain_module = {"Administration": 1, "Listes": 1, "Emplacements": 4, "Machines": 2, "Paramètres": 2, "DI": 5, "OT": 6,
                     "Gammes": 7, "Planning": 8, "Personnel": 9, "Coûts": 9, "Compétences": 9, "Feuilles": 9, "Catalogue": 10,
                     "Stock": 10, "Fournisseurs": 11, "DA": 11, "BC": 11, "Suivi": 11, "Demandes": 11, "AMDEC": 12,
                     "Surveillance": 13, "KPI": 14}
    for i, role in enumerate(ROLE_KEYS):
        name = f"Rôle {role}"
        idx.append(f"- [[{name}]]")
        lines, mods = [], []
        for row in role_rows:
            right = row[i + 1]
            if right in ("–", "-"):
                continue
            mod = domain_module.get(row[0].split()[0].rstrip(","))
            ref = f" → [[{module_note(mod)}]]" if mod else ""
            lines.append(f"| {row[0]} | {right} |")
            if mod and module_note(mod) not in mods:
                mods.append(module_note(mod))
        body = (f"# {name}\n\nL = lecture · C = création · M = modification · « Tout » = tous les droits.\n\n"
                "| Domaine | Droits |\n|---|---|\n" + "\n".join(lines) + f"\n\n## Modules accessibles\n{link_list(mods)}")
        v.write("Rôles", name, {"type": "rôle", "tags": ["gmao/role"], "aliases": [role]}, body)
    v.write("Rôles", "Rôles", {"type": "index", "tags": ["gmao/index"]}, "\n".join(idx))

    # ---- Stack
    idx = ["# Stack technique\n", "Stack imposée par [[SPEC.md]], compléments justifiés dans [[E6]].\n"]
    for group, techs in STACK.items():
        idx.append(f"\n## {group}")
        for t in techs:
            idx.append(f"- [[{t}]]")
            v.write("Stack", t, {"type": "technologie", "tags": ["gmao/stack", f"gmao/stack/{group.lower()}"]},
                    f"# {t}\n\nCouche : {group} · voir [[Stack technique]] et [[Architecture]].")
    v.write("Stack", "Stack technique", {"type": "index", "tags": ["gmao/index"]}, "\n".join(idx))

    return v.count


COLOR_GROUPS = [
    ("path:\"GMAO Project/Lots\" OR path:\"GMAO Project/Phases\"", 0xE8A33D),
    ("path:\"GMAO Project/Entités\"", 0x4C9BE8),
    ("path:\"GMAO Project/Règles métier\"", 0xE04F5F),
    ("path:\"GMAO Project/Écarts\" OR path:\"GMAO Project/Décisions\" OR path:\"GMAO Project/Questions\"", 0x9B6BD6),
    ("path:\"GMAO Project/Apps\"", 0x3DBE7A),
    ("path:\"GMAO Project/Modules SPEC\"", 0x2BB5B0),
    ("path:\"GMAO Project/Rôles\"", 0xD46FB0),
    ("path:\"GMAO Project/Stack\"", 0x8A8F98),
    ("path:\"GMAO Project/Documents\" OR file:\"GMAO Project\"", 0xF2D35B),
]


def set_graph_colors(vault_root: Path):
    path = vault_root / ".obsidian" / "graph.json"
    if not path.parent.exists():
        return
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    others = [g for g in data.get("colorGroups", []) if "GMAO Project" not in g.get("query", "")]
    data["colorGroups"] = others + [{"query": q, "color": {"a": 1, "rgb": c}} for q, c in COLOR_GROUPS]
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--vault", required=True, help="dossier racine du coffre Obsidian")
    parser.add_argument("--no-colors", action="store_true", help="ne pas toucher aux groupes de couleurs du graphe")
    args = parser.parse_args()
    root = Path(args.vault)
    n = build(root)
    if not args.no_colors:
        set_graph_colors(root)
    print(f"{n} notes écrites dans {root / OUT_NAME}")
