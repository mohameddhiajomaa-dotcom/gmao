# Phase 1 — Lot 3.2 : Modèles de machine et imports — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Choix de l'utilisateur :** exécution native, **aucun commit**. Ce plan suit le lot 3.1 (`2026-11-08-phase1-lot3-1-emplacements-machines.md`) et s'appuie sur tout ce qu'il produit.

**Goal:** Un responsable décrit une fois un modèle de machine (famille, caractéristiques et attributs par défaut, arbre des sous-ensembles et composants), le fait évoluer par versions, puis crée une machine complète depuis ce modèle en un formulaire ; il peut aussi enregistrer une machine existante comme modèle. Emplacements, machines et composants s'importent depuis Excel ou CSV avec rapport d'erreurs.

**Architecture:** Les modèles de machine vivent dans l'app `assets` (`MachineTemplate`, `TemplateNode`), référentiel commun à l'organisation (`OrganisationScopedViewSet`). La création depuis un modèle est un service transactionnel qui passe par `create_asset` (lot 3.1) pour chaque nœud, puis appelle les *extensions* enregistrées (aucune à ce lot : `preventive` et `monitoring` s'y brancheront, 01-architecture § 2.3). La machine garde le modèle et sa version (copie figée, D15). Les imports sont trois `Importer` du cadre du lot 2.2.

**Tech Stack:** existant (lots 1 à 3.1) ; aucune nouvelle dépendance.

**Spec:** [docs/SPEC.md](../../SPEC.md) § 1 (imports) et 2.2 ; conception : [00-synthese](../../conception/00-synthese.md) D15, E14 ; [01-architecture](../../conception/01-architecture.md) § 2.3 ; [02-modele-de-donnees](../../conception/02-modele-de-donnees.md) § 6.2 ; [03-api](../../conception/03-api.md) § 5 (imports) et 8 ; [04-ecrans](../../conception/04-ecrans.md) § 3.3 (« Nouvelle machine », « Modèles de machine »).

## Global Constraints

- SPEC 2.2 : « Un modèle regroupe : l'arborescence des sous-ensembles et composants, la nomenclature de pièces, les gammes préventives, les points de mesure et les paramètres. » ; « Créer une machine à partir d'un modèle copie toute cette structure automatiquement. » (E14 : arbre et attributs à ce lot ; nomenclature au lot 4 ; gammes et paramètres en 2B ; points de mesure en phase 4.)
- D15 : « Créer une machine depuis un modèle en fait une **copie figée** : la machine garde la référence et la version du modèle, mais une modification ultérieure du modèle ne se propage pas. »
- 04-ecrans § 3.3 : « Nouvelle machine : vierge ou depuis un modèle. Le formulaire demande site, emplacement, code, n° de série, puis affiche ce qui sera copié » ; « Modèles de machine : liste ; éditeur avec les onglets Arbre […] ; versions ; bouton « Créer une machine depuis ce modèle ». »
- SPEC § 1 : « Import et export Excel/CSV : machines, composants, articles, nomenclatures, fournisseurs, personnel, historique. » ; 03-api § 5 : ressources `assets` (machines), `components`, `locations`.
- Matrice des rôles : « Machines, composants, modèles, nomenclatures » = Admin, Resp. maint., Méthodes : Tout ; Chef d'équipe, Technicien, Magasinier, Acheteur, Demandeur, Direction : L ; RH : –. Écrire dans un référentiel de l'organisation exige un rôle valable sur tous les sites (E24).
- Conventions des lots précédents (erreurs, i18n, audit, suppression logique, commandes Docker, régénération du schéma et des types).

## Review Focus

- **Création à moitié faite** : un des codes à créer existe déjà sur le site, ou une extension échoue → aucune machine ni composant n'est créé → tests tâche 2.
- **Copie figée** : une nouvelle version du modèle ne change pas les machines déjà créées, qui gardent la version d'origine → test tâche 2.
- **Brouillon et version active** : modifier un modèle actif ou ses nœuds → refusé ; activer la version 2 rend la version 1 obsolète ; une seule version active par code → tests tâche 1.
- **Import d'un arbre** : un composant dont le parent est inconnu (ou défini plus bas dans le fichier) → erreur sur sa ligne, colonne « Parent (code) » ; les lignes valides sont enregistrées → tests tâche 4.
- **Droits par site** : un responsable limité à un site ne crée pas de modèle, mais crée une machine depuis un modèle actif sur son site, pas sur un autre → tests tâches 1 et 2.

## Hors périmètre de ce lot

- Nomenclature du modèle (`/machine-templates/{id}/bom/`) et import des nomenclatures : lot 4.
- Paramètres et plans PM du modèle : 2B ; points de mesure : phase 4.
- Écran « écarts au modèle » (D15, « pourra être ajouté plus tard »).
- Glisser-déposer dans l'arbre du modèle (remplacé par « Monter / Descendre » et « Déplacer sous… »).

## Écarts à la conception (consignés à la tâche 8, écart E27)

1. Un modèle ne se modifie qu'en **brouillon** ; « Activer » rend une version active et la précédente obsolète ; « Nouvelle version » crée un brouillon à partir de n'importe quelle version.
2. Arbre du modèle réordonné par boutons (« Monter », « Descendre », « Déplacer sous… »), utilisables au clavier, au lieu du glisser-déposer.
3. Code d'un composant créé = code de la machine + suffixe du nœud ; le suffixe est unique dans le modèle.
4. Les attributs obligatoires de la famille peuvent rester vides dans le modèle ; ils sont exigés à la création de la machine.
5. Import : une ligne dont le code existe déjà met à jour l'objet (comme pour les tiers, lot 2.2) ; un changement d'emplacement importé est un déplacement historisé (motif « Import »).
6. Les machines créées depuis un modèle s'affichent filtrées par modèle (`?template=`) ; leur fiche montre « Modèle d'origine : <code> v<version> ».

## Structure des fichiers

```text
backend/apps/assets/
├── models/templates.py                 # MachineTemplate, TemplateNode
├── services/templates.py               # brouillon, activation, versions, création depuis un modèle, extensions, enregistrer comme modèle
├── services/attributes.py              # + clean_attributes(..., partial=True)
├── api/templates.py
├── importers/{__init__,common,locations,assets,components}.py
├── seed.py                             # + seed_templates
└── tests/test_{templates,instantiate,save_as_template,importers}.py
frontend/src/features/
├── machine-templates/                  # liste, éditeur (Général, Attributs, Arbre, Versions, Historique)
└── assets/                             # création depuis un modèle, « Enregistrer comme modèle », modèle d'origine
```

---

### Task 1: Modèles de machine, nœuds et versions (API)

**Files:**
- Create: `backend/apps/assets/models/templates.py`, `backend/apps/assets/services/templates.py`, `backend/apps/assets/api/templates.py`, `backend/apps/assets/migrations/0006_templates.py`, `backend/apps/assets/tests/test_templates.py`
- Modify: `backend/apps/assets/models/__init__.py`, `backend/apps/assets/services/attributes.py`, `backend/apps/assets/apps.py` (audit, contrôle d'utilisation des familles), `backend/apps/core/system_roles.py`, `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Consumes: `AssetClass`, `clean_attributes`, `effective_attributes`, `classes.register_usage_check` (lot 3.1, tâche 3) ; `core.Company`.
- Produces:
  - `TemplateStatus(TextChoices)` : `DRAFT` « Brouillon », `ACTIVE` « Actif », `OBSOLETE` « Obsolète ».
  - `TEMPLATE_DEFAULT_FIELDS` : `supply_voltage_v, installed_power_kw, compressed_air_bar, water_required, length_mm, width_mm, height_mm, weight_kg, nominal_rate_per_hour, shifts_per_day, annual_operating_hours, downtime_cost_per_hour, replacement_value` (caractéristiques copiées sur la machine).
  - `MachineTemplate(BaseModel, SoftDeleteModel)` : `organisation`, `asset_class` (FK, PROTECT, famille de machines obligatoire), `code` (`CharField(40)`), `name` (`CharField(200)`), `manufacturer` (FK `core.Company`, nullable), `model` (`CharField(100)`), `version` (`PositiveIntegerField`, défaut 1), `status` (défaut `DRAFT`), `machine_defaults` (`JSONField`, clés de `TEMPLATE_DEFAULT_FIELDS` seulement, valeurs validées avec les règles des champs d'`Asset` et stockées en JSON : décimaux en chaîne normalisée à leur nombre de décimales, ex. `"850.000"`, entiers et booléens tels quels), `attributes` (`JSONField`), `description`. Unicité `(organisation, Upper(code), version)` vivante ; au plus un `ACTIVE` par `(organisation, Upper(code))` (contrainte partielle).
  - `TemplateNode(BaseModel)` : `template` (FK, CASCADE, `related_name="nodes"`), `parent` (FK `self`, CASCADE, nullable, `related_name="children"`), `sequence` (`PositiveIntegerField`), `code_suffix` (`CharField(30)`, `^[-A-Za-z0-9_.]{1,30}$`), `name`, `node_type` (`SUB_ASSEMBLY` ou `COMPONENT`), `asset_class` (type de composant, obligatoire pour un composant), `manufacturer` (nullable), `manufacturer_ref`, `expected_life_value`, `expected_life_unit` (repris du type s'ils sont vides), `attributes`. `default_permissions = ()`. Unicité `(template, Upper(code_suffix))` (`code_suffix` « Ce suffixe existe déjà dans le modèle. »). Mêmes règles de type que les actifs (un sous-ensemble ne se place pas sous un composant ; pas de boucle).
  - `clean_attributes(asset_class, values, *, partial: bool = False)` : avec `partial=True`, un attribut obligatoire absent n'est pas une erreur (attributs du modèle).
  - `services.templates` :
    - `create_template(*, organisation, asset_class, code, name, user=None, **fields) -> MachineTemplate` (brouillon, version 1 ; code déjà pris par un autre modèle → `code` « Un modèle porte déjà ce code. »)
    - `update_template(template, *, user=None, **changes)` ; `add_node(template, *, parent=None, user=None, **fields) -> TemplateNode` ; `update_node(node, *, user=None, **changes)` (dont `parent` et `sequence`) ; `delete_node(node)` (supprime son sous-arbre) — tous refusés hors brouillon : `BusinessRuleError` `not_draft` « Seul un brouillon se modifie : créez une nouvelle version. »
    - `activate(template, *, user=None) -> MachineTemplate` : brouillon → actif ; l'ancienne version active du même code → obsolète ; hors brouillon → `not_draft`.
    - `new_version(template, *, user=None) -> MachineTemplate` : copie (champs et nœuds, parents remappés) en brouillon, version = plus grande version du code + 1 ; un brouillon du même code existe déjà → `draft_exists` « Un brouillon de ce modèle existe déjà (version %(version)s). »
    - `delete_template(template, *, user=None)` : suppression logique ; refusée si des machines en ont été créées (`in_use` « %(count)s machine(s) ont été créées depuis ce modèle. »).
  - API (`OrganisationScopedViewSet`, permissions `assets.<action>_machinetemplate`) : `/machine-templates/?status=&asset_class=&code=&search=` ; `MachineTemplateSerializer = {id, code, name, version, status, asset_class, asset_class_name, manufacturer, manufacturer_name, model, machine_defaults, attributes, description, sub_assembly_count, component_count, machine_count, created_at, updated_at}` (`version`, `status` et les compteurs en lecture seule ; `code` en lecture seule après création) ; `POST /{id}/activate/` → 200 ; `POST /{id}/new-version/` → 201 ; `GET /{id}/versions/` (toutes les versions du même code, version décroissante) ; `GET /{id}/history/`.
  - `/machine-templates/{id}/nodes/` (liste à plat, sans pagination, ordre de l'arbre : parent puis `sequence` ; création) et `/machine-templates/{id}/nodes/{node_id}/` (`PATCH`, `DELETE`) : lecture `view_machinetemplate`, écriture `change_machinetemplate` sur tous les sites. `TemplateNodeSerializer = {id, parent, sequence, code_suffix, name, node_type, asset_class, asset_class_name, manufacturer, manufacturer_ref, expected_life_value, expected_life_unit, attributes}`.
  - `system_roles` : `ASSET_READ += ("assets.view_machinetemplate",)` ; `ASSET_ALL += add/change/delete_machinetemplate`.
  - Audit : `MachineTemplate` (`organisation="organisation_id"`), `TemplateNode` (`organisation="template.organisation_id"`). Contrôle d'utilisation des familles : une famille utilisée par un modèle ou un nœud ne se supprime pas.

- [ ] **Step 1: Écrire les tests**

```python
import pytest

from apps.assets.services import classes, templates
from apps.common.exceptions import BusinessRuleError

pytestmark = pytest.mark.django_db
URL = "/api/v1/machine-templates/"


@pytest.fixture
def robot(org):
    family = classes.create_class(organisation=org, kind="MACHINE_FAMILY", code="ROB", name="Robot de soudure")
    family.attributes.create(code="axes", label="Axes", data_type="NUMBER", required=True, rank=1)
    return family


@pytest.fixture
def motor(org):
    return classes.create_class(organisation=org, kind="COMPONENT_TYPE", code="MOT", name="Moteur", default_life_value=40000, default_life_unit="HOURS")


@pytest.fixture
def draft(org, robot, motor):
    template = templates.create_template(organisation=org, asset_class=robot, code="ROB-KR210", name="Robot KUKA KR 210", machine_defaults={"installed_power_kw": "12.00"})
    cabinet = templates.add_node(template, code_suffix="-AR01", name="Armoire", node_type="SUB_ASSEMBLY", sequence=2)
    templates.add_node(template, code_suffix="-M1", name="Moteur axe 1", node_type="COMPONENT", asset_class=motor, sequence=1)
    templates.add_node(template, parent=cabinet, code_suffix="-AR01-M1", name="Ventilateur", node_type="COMPONENT", asset_class=motor, sequence=1)
    return template


def test_required_family_attributes_may_stay_empty_in_a_template(draft):
    assert draft.attributes == {}


def test_a_component_node_takes_the_life_of_its_type(draft):
    node = draft.nodes.get(code_suffix="-M1")
    assert (node.expected_life_value, node.expected_life_unit) == (40000, "HOURS")


def test_an_active_template_is_read_only(draft):
    templates.activate(draft)
    with pytest.raises(BusinessRuleError) as error:
        templates.add_node(draft, code_suffix="-M2", name="Moteur axe 2", node_type="SUB_ASSEMBLY", sequence=3)
    assert error.value.code == "not_draft"


def test_activating_a_new_version_retires_the_previous_one(draft):
    templates.activate(draft)
    second = templates.new_version(draft)
    assert (second.version, second.status, second.nodes.count()) == (2, "DRAFT", 3)
    assert second.nodes.get(code_suffix="-AR01-M1").parent.code_suffix == "-AR01"
    templates.activate(second)
    draft.refresh_from_db()
    assert draft.status == "OBSOLETE"


def test_only_one_draft_per_code(draft):
    templates.activate(draft)
    templates.new_version(draft)
    with pytest.raises(BusinessRuleError) as error:
        templates.new_version(draft)
    assert error.value.code == "draft_exists"


def test_a_suffix_is_unique_in_the_template(api_client, admin, draft, motor):
    api_client.force_authenticate(admin)
    body = api_client.post(f"{URL}{draft.id}/nodes/", {"code_suffix": "-m1", "name": "Doublon", "node_type": "COMPONENT", "asset_class": str(motor.id), "sequence": 9}, format="json").json()
    assert body["errors"]["code_suffix"] == ["Ce suffixe existe déjà dans le modèle."]


def test_the_api_lists_nodes_in_tree_order_with_counts(api_client, admin, draft):
    api_client.force_authenticate(admin)
    nodes = api_client.get(f"{URL}{draft.id}/nodes/").json()
    assert [n["code_suffix"] for n in nodes] == ["-M1", "-AR01", "-AR01-M1"]
    body = api_client.get(f"{URL}{draft.id}/").json()
    assert (body["sub_assembly_count"], body["component_count"], body["machine_count"]) == (1, 2, 0)


def test_a_technician_reads_and_a_site_limited_manager_cannot_create(api_client, make_member, org, robot, draft):
    from apps.core.tests.factories import SiteFactory
    api_client.force_authenticate(make_member("technician"))
    assert api_client.get(URL).json()["count"] == 1
    api_client.force_authenticate(make_member("maintenance_manager", site=SiteFactory(organisation=org)))
    assert api_client.post(URL, {"asset_class": str(robot.id), "code": "ROB-X", "name": "X"}, format="json").status_code == 403


def test_versions_endpoint_lists_every_version(api_client, admin, draft):
    templates.activate(draft)
    templates.new_version(draft)
    api_client.force_authenticate(admin)
    assert [v["version"] for v in api_client.get(f"{URL}{draft.id}/versions/").json()] == [2, 1]
```

- [ ] **Step 2: Lancer les tests et les voir échouer**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/assets/tests/test_templates.py -q`
Expected: FAIL (`ImportError` sur `templates`).

- [ ] **Step 3: Écrire modèles, services, vues ; migration ; schéma**

- [ ] **Step 4: Lancer les tests**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -q`, `ruff`, `makemigrations --check`, `spectacular … --fail-on-warn`
Expected: PASS ; propres.

---

### Task 2: Créer une machine depuis un modèle (copie figée, extensions)

**Files:**
- Create: `backend/apps/assets/migrations/0007_asset_template.py`, `backend/apps/assets/tests/test_instantiate.py`
- Modify: `backend/apps/assets/models/assets.py`, `backend/apps/assets/services/templates.py`, `backend/apps/assets/api/{templates,assets}.py`, `backend/schema.yml`

**Interfaces:**
- Consumes: tâche 1 ; `create_asset` (lot 3.1, tâche 4) ; `writable_sites`.
- Produces:
  - `Asset.template` (FK `MachineTemplate`, PROTECT, nullable, `related_name="assets"`) et `Asset.template_version` (`PositiveIntegerField`, nullable), en lecture seule dans l'API ; `AssetSerializer` gagne `template`, `template_code`, `template_version` ; filtre `/assets/?template=<id>` (machines créées depuis **n'importe quelle version** de ce code de modèle).
  - `services.templates.register_instantiation_extension(extension: Callable[[MachineTemplate, Asset, dict[UUID, Asset]], None]) -> None` : liste de module `_extensions`, appelée dans la transaction avec le modèle, la machine créée et la table « nœud du modèle → actif créé ».
  - `services.templates.instantiate(template, *, site, code, location=None, name="", serial_number="", manufacture_year=None, commissioning_date=None, purchase_date=None, attributes=None, user=None) -> Asset` : modèle non actif → `BusinessRuleError` `not_active` « Seul un modèle actif sert à créer une machine. » ; codes à créer (machine + chaque `code + code_suffix`) déjà présents sur le site → `ValidationError({"code": ["Ces codes existent déjà sur le site : %(codes)s."]})` (codes triés, séparés par des virgules) avant toute écriture ; puis, dans une transaction : machine (`asset_class`, `manufacturer`, `model`, `machine_defaults`, attributs = `{**template.attributes, **attributes}` validés **sans** `partial`, `name` = celui du modèle si vide, `template`, `template_version`), nœuds dans l'ordre de l'arbre (`installed_on` = `commissioning_date`), extensions.
  - `POST /machine-templates/{id}/instantiate/` `{site, location?, code, name?, serial_number?, manufacture_year?, commissioning_date?, purchase_date?, attributes?}` → 201 `AssetSerializer` ; exige `assets.view_machinetemplate` et `assets.add_asset` sur le site demandé (site hors `writable_sites` → 400 `site`, comme ailleurs).

- [ ] **Step 1: Écrire les tests**

Fixtures `robot`, `motor`, `draft` de la tâche 1 déplacées dans `apps/assets/tests/conftest.py` ; `active` = `draft` activé ; `site`, `line` du lot 3.1.

```python
def test_a_machine_copies_the_whole_tree(active, site, line):
    machine = templates.instantiate(active, site=site, location=line, code="RS-21", serial_number="KR-0001", commissioning_date=date(2025, 3, 1), attributes={"axes": 6})
    children = Asset.objects.filter(path__startswith=machine.path).exclude(pk=machine.pk)
    assert sorted(children.values_list("code", flat=True)) == ["RS-21-AR01", "RS-21-AR01-M1", "RS-21-M1"]
    assert Asset.objects.get(code="RS-21-AR01-M1").parent.code == "RS-21-AR01"
    assert (machine.name, machine.installed_power_kw, machine.template_version) == ("Robot KUKA KR 210", Decimal("12.00"), 1)
    assert set(children.values_list("installed_on", flat=True)) == {date(2025, 3, 1)}


def test_required_attributes_are_asked_at_creation(active, site):
    with pytest.raises(ValidationError) as error:
        templates.instantiate(active, site=site, code="RS-22")
    assert error.value.message_dict == {"attributes.axes": ["Ce champ est obligatoire."]}


def test_a_taken_code_creates_nothing(active, site, motor):
    assets.create_asset(site=site, node_type="MACHINE", asset_class=active.asset_class, code="RS-23-M1", name="Intrus", attributes={"axes": 6})
    with pytest.raises(ValidationError) as error:
        templates.instantiate(active, site=site, code="RS-23", attributes={"axes": 6})
    assert error.value.message_dict["code"] == ["Ces codes existent déjà sur le site : RS-23-M1."]
    assert not Asset.objects.filter(code="RS-23").exists()


def test_a_failing_extension_rolls_everything_back(active, site, monkeypatch):
    def boom(template, machine, nodes):
        raise RuntimeError("extension en échec")
    monkeypatch.setattr(templates, "_extensions", [boom])
    with pytest.raises(RuntimeError):
        templates.instantiate(active, site=site, code="RS-24", attributes={"axes": 6})
    assert not Asset.objects.filter(code__startswith="RS-24").exists()


def test_extensions_receive_the_node_map(active, site, monkeypatch):
    seen = {}
    monkeypatch.setattr(templates, "_extensions", [lambda t, m, nodes: seen.update({n.code_suffix: a.code for n, a in ((TemplateNode.objects.get(pk=k), v) for k, v in nodes.items())})])
    templates.instantiate(active, site=site, code="RS-25", attributes={"axes": 6})
    assert seen == {"-M1": "RS-25-M1", "-AR01": "RS-25-AR01", "-AR01-M1": "RS-25-AR01-M1"}


def test_a_new_version_does_not_change_existing_machines(active, site, motor):
    machine = templates.instantiate(active, site=site, code="RS-26", attributes={"axes": 6})
    second = templates.new_version(active)
    templates.add_node(second, code_suffix="-M2", name="Moteur axe 2", node_type="COMPONENT", asset_class=motor, sequence=3)
    templates.activate(second)
    assert not Asset.objects.filter(code="RS-26-M2").exists()
    machine.refresh_from_db()
    assert machine.template_version == 1


def test_a_draft_cannot_be_instantiated(draft, site):
    with pytest.raises(BusinessRuleError) as error:
        templates.instantiate(draft, site=site, code="RS-27", attributes={"axes": 6})
    assert error.value.code == "not_active"


def test_a_site_limited_planner_instantiates_on_his_site_only(api_client, make_member, org, active, site):
    other = SiteFactory(organisation=org)
    api_client.force_authenticate(make_member("planner", site=site))
    ok = api_client.post(f"/api/v1/machine-templates/{active.id}/instantiate/", {"site": str(site.id), "code": "RS-28", "attributes": {"axes": 6}}, format="json")
    assert (ok.status_code, ok.json()["template_code"]) == (201, "ROB-KR210")
    refused = api_client.post(f"/api/v1/machine-templates/{active.id}/instantiate/", {"site": str(other.id), "code": "RS-29", "attributes": {"axes": 6}}, format="json")
    assert "site" in refused.json()["errors"]


def test_assets_can_be_filtered_by_template_across_versions(api_client, admin, active, site):
    templates.instantiate(active, site=site, code="RS-30", attributes={"axes": 6})
    second = templates.new_version(active)
    templates.activate(second)
    templates.instantiate(second, site=site, code="RS-31", attributes={"axes": 6})
    api_client.force_authenticate(admin)
    codes = [r["code"] for r in api_client.get("/api/v1/assets/", {"template": str(active.id), "node_type": "MACHINE"}).json()["results"]]
    assert codes == ["RS-30", "RS-31"]
```

- [ ] **Step 2: Lancer les tests et les voir échouer**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/assets/tests/test_instantiate.py -q`
Expected: FAIL (`AttributeError` : `instantiate` absent).

- [ ] **Step 3: Écrire les champs, le service, l'action, le filtre ; migration ; schéma**

- [ ] **Step 4: Lancer les tests**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -q`, `ruff`, `makemigrations --check`, `spectacular … --fail-on-warn`
Expected: PASS ; propres.

---

### Task 3: Enregistrer une machine comme modèle

**Files:**
- Create: `backend/apps/assets/tests/test_save_as_template.py`
- Modify: `backend/apps/assets/services/templates.py`, `backend/apps/assets/api/assets.py`, `backend/schema.yml`

**Interfaces:**
- Produces:
  - `services.templates.save_as_template(machine, *, code, name, user=None) -> MachineTemplate` : machine seulement (`BusinessRuleError` `not_a_machine` « Seule une machine s'enregistre comme modèle. ») ; brouillon version 1 ; copie `asset_class`, `manufacturer`, `model`, les valeurs non vides de `TEMPLATE_DEFAULT_FIELDS`, `attributes`, et les descendants vivants (nature, type, nom, fabricant, référence, durée de vie, attributs, ordre par code) ; suffixe = code du nœud sans le code de la machine en tête s'il commence par lui, sinon `"-" + code` ; un suffixe déjà pris (sans casse) reçoit `-2`, `-3`…
  - `POST /assets/{id}/save-as-template/` `{code, name}` → 201 `MachineTemplateSerializer` ; exige `assets.view_asset` sur le site de la machine et `assets.add_machinetemplate` sur tous les sites.

- [ ] **Step 1: Écrire les tests**

```python
def test_a_machine_becomes_a_draft_template(machine_with_tree):
    template = templates.save_as_template(machine_with_tree, code="PRS-H400", name="Presse hydraulique 400 t")
    assert (template.status, template.version, template.asset_class, template.attributes) == ("DRAFT", 1, machine_with_tree.asset_class, {"force_t": 400})
    assert template.machine_defaults["downtime_cost_per_hour"] == "850.000"
    assert sorted(template.nodes.values_list("code_suffix", flat=True)) == ["-GH01", "-GH01-M1"]
    assert template.nodes.get(code_suffix="-GH01-M1").parent.code_suffix == "-GH01"


def test_foreign_codes_get_a_dash_and_collisions_a_number(site, machine_with_tree, motor):
    assets.create_asset(site=site, node_type="COMPONENT", parent=machine_with_tree, asset_class=motor, code="MOT-SPARE", name="Moteur")
    assets.create_asset(site=site, node_type="COMPONENT", parent=machine_with_tree, asset_class=motor, code="PR-400-MOT-SPARE", name="Moteur bis")
    template = templates.save_as_template(machine_with_tree, code="PRS-X", name="X")
    assert {"-MOT-SPARE", "-MOT-SPARE-2"} <= set(template.nodes.values_list("code_suffix", flat=True))


def test_only_a_machine_is_saved_as_a_template(machine_with_tree):
    component = machine_with_tree.children.first()
    with pytest.raises(BusinessRuleError) as error:
        templates.save_as_template(component, code="X", name="X")
    assert error.value.code == "not_a_machine"


def test_the_api_needs_an_all_sites_role(api_client, make_member, site, machine_with_tree):
    api_client.force_authenticate(make_member("planner", site=site))
    url = f"/api/v1/assets/{machine_with_tree.id}/save-as-template/"
    assert api_client.post(url, {"code": "PRS-Y", "name": "Y"}, format="json").status_code == 403
```

(`machine_with_tree` : `PR-400` de la tâche 4 du lot 3.1 avec `downtime_cost_per_hour=850`, un sous-ensemble `PR-400-GH01` et un composant `PR-400-GH01-M1`.)

- [ ] **Step 2: Lancer les tests et les voir échouer**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/assets/tests/test_save_as_template.py -q`
Expected: FAIL (`AttributeError` : `save_as_template` absent).

- [ ] **Step 3: Écrire le service et l'action ; schéma**

- [ ] **Step 4: Lancer les tests**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -q`, `ruff`, `spectacular … --fail-on-warn`
Expected: PASS ; propres.

---

### Task 4: Imports des emplacements, machines et composants

**Files:**
- Create: `backend/apps/assets/importers/{__init__,common,locations,assets,components}.py`, `backend/apps/assets/tests/test_importers.py`
- Modify: `backend/apps/assets/apps.py` (enregistrement des trois importeurs)

**Interfaces:**
- Consumes: cadre d'import du lot 2.2 (`Importer`, `ImportColumn`, `RowError`, `normalise`, `run_import_job`) ; services `locations` et `assets` du lot 3.1.
- Produces (l'importeur des emplacements vit dans `assets/importers` parce qu'il est enregistré par l'app la plus haute qui l'utilise ; il n'appelle que les services de `locations`) :
  - `importers.common` : `site_by_code(organisation, raw) -> Site` (`RowError("site", "Site inconnu : %(code)s.")`) ; `parse_date(raw) -> date | None` (« AAAA-MM-JJ », « JJ/MM/AAAA », « AAAA-MM-JJ HH:MM:SS » d'Excel ; sinon « Date attendue (JJ/MM/AAAA). ») ; `parse_decimal(raw) -> Decimal | None` (virgule ou point ; sinon « Nombre attendu. ») ; `choice(raw, choices, column)` (code ou libellé, sans casse ni accents ; sinon « Valeur inconnue : %(value)s. ») ; `parse_attributes(raw) -> dict` (« code=valeur; code=valeur » ; sinon `RowError("attributes", "Format attendu : code=valeur; code=valeur.")`) ; `company_by_name_or_code(organisation, raw, column)`.
  - `LocationsImporter` : ressource `locations`, libellé « Emplacements », permission `locations.add_location` ; colonnes `site`* « Site », `code`* « Code », `name`* « Désignation », `location_type`* « Type », `parent` « Parent » (code d'un emplacement du même site, déjà présent ou créé plus haut dans le fichier), `floor_number` « N° d'étage », `description` « Description ». Code existant → mise à jour (et `move_location` si le parent change).
  - `AssetsImporter` : ressource `assets`, libellé « Machines », permission `assets.add_asset` ; colonnes `site`*, `code`*, `name`*, `asset_class`* « Famille (code) », `location` « Emplacement (code) », `manufacturer` « Constructeur », `model` « Modèle », `manufacture_year` « Année », `serial_number` « N° de série », `integrator` « Intégrateur », `commissioning_date` « Mise en service », `purchase_date` « Date d'achat », `acquisition_cost` « Coût d'acquisition », `replacement_value` « Valeur de remplacement », `warranty_end` « Fin de garantie », `downtime_cost_per_hour` « Coût horaire d'arrêt », `installed_power_kw` « Puissance (kW) », `annual_operating_hours` « Heures/an », `attributes` « Attributs ». Code existant → `update_asset` (version courante) et, si l'emplacement change, `move_asset(reason="Import")`.
  - `ComponentsImporter` : ressource `components`, libellé « Composants », permission `assets.add_asset` ; colonnes `site`*, `parent`* « Parent (code) » (machine ou sous-ensemble du site), `code`*, `name`*, `node_type`* « Nature » (Sous-ensemble ou Composant), `asset_class` « Type (code) », `manufacturer` « Fabricant », `manufacturer_ref` « Référence fabricant », `installed_on` « Date de montage », `expected_life_value` « Durée de vie », `expected_life_unit` « Unité de durée » (Heures ou Cycles), `attributes`. Code existant → mise à jour (sans déplacement).
  - Codes de référence introuvables : `RowError("parent", "Parent inconnu : %(code)s.")`, `RowError("location", "Emplacement inconnu : %(code)s.")`, `RowError("asset_class", "Famille inconnue : %(code)s.")` (ou « Type inconnu : … » pour les composants).
  - Les erreurs de service (`ValidationError`) d'une ligne deviennent des `RowError` sur la colonne correspondante ; `attributes.<code>` → colonne `attributes`, message « <code> : <message> ». Le rapport affiche l'en-tête de la colonne (comportement du cadre du lot 2.2).

- [ ] **Step 1: Écrire les tests**

```python
@pytest.fixture
def run(api_client, admin, run_import):
    """CSV « ; » construit depuis des dictionnaires {en-tête: valeur} ; renvoie la tâche (JSON)."""


def test_locations_are_imported_in_file_order(run, site):
    job = run("locations", [
        {"Site": "SFX", "Code": "BAT-D", "Désignation": "Bâtiment D", "Type": "Bâtiment"},
        {"Site": "SFX", "Code": "D-N0", "Désignation": "RDC", "Type": "Niveau", "Parent": "BAT-D", "N° d'étage": "0"},
    ])
    assert (job["status"], job["rows_ok"], job["errors"]) == ("DONE", 2, [])
    assert Location.objects.get(code="D-N0").parent.code == "BAT-D"


def test_a_component_with_an_unknown_parent_fails_alone(run, site, machine):
    job = run("components", [
        {"Site": "SFX", "Parent (code)": "INCONNU", "Code": "X-1", "Désignation": "X", "Nature": "Composant", "Type (code)": "MOT"},
        {"Site": "SFX", "Parent (code)": "PR-400", "Code": "PR-400-M9", "Désignation": "Moteur", "Nature": "Composant", "Type (code)": "MOT"},
    ])
    assert job["rows_ok"] == 1
    assert job["errors"] == [{"row": 2, "column": "Parent (code)", "message": "Parent inconnu : INCONNU."}]


def test_machines_are_created_with_attributes_and_dates(run, site, line, press):
    job = run("assets", [{"Site": "SFX", "Code": "PR-800", "Désignation": "Presse 800 t", "Famille (code)": "PRS", "Emplacement (code)": "A-E1", "Mise en service": "15/03/2021", "Attributs": "force_t=800", "Coût horaire d'arrêt": "1 200,500"}])
    machine = Asset.objects.get(code="PR-800")
    assert (job["rows_ok"], machine.attributes, machine.commissioning_date, machine.downtime_cost_per_hour) == (1, {"force_t": 800}, date(2021, 3, 15), Decimal("1200.500"))


def test_a_bad_attribute_is_reported_on_its_column(run, site, press):
    job = run("assets", [{"Site": "SFX", "Code": "PR-801", "Désignation": "P", "Famille (code)": "PRS", "Attributs": "force_t=lourd"}])
    assert job["errors"] == [{"row": 2, "column": "Attributs", "message": "force_t : Nombre attendu."}]


def test_an_existing_machine_is_updated_and_its_move_recorded(run, site, machine):
    locations.create_location(site=site, code="A-E2", name="E2", location_type="LINE")
    run("assets", [{"Site": "SFX", "Code": "PR-400", "Désignation": "Presse 400 t (révisée)", "Famille (code)": "PRS", "Emplacement (code)": "A-E2", "Attributs": "force_t=400"}])
    machine.refresh_from_db()
    assert (machine.name, machine.location.code) == ("Presse 400 t (révisée)", "A-E2")
    assert machine.movements.get().reason == "Import"


def test_the_importers_are_offered_to_all_sites_managers_only(api_client, make_member, org, site):
    api_client.force_authenticate(make_member("maintenance_manager"))
    resources = {r["resource"] for r in api_client.get("/api/v1/imports/resources/").json()}
    assert {"locations", "assets", "components"} <= resources
    api_client.force_authenticate(make_member("maintenance_manager", site=site))
    assert not {"locations", "assets", "components"} & {r["resource"] for r in api_client.get("/api/v1/imports/resources/").json()}
```

(La fixture `run_import` de `apps/core/tests/test_imports.py` passe dans `backend/conftest.py` ; `run` écrit les en-têtes de l'importeur (la première ligne du rapport de données est la ligne 2, l'en-tête étant la ligne 1) et renvoie la tâche lue par `GET /imports/{id}/`.)

- [ ] **Step 2: Lancer les tests et les voir échouer**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/assets/tests/test_importers.py -q`
Expected: FAIL (ressources inconnues).

- [ ] **Step 3: Écrire les aides communes et les trois importeurs ; les enregistrer**

- [ ] **Step 4: Lancer les tests**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -q`, `ruff`
Expected: PASS ; propres.

---

### Task 5: Frontend : liste et éditeur des modèles de machine

**Files:**
- Create: `frontend/src/features/machine-templates/{api.ts,TemplatesPage.tsx,TemplateCreateDialog.tsx,TemplatePage.tsx,TemplateTreeTab.tsx,TemplateNodeDialog.tsx,VersionsTab.tsx,templates.test.tsx}`, `frontend/src/features/assets/CharacteristicsFields.tsx`
- Modify: `frontend/src/features/assets/AssetForm.tsx` (utilise `CharacteristicsFields`), `frontend/src/lib/api/schema.ts`, `frontend/src/router.tsx`, `frontend/src/components/layout/Sidebar.tsx`, `frontend/src/locales/{fr,en}/common.json`, `frontend/src/test/server.ts`, `frontend/src/features/audit/api.ts` (historique `machine-templates`)

**Interfaces:**
- Consumes: tâches 1 à 3 ; `TreeView`, `AttributeFields`, `labels.tsx` du lot 3.1.
- Produces:
  - `CharacteristicsFields` : sections Caractéristiques et Gestion de la fiche machine, extraites d'`AssetForm` (rendu de la fiche inchangé, ses tests restent verts) ; réutilisées pour `machine_defaults` (champs de `TEMPLATE_DEFAULT_FIELDS` seulement).
  - Route `/machine-templates` (menu principal « Modèles de machine », icône `Copy`, permission `assets.change_machinetemplate`) : colonnes Code, Version, Désignation, Statut (badge Brouillon / Actif / Obsolète), Famille, Constructeur, Composition (« 2 sous-ensembles, 7 composants »), Machines créées ; filtre statut ; « Nouveau modèle » (code, désignation, famille, constructeur, modèle) → éditeur.
  - Route `/machine-templates/$templateId` : en-tête (code v<version>, statut ; actions « Activer » (brouillon), « Nouvelle version », « Créer une machine » (actif, ouvre le dialogue de la tâche 6), « Supprimer » (sans machine créée)) ; hors brouillon, bandeau « Version active : créez une nouvelle version pour la modifier. » et tout en lecture seule ; onglets Général (désignation, famille, constructeur, modèle, description, `CharacteristicsFields`) · Attributs (`AttributeFields`, obligatoires non exigés) · Arbre · Versions · Historique.
  - `TemplateTreeTab` : `TreeView` construit à partir de la liste à plat des nœuds ; sélection → détails ; boutons « Ajouter sous ce nœud » / « Ajouter à la racine », « Modifier », « Monter », « Descendre » (échange les `sequence` de deux frères), « Déplacer sous… » (choix d'un sous-ensemble du modèle ou de la racine), « Supprimer » (confirmation : « Supprimer ce nœud et ses N descendants ? »).
  - `TemplateNodeDialog` : nature, suffixe, désignation, type (composant), fabricant, référence, durée de vie (préremplie depuis le type), attributs du type.

- [ ] **Step 1: Régénérer les types de l'API**

Run: `npm run api:types` → `schema.ts` contient `/api/v1/machine-templates/{id}/instantiate/`.

- [ ] **Step 2: Écrire les tests**

```tsx
it("lists templates with their status and composition", async () => { /* « ROB-KR210 », « v2 », « Actif », « 1 sous-ensemble, 2 composants » */ });
it("an active template is read-only with a banner", async () => { /* bandeau ; aucun bouton Ajouter ; « Nouvelle version » visible */ });
it("adds a node under the selected sub-assembly", async () => { /* POST nodes { parent: "<AR01>", code_suffix: "-AR01-VA1", node_type: "COMPONENT", asset_class, expected_life_value: "60000" } */ });
it("moves a node up by swapping sequences", async () => { /* « Monter » sur le 2e frère → deux PATCH { sequence } */ });
it("activates a draft", async () => { /* POST activate → statut « Actif » */ });
it("creates a new version and opens it", async () => { /* POST new-version → navigation vers le nouveau modèle */ });
```

- [ ] **Step 3: Lancer les tests et les voir échouer**

Run: `npx vitest run src/features/machine-templates`
Expected: FAIL (modules absents).

- [ ] **Step 4: Écrire `CharacteristicsFields`, les pages, l'arbre et les dialogues ; route, menu, traductions, MSW**

- [ ] **Step 5: Lancer les tests et les contrôles**

Run: `npm run test -- --run`, `npm run lint`, `npm run typecheck`, `npx prettier --check src`
Expected: PASS ; propres.

---

### Task 6: Frontend : nouvelle machine depuis un modèle, « Enregistrer comme modèle »

**Files:**
- Create: `frontend/src/features/assets/{SaveAsTemplateDialog.tsx,from-template.test.tsx}`
- Modify: `frontend/src/features/assets/{AssetCreateDialog.tsx,AssetPage.tsx,AssetsPage.tsx,api.ts}`, `frontend/src/features/machine-templates/TemplatePage.tsx`, `frontend/src/locales/{fr,en}/common.json`, `frontend/src/test/server.ts`

**Interfaces:**
- Produces:
  - `AssetCreateDialog` : choix « Machine vierge » / « Depuis un modèle » (props facultative `templateId` pour ouvrir directement en mode modèle, utilisée par « Créer une machine » de l'éditeur) ; en mode modèle : modèle (actifs seulement, « code v<version> — désignation »), site, emplacement, code, désignation (préremplie), n° de série, année, mise en service, attributs de la famille préremplis depuis le modèle et modifiables ; résumé « Sera copié : 1 sous-ensemble, 2 composants (codes RS-21-AR01, …) » ; `POST …/instantiate/` ; erreur de codes pris affichée sous le champ code ; navigation vers la fiche créée.
  - Fiche machine : ligne « Modèle d'origine : <code> v<version> » (lien vers le modèle) ; action « Enregistrer comme modèle » (permission `assets.add_machinetemplate` sur tous les sites) → `SaveAsTemplateDialog` (code, désignation) → navigation vers le modèle créé.
  - Liste des machines : filtre « Modèle d'origine » (`template`).

- [ ] **Step 1: Écrire les tests**

```tsx
it("creates a machine from an active template", async () => { /* mode « Depuis un modèle », ROB-KR210 v2, code RS-21 → résumé « 1 sous-ensemble, 2 composants » ; POST instantiate { site, location, code: "RS-21", attributes: { axes: 6, … } } → navigation /assets/<id> */ });
it("shows taken codes under the code field", async () => { /* 400 { errors: { code: ["Ces codes existent déjà sur le site : RS-21-M1."] } } */ });
it("shows the template of origin on the machine sheet", async () => { /* « Modèle d'origine : ROB-KR210 v2 » */ });
it("saves a machine as a template", async () => { /* POST save-as-template { code: "PRS-H400", name } → navigation /machine-templates/<id> */ });
it("filters machines by template", async () => { /* template=<id> dans la requête */ });
```

- [ ] **Step 2: Lancer les tests et les voir échouer**

Run: `npx vitest run src/features/assets/from-template.test.tsx`
Expected: FAIL.

- [ ] **Step 3: Écrire le mode modèle du dialogue, le dialogue d'enregistrement, l'en-tête et le filtre ; traductions, MSW**

- [ ] **Step 4: Lancer les tests et les contrôles**

Run: `npm run test -- --run`, `npm run lint`, `npm run typecheck`, `npx prettier --check src`, `npm run build`
Expected: PASS ; propres ; build OK.

---

### Task 7: Jeu de démonstration : modèles et machines créées depuis un modèle

**Files:**
- Modify: `backend/apps/assets/seed.py` (+ `seed_templates`), `backend/apps/assets/apps.py` (enregistré après `seed_assets`), `backend/apps/assets/tests/test_seed.py`

**Interfaces:**
- Produces: `seed_templates(org) -> str` (« 4 modèles, 21 machines créées depuis un modèle »), idempotent, par les services ; contenu pinné :
  - `ROB-KR210` « Robot de soudure KUKA KR 210 » (famille ROB, constructeur KUKA ; caractéristiques : 400 V, 12 kW, 1 068 kg, 2 postes/jour, 4 400 h/an ; attributs : 6 axes, 210 kg, 2 700 mm, « Point ») : nœuds `-M1` à `-M3` Moteurs d'axes, `-RD1` Réducteur axe 1, `-TO1` Torche, `-AR01` Contrôleur (avec `-AR01-VA1` Variateur). Version 1 activée, **4 machines** `RS-31` à `RS-34` (Sousse, `C-A1`) créées depuis elle ; puis version 2 (ajout de `-TO2` Seconde torche) activée → version 1 obsolète ; **8 machines** `RS-21` à `RS-28` (Sfax, `B-S2`) depuis la version 2.
  - `CNC-DMU50` « Centre d'usinage 5 axes » (famille CNC) v1 actif : `-GM01` Broche (moteur de broche, roulements), `-AR01` Armoire (commande numérique, variateur) ; **4 machines** `CU-11` à `CU-14` (Sfax, `B-U1`).
  - `CNV-RLX` « Convoyeur à rouleaux standard » (famille CNV) v1 actif : moteur, réducteur, roulements ; **5 machines** `CV-21` à `CV-25` (Sousse, `C-A1`).
  - `FOU-TT` « Four de trempe » (famille FOU) **brouillon**, deux brûleurs et une armoire (pour montrer l'édition).
  - Chaque machine créée reçoit une évaluation de criticité (comme au lot 3.1). Total du jeu : **60 machines** (SPEC : « ~60 machines hiérarchisées avec leurs composants »).

- [ ] **Step 1: Écrire les tests**

```python
def test_the_template_seed_reaches_60_machines():
    org = seed_core("Demo-2026!")  # organisation de démonstration, avec les tiers (KUKA…)
    for seeder in (seed_locations, seed_assets, seed_templates, seed_templates):
        seeder(org)
    assert Asset.objects.filter(site__organisation=org, node_type="MACHINE").count() == 60
    assert MachineTemplate.objects.get(code="ROB-KR210", version=1).status == "OBSOLETE"
    assert Asset.objects.filter(template__code="ROB-KR210", template_version=2).count() == 8
    assert MachineTemplate.objects.get(code="FOU-TT").status == "DRAFT"
```

- [ ] **Step 2: Lancer le test et le voir échouer**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/assets/tests/test_seed.py -q`
Expected: FAIL (`ImportError` sur `seed_templates`).

- [ ] **Step 3: Écrire `seed_templates` et l'enregistrer**

- [ ] **Step 4: Lancer les tests et le seed**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -q` puis `docker compose exec backend python manage.py seed_demo` (deux fois)
Expected: PASS ; « … 60 machines … 4 modèles … » ; le second lancement ne crée rien.

---

### Task 8: Documentation et vérification de bout en bout

**Files:**
- Modify: `docs/conception/00-synthese.md` (E27), `docs/conception/02-modele-de-donnees.md` (§ 6.2), `docs/conception/03-api.md` (§ 5 et 8 : `activate`, `versions`, nœuds), `README.md`, `CLAUDE.md`

- [ ] **Step 1: Consigner l'écart E27 et mettre la conception à jour**

E27 reprend les 6 points de la section « Écarts à la conception » de ce plan, avec leur justification.

- [ ] **Step 2: Vérification complète**

Run : backend `pytest -q`, `ruff check . && ruff format --check .`, `makemigrations --check --dry-run`, `spectacular --file schema.yml --validate --fail-on-warn` ; frontend `npm run test -- --run`, `npm run lint`, `npm run typecheck`, `npx prettier --check src`, `npm run build`.
Expected: tout vert.

- [ ] **Step 3: Pile de développement**

Run : `docker compose up -d --build`, `migrate`, `seed_demo` ; script de contrôle par le proxy Vite : liste des modèles, nœuds de `ROB-KR210` v2, création d'une machine `RS-40` depuis ce modèle (arbre copié), codes pris (400), « Enregistrer comme modèle » de `PR-400`, import d'un CSV de 3 emplacements dont un faux (2/3, erreur sur la ligne), import de 2 composants.
Expected: chaque appel renvoie le résultat attendu.

---

## Contrôles manuels (navigateur, `admin@demo.gmao` / `Demo-2026!`)

1. Modèles de machine : ouvrir `ROB-KR210` v2 (lecture seule, bandeau), comparer avec v1 dans l'onglet Versions.
2. Ouvrir le brouillon `FOU-TT`, ajouter un composant sous l'armoire, le monter, puis activer le modèle.
3. « Créer une machine » depuis `FOU-TT` sur Sousse, `C-TTH` : vérifier le résumé, puis l'arbre de la machine créée.
4. Machines › filtre « Modèle d'origine : ROB-KR210 » : 12 robots (v1 et v2).
5. Fiche `PR-400` › « Enregistrer comme modèle » : le brouillon reprend ses composants.
6. Administration › Imports : télécharger le modèle « Composants », ajouter deux lignes (une avec un parent inconnu), importer → rapport 1/2 avec l'erreur sur la colonne « Parent (code) ».
