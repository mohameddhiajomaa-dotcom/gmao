# Phase 1 — Lot 3.1 : Emplacements et machines — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Choix de l'utilisateur :** exécution native, **aucun commit** (l'utilisateur commite lui-même ; ce plan n'a pas d'étape `git`). Lot 2 validé le 2026-11-08 (« je valide lot 2 passe a lot 3 »). Le lot 3 est découpé en deux plans : ce plan (3.1), puis le lot 3.2 « Modèles de machine et imports » (`2026-11-08-phase1-lot3-2-modeles-imports.md`).

**Goal:** Un responsable décrit ses usines en arbre (bâtiments, niveaux, zones ou ateliers, lignes, postes) et y installe ses machines : fiche complète (famille et attributs, caractéristiques, données de gestion), arbre des sous-ensembles et composants avec leur statut, statut avec motif, criticité A/B/C calculée par une grille pondérée, constructeur, SAV et prestataires, documents, déplacements historisés et QR code imprimable.

**Architecture:** Deux nouvelles apps, `locations` (arbre des emplacements, qui ne connaît pas les machines) et `assets` (familles, machines et composants, criticité, fournisseurs de la machine, mouvements). Les deux arbres utilisent un chemin matérialisé maison (`apps/common/tree.py` : `parent` + `path` fait des UUID des ancêtres), compatible avec la suppression logique. Les règles vivent dans `services/` ; les vues s'appuient sur `SiteScopedViewSet` (machines, emplacements) et `OrganisationScopedViewSet` (familles, grille) du lot 2.1 ; recherche, export, documents, commentaires et historique se branchent sur les registres du lot 2.2.

**Tech Stack:** existant ; nouvelles dépendances Python : `segno` (QR code, prévu par 01-architecture § 2.4) et `weasyprint` (PDF des étiquettes, prévu par 01-architecture § 2.4 pour tous les documents générés), avec les bibliothèques système de WeasyPrint dans l'image Docker. Aucune dépendance npm.

**Spec:** [docs/SPEC.md](../../SPEC.md) § 2.1, 3.1, 3.2, 4.1, 11.3, règles 6 et 18, « UX / UI » ; conception : [00-synthese](../../conception/00-synthese.md) D5, D6, D14, D16, D22 ; [01-architecture](../../conception/01-architecture.md) § 2.3, 2.4 et 3.1 ; [02-modele-de-donnees](../../conception/02-modele-de-donnees.md) § 5 et 6.1 ; [03-api](../../conception/03-api.md) § 6 et 7 ; [04-ecrans](../../conception/04-ecrans.md) § 2.5 et 3.3.

## Global Constraints

- SPEC 4.1 : « Site → bâtiment → niveau/étage → zone/atelier → ligne → poste. » ; « l'emplacement est une position fonctionnelle fixe ; la machine est un actif physique installé dans un emplacement, qui peut être déplacé. » ; D5 : l'ordre est imposé, un niveau peut être sauté.
- SPEC 2.1, identification : « code, désignation, famille […] ; constructeur, modèle, année, n° de série, intégrateur ; photo de la plaque signalétique, QR code imprimable. »
- SPEC 2.1, caractéristiques : « alimentation (tension, puissance installée, air comprimé, eau) ; dimensions et poids ; capacité nominale (cadence en pièces/h) ; régime d'exploitation (postes/jour, heures/an). »
- SPEC 2.1, gestion : « statut : En service, En panne, En maintenance, À l'arrêt, Réformé ; criticité A/B/C, calculée par une grille pondérée (sécurité, production, qualité, environnement, coût) ; coût horaire d'arrêt […] ; date d'achat, date de mise en service, coût d'acquisition, valeur de remplacement, fin de garantie. »
- SPEC 2.1 : « Attributs techniques dynamiques, définis par l'administrateur pour chaque famille de machine. » ; « Une machine est un actif physique : elle peut être déplacée, et chaque mouvement est historisé. »
- SPEC 3.1 : « Machine → sous-ensembles […] → composants […]. Affichage sous forme d'arbre navigable, avec le statut de chaque élément. » ; SPEC 3.2 (part du lot) : « Code, désignation, type, fabricant et sa référence, caractéristiques techniques. Criticité, statut, date de montage. Durée de vie prévue (en heures ou en cycles). »
- SPEC 11.3 : « Pour chaque machine : le constructeur, le SAV et les prestataires habilités à intervenir. »
- Règle 6 : « Le déplacement d'une machine (emplacement ou position sur le plan) est historisé. » Règle 18 : permissions contrôlées dans l'API ; un utilisateur ne voit que les données de ses sites.
- Codes couleur (04-ecrans § 2.5) : criticité « A rouge · B ambre · C vert » ; statut « En service : vert · En panne : rouge · En maintenance : orange · À l'arrêt : gris · Réformé : gris foncé barré ».
- Matrice des rôles (01-architecture § 3.1) : « Emplacements » = Admin, Resp. maint., Méthodes : Tout ; Chef d'équipe, Technicien, Magasinier, Demandeur, Direction : L ; Acheteur, RH : – . « Machines, composants, modèles » = Admin, Resp. maint., Méthodes : Tout ; Chef d'équipe, Technicien, Magasinier, Acheteur, Demandeur, Direction : L ; RH : – .
- Montants en `Decimal(14,3)` (TND), jamais de `float`.
- Conventions des lots 1 et 2 : UUID v7, suppression logique, format d'erreur `{type, code, detail, errors}`, erreurs de champ levées par les services en `django.core.exceptions.ValidationError({champ: [message]})`, règles sans champ en `BusinessRuleError(message, code=…)`, messages en français (gettext), code et URL en anglais, interface FR/EN, journal d'audit sur chaque modèle modifiable.
- Commandes backend : `docker compose run --rm -e RUN_MIGRATIONS=0 backend <commande>` ; frontend sur l'hôte, dans `frontend/`. Après tout changement d'API : `python manage.py spectacular --file schema.yml --validate --fail-on-warn`, puis `npm run api:types`.

## Review Focus

- **Boucle dans un arbre** : déplacer un emplacement ou un composant sous l'un de ses propres descendants → 400, rien n'est modifié → tests tâches 1 et 6.
- **Fuite entre sites** : installer une machine sur un emplacement d'un autre site, accrocher un composant sous une machine d'un site non autorisé, déplacer vers un autre site → 400 ou 404, jamais appliqué → tests tâches 4, 5 et 6.
- **Deux personnes modifient la même fiche** : la seconde reçoit 409 `stale_version` et n'écrase pas la première ; l'interface le dit et recharge la fiche → tests tâches 5 et 13.
- **Suppression d'un objet utilisé** : emplacement avec sous-emplacements ou machines, famille utilisée, machine avec composants → 400 explicite, rien n'est supprimé → tests tâches 1, 3 et 4.
- **Attribut dynamique invalide** : texte dans un nombre, choix hors liste, date mal formée, attribut obligatoire absent → 400 sur `attributes.<code>` ; une clé inconnue de la famille est ignorée (jamais enregistrée) → tests tâches 3 et 4.

## Hors périmètre de ce lot

- **Lot 3.2** : modèles de machine (arbre, versions, création d'une machine depuis un modèle, « Enregistrer comme modèle ») ; imports des emplacements, machines et composants.
- **Lot 4** (pièces) : nomenclature (`BomLine`, onglet Pièces de rechange), pièce de remplacement d'un composant (`spare_item`), règle 12 à la réforme, `/scan/`.
- **Phase 2A** : historique de montage, remplacement de composant par OT, contrats et garanties ; **2B** : compteurs, usage et fin de vie des composants (`usage_since_install`, `life_alert_pct`), paramètres et recettes, plan d'usine et positions (`FloorPlan`, `AssetPosition`, « Voir sur le plan ») ; **phase 3** : carte géographique multi-sites (tu l'avais demandée pour situer tes usines : elle est prévue en phase 3 par SPEC, je peux l'avancer si tu le souhaites), AMDEC ; **phase 4** : `expected_life_years` (score de santé).
- Onglets de la fiche machine qui dépendent d'autres lots (Paramètres, Pièces, Compteurs, Plans préventifs, Historique OT, Coûts, AMDEC) : ils apparaîtront avec leurs lots ; la fiche n'affiche que les onglets qui fonctionnent.
- Transfert d'une machine vers un autre site.

## Écarts à la conception (consignés à la tâche 16, écart E26)

1. Chemin matérialisé maison (`apps/common/tree.py`) au lieu de django-treebeard : treebeard réattribue les chemins en ignorant les lignes supprimées logiquement (collisions) et tient un compteur d'enfants que la suppression logique fausse.
2. `Location.floor_number` (numéro de niveau : −1, 0, 1…), réservé aux niveaux, pour trier les étages et les compter (tu avais demandé « le nombre des étages »).
3. Constructeur et intégrateur sont des champs de la machine ; `AssetSupplier` ne porte que les rôles SAV, contrat de maintenance et prestataire habilité (pas de doublon). Le champ `supplier` de la machine est retiré (absent de SPEC 2.1).
4. `Asset.status_reason` et `status_changed_at` : motif et date du dernier changement de statut, comme pour les tiers (lot 2.1).
5. La réforme est définitive et s'applique aussi aux sous-ensembles et composants de la machine.
6. Une seule grille de criticité par organisation, créée avec des poids par défaut à la première lecture.
7. Un déplacement reste sur le site de la machine.
8. `/assets/lookup/?code=` est remplacé par le filtre exact `?code=` de `/assets/`.
9. Le QR code contient l'adresse de la fiche (`{FRONTEND_URL}/assets/<id>`) : l'appareil photo d'un téléphone l'ouvre directement.
10. Toute modification d'une machine transmet sa `version` ; une version périmée renvoie 409.

## Structure des fichiers

```text
backend/
├── conftest.py                         # + fixtures org, admin, make_member (déplacées depuis apps/core/tests/conftest.py)
├── config/settings/base.py             # INSTALLED_APPS + apps.locations, apps.assets
├── config/api_v1.py                    # nouvelles routes
├── apps/common/
│   ├── tree.py                         # TreeModel (parent, path), rebase()
│   ├── models.py                       # + VersionedModel
│   └── exceptions.py                   # + StaleVersionError (409)
├── apps/core/
│   ├── system_roles.py                 # MANAGED_APPS + briques LOCATION_*, ASSET_*
│   ├── seed.py                         # + registre des jeux de démonstration des autres apps
│   ├── models/saved_views.py           # + ressource « assets »
│   └── api/companies.py                # + GET /companies/{id}/machines/ (via un fournisseur enregistré par assets)
├── apps/locations/
│   ├── apps.py · models.py · services.py · seed.py
│   ├── api/{serializers,views}.py
│   └── tests/test_{locations,locations_api,seed}.py
└── apps/assets/
    ├── apps.py · seed.py
    ├── models/{__init__,classes,assets,criticality,suppliers,movements}.py
    ├── services/{classes,attributes,assets,status,movements,criticality,suppliers,labels}.py
    ├── api/{classes,assets,criticality,suppliers,labels}.py
    ├── templates/assets/labels.html
    └── tests/test_{classes,assets,assets_api,status_moves,criticality,suppliers,labels,seed}.py
infra/docker/backend.Dockerfile         # bibliothèques système de WeasyPrint
frontend/src/
├── components/tree/TreeView.tsx        # arbre chargé à la demande (+ test)
├── components/data-table/DataTable.tsx # + sélection de lignes
├── features/locations/                 # explorateur : emplacements, machines, composants
├── features/asset-classes/             # familles, types, attributs ; grille de criticité
├── features/assets/                    # liste, création, fiche et onglets, dialogues
└── features/companies/MachinesTab.tsx  # onglet « Machines » de la fiche tiers
```

---

### Task 1: Arbre maison et app `locations` (modèle et règles)

**Files:**
- Create: `backend/apps/common/tree.py`, `backend/apps/locations/{__init__,apps,models,services}.py`, `backend/apps/locations/migrations/0001_initial.py`, `backend/apps/locations/tests/{__init__,test_locations}.py`
- Modify: `backend/conftest.py` (fixtures `org`, `admin`, `make_member` déplacées ici, retirées de `apps/core/tests/conftest.py`), `backend/config/settings/base.py`, `backend/apps/core/system_roles.py`, `backend/apps/core/tests/test_rbac.py` (si un test fige la liste des apps)

**Interfaces:**
- Produces:
  - `apps.common.tree.TreeModel` (abstrait) : `parent = ForeignKey("self", PROTECT, null=True, blank=True, related_name="children")`, `path = CharField(max_length=500, editable=False)` ; `path` = `"<hex parent>/…/<hex soi>/"` (UUID en `.hex`), calculé au premier `save()` ; `descendants(include_self=False) -> QuerySet` (préfixe de `path`, lignes vivantes) ; `ancestor_ids -> list[UUID]` (racine d'abord, sans soi) ; `is_descendant_of(other) -> bool`. Chaque modèle concret déclare `models.Index(fields=["path"], opclasses=["varchar_pattern_ops"], name=…)`.
  - `apps.common.tree.rebase(node, new_parent) -> None` : fixe `node.parent` et `node.path` en mémoire et réécrit, en une requête `UPDATE`, le chemin de tous ses descendants **y compris supprimés logiquement** (`_base_manager`). L'appelant sauvegarde `node`.
  - `LocationType(TextChoices)` : `BUILDING` « Bâtiment », `FLOOR` « Niveau », `ZONE` « Zone ou atelier », `LINE` « Ligne », `POSITION` « Poste », `OTHER` « Autre » ; rangs `BUILDING 1 → POSITION 5` ; `OTHER` sans rang.
  - `Location(BaseModel, SoftDeleteModel, TreeModel)` : `site` (FK `core.Site`, PROTECT, `related_name="locations"`), `code` (`CharField(30)`), `name` (`CharField(150)`), `location_type`, `floor_number` (`SmallIntegerField`, nullable), `description` (`TextField`, vide permis), `is_active` (défaut vrai). Unicité `(site, Upper(code))` sur les lignes vivantes (`locations_location_code_uniq`). Tri par défaut : `floor_number`, `code`.
  - `apps.locations.services` :
    - `create_location(*, site, code, name, location_type, parent=None, floor_number=None, description="", user=None) -> Location`
    - `update_location(location, *, user=None, **changes) -> Location` (`code`, `name`, `location_type`, `floor_number`, `description`, `is_active` ; un changement de type est revalidé contre le parent et les enfants)
    - `move_location(location, parent: Location | None, *, user=None) -> Location`
    - `delete_location(location, *, user=None) -> None` (suppression logique)
    - `register_usage_check(check: Callable[[Location], str | None]) -> None` : ajoute `check` à la liste de module `_usage_checks` ; `delete_location` refuse avec le premier message non vide (`BusinessRuleError`, code `in_use`).
  - Règle d'ordre : un type rangé doit avoir un rang **strictement supérieur** à celui du plus proche ancêtre qui n'est pas `OTHER` (sous le site directement : tout type) ; `OTHER` se place partout. Au déplacement, la règle est vérifiée pour tout le sous-arbre. Message, sur `parent` : `« %(type)s » ne peut pas être placé sous « %(parent)s » (ordre : bâtiment, niveau, zone ou atelier, ligne, poste).`
  - Autres erreurs : code en double → `code` « Ce code existe déjà sur ce site. » ; parent d'un autre site → `parent` « Le parent doit être sur le même site. » ; `floor_number` hors niveau → `floor_number` « Seul un niveau porte un numéro d'étage. » ; boucle → `parent` « Un emplacement ne peut pas être placé sous lui-même ou sous l'un de ses descendants. » ; sous-emplacements vivants à la suppression → `BusinessRuleError` code `has_children` « Supprimez ou déplacez d'abord les sous-emplacements. »
  - `system_roles` : `MANAGED_APPS = ("core", "locations", "assets")` ; `LOCATION_READ = ("locations.view_location",)` ; `LOCATION_ALL = LOCATION_READ + add/change/delete_location` ; Resp. maint. et Méthodes reçoivent `LOCATION_ALL` ; Chef d'équipe, Technicien, Magasinier, Demandeur reçoivent `LOCATION_READ` ; Acheteur et RH rien. (Les briques `ASSET_*` arrivent tâche 4.)
  - Audit : `audit.register(Location, organisation="site.organisation_id", exclude=("path",))`.

- [ ] **Step 1: Déplacer les fixtures communes**

`org`, `admin` et `make_member` passent dans `backend/conftest.py` (mêmes corps) pour que les tests de `locations` et `assets` les utilisent. Lancer `pytest apps/core -q` : tous les tests du lot 2 passent encore (217).

- [ ] **Step 2: Écrire les tests**

```python
import pytest
from django.core.exceptions import ValidationError

from apps.common.exceptions import BusinessRuleError
from apps.core.rbac import has_perm_somewhere
from apps.core.tests.factories import SiteFactory
from apps.locations import services
from apps.locations.models import Location, LocationType as T

pytestmark = pytest.mark.django_db


@pytest.fixture
def site(org):
    return SiteFactory(organisation=org)


def make(site, code, location_type, parent=None, **extra):
    return services.create_location(
        site=site, parent=parent, code=code, name=code, location_type=location_type, **extra
    )


def test_a_level_can_be_skipped_but_not_reversed(site):
    building = make(site, "BAT-A", T.BUILDING)
    zone = make(site, "A-EMB", T.ZONE, parent=building)  # pas de niveau : permis
    with pytest.raises(ValidationError) as error:
        make(site, "A-N0", T.FLOOR, parent=zone)
    assert error.value.message_dict["parent"] == [
        "« Niveau » ne peut pas être placé sous « Zone ou atelier » "
        "(ordre : bâtiment, niveau, zone ou atelier, ligne, poste)."
    ]


def test_other_fits_anywhere_and_keeps_the_order_below_it(site):
    line = make(site, "L1", T.LINE)
    other = make(site, "STOCK", T.OTHER, parent=line)
    make(site, "P1", T.POSITION, parent=other)
    with pytest.raises(ValidationError):
        make(site, "Z1", T.ZONE, parent=other)  # le plus proche ancêtre rangé est une ligne


def test_the_path_lists_the_ancestors(site):
    building = make(site, "BAT-A", T.BUILDING)
    floor = make(site, "A-N0", T.FLOOR, parent=building, floor_number=0)
    zone = make(site, "A-EMB", T.ZONE, parent=floor)
    assert zone.path == f"{building.id.hex}/{floor.id.hex}/{zone.id.hex}/"
    assert zone.ancestor_ids == [building.id, floor.id]
    assert set(building.descendants()) == {floor, zone}


def test_codes_are_unique_per_site_ignoring_case(org, site):
    make(site, "BAT-A", T.BUILDING)
    with pytest.raises(ValidationError) as error:
        make(site, "bat-a", T.BUILDING)
    assert error.value.message_dict["code"] == ["Ce code existe déjà sur ce site."]
    make(SiteFactory(organisation=org), "BAT-A", T.BUILDING)  # autre site : permis


def test_the_parent_must_be_on_the_same_site(org, site):
    other_building = make(SiteFactory(organisation=org), "BAT-X", T.BUILDING)
    with pytest.raises(ValidationError) as error:
        make(site, "X-N0", T.FLOOR, parent=other_building)
    assert error.value.message_dict["parent"] == ["Le parent doit être sur le même site."]


def test_only_a_floor_has_a_floor_number(site):
    with pytest.raises(ValidationError) as error:
        make(site, "BAT-A", T.BUILDING, floor_number=1)
    assert error.value.message_dict["floor_number"] == ["Seul un niveau porte un numéro d'étage."]


def test_moving_a_location_rewrites_the_paths_below(site):
    building = make(site, "BAT-A", T.BUILDING)
    floor_0 = make(site, "A-N0", T.FLOOR, parent=building, floor_number=0)
    floor_1 = make(site, "A-N1", T.FLOOR, parent=building, floor_number=1)
    zone = make(site, "A-EMB", T.ZONE, parent=floor_0)
    line = make(site, "A-E1", T.LINE, parent=zone)

    services.move_location(zone, floor_1)

    line.refresh_from_db()
    assert line.path == f"{building.id.hex}/{floor_1.id.hex}/{zone.id.hex}/{line.id.hex}/"


def test_a_location_cannot_move_below_its_own_descendant(site):
    building = make(site, "BAT-A", T.BUILDING)
    floor = make(site, "A-N0", T.FLOOR, parent=building)
    with pytest.raises(ValidationError) as error:
        services.move_location(building, floor)
    assert "parent" in error.value.message_dict
    building.refresh_from_db()
    assert building.parent is None


def test_moving_checks_the_order_of_the_whole_subtree(site):
    other = make(site, "RESERVE", T.OTHER)
    make(site, "BAT-Z", T.BUILDING, parent=other)
    line = make(site, "L9", T.LINE)
    with pytest.raises(ValidationError):
        services.move_location(other, line)  # le bâtiment se retrouverait sous une ligne


def test_a_location_with_children_cannot_be_deleted(site):
    building = make(site, "BAT-A", T.BUILDING)
    make(site, "A-N0", T.FLOOR, parent=building)
    with pytest.raises(BusinessRuleError) as error:
        services.delete_location(building)
    assert error.value.code == "has_children"


def test_a_registered_usage_check_blocks_deletion(site, monkeypatch):
    monkeypatch.setattr(services, "_usage_checks", [lambda location: "3 machines y sont installées."])
    building = make(site, "BAT-A", T.BUILDING)
    with pytest.raises(BusinessRuleError) as error:
        services.delete_location(building)
    assert (error.value.code, error.value.message) == ("in_use", "3 machines y sont installées.")


def test_deleting_is_logical_and_frees_the_code(site):
    services.delete_location(make(site, "BAT-A", T.BUILDING))
    assert Location.all_objects.filter(code="BAT-A").exists()
    make(site, "BAT-A", T.BUILDING)


def test_system_roles_receive_location_permissions(make_member):
    assert has_perm_somewhere(make_member("maintenance_manager"), "locations.add_location")
    technician = make_member("technician")
    assert has_perm_somewhere(technician, "locations.view_location")
    assert not has_perm_somewhere(technician, "locations.add_location")
    assert not has_perm_somewhere(make_member("buyer"), "locations.view_location")
```

- [ ] **Step 3: Lancer les tests et les voir échouer**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/locations -q`
Expected: FAIL à la collecte (`ModuleNotFoundError: apps.locations`).

- [ ] **Step 4: Écrire `tree.py`, l'app `locations` et ses services ; générer la migration**

`rebase()` réécrit les descendants par `UPDATE … SET path = <nouveau préfixe> || substr(path, <longueur de l'ancien> + 1) WHERE path LIKE '<ancien>%'` (`Concat`/`Substr` de Django). Les services verrouillent la ligne déplacée (`select_for_update`) et tournent dans `transaction.atomic`. `makemigrations locations`. Enregistrer l'app (`LocationsConfig`, label `locations`, `verbose_name` « Emplacements ») et l'audit dans `ready()`.

- [ ] **Step 5: Lancer les tests**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -q`
Expected: PASS (217 + 13). Puis `ruff check . && ruff format --check .` et `python manage.py makemigrations --check --dry-run` : propres.

---

### Task 2: API des emplacements

**Files:**
- Create: `backend/apps/locations/api/{__init__,serializers,views}.py`, `backend/apps/locations/tests/test_locations_api.py`
- Modify: `backend/config/api_v1.py`, `backend/apps/locations/apps.py` (recherche, cibles), `backend/schema.yml`

**Interfaces:**
- Consumes: tâche 1 ; `SiteScopedViewSet`, `HistoryMixin`, `ExportMixin`, `search.register`, `targets.register`.
- Produces:
  - `/locations/` (`SiteScopedViewSet`, permissions `locations.<action>_location`) : liste paginée, filtres `site`, `parent` (`null` = racines du site), `location_type`, `is_active`, `search` (code, nom) ; `POST`, `GET/PATCH/DELETE /{id}/` (passent par les services), `GET /{id}/history/`, `GET /export/?file_format=` (colonnes : Site, Code, Désignation, Type, N° d'étage, Parent, Chemin).
  - `LocationSerializer` : `id, site, parent, code, name, location_type, floor_number, description, is_active, ancestors, has_children, created_at, updated_at` ; `ancestors` = `[{id, code, name, location_type}]`, racine d'abord ; `site` et `parent` en lecture seule après création.
  - `GET /locations/tree/?site=&parent=` : enfants directs (sans pagination, 500 au plus), triés par numéro d'étage puis code ; `site` obligatoire sans `parent` (400 sinon) ; éléments `LocationTreeNode = {id, code, name, location_type, floor_number, has_children}`.
  - `POST /locations/{id}/move/` `{parent: uuid | null}` → `LocationSerializer` ; permission `locations.change_location`.
  - Recherche : fournisseur `locations` (« Emplacements », `locations.view_location`, champs `name`, `code`, lien `/locations?location=<id>`, sous-libellé « <type> · <code du site> »).
  - Cible de documents et commentaires : `locations.location` (`view_location` / `change_location`, `site="site_id"`, `organisation="site.organisation_id"`).

- [ ] **Step 1: Écrire les tests**

```python
import pytest

from apps.core.tests.factories import SiteFactory
from apps.locations import services
from apps.locations.models import Location

pytestmark = pytest.mark.django_db
URL = "/api/v1/locations/"


@pytest.fixture
def site(org):
    return SiteFactory(organisation=org, code="SFX")


@pytest.fixture
def building(site):
    return services.create_location(site=site, code="BAT-A", name="Bâtiment A", location_type="BUILDING")


def test_a_manager_creates_a_floor_in_a_building(api_client, make_member, site, building):
    api_client.force_authenticate(make_member("maintenance_manager"))
    response = api_client.post(URL, {
        "site": str(site.id), "parent": str(building.id), "code": "A-N0",
        "name": "Rez-de-chaussée", "location_type": "FLOOR", "floor_number": 0,
    }, format="json")
    assert response.status_code == 201
    assert response.json()["ancestors"] == [
        {"id": str(building.id), "code": "BAT-A", "name": "Bâtiment A", "location_type": "BUILDING"}
    ]


def test_a_technician_reads_but_cannot_create(api_client, make_member, site, building):
    api_client.force_authenticate(make_member("technician"))
    assert api_client.get(URL).status_code == 200
    payload = {"site": str(site.id), "code": "BAT-B", "name": "B", "location_type": "BUILDING"}
    assert api_client.post(URL, payload, format="json").status_code == 403


def test_a_buyer_has_no_access(api_client, make_member, building):
    api_client.force_authenticate(make_member("buyer"))
    assert api_client.get(URL).status_code == 403


def test_another_sites_locations_are_invisible(api_client, make_member, org, site, building):
    other_site = SiteFactory(organisation=org, code="SOU")
    other = services.create_location(site=other_site, code="BAT-C", name="C", location_type="BUILDING")
    api_client.force_authenticate(make_member("maintenance_manager", site=site))

    assert [row["code"] for row in api_client.get(URL).json()["results"]] == ["BAT-A"]
    assert api_client.get(f"{URL}{other.id}/").status_code == 404
    payload = {"site": str(other_site.id), "code": "X", "name": "X", "location_type": "BUILDING"}
    assert "site" in api_client.post(URL, payload, format="json").json()["errors"]


def test_the_tree_lists_direct_children(api_client, admin, site, building):
    floor = services.create_location(site=site, parent=building, code="A-N0", name="RDC", location_type="FLOOR", floor_number=0)
    services.create_location(site=site, parent=floor, code="A-EMB", name="Emboutissage", location_type="ZONE")
    api_client.force_authenticate(admin)

    roots = api_client.get(f"{URL}tree/", {"site": str(site.id)}).json()
    children = api_client.get(f"{URL}tree/", {"parent": str(building.id)}).json()

    assert [(n["code"], n["has_children"]) for n in roots] == [("BAT-A", True)]
    assert [(n["code"], n["floor_number"], n["has_children"]) for n in children] == [("A-N0", 0, True)]
    assert api_client.get(f"{URL}tree/").status_code == 400


def test_move_endpoint_reparents_a_location(api_client, admin, site, building):
    other = services.create_location(site=site, code="BAT-B", name="B", location_type="BUILDING")
    floor = services.create_location(site=site, parent=building, code="B-N0", name="RDC", location_type="FLOOR")
    api_client.force_authenticate(admin)
    response = api_client.post(f"{URL}{floor.id}/move/", {"parent": str(other.id)}, format="json")
    assert response.status_code == 200
    assert Location.objects.get(pk=floor.pk).parent_id == other.id


def test_changes_are_in_the_history(api_client, admin, building):
    api_client.force_authenticate(admin)
    api_client.patch(f"{URL}{building.id}/", {"name": "Bâtiment A — Emboutissage"}, format="json")
    entries = api_client.get(f"{URL}{building.id}/history/").json()["results"]
    assert entries[0]["changes"]["name"] == ["Bâtiment A", "Bâtiment A — Emboutissage"]


def test_export_lists_the_path(api_client, admin, site, building):
    services.create_location(site=site, parent=building, code="A-N0", name="RDC", location_type="FLOOR")
    api_client.force_authenticate(admin)
    lines = api_client.get(f"{URL}export/", {"file_format": "csv"}).content.decode("utf-8-sig").splitlines()
    assert lines[0] == "Site;Code;Désignation;Type;N° d'étage;Parent;Chemin"
    assert lines[2].endswith(";BAT-A;BAT-A / A-N0")


def test_search_finds_a_location_without_accents(api_client, admin, building):
    api_client.force_authenticate(admin)
    results = api_client.get("/api/v1/search/", {"q": "batiment"}).json()
    assert [(r["type"], r["code"]) for r in results] == [("locations", "BAT-A")]


def test_a_document_can_be_attached_to_a_location(api_client, admin, building):
    api_client.force_authenticate(admin)
    response = api_client.get("/api/v1/documents/", {"target": f"locations.location:{building.id}"})
    assert response.status_code == 200
```

- [ ] **Step 2: Lancer les tests et les voir échouer**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/locations/tests/test_locations_api.py -q`
Expected: FAIL (404 sur `/api/v1/locations/`).

- [ ] **Step 3: Écrire les sérialiseurs, la vue, les routes ; brancher recherche et cible**

`has_children` par `Exists` (enfants vivants), annoté dans `get_queryset`. La vue convertit `ValidationError` des services en erreurs DRF comme au lot 2.1 (`CompanyViewSet`). Régénérer `schema.yml`.

- [ ] **Step 4: Lancer les tests**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -q` puis `python manage.py spectacular --file schema.yml --validate --fail-on-warn`
Expected: PASS ; schéma valide, sans avertissement.

---

### Task 3: Familles de machines, types de composants et attributs dynamiques (API)

**Files:**
- Create: `backend/apps/assets/{__init__,apps}.py`, `backend/apps/assets/models/{__init__,classes}.py`, `backend/apps/assets/services/{__init__,classes,attributes}.py`, `backend/apps/assets/api/{__init__,classes}.py`, `backend/apps/assets/migrations/0001_initial.py`, `backend/apps/assets/tests/{__init__,test_classes}.py`
- Modify: `backend/config/settings/base.py`, `backend/config/api_v1.py`, `backend/apps/core/system_roles.py`, `backend/schema.yml`

**Interfaces:**
- Produces:
  - `AssetClassKind(TextChoices)` : `MACHINE_FAMILY` « Famille de machines », `COMPONENT_TYPE` « Type de composant ».
  - `LifeUnit(TextChoices)` : `HOURS` « Heures », `CYCLES` « Cycles ».
  - `AttributeDataType(TextChoices)` : `TEXT` « Texte », `NUMBER` « Nombre », `BOOL` « Oui / non », `DATE` « Date », `CHOICE` « Liste de choix ».
  - `AssetClass(BaseModel, SoftDeleteModel)` : `organisation` (FK), `kind`, `parent` (FK `self`, PROTECT, nullable, `related_name="children"`), `code` (`CharField(30)`), `name` (`CharField(150)`), `description`, `default_life_value` (`DecimalField(12, 1)`, nullable), `default_life_unit` (`LifeUnit`, vide permis). Unicité `(organisation, kind, Upper(code))` vivante. Petite table : pas de chemin, les ancêtres se lisent en boucle.
  - `AssetClassAttribute(BaseModel)` : `asset_class` (FK, CASCADE, `related_name="attributes"`), `code` (`^[a-z][a-z0-9_]{0,39}$`), `label` (`CharField(100)`), `data_type`, `unit` (FK `core.UnitOfMeasure`, nullable), `choices` (`ArrayField(CharField(100))`, vide permis), `required` (bool), `rank` (entier). `default_permissions = ()` (droits de la famille). Unicité `(asset_class, code)`.
  - `services.classes` : `create_class(*, organisation, kind, code, name, parent=None, **fields) -> AssetClass` ; `update_class(asset_class, **changes)` ; `delete_class(asset_class, *, user=None)` (refus `has_children` « Supprimez d'abord les sous-familles. », puis contrôles enregistrés par `register_usage_check(check)` comme pour les emplacements, code `in_use`) ; `ancestors(asset_class) -> list[AssetClass]` (racine d'abord) ; `descendant_ids(asset_class) -> set[UUID]` (soi compris).
  - Règles : parent de même organisation et de même `kind` (`parent` « La famille parente doit être du même genre. ») ; pas de boucle (`parent` « Une famille ne peut pas être placée sous elle-même ou sous l'une de ses sous-familles. ») ; un code d'attribut est unique dans la lignée (soi et ancêtres : `code` « Cet attribut existe déjà dans la famille ou une famille parente. ») ; `CHOICE` exige au moins un choix (`choices` « Indiquez au moins un choix. »), les autres types n'en ont pas.
  - `services.attributes.effective_attributes(asset_class) -> list[AssetClassAttribute]` : ceux des ancêtres puis les siens, chacun trié par `rank`.
  - `services.attributes.clean_attributes(asset_class, values: dict) -> dict` : garde les seules clés définies ; `None` et `""` valent absence ; conversions : `NUMBER` → `int` si entier sinon `float` (« Nombre attendu. »), `BOOL` → `bool` (« Oui ou non attendu. »), `DATE` → chaîne ISO (« Date attendue (AAAA-MM-JJ). »), `CHOICE` (« Valeur non prévue : %(value)s. »), `TEXT` ≤ 500 caractères ; obligatoire absent → « Ce champ est obligatoire. ». Erreurs levées en `ValidationError({"attributes.<code>": [message]})` : une clé à point, que le gestionnaire d'erreurs existant (`as_serializer_error`) transmet telle quelle et que React Hook Form rattache directement au champ `attributes.<code>`.
  - API (`OrganisationScopedViewSet`, permissions `assets.<action>_assetclass`) : `/asset-classes/?kind=&parent=&search=` ; `AssetClassSerializer = {id, kind, parent, code, name, description, default_life_value, default_life_unit, attributes, inherited_attributes}` (les deux listes en lecture seule ; `parent` et `kind` en lecture seule après création) ; `/asset-classes/{id}/attributes/` et `/asset-classes/{id}/attributes/{attr_id}/` (liste, création, modification, suppression ; lecture `view_assetclass`, écriture `change_assetclass` sur tous les sites, comme les contacts d'un tiers) ; `AssetClassAttributeSerializer = {id, code, label, data_type, unit, choices, required, rank}` ; `GET /asset-classes/{id}/history/`.
  - `system_roles` : `ASSET_READ = ("assets.view_asset", "assets.view_assetclass", "assets.view_criticalitygrid")` ; `ASSET_ALL = ASSET_READ + add/change/delete_asset + add/change/delete_assetclass + change_criticalitygrid`. Les modèles `Asset` et `CriticalityGrid` arrivent tâches 4 et 7 : les codes inconnus sont ignorés par `resolve_permissions`, donc les briques peuvent être déclarées dès maintenant. Resp. maint. et Méthodes : `ASSET_ALL` ; Chef d'équipe, Technicien, Magasinier, Acheteur, Demandeur : `ASSET_READ` ; RH : rien.
  - Audit : `AssetClass` (`organisation="organisation_id"`), `AssetClassAttribute` (`organisation="asset_class.organisation_id"`).

- [ ] **Step 1: Écrire les tests**

```python
import pytest
from django.core.exceptions import ValidationError

from apps.assets.services import attributes, classes

pytestmark = pytest.mark.django_db
URL = "/api/v1/asset-classes/"


@pytest.fixture
def press(org):
    family = classes.create_class(organisation=org, kind="MACHINE_FAMILY", code="PRS", name="Presse")
    family.attributes.create(code="force_t", label="Force (t)", data_type="NUMBER", required=True, rank=1)
    return family


@pytest.fixture
def hydraulic(org, press):
    sub = classes.create_class(organisation=org, kind="MACHINE_FAMILY", code="PRS-H", name="Presse hydraulique", parent=press)
    sub.attributes.create(code="fluid", label="Fluide", data_type="CHOICE", choices=["HLP 46", "HLP 68"], rank=1)
    return sub


def test_a_subfamily_inherits_its_parents_attributes(hydraulic):
    assert [a.code for a in attributes.effective_attributes(hydraulic)] == ["force_t", "fluid"]


def test_clean_attributes_converts_and_drops_unknown_keys(hydraulic):
    cleaned = attributes.clean_attributes(hydraulic, {"force_t": "400", "fluid": "HLP 46", "colour": "bleu"})
    assert cleaned == {"force_t": 400, "fluid": "HLP 46"}


@pytest.mark.parametrize(
    ("values", "code", "message"),
    [
        ({"force_t": "beaucoup"}, "force_t", "Nombre attendu."),
        ({"force_t": 400, "fluid": "Eau"}, "fluid", "Valeur non prévue : Eau."),
        ({"fluid": "HLP 46"}, "force_t", "Ce champ est obligatoire."),
    ],
)
def test_clean_attributes_reports_the_faulty_attribute(hydraulic, values, code, message):
    with pytest.raises(ValidationError) as error:
        attributes.clean_attributes(hydraulic, values)
    assert error.value.message_dict == {f"attributes.{code}": [message]}


def test_an_attribute_code_is_unique_in_the_family_line(api_client, admin, hydraulic):
    api_client.force_authenticate(admin)
    response = api_client.post(f"{URL}{hydraulic.id}/attributes/", {"code": "force_t", "label": "Force", "data_type": "NUMBER"}, format="json")
    assert response.json()["errors"]["code"] == ["Cet attribut existe déjà dans la famille ou une famille parente."]


def test_a_choice_attribute_needs_choices(api_client, admin, press):
    api_client.force_authenticate(admin)
    response = api_client.post(f"{URL}{press.id}/attributes/", {"code": "drive", "label": "Entraînement", "data_type": "CHOICE"}, format="json")
    assert response.json()["errors"]["choices"] == ["Indiquez au moins un choix."]


def test_a_subfamily_has_the_kind_of_its_parent(api_client, admin, press):
    api_client.force_authenticate(admin)
    response = api_client.post(URL, {"kind": "COMPONENT_TYPE", "code": "MOT", "name": "Moteur", "parent": str(press.id)}, format="json")
    assert response.json()["errors"]["parent"] == ["La famille parente doit être du même genre."]


def test_a_family_with_subfamilies_cannot_be_deleted(api_client, admin, hydraulic, press):
    api_client.force_authenticate(admin)
    assert api_client.delete(f"{URL}{press.id}/").json()["code"] == "has_children"


def test_a_manager_creates_a_family_and_a_technician_only_reads(api_client, make_member):
    api_client.force_authenticate(make_member("maintenance_manager"))
    created = api_client.post(URL, {"kind": "MACHINE_FAMILY", "code": "ROB", "name": "Robot de soudure"}, format="json")
    assert created.status_code == 201
    api_client.force_authenticate(make_member("technician"))
    assert [c["code"] for c in api_client.get(URL, {"kind": "MACHINE_FAMILY"}).json()["results"]] == ["ROB"]
    assert api_client.post(URL, {"kind": "MACHINE_FAMILY", "code": "CNC", "name": "CNC"}, format="json").status_code == 403


def test_a_manager_limited_to_one_site_cannot_write_families(api_client, make_member, org):
    from apps.core.tests.factories import SiteFactory
    api_client.force_authenticate(make_member("maintenance_manager", site=SiteFactory(organisation=org)))
    assert api_client.post(URL, {"kind": "MACHINE_FAMILY", "code": "FOU", "name": "Four"}, format="json").status_code == 403


def test_the_serializer_separates_own_and_inherited_attributes(api_client, admin, hydraulic):
    api_client.force_authenticate(admin)
    body = api_client.get(f"{URL}{hydraulic.id}/").json()
    assert ([a["code"] for a in body["inherited_attributes"]], [a["code"] for a in body["attributes"]]) == (["force_t"], ["fluid"])
```

- [ ] **Step 2: Lancer les tests et les voir échouer**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/assets -q`
Expected: FAIL à la collecte (`ModuleNotFoundError: apps.assets`).

- [ ] **Step 3: Écrire l'app `assets` (familles, attributs, services, API) ; migration ; schéma**

`AssetsConfig` (label `assets`, `verbose_name` « Machines et composants »). La vue imbriquée des attributs suit `CompanyContactViewSet` (lot 2.1) : la famille est résolue dans l'organisation de l'utilisateur, absente → 404.

- [ ] **Step 4: Lancer les tests**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -q`, `ruff check .`, `makemigrations --check --dry-run`, `spectacular … --fail-on-warn`
Expected: PASS ; propres.

---

### Task 4: Machines et composants (modèle et services)

**Files:**
- Create: `backend/apps/assets/models/assets.py`, `backend/apps/assets/services/assets.py`, `backend/apps/assets/migrations/0002_asset.py`, `backend/apps/assets/tests/test_assets.py`
- Modify: `backend/apps/common/models.py` (`VersionedModel`), `backend/apps/common/exceptions.py` (`StaleVersionError`), `backend/apps/common/api/exceptions.py` (si besoin pour le 409), `backend/apps/assets/models/__init__.py`, `backend/apps/assets/apps.py`

**Interfaces:**
- Consumes: `TreeModel`, `rebase` (tâche 1) ; `Location`, `register_usage_check` de `locations` (tâche 1) ; `clean_attributes`, `classes.register_usage_check` (tâche 3) ; `core.Company`.
- Produces:
  - `VersionedModel` (abstrait, `apps.common.models`) : `version = PositiveIntegerField(default=1)`. `StaleVersionError(APIException)` : statut 409, code `stale_version`, message « Cette fiche a été modifiée entre-temps par quelqu'un d'autre. Rechargez-la avant d'enregistrer. »
  - `NodeType(TextChoices)` : `MACHINE` « Machine », `SUB_ASSEMBLY` « Sous-ensemble », `COMPONENT` « Composant ».
  - `AssetStatus(TextChoices)` : `IN_SERVICE` « En service », `BROKEN_DOWN` « En panne », `IN_MAINTENANCE` « En maintenance », `STOPPED` « À l'arrêt », `DECOMMISSIONED` « Réformé ».
  - `Criticality(TextChoices)` : `A`, `B`, `C` (libellés « A », « B », « C »).
  - `Asset(BaseModel, SoftDeleteModel, VersionedModel, TreeModel)` — champs, dans cet ordre : `site` (FK, PROTECT), `node_type`, `location` (FK `locations.Location`, PROTECT, nullable : machines seulement ; vide = machine non installée), `asset_class` (FK, PROTECT, nullable), `code` (`CharField(40)`), `name` (`CharField(200)`), `manufacturer` (FK `core.Company`, PROTECT, nullable, `related_name="manufactured_assets"`), `manufacturer_ref` (`CharField(100)`), `model` (`CharField(100)`), `manufacture_year` (`PositiveSmallIntegerField`, nullable, 1900 à l'année en cours + 1), `serial_number` (`CharField(100)`), `integrator` (FK `core.Company`, nullable, `related_name="integrated_assets"`), `supply_voltage_v` (`Decimal(8,1)`), `installed_power_kw` (`Decimal(10,2)`), `compressed_air_bar` (`Decimal(5,2)`), `water_required` (bool), `length_mm`, `width_mm`, `height_mm` (`PositiveIntegerField`), `weight_kg` (`Decimal(10,1)`), `nominal_rate_per_hour` (`Decimal(10,1)`), `shifts_per_day` (`PositiveSmallIntegerField`, 1 à 4), `annual_operating_hours` (`PositiveIntegerField`, ≤ 8784), `status` (défaut `IN_SERVICE`), `status_reason` (`TextField`), `status_changed_at` (nullable), `criticality` (`CharField(1)`, vide = non évaluée), `criticality_score` (`Decimal(4,2)`, nullable), `downtime_cost_per_hour`, `acquisition_cost`, `replacement_value` (`Decimal(14,3)`), `purchase_date`, `commissioning_date`, `installed_on`, `warranty_end` (dates), `expected_life_value` (`Decimal(12,1)`), `expected_life_unit` (`LifeUnit`, vide permis), `attributes` (`JSONField`, défaut `{}`). Tous les champs non cités « obligatoires » sont facultatifs. Index : `path` (`varchar_pattern_ops`), `(site, node_type, status)`, GIN sur `attributes`. Unicité `(site, Upper(code))` vivante.
  - `services.assets` :
    - `create_asset(*, user=None, **fields) -> Asset`
    - `update_asset(asset, *, expected_version: int, user=None, **changes) -> Asset` : verrouille la ligne, compare `version` (`StaleVersionError`), applique, incrémente `version`. Champs modifiables : tous sauf `site`, `parent`, `node_type`, `location`, `status*`, `criticality*`.
    - `delete_asset(asset, *, user=None) -> None` : refus `has_children` « Supprimez d'abord les sous-ensembles et composants. »
    - `root_machine(asset) -> Asset` (premier élément du chemin) ; `effective_location(asset) -> Location | None` (celui de la machine racine).
  - Règles (erreurs de champ) :
    - `MACHINE` sans parent ; `SUB_ASSEMBLY` et `COMPONENT` avec un parent (`parent` « Un sous-ensemble ou un composant se rattache à une machine. » / « Une machine ne se rattache à aucun parent. ») ; un `SUB_ASSEMBLY` ne se place pas sous un `COMPONENT` (`parent` « Un sous-ensemble ne se place pas sous un composant. ») ;
    - `parent.site == site` (`parent` « Le parent doit être sur le même site. ») ; `location.site == site` (`location` « L'emplacement doit être sur le site de la machine. ») ; `location` réservé aux machines (`location` « Seule une machine est installée sur un emplacement. ») ;
    - famille : obligatoire pour une machine (genre `MACHINE_FAMILY`), type obligatoire pour un composant, facultatif pour un sous-ensemble (genre `COMPONENT_TYPE`) (`asset_class` « Choisissez une famille de machines. » / « Choisissez un type de composant. ») ; famille d'une autre organisation → inconnue ;
    - `attributes` = `clean_attributes(asset_class, attributes)` (vide si pas de famille) ; à la création d'un composant, `expected_life_value` et `expected_life_unit` vides reprennent ceux du type ;
    - code en double sur le site → `code` « Ce code existe déjà sur ce site. ».
  - Contrôles d'utilisation enregistrés dans `AssetsConfig.ready()` : emplacement → « %(count)s machine(s) y sont installées. » ; famille ou type → « %(count)s machine(s) ou composant(s) l'utilisent. ».
  - Audit : `audit.register(Asset, organisation="site.organisation_id", exclude=("path", "version"))`.

- [ ] **Step 1: Écrire les tests**

```python
import pytest
from django.core.exceptions import ValidationError

from apps.assets.services import assets, classes
from apps.common.exceptions import BusinessRuleError, StaleVersionError
from apps.core.tests.factories import SiteFactory
from apps.locations import services as locations

pytestmark = pytest.mark.django_db


@pytest.fixture
def site(org):
    return SiteFactory(organisation=org, code="SFX")


@pytest.fixture
def line(site):
    return locations.create_location(site=site, code="A-E1", name="Ligne E1", location_type="LINE")


@pytest.fixture
def press(org):
    family = classes.create_class(organisation=org, kind="MACHINE_FAMILY", code="PRS", name="Presse")
    family.attributes.create(code="force_t", label="Force (t)", data_type="NUMBER", required=True, rank=1)
    return family


@pytest.fixture
def motor(org):
    return classes.create_class(organisation=org, kind="COMPONENT_TYPE", code="MOT", name="Moteur", default_life_value=40000, default_life_unit="HOURS")


@pytest.fixture
def machine(site, line, press):
    return assets.create_asset(site=site, node_type="MACHINE", location=line, asset_class=press, code="PR-400", name="Presse 400 t", attributes={"force_t": 400})


def test_a_machine_is_installed_on_a_location_of_its_site(org, site, press):
    other_line = locations.create_location(site=SiteFactory(organisation=org), code="X", name="X", location_type="LINE")
    with pytest.raises(ValidationError) as error:
        assets.create_asset(site=site, node_type="MACHINE", location=other_line, asset_class=press, code="PR-1", name="P", attributes={"force_t": 1})
    assert error.value.message_dict["location"] == ["L'emplacement doit être sur le site de la machine."]


def test_components_hang_below_a_machine(site, machine, motor):
    group = assets.create_asset(site=site, node_type="SUB_ASSEMBLY", parent=machine, code="PR-400-GH01", name="Groupe hydraulique")
    pump_motor = assets.create_asset(site=site, node_type="COMPONENT", parent=group, asset_class=motor, code="PR-400-GH01-M1", name="Moteur de pompe")
    assert pump_motor.path.startswith(machine.path)
    assert assets.root_machine(pump_motor) == machine
    assert (pump_motor.expected_life_value, pump_motor.expected_life_unit) == (40000, "HOURS")
    with pytest.raises(ValidationError):
        assets.create_asset(site=site, node_type="SUB_ASSEMBLY", parent=pump_motor, code="X1", name="X")
    with pytest.raises(ValidationError):
        assets.create_asset(site=site, node_type="COMPONENT", asset_class=motor, code="X2", name="X")


def test_a_component_lives_on_its_machines_site(org, machine, motor):
    with pytest.raises(ValidationError) as error:
        assets.create_asset(site=SiteFactory(organisation=org), node_type="COMPONENT", parent=machine, asset_class=motor, code="M9", name="M")
    assert error.value.message_dict["parent"] == ["Le parent doit être sur le même site."]


def test_the_family_kind_matches_the_node_type(site, line, motor):
    with pytest.raises(ValidationError) as error:
        assets.create_asset(site=site, node_type="MACHINE", location=line, asset_class=motor, code="PR-2", name="P")
    assert error.value.message_dict["asset_class"] == ["Choisissez une famille de machines."]


def test_attributes_follow_the_family(site, line, press):
    with pytest.raises(ValidationError):
        assets.create_asset(site=site, node_type="MACHINE", location=line, asset_class=press, code="PR-3", name="P", attributes={})


def test_codes_are_unique_per_site_ignoring_case(site, machine, press):
    with pytest.raises(ValidationError) as error:
        assets.create_asset(site=site, node_type="MACHINE", asset_class=press, code="pr-400", name="Doublon", attributes={"force_t": 1})
    assert error.value.message_dict["code"] == ["Ce code existe déjà sur ce site."]


def test_a_stale_version_is_refused(machine):
    assets.update_asset(machine, expected_version=1, name="Presse hydraulique 400 t")
    machine.refresh_from_db()
    assert machine.version == 2
    with pytest.raises(StaleVersionError):
        assets.update_asset(machine, expected_version=1, name="Écrasement")


def test_an_asset_with_components_cannot_be_deleted(site, machine, motor):
    assets.create_asset(site=site, node_type="COMPONENT", parent=machine, asset_class=motor, code="PR-400-M1", name="Moteur")
    with pytest.raises(BusinessRuleError) as error:
        assets.delete_asset(machine)
    assert error.value.code == "has_children"


def test_a_location_with_machines_cannot_be_deleted(line, machine):
    with pytest.raises(BusinessRuleError) as error:
        locations.delete_location(line)
    assert error.value.message == "1 machine(s) y sont installées."


def test_a_family_in_use_cannot_be_deleted(press, machine):
    with pytest.raises(BusinessRuleError) as error:
        classes.delete_class(press)
    assert error.value.code == "in_use"
```

- [ ] **Step 2: Lancer les tests et les voir échouer**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/assets/tests/test_assets.py -q`
Expected: FAIL (`ImportError` sur `apps.assets.services.assets`).

- [ ] **Step 3: Écrire `VersionedModel`, `StaleVersionError`, le modèle `Asset`, ses services ; migration**

Une seule fonction `_validate(asset)` porte les règles, appelée par `create_asset` et `update_asset` ; elle rassemble toutes les erreurs de champ avant de lever.

- [ ] **Step 4: Lancer les tests**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -q`, `ruff`, `makemigrations --check`
Expected: PASS ; propres.

---

### Task 5: API des machines et composants

**Files:**
- Create: `backend/apps/assets/api/assets.py`, `backend/apps/assets/tests/test_assets_api.py`
- Modify: `backend/config/api_v1.py`, `backend/apps/assets/apps.py` (recherche, cible), `backend/apps/core/models/saved_views.py` (+ `("assets", _("Machines"))`, migration `core`), `backend/schema.yml`

**Interfaces:**
- Consumes: tâche 4.
- Produces:
  - `/assets/` (`SiteScopedViewSet`, permissions `assets.<action>_asset`, `ExportMixin`, `HistoryMixin`) : création et modification par les services.
  - Filtres : `site`, `node_type`, `location` (l'emplacement **et ses descendants**, machines seulement), `asset_class` (la famille et ses sous-familles), `status` (plusieurs valeurs séparées par des virgules), `criticality`, `manufacturer`, `under_warranty` (`true` : `warranty_end` ≥ aujourd'hui), `parent`, `code` (exact, sans casse), `search` (code, nom, n° de série, modèle). Tri par défaut : code.
  - `AssetSerializer` (lecture) : tous les champs du modèle sauf `path` et `deleted_*`, plus `asset_class_name`, `manufacturer_name`, `integrator_name`, `site_code`, `machine` (`{id, code, name}` de la machine racine, `null` pour une machine), `ancestors` (`[{id, code, name, node_type}]`, racine d'abord), `location_path` (`[{id, code, name, location_type}]` de l'emplacement effectif, racine d'abord ; `[]` si non installée), `has_children`.
  - Écriture : à la création, `site`, `node_type`, `parent`, `location` et les champs descriptifs ; en lecture seule ensuite : `site`, `node_type`, `parent`, `location`, `status`, `status_reason`, `status_changed_at`, `criticality`, `criticality_score`. `version` est **obligatoire** en modification (`PATCH`/`PUT`), absente → 400 ; périmée → 409 `stale_version`. `parent`, `location`, `asset_class`, `manufacturer`, `integrator` ne proposent que des objets visibles par l'utilisateur dans son organisation (sinon « Objet inconnu »).
  - `GET /assets/tree/?location=&parent=` : sans pagination (500 au plus) ; `location` → machines installées directement sur cet emplacement ; `parent` → enfants d'un nœud ; l'un des deux obligatoire (400 sinon) ; éléments `AssetTreeNode = {id, code, name, node_type, status, criticality, asset_class_name, has_children}`.
  - Export (colonnes) : Site, Code, Désignation, Type, Famille ou type, Emplacement, Machine, Constructeur, Modèle, Année, N° de série, Statut, Criticité, Coût horaire d'arrêt, Fin de garantie.
  - Recherche : fournisseur `assets` (« Machines et composants », `assets.view_asset`, champs `code`, `name`, `serial_number`, lien `/assets/<id>`, sous-libellé « <type de nœud> · <code du site> »).
  - Cible : `assets.asset` (`view_asset` / `change_asset`, `site="site_id"`, `organisation="site.organisation_id"`).

- [ ] **Step 1: Écrire les tests**

Fixtures `site`, `line`, `press`, `motor`, `machine` reprises de la tâche 4 (placer celles qui servent à plusieurs fichiers dans `apps/assets/tests/conftest.py`).

```python
URL = "/api/v1/assets/"


def test_a_planner_creates_a_machine_then_a_component(api_client, make_member, site, line, press, motor):
    api_client.force_authenticate(make_member("planner"))
    machine = api_client.post(URL, {"site": str(site.id), "node_type": "MACHINE", "location": str(line.id), "asset_class": str(press.id), "code": "PR-630", "name": "Presse 630 t", "attributes": {"force_t": 630}}, format="json")
    assert machine.status_code == 201
    assert machine.json()["location_path"][-1]["code"] == "A-E1"
    component = api_client.post(URL, {"site": str(site.id), "node_type": "COMPONENT", "parent": machine.json()["id"], "asset_class": str(motor.id), "code": "PR-630-M1", "name": "Moteur principal"}, format="json")
    assert component.json()["machine"]["code"] == "PR-630"


def test_a_technician_reads_but_cannot_edit(api_client, make_member, machine):
    api_client.force_authenticate(make_member("technician"))
    assert api_client.get(f"{URL}{machine.id}/").status_code == 200
    assert api_client.patch(f"{URL}{machine.id}/", {"name": "X", "version": 1}, format="json").status_code == 403


def test_another_sites_assets_are_invisible_and_unusable(api_client, make_member, org, site, machine, motor):
    other_site = SiteFactory(organisation=org, code="SOU")
    other_line = locations.create_location(site=other_site, code="C-A1", name="A1", location_type="LINE")
    api_client.force_authenticate(make_member("planner", site=other_site))
    assert api_client.get(URL).json()["results"] == []
    assert api_client.get(f"{URL}{machine.id}/").status_code == 404
    body = api_client.post(URL, {"site": str(other_site.id), "node_type": "COMPONENT", "parent": str(machine.id), "asset_class": str(motor.id), "code": "M1", "name": "M"}, format="json").json()
    assert "parent" in body["errors"]


def test_the_location_filter_includes_sub_locations(api_client, admin, site, line, machine):
    building = locations.create_location(site=site, code="BAT-A", name="A", location_type="BUILDING")
    locations.move_location(line, building)
    api_client.force_authenticate(admin)
    assert [r["code"] for r in api_client.get(URL, {"location": str(building.id)}).json()["results"]] == ["PR-400"]


def test_the_family_filter_includes_sub_families(api_client, admin, org, site, press, machine):
    sub = classes.create_class(organisation=org, kind="MACHINE_FAMILY", code="PRS-H", name="Hydraulique", parent=press)
    assets.create_asset(site=site, node_type="MACHINE", asset_class=sub, code="PR-250", name="P", attributes={"force_t": 250})
    api_client.force_authenticate(admin)
    codes = [r["code"] for r in api_client.get(URL, {"asset_class": str(press.id)}).json()["results"]]
    assert codes == ["PR-250", "PR-400"]


def test_the_under_warranty_filter(api_client, admin, machine):
    assets.update_asset(machine, expected_version=1, warranty_end=date.today() + timedelta(days=30))
    api_client.force_authenticate(admin)
    assert api_client.get(URL, {"under_warranty": "true"}).json()["count"] == 1


def test_the_code_filter_is_exact_and_ignores_case(api_client, admin, machine):
    api_client.force_authenticate(admin)
    assert api_client.get(URL, {"code": "pr-400"}).json()["count"] == 1
    assert api_client.get(URL, {"code": "PR-40"}).json()["count"] == 0


def test_the_tree_lists_machines_of_a_location_then_children(api_client, admin, site, line, machine, motor):
    assets.create_asset(site=site, node_type="COMPONENT", parent=machine, asset_class=motor, code="PR-400-M1", name="Moteur")
    api_client.force_authenticate(admin)
    machines = api_client.get(f"{URL}tree/", {"location": str(line.id)}).json()
    children = api_client.get(f"{URL}tree/", {"parent": str(machine.id)}).json()
    assert [(n["code"], n["status"], n["has_children"]) for n in machines] == [("PR-400", "IN_SERVICE", True)]
    assert [n["asset_class_name"] for n in children] == ["Moteur"]


def test_concurrent_updates_return_409(api_client, admin, machine):
    api_client.force_authenticate(admin)
    first = api_client.patch(f"{URL}{machine.id}/", {"name": "Presse A", "version": 1}, format="json")
    second = api_client.patch(f"{URL}{machine.id}/", {"name": "Presse B", "version": 1}, format="json")
    assert (first.status_code, first.json()["version"]) == (200, 2)
    assert (second.status_code, second.json()["code"]) == (409, "stale_version")
    assert api_client.patch(f"{URL}{machine.id}/", {"name": "Presse C"}, format="json").json()["errors"]["version"]


def test_the_location_is_read_only_after_creation(api_client, admin, site, machine):
    other = locations.create_location(site=site, code="A-E2", name="E2", location_type="LINE")
    api_client.force_authenticate(admin)
    api_client.patch(f"{URL}{machine.id}/", {"location": str(other.id), "version": 1}, format="json")
    machine.refresh_from_db()
    assert machine.location.code == "A-E1"


def test_invalid_attributes_are_reported_by_code(api_client, admin, machine):
    api_client.force_authenticate(admin)
    body = api_client.patch(f"{URL}{machine.id}/", {"attributes": {"force_t": "lourd"}, "version": 1}, format="json").json()
    assert body["errors"]["attributes.force_t"] == ["Nombre attendu."]


def test_search_finds_a_machine_by_serial_number(api_client, admin, machine):
    assets.update_asset(machine, expected_version=1, serial_number="SCH-2018-0412")
    api_client.force_authenticate(admin)
    assert [r["code"] for r in api_client.get("/api/v1/search/", {"q": "SCH-2018"}).json()] == ["PR-400"]


def test_export_xlsx(api_client, admin, machine):
    api_client.force_authenticate(admin)
    response = api_client.get(f"{URL}export/", {"file_format": "xlsx"})
    assert response.status_code == 200 and response["Content-Disposition"].endswith('.xlsx"')
```

- [ ] **Step 2: Lancer les tests et les voir échouer**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/assets/tests/test_assets_api.py -q`
Expected: FAIL (404 sur `/api/v1/assets/`).

- [ ] **Step 3: Écrire le sérialiseur, la vue, les filtres, les routes ; brancher recherche, cible et vue enregistrée**

`location_path` et `machine` se calculent à partir de `ancestor_ids` avec un préchargement par page (pas de requête par ligne : `select_related` sur `location`, cache des emplacements et des machines racines de la page). Migration `core` pour la nouvelle ressource de vue enregistrée.

- [ ] **Step 4: Lancer les tests**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -q`, `ruff`, `makemigrations --check`, `spectacular … --fail-on-warn`
Expected: PASS ; propres.

---

### Task 6: Statut et déplacements (règle 6)

**Files:**
- Create: `backend/apps/assets/models/movements.py`, `backend/apps/assets/services/{status,movements}.py`, `backend/apps/assets/migrations/0003_assetmovement.py`, `backend/apps/assets/tests/test_status_moves.py`
- Modify: `backend/apps/assets/api/assets.py`, `backend/apps/assets/models/__init__.py`, `backend/schema.yml`

**Interfaces:**
- Consumes: tâches 4 et 5 ; `rebase`.
- Produces:
  - `services.status.change_status(asset, status: str, reason: str = "", *, user=None) -> Asset` : même statut → `BusinessRuleError` `same_status` « La machine a déjà ce statut. » ; machine réformée → `already_decommissioned` « Une machine réformée ne change plus de statut. » ; `DECOMMISSIONED` exige un motif (`reason` « Indiquez le motif de la réforme. ») et réforme aussi les descendants vivants (même motif, chacun sauvegardé pour l'audit) ; met `status_reason` (le motif, vide permis hors réforme) et `status_changed_at` ; incrémente `version`.
  - `AssetMovement(BaseModel)` : `asset` (FK, CASCADE, `related_name="movements"`), `from_location`, `to_location` (FK `locations.Location`, PROTECT, nullables), `from_parent`, `to_parent` (FK `Asset`, PROTECT, nullables, `related_name="+"`), `moved_at` (défaut maintenant), `moved_by` (FK utilisateur, nullable), `reason` (`TextField`). Immuable, `default_permissions = ()`, tri `-moved_at`. (`work_order` arrivera au lot 6.)
  - `services.movements.move_asset(asset, *, location=..., parent=..., reason: str = "", user=None) -> AssetMovement` (`...` = argument non fourni ; `location=None` = machine désinstallée) : machine → `location` (emplacement du même site ou `None`) ; composant ou sous-ensemble → `parent` (même site, hors de son propre sous-arbre, règles de type de la tâche 4) ; même destination → `same_location` « La machine est déjà à cet endroit. » ; autre site → `location`/`parent` « Le déplacement reste sur le site de la machine. » ; réformé → `decommissioned` « Une machine réformée ne se déplace plus. » ; boucle → `parent` « Un élément ne peut pas être placé sous lui-même ou sous l'un de ses descendants. ». Une seule transaction : `rebase` si le parent change, sauvegarde du nœud (audit), écriture du mouvement.
  - `POST /assets/{id}/change-status/` `{status, reason}` → `AssetSerializer` (permission `change_asset`).
  - `POST /assets/{id}/move/` `{location?: uuid | null, parent?: uuid, reason?: str}` → 201 `AssetMovementSerializer` ; `GET /assets/{id}/movements/` (paginé, `view_asset`). `AssetMovementSerializer = {id, moved_at, moved_by: {id, full_name} | null, from_location, to_location: {id, code, name} | null, from_parent, to_parent: {id, code, name} | null, reason}`.

- [ ] **Step 1: Écrire les tests**

```python
def test_a_breakdown_keeps_its_reason_and_time(machine):
    status.change_status(machine, "BROKEN_DOWN", "Fuite sur le vérin principal")
    machine.refresh_from_db()
    assert (machine.status, machine.status_reason) == ("BROKEN_DOWN", "Fuite sur le vérin principal")
    assert machine.status_changed_at is not None


def test_the_same_status_is_refused(machine):
    with pytest.raises(BusinessRuleError) as error:
        status.change_status(machine, "IN_SERVICE")
    assert error.value.code == "same_status"


def test_decommissioning_needs_a_reason_reaches_components_and_is_final(site, machine, motor):
    component = assets.create_asset(site=site, node_type="COMPONENT", parent=machine, asset_class=motor, code="PR-400-M1", name="Moteur")
    with pytest.raises(ValidationError):
        status.change_status(machine, "DECOMMISSIONED")
    status.change_status(machine, "DECOMMISSIONED", "Remplacée par PR-630")
    component.refresh_from_db()
    assert component.status == "DECOMMISSIONED"
    with pytest.raises(BusinessRuleError) as error:
        status.change_status(machine, "IN_SERVICE")
    assert error.value.code == "already_decommissioned"


def test_moving_a_machine_records_a_movement(site, line, machine, admin):
    target = locations.create_location(site=site, code="A-E2", name="Ligne E2", location_type="LINE")
    movement = movements.move_asset(machine, location=target, reason="Réimplantation", user=admin)
    machine.refresh_from_db()
    assert machine.location == target
    assert (movement.from_location, movement.to_location, movement.moved_by, movement.reason) == (line, target, admin, "Réimplantation")


def test_moving_to_the_same_place_is_refused(line, machine):
    with pytest.raises(BusinessRuleError) as error:
        movements.move_asset(machine, location=line)
    assert error.value.code == "same_location"


def test_moving_to_another_site_is_refused(org, machine):
    elsewhere = locations.create_location(site=SiteFactory(organisation=org), code="C-A1", name="A1", location_type="LINE")
    with pytest.raises(ValidationError) as error:
        movements.move_asset(machine, location=elsewhere)
    assert error.value.message_dict["location"] == ["Le déplacement reste sur le site de la machine."]


def test_moving_a_component_to_another_machine_moves_its_subtree(site, press, machine, motor):
    other = assets.create_asset(site=site, node_type="MACHINE", asset_class=press, code="PR-630", name="P", attributes={"force_t": 630})
    group = assets.create_asset(site=site, node_type="SUB_ASSEMBLY", parent=machine, code="GH01", name="Groupe")
    pump = assets.create_asset(site=site, node_type="COMPONENT", parent=group, asset_class=motor, code="GH01-M1", name="Moteur")
    movement = movements.move_asset(group, parent=other)
    pump.refresh_from_db()
    assert pump.path.startswith(other.path)
    assert (movement.from_parent, movement.to_parent) == (machine, other)


def test_an_element_cannot_move_below_itself(site, machine, motor):
    group = assets.create_asset(site=site, node_type="SUB_ASSEMBLY", parent=machine, code="GH01", name="Groupe")
    inner = assets.create_asset(site=site, node_type="SUB_ASSEMBLY", parent=group, code="GH02", name="Sous-groupe")
    with pytest.raises(ValidationError):
        movements.move_asset(group, parent=inner)


def test_a_decommissioned_machine_does_not_move(site, machine):
    status.change_status(machine, "DECOMMISSIONED", "Hors d'usage")
    with pytest.raises(BusinessRuleError) as error:
        movements.move_asset(machine, location=None)
    assert error.value.code == "decommissioned"


def test_the_api_moves_and_lists_movements(api_client, admin, make_member, site, machine):
    target = locations.create_location(site=site, code="A-E2", name="E2", location_type="LINE")
    api_client.force_authenticate(make_member("technician"))
    assert api_client.post(f"{URL}{machine.id}/move/", {"location": str(target.id)}, format="json").status_code == 403
    api_client.force_authenticate(admin)
    assert api_client.post(f"{URL}{machine.id}/move/", {"location": str(target.id), "reason": "Ligne E2"}, format="json").status_code == 201
    rows = api_client.get(f"{URL}{machine.id}/movements/").json()["results"]
    assert (rows[0]["to_location"]["code"], rows[0]["moved_by"]["id"]) == ("A-E2", str(admin.id))


def test_the_api_changes_the_status(api_client, admin, machine):
    api_client.force_authenticate(admin)
    body = api_client.post(f"{URL}{machine.id}/change-status/", {"status": "STOPPED", "reason": "Attente de pièces"}, format="json").json()
    assert (body["status"], body["status_reason"]) == ("STOPPED", "Attente de pièces")
```

- [ ] **Step 2: Lancer les tests et les voir échouer**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/assets/tests/test_status_moves.py -q`
Expected: FAIL (`ImportError` sur `status`, `movements`).

- [ ] **Step 3: Écrire le modèle, les services et les actions ; migration ; schéma**

- [ ] **Step 4: Lancer les tests**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -q`, `ruff`, `makemigrations --check`, `spectacular … --fail-on-warn`
Expected: PASS ; propres.

---

### Task 7: Criticité calculée par une grille pondérée

**Files:**
- Create: `backend/apps/assets/models/criticality.py`, `backend/apps/assets/services/criticality.py`, `backend/apps/assets/api/criticality.py`, `backend/apps/assets/migrations/0004_criticality.py`, `backend/apps/assets/tests/test_criticality.py`
- Modify: `backend/apps/assets/models/__init__.py`, `backend/apps/assets/api/assets.py`, `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Produces:
  - Critères fixes, dans cet ordre (SPEC 2.1) : `safety` « Sécurité », `production` « Production », `quality` « Qualité », `environment` « Environnement », `cost` « Coût ». Échelle de notes 1 à 4.
  - `CriticalityGrid(BaseModel)` : `organisation` (OneToOne), `weights` (`JSONField` `{critère: entier 0–10}`), `threshold_a`, `threshold_b` (`Decimal(4,2)`). `default_permissions = ("view", "change")`. Défauts : poids `safety 3, production 3, quality 2, environment 1, cost 1` ; seuils `A ≥ 3.00`, `B ≥ 2.00`.
  - `CriticalityAssessment(BaseModel)` : `asset` (FK, CASCADE, `related_name="criticality_assessments"`), `grid` (FK), `scores` (`JSONField`), `weighted_score` (`Decimal(4,2)`), `result` (`Criticality`), `assessed_by` (FK utilisateur), `assessed_at`, `comment`. Immuable, `default_permissions = ()`, tri `-assessed_at`.
  - `services.criticality.get_grid(organisation) -> CriticalityGrid` (créée avec les défauts si absente) ; `update_grid(grid, *, weights: dict, threshold_a, threshold_b, user=None)` ; `compute(grid, scores: dict) -> tuple[Decimal, str]` : `Σ(poids × note) / Σ(poids)`, arrondi à 0,01 (`ROUND_HALF_UP`), puis A si ≥ `threshold_a`, B si ≥ `threshold_b`, sinon C ; `assess(asset, scores, comment="", *, user) -> CriticalityAssessment` : écrit l'évaluation et met à jour `asset.criticality`, `asset.criticality_score` (et `version`).
  - Validation : chaque critère noté de 1 à 4, aucun en trop (`scores` « Notez chaque critère de 1 à 4. ») ; poids entiers de 0 à 10, somme > 0 (`weights` « Donnez un poids de 0 à 10 à chaque critère, au moins un poids non nul. ») ; `1 ≤ threshold_b < threshold_a ≤ 4` (`threshold_a` « Le seuil A doit dépasser le seuil B, entre 1 et 4. »).
  - API : `GET /criticality-grid/` (`assets.view_criticalitygrid`, au moins un site) et `PUT /criticality-grid/` (`assets.change_criticalitygrid`, tous les sites) ; `CriticalityGridSerializer = {criteria: [{code, label, weight}], threshold_a, threshold_b, updated_at}` en lecture, `{weights: {code: int}, threshold_a, threshold_b}` en écriture. `GET /assets/{id}/criticality-assessments/` (paginé, `view_asset`) et `POST` `{scores, comment}` (`change_asset` sur le site) → 201 `{id, scores, weighted_score, result, assessed_by: {id, full_name}, assessed_at, comment}`. Audit : `CriticalityGrid` (`organisation="organisation_id"`).

- [ ] **Step 1: Écrire les tests**

```python
def test_the_default_grid_is_created_on_first_read(org):
    grid = criticality.get_grid(org)
    assert grid.weights == {"safety": 3, "production": 3, "quality": 2, "environment": 1, "cost": 1}
    assert (grid.threshold_a, grid.threshold_b) == (Decimal("3.00"), Decimal("2.00"))


def test_an_assessment_computes_the_weighted_score_and_the_class(machine, admin):
    assessment = criticality.assess(machine, {"safety": 4, "production": 4, "quality": 2, "environment": 1, "cost": 2}, user=admin)
    machine.refresh_from_db()
    assert (assessment.weighted_score, assessment.result) == (Decimal("3.10"), "A")
    assert (machine.criticality, machine.criticality_score) == ("A", Decimal("3.10"))


@pytest.mark.parametrize(("note", "expected"), [(2, "B"), (1, "C")])
def test_thresholds_give_b_and_c(org, note, expected):
    grid = criticality.get_grid(org)
    assert criticality.compute(grid, dict.fromkeys(["safety", "production", "quality", "environment", "cost"], note))[1] == expected


@pytest.mark.parametrize("scores", [{"safety": 4}, {"safety": 5, "production": 1, "quality": 1, "environment": 1, "cost": 1}])
def test_every_criterion_is_scored_from_1_to_4(machine, admin, scores):
    with pytest.raises(ValidationError) as error:
        criticality.assess(machine, scores, user=admin)
    assert error.value.message_dict["scores"] == ["Notez chaque critère de 1 à 4."]


def test_the_grid_rejects_inconsistent_thresholds(api_client, admin):
    api_client.force_authenticate(admin)
    body = api_client.put("/api/v1/criticality-grid/", {"weights": {"safety": 3, "production": 3, "quality": 2, "environment": 1, "cost": 1}, "threshold_a": "2.00", "threshold_b": "2.50"}, format="json").json()
    assert body["errors"]["threshold_a"] == ["Le seuil A doit dépasser le seuil B, entre 1 et 4."]


def test_only_an_all_sites_manager_changes_the_grid(api_client, make_member, org, site):
    api_client.force_authenticate(make_member("maintenance_manager", site=site))
    assert api_client.get("/api/v1/criticality-grid/").status_code == 200
    payload = {"weights": {"safety": 1, "production": 1, "quality": 1, "environment": 1, "cost": 1}, "threshold_a": "3.00", "threshold_b": "2.00"}
    assert api_client.put("/api/v1/criticality-grid/", payload, format="json").status_code == 403


def test_assessments_are_listed_newest_first(api_client, admin, machine):
    api_client.force_authenticate(admin)
    for note in (1, 4):
        api_client.post(f"/api/v1/assets/{machine.id}/criticality-assessments/", {"scores": dict.fromkeys(["safety", "production", "quality", "environment", "cost"], note)}, format="json")
    rows = api_client.get(f"/api/v1/assets/{machine.id}/criticality-assessments/").json()["results"]
    assert [r["result"] for r in rows] == ["A", "C"]
```

- [ ] **Step 2: Lancer les tests et les voir échouer**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/assets/tests/test_criticality.py -q`
Expected: FAIL (`ImportError` sur `criticality`).

- [ ] **Step 3: Écrire modèles, services, vues ; migration ; schéma**

- [ ] **Step 4: Lancer les tests**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -q`, `ruff`, `makemigrations --check`, `spectacular … --fail-on-warn`
Expected: PASS ; propres.

---

### Task 8: Constructeur, SAV et prestataires de la machine (SPEC 11.3)

**Files:**
- Create: `backend/apps/assets/models/suppliers.py`, `backend/apps/assets/services/suppliers.py`, `backend/apps/assets/api/suppliers.py`, `backend/apps/assets/migrations/0005_assetsupplier.py`, `backend/apps/assets/tests/test_suppliers.py`
- Modify: `backend/apps/core/api/companies.py` (action `machines`), `backend/apps/assets/apps.py`, `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Produces:
  - `AssetSupplierRole(TextChoices)` : `AFTER_SALES` « SAV », `MAINTENANCE_CONTRACT` « Contrat de maintenance », `AUTHORIZED_PROVIDER` « Prestataire habilité ».
  - `AssetSupplier(BaseModel)` : `asset` (FK, CASCADE, `related_name="suppliers"`), `company` (FK `core.Company`, PROTECT, `related_name="asset_links"`), `role`, `contact` (FK `core.CompanyContact`, SET_NULL, nullable), `notes`. Unicité `(asset, company, role)` (`company` « Ce tiers a déjà ce rôle sur la machine. »). `default_permissions = ()`. Audit (`organisation="asset.site.organisation_id"`).
  - Règles : tiers de l'organisation de la machine (sinon « Objet inconnu ») ; contact rattaché à ce tiers (`contact` « Ce contact n'appartient pas à ce tiers. »).
  - `/assets/{asset_id}/suppliers/` (liste sans pagination, création) et `/assets/{asset_id}/suppliers/{id}/` (`PATCH`, `DELETE`) : lecture `view_asset`, écriture `change_asset` sur le site de la machine ; machine invisible → 404. `AssetSupplierSerializer = {id, company, company_name, role, contact, contact_name, contact_phone, contact_email, notes}`.
  - `GET /companies/{id}/machines/` (permission `core.view_company`) : machines et composants liés au tiers **parmi ceux que l'utilisateur peut lire** (`assets.view_asset` par site), paginés, triés par code : `{id, code, name, node_type, site_code, status, roles: ["MANUFACTURER" | "INTEGRATOR" | rôles de AssetSupplier]}`. `core` n'importe pas `assets` : `assets` enregistre au démarrage un fournisseur `core.api.companies.register_company_machines(provider: Callable[[user, company], QuerySet])` ; sans fournisseur, la liste est vide.

- [ ] **Step 1: Écrire les tests**

```python
@pytest.fixture
def schuler(org):
    company = Company.objects.create(organisation=org, code="TI-00001", name="Schuler", types=["MACHINE_BUILDER"])
    company.contacts.create(name="Jürgen Weber", role="AFTER_SALES", phone="+49 7161 000 101", is_primary=True)
    return company


def test_a_manager_links_the_after_sales_with_its_contact(api_client, make_member, machine, schuler):
    api_client.force_authenticate(make_member("maintenance_manager"))
    contact = schuler.contacts.get()
    response = api_client.post(f"/api/v1/assets/{machine.id}/suppliers/", {"company": str(schuler.id), "role": "AFTER_SALES", "contact": str(contact.id)}, format="json")
    assert response.status_code == 201
    assert (response.json()["contact_name"], response.json()["contact_phone"]) == ("Jürgen Weber", "+49 7161 000 101")


def test_the_contact_must_belong_to_the_company(api_client, admin, org, machine, schuler):
    other = Company.objects.create(organisation=org, code="TI-00002", name="KUKA", types=["MACHINE_BUILDER"])
    api_client.force_authenticate(admin)
    body = api_client.post(f"/api/v1/assets/{machine.id}/suppliers/", {"company": str(other.id), "role": "AFTER_SALES", "contact": str(schuler.contacts.get().id)}, format="json").json()
    assert body["errors"]["contact"] == ["Ce contact n'appartient pas à ce tiers."]


def test_a_company_of_another_organisation_is_unknown(api_client, admin, machine):
    foreign = Company.objects.create(organisation=OrganisationFactory(), code="TI-00001", name="Ailleurs", types=["REPAIRER"])
    api_client.force_authenticate(admin)
    body = api_client.post(f"/api/v1/assets/{machine.id}/suppliers/", {"company": str(foreign.id), "role": "AFTER_SALES"}, format="json").json()
    assert "company" in body["errors"]


def test_the_same_role_twice_is_refused(api_client, admin, machine, schuler):
    api_client.force_authenticate(admin)
    payload = {"company": str(schuler.id), "role": "AFTER_SALES"}
    api_client.post(f"/api/v1/assets/{machine.id}/suppliers/", payload, format="json")
    body = api_client.post(f"/api/v1/assets/{machine.id}/suppliers/", payload, format="json").json()
    assert body["errors"]["company"] == ["Ce tiers a déjà ce rôle sur la machine."]


def test_company_machines_lists_every_role(api_client, admin, machine, schuler):
    assets.update_asset(machine, expected_version=1, manufacturer=schuler)
    AssetSupplier.objects.create(asset=machine, company=schuler, role="AFTER_SALES")
    api_client.force_authenticate(admin)
    rows = api_client.get(f"/api/v1/companies/{schuler.id}/machines/").json()["results"]
    assert [(r["code"], sorted(r["roles"])) for r in rows] == [("PR-400", ["AFTER_SALES", "MANUFACTURER"])]


def test_company_machines_respects_the_users_sites(api_client, make_member, org, machine, schuler):
    assets.update_asset(machine, expected_version=1, manufacturer=schuler)
    api_client.force_authenticate(make_member("buyer", site=SiteFactory(organisation=org)))
    assert api_client.get(f"/api/v1/companies/{schuler.id}/machines/").json()["results"] == []
```

- [ ] **Step 2: Lancer les tests et les voir échouer**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/assets/tests/test_suppliers.py -q`
Expected: FAIL (`ImportError` sur `AssetSupplier`).

- [ ] **Step 3: Écrire modèle, vue imbriquée, fournisseur « machines d'un tiers » ; migration ; schéma**

- [ ] **Step 4: Lancer les tests**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -q`, `ruff`, `makemigrations --check`, `spectacular … --fail-on-warn`
Expected: PASS ; propres.

---

### Task 9: QR code et planche d'étiquettes PDF

**Files:**
- Create: `backend/apps/assets/services/labels.py`, `backend/apps/assets/api/labels.py`, `backend/apps/assets/templates/assets/labels.html`, `backend/apps/assets/tests/test_labels.py`
- Modify: `backend/pyproject.toml` + `uv.lock` (`segno`, `weasyprint`), `infra/docker/backend.Dockerfile`, `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Produces:
  - `services.labels.sheet_url(asset) -> str` = `f"{settings.FRONTEND_URL}/assets/{asset.id}"`.
  - `services.labels.qr_svg(text: str) -> bytes` (segno, correction d'erreur `M`, marge 2 modules).
  - `services.labels.labels_pdf(assets: list[Asset]) -> bytes` : A4, **24 étiquettes par page** (3 colonnes × 8 lignes, 70 × 37 mm) ; chaque étiquette : QR (30 mm) à gauche ; à droite le code en gras, la désignation (deux lignes au plus), « <code du site> · <code de l'emplacement effectif> ». HTML rendu par le gabarit puis WeasyPrint ; QR embarqué en SVG.
  - `GET /assets/{id}/qr-code/` → `image/svg+xml` (`view_asset`).
  - `POST /assets/labels/` `{assets: [uuid] (1 à 100)}` → `application/pdf`, `Content-Disposition: attachment; filename="etiquettes-AAAAMMJJ.pdf"` ; un identifiant invisible ou inconnu → 400 `assets` « Machine inconnue. » ; plus de 100 → 400 `assets` « 100 étiquettes au plus par planche. ».
  - Dockerfile : `apt-get install -y --no-install-recommends curl libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core` ; reconstruire l'image (`docker compose build backend`).

- [ ] **Step 1: Ajouter les dépendances et reconstruire l'image**

`uv add segno weasyprint` (dans le conteneur : `docker compose run --rm -e RUN_MIGRATIONS=0 backend uv add segno weasyprint`), modifier le Dockerfile, puis `docker compose build backend`. Vérifier : `docker compose run --rm -e RUN_MIGRATIONS=0 backend python -c "import weasyprint, segno; print(weasyprint.__version__)"` affiche une version, sans erreur de bibliothèque.

- [ ] **Step 2: Écrire les tests**

```python
import re

PAGE = re.compile(rb"/Type\s*/Page[^s]")


def test_the_qr_code_is_an_svg_of_the_sheet_url(api_client, admin, machine, settings):
    settings.FRONTEND_URL = "https://gmao.example"
    assert labels.sheet_url(machine) == f"https://gmao.example/assets/{machine.id}"
    api_client.force_authenticate(admin)
    response = api_client.get(f"/api/v1/assets/{machine.id}/qr-code/")
    assert response["Content-Type"] == "image/svg+xml"
    assert response.content == labels.qr_svg(labels.sheet_url(machine))


def test_a_sheet_holds_24_labels(api_client, admin, site, press):
    machines = [assets.create_asset(site=site, node_type="MACHINE", asset_class=press, code=f"PR-{n:02}", name="Presse", attributes={"force_t": 100}) for n in range(25)]
    api_client.force_authenticate(admin)
    response = api_client.post("/api/v1/assets/labels/", {"assets": [str(m.id) for m in machines]}, format="json")
    assert response["Content-Type"] == "application/pdf"
    assert response.content.startswith(b"%PDF") and len(PAGE.findall(response.content)) == 2


def test_labels_refuse_an_invisible_machine(api_client, make_member, org, machine):
    api_client.force_authenticate(make_member("technician", site=SiteFactory(organisation=org)))
    body = api_client.post("/api/v1/assets/labels/", {"assets": [str(machine.id)]}, format="json").json()
    assert body["errors"]["assets"] == ["Machine inconnue."]


def test_labels_are_limited_to_100(api_client, admin):
    api_client.force_authenticate(admin)
    body = api_client.post("/api/v1/assets/labels/", {"assets": [str(uuid7()) for _ in range(101)]}, format="json").json()
    assert body["errors"]["assets"] == ["100 étiquettes au plus par planche."]
```

- [ ] **Step 3: Lancer les tests et les voir échouer**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/assets/tests/test_labels.py -q`
Expected: FAIL (`ImportError` sur `labels`).

- [ ] **Step 4: Écrire le service, le gabarit et les vues ; schéma**

- [ ] **Step 5: Lancer les tests**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -q`, `ruff`, `spectacular … --fail-on-warn`
Expected: PASS ; propres.

---

### Task 10: Frontend : arbre réutilisable et explorateur des emplacements

**Files:**
- Create: `frontend/src/components/tree/TreeView.tsx`, `frontend/src/components/tree/TreeView.test.tsx`, `frontend/src/features/locations/{api.ts,labels.tsx,LocationsPage.tsx,LocationPanel.tsx,LocationFormDialog.tsx,MoveLocationDialog.tsx,locations.test.tsx}`
- Modify: `frontend/src/lib/api/schema.ts` (`npm run api:types`), `frontend/src/router.tsx`, `frontend/src/components/layout/Sidebar.tsx`, `frontend/src/locales/{fr,en}/common.json`, `frontend/src/test/{server.ts,fixtures.ts}`, `frontend/src/features/audit/api.ts` (historique `locations`)

**Interfaces:**
- Consumes: `/locations/`, `/locations/tree/`, `/locations/{id}/move/`, `/sites/` ; `useCurrentSite` ; `DocumentsPanel`, `HistoryList`, `ConfirmDialog`, `Field`.
- Produces:
  - `TreeView` : `type TreeNodeData = { id: string; kind: string; label: ReactNode; expandable: boolean }` ; props `{ roots: TreeNodeData[]; useChildren: (node: TreeNodeData, enabled: boolean) => { data?: TreeNodeData[]; isPending: boolean }; selectedId?: string; onSelect: (node: TreeNodeData) => void; emptyLabel: string }`. Enfants chargés à la première ouverture ; `role="tree"`, `role="treeitem"`, `aria-expanded`, `aria-selected` ; bouton d'ouverture avec `aria-label` « Déplier <libellé> » / « Replier <libellé> ». Un nœud ouvert sans enfant affiche `emptyLabel`.
  - Route `/locations` (permission `locations.view_location`), entrée de menu principale « Emplacements » (icône `Network`), paramètre de recherche facultatif `?location=<id>` (ouvre le panneau de cet emplacement, lien de la recherche Ctrl+K).
  - `LocationsPage` : arbre à gauche (racines = sites accessibles, ou le site choisi dans la barre du haut ; enfants d'un site = `/locations/tree/?site=` ; enfants d'un emplacement = ses sous-emplacements — les machines s'ajoutent tâche 14) ; panneau à droite : site sélectionné → nom, bouton « Ajouter un emplacement » ; emplacement → fil d'ariane (`ancestors`), type, numéro d'étage, description, onglets Détails · Documents · Historique, boutons « Ajouter un sous-emplacement », « Modifier », « Déplacer », « Supprimer » (affichés avec `locations.add/change/delete_location` sur le site, `hasPerm` par site).
  - `LocationFormDialog` : type (liste filtrée par la règle d'ordre selon le parent, `OTHER` toujours proposé), code, désignation, n° d'étage (visible pour `FLOOR` seulement), description ; erreurs de l'API sous les champs.
  - `MoveLocationDialog` : choix du nouveau parent parmi les emplacements du même site (liste `/locations/?site=` à plat, libellé = chemin), « Racine du site » ; `POST …/move/`.
  - `labels.tsx` : `locationTypeLabel(type, t)` et l'icône par type.

- [ ] **Step 1: Régénérer les types de l'API**

Run (dans `frontend/`) : `npm run api:types`
Expected: `src/lib/api/schema.ts` contient `/api/v1/locations/tree/` et `/api/v1/assets/`.

- [ ] **Step 2: Écrire les tests**

```tsx
// TreeView.test.tsx
it("loads children when a node is expanded and selects on click", async () => {
  const useChildren = vi.fn((node: TreeNodeData, enabled: boolean) =>
    enabled ? { data: [{ id: "c1", kind: "leaf", label: "Enfant", expandable: false }], isPending: false } : { isPending: false });
  const onSelect = vi.fn();
  render(<TreeView roots={[{ id: "r1", kind: "root", label: "Racine", expandable: true }]} useChildren={useChildren} onSelect={onSelect} emptyLabel="Vide" />);
  expect(screen.queryByText("Enfant")).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Déplier Racine" }));
  expect(screen.getByRole("treeitem", { name: /Racine/ })).toHaveAttribute("aria-expanded", "true");
  await userEvent.click(screen.getByText("Enfant"));
  expect(onSelect).toHaveBeenCalledWith(expect.objectContaining({ id: "c1" }));
});

// locations.test.tsx
it("a manager adds a floor under a building", async () => { /* déplier SFX, sélectionner BAT-A,
  « Ajouter un sous-emplacement », type « Niveau », n° d'étage 0 → POST reçu =
  { site, parent: "<BAT-A>", location_type: "FLOOR", floor_number: 0, code: "A-N0", name: "Rez-de-chaussée" } ;
  le type « Bâtiment » n'est pas proposé sous un bâtiment */ });
it("a technician browses without any edit button", async () => { /* aucun bouton Ajouter/Modifier/Déplacer/Supprimer */ });
it("moving a location posts its new parent", async () => { /* POST …/move/ { parent: "<BAT-B>" } */ });
it("an API refusal to delete is shown", async () => { /* DELETE → 400 has_children → toast avec le message */ });
it("opens the panel of the location given in the URL", async () => { /* /locations?location=<id> → panneau affiché */ });
```

- [ ] **Step 3: Lancer les tests et les voir échouer**

Run: `npx vitest run src/components/tree src/features/locations`
Expected: FAIL (modules absents).

- [ ] **Step 4: Écrire l'arbre, les appels d'API, la page, les dialogues ; route, menu, traductions FR/EN, gestionnaires MSW**

- [ ] **Step 5: Lancer les tests et les contrôles**

Run: `npm run test -- --run`, `npm run lint`, `npm run typecheck`, `npx prettier --check src`
Expected: PASS ; propres.

---

### Task 11: Frontend : familles, types, attributs et grille de criticité

**Files:**
- Create: `frontend/src/features/asset-classes/{api.ts,AssetClassesPage.tsx,AssetClassFormDialog.tsx,AttributesEditor.tsx,CriticalityGridPage.tsx,asset-classes.test.tsx}`
- Modify: `frontend/src/router.tsx`, `frontend/src/components/layout/Sidebar.tsx`, `frontend/src/locales/{fr,en}/common.json`, `frontend/src/test/server.ts`, `frontend/src/features/audit/api.ts` (historique `asset-classes`)

**Interfaces:**
- Produces:
  - Route `/administration/asset-classes` (menu Administration « Familles et types », permission `assets.change_assetclass`) : deux onglets « Familles de machines » et « Types de composants » ; liste en arbre (famille › sous-familles) ; fiche à droite : code, nom, description, durée de vie par défaut (types de composants), attributs hérités (lecture seule) et propres (`AttributesEditor`).
  - `AttributesEditor` : tableau des attributs (code, libellé, type, unité, obligatoire, rang) ; ajout et modification dans un dialogue ; pour `CHOICE`, saisie des choix (un par ligne), au moins un exigé côté client ; suppression avec confirmation.
  - Route `/administration/criticality-grid` (menu « Grille de criticité », permission `assets.change_criticalitygrid`) : un poids par critère (0 à 10), seuils A et B, aperçu en clair « Note pondérée = Σ(poids × note) / Σ(poids) ; A si ≥ 3,00, B si ≥ 2,00, sinon C » ; validation Zod identique à l'API (`threshold_b < threshold_a`, somme des poids > 0).
  - `useCriticalityGrid()` exporté (réutilisé tâche 13).

- [ ] **Step 1: Écrire les tests**

```tsx
it("creates a family then one of its attributes", async () => { /* POST /asset-classes/ { kind: "MACHINE_FAMILY", code: "PRS", name: "Presse" }
  puis POST /asset-classes/<id>/attributes/ { code: "force_t", label: "Force (t)", data_type: "NUMBER", required: true } */ });
it("a choice attribute needs at least one choice", async () => { /* type « Liste de choix », choix vides → « Indiquez au moins un choix. », aucun POST */ });
it("shows inherited attributes read-only", async () => { /* sous-famille : « force_t » listé sous « Hérités de Presse », sans bouton modifier */ });
it("saves the criticality grid", async () => { /* PUT /criticality-grid/ { weights: {...}, threshold_a: "3.00", threshold_b: "2.00" } */ });
it("refuses a B threshold above A", async () => { /* message « Le seuil A doit dépasser le seuil B, entre 1 et 4. » */ });
```

- [ ] **Step 2: Lancer les tests et les voir échouer**

Run: `npx vitest run src/features/asset-classes`
Expected: FAIL (modules absents).

- [ ] **Step 3: Écrire les pages ; routes, menu, traductions, MSW**

- [ ] **Step 4: Lancer les tests et les contrôles**

Run: `npm run test -- --run`, `npm run lint`, `npm run typecheck`, `npx prettier --check src`
Expected: PASS ; propres.

---

### Task 12: Frontend : liste des machines, création et étiquettes

**Files:**
- Create: `frontend/src/features/assets/{api.ts,labels.tsx,AssetsPage.tsx,AssetCreateDialog.tsx,AttributeFields.tsx,assets-list.test.tsx}`
- Modify: `frontend/src/components/data-table/DataTable.tsx` (+ test), `frontend/src/router.tsx`, `frontend/src/components/layout/Sidebar.tsx`, `frontend/src/locales/{fr,en}/common.json`, `frontend/src/test/server.ts`

**Interfaces:**
- Produces:
  - `DataTable` : props facultatives `selectable?: boolean`, `getRowId?: (row) => string`, `onSelectionChange?: (ids: string[]) => void` (case à cocher par ligne et « tout sélectionner » de la page, libellés accessibles « Sélectionner <ligne> » / « Tout sélectionner »). Sans ces props, rendu inchangé (tests existants verts).
  - `labels.tsx` : `AssetStatusBadge` (couleurs : `IN_SERVICE` vert, `BROKEN_DOWN` rouge, `IN_MAINTENANCE` orange, `STOPPED` gris, `DECOMMISSIONED` gris foncé barré), `CriticalityBadge` (A rouge, B ambre, C vert, vide « Non évaluée »), `nodeTypeLabel`.
  - `api.ts` : `assetsKeys`, `useAssets(params)`, `useAsset(id)`, `useCreateAsset()`, `useUpdateAsset(id)` (envoie `version`), `useAssetTree(...)`, `useChangeStatus(id)`, `useMoveAsset(id)`, `useMovements(id)`, `useAssessments(id)`, `useAssess(id)`, `useAssetSuppliers(id)` + mutations, `downloadLabels(ids)` (POST, blob, `etiquettes-AAAAMMJJ.pdf`) ; type `AssetListParams = { page; search; site?; location?; assetClass?; status?; criticality?; underWarranty?: boolean; nodeType: "MACHINE" }`.
  - Route `/assets` (menu principal « Machines », icône `Cog`, permission `assets.view_asset`) : colonnes Code, Désignation, Famille, Emplacement (dernier élément de `location_path`), Statut, Criticité, Constructeur ; filtres recherche, statut, criticité, famille, « Sous garantie » ; site de la barre du haut appliqué ; `SavedViewMenu` (ressource `assets`) ; `ExportMenu` ; sélection → bouton « Imprimer les étiquettes (n) » (100 au plus) ; bouton « Nouvelle machine » (`assets.add_asset` sur au moins un site).
  - `AssetCreateDialog` : site (sites où l'utilisateur a `assets.add_asset`), emplacement (emplacements du site, libellé = chemin, facultatif), famille, code, désignation, constructeur (tiers « Constructeur de machines »), modèle, n° de série, puis les attributs de la famille (`AttributeFields`) ; après création, navigation vers `/assets/<id>`.
  - `AttributeFields` : `{ attributes: AssetClassAttribute[]; register/control RHF }` → un champ par attribut selon son type (texte, nombre, case à cocher, date, liste) ; libellé + unité ; obligatoire marqué ; erreurs `attributes.<code>`.

- [ ] **Step 1: Écrire les tests**

```tsx
it("lists machines with their status and criticality", async () => { /* « En panne », « A » visibles ; la requête porte node_type=MACHINE */ });
it("sends the filters as query parameters", async () => { /* statut En panne + criticité A + sous garantie → status=BROKEN_DOWN&criticality=A&under_warranty=true */ });
it("creates a machine and opens its sheet", async () => { /* attribut obligatoire « Force (t) » requis ; POST { site, location, asset_class, code: "PR-630", name, attributes: { force_t: 630 } } → navigation /assets/<id> */ });
it("prints the labels of the selected machines", async () => { /* 2 cases cochées → « Imprimer les étiquettes (2) » → POST /assets/labels/ { assets: [id1, id2] } */ });
it("hides the creation button from a technician", async () => {});
// DataTable.test.tsx
it("reports the selected row ids", async () => {});
```

- [ ] **Step 2: Lancer les tests et les voir échouer**

Run: `npx vitest run src/features/assets src/components/data-table`
Expected: FAIL (modules absents, sélection absente).

- [ ] **Step 3: Écrire la sélection du tableau, les appels d'API, la page et le dialogue ; route, menu, traductions, MSW**

- [ ] **Step 4: Lancer les tests et les contrôles**

Run: `npm run test -- --run`, `npm run lint`, `npm run typecheck`, `npx prettier --check src`
Expected: PASS ; propres.

---

### Task 13: Frontend : fiche machine (en-tête, Général, statut, criticité, QR)

**Files:**
- Create: `frontend/src/features/assets/{AssetPage.tsx,AssetForm.tsx,StatusDialog.tsx,CriticalityDialog.tsx,QrDialog.tsx,AssetPhoto.tsx,asset-sheet.test.tsx}`
- Modify: `frontend/src/router.tsx`, `frontend/src/locales/{fr,en}/common.json`, `frontend/src/test/server.ts`, `frontend/src/features/audit/api.ts` (historique `assets`)

**Interfaces:**
- Consumes: tâches 11 (`useCriticalityGrid`) et 12 (`api.ts`, `labels.tsx`, `AttributeFields`) ; `DocumentsPanel`, `CommentsPanel`, `HistoryList`.
- Produces:
  - Route `/assets/$assetId` (permission `assets.view_asset`). Sert aussi aux sous-ensembles et composants.
  - En-tête : photo (`AssetPhoto` : dernière image `PHOTO` ou `NAMEPLATE` de la machine, chargée en blob ; rien s'il n'y en a pas), code · désignation, `AssetStatusBadge` (motif en infobulle), `CriticalityBadge`, fil d'ariane de l'emplacement (`location_path`, liens vers `/locations?location=`), pour un composant le lien vers sa machine (`machine`), constructeur (année), « Arrêt : <coût> TND/h » ; actions (selon `assets.change_asset` sur le site) : « Changer le statut », « Évaluer la criticité », « QR code », « Supprimer » (avec `delete_asset`).
  - Onglets d'une machine : Général · Composants · Fournisseurs & SAV · Localisation · Documents · Commentaires · Historique ; d'un sous-ensemble ou composant : Général · Composants · Documents · Commentaires · Historique. (Composants, Fournisseurs & SAV, Localisation : tâche 14.)
  - `AssetForm` (onglet Général) : sections Identification, Caractéristiques (alimentation, dimensions et poids, cadence, régime), Gestion (coût horaire d'arrêt, dates, coûts, fin de garantie), Composant (date de montage, durée de vie prévue et unité — composants seulement), Attributs de la famille ; famille modifiable (les attributs suivent la nouvelle famille) ; lecture seule sans droit ; `PATCH` avec `version` ; sur 409 : toast « Cette fiche a été modifiée entre-temps par quelqu'un d'autre. Elle a été rechargée. », rechargement de la fiche, saisie abandonnée.
  - `StatusDialog` : choix du statut (le statut actuel exclu), motif (obligatoire pour « Réformé », avec l'avertissement « Définitif : les sous-ensembles et composants seront aussi réformés. »).
  - `CriticalityDialog` : une note 1–4 par critère, aperçu de la note pondérée et de la classe calculé avec la grille courante, commentaire ; liste des évaluations précédentes.
  - `QrDialog` : image du QR (`/qr-code/` en blob), boutons « Télécharger » (SVG) et « Imprimer l'étiquette » (`downloadLabels([id])`).

- [ ] **Step 1: Écrire les tests**

```tsx
it("shows the header of a machine", async () => { /* « PR-400 · Presse 400 t », « En service », « A », « BAT-A › A-N0 › A-EMB › A-E1 », « Arrêt : 850,000 TND/h » */ });
it("saves the general tab with the version and the family attributes", async () => { /* PATCH { version: 3, name, attributes: { force_t: 400, fluid: "HLP 46" } } */ });
it("reloads the sheet after a 409", async () => { /* PATCH → 409 stale_version → toast + nouveau GET de la fiche */ });
it("a decommission needs a reason", async () => { /* « Réformé » sans motif → « Indiquez le motif de la réforme. », aucun POST ; avec motif → POST change-status */ });
it("previews the criticality before saving", async () => { /* notes 4,4,2,1,2 → « 3,10 — A » ; POST { scores } */ });
it("a technician sees a read-only sheet", async () => { /* champs désactivés, aucune action */ });
it("a component sheet links to its machine and hides machine-only tabs", async () => {});
```

- [ ] **Step 2: Lancer les tests et les voir échouer**

Run: `npx vitest run src/features/assets/asset-sheet.test.tsx`
Expected: FAIL (modules absents).

- [ ] **Step 3: Écrire la fiche, le formulaire et les dialogues ; route, traductions, MSW**

- [ ] **Step 4: Lancer les tests et les contrôles**

Run: `npm run test -- --run`, `npm run lint`, `npm run typecheck`, `npx prettier --check src`
Expected: PASS ; propres.

---

### Task 14: Frontend : composants, fournisseurs et SAV, localisation ; explorateur et fiche tiers

**Files:**
- Create: `frontend/src/features/assets/{ComponentsTab.tsx,ComponentFormDialog.tsx,SuppliersTab.tsx,LocationTab.tsx,MoveAssetDialog.tsx,AssetSummaryPanel.tsx,asset-tabs.test.tsx}`, `frontend/src/features/companies/MachinesTab.tsx`
- Modify: `frontend/src/features/assets/AssetPage.tsx`, `frontend/src/features/locations/{LocationsPage.tsx,locations.test.tsx}`, `frontend/src/features/companies/{CompanyPage.tsx,companies.test.tsx}`, `frontend/src/locales/{fr,en}/common.json`, `frontend/src/test/server.ts`

**Interfaces:**
- Consumes: tâches 10, 12, 13 ; `/assets/tree/`, `/assets/{id}/suppliers/`, `/assets/{id}/move/`, `/assets/{id}/movements/`, `/companies/{id}/contacts/`, `/companies/{id}/machines/`.
- Produces:
  - `ComponentsTab` : `TreeView` des enfants (`/assets/tree/?parent=`) avec badge de statut et type ; sélection → résumé (code, type, référence fabricant, date de montage, durée de vie prévue, lien « Ouvrir la fiche ») ; « Ajouter un sous-ensemble ou composant » sous le nœud choisi (ou sous la machine) : `ComponentFormDialog` (nature, type de composant, code proposé = code du parent + « - », désignation, fabricant, référence, date de montage, durée de vie prévue — préremplie depuis le type —, attributs du type).
  - `SuppliersTab` : constructeur et intégrateur de la fiche (lecture) ; liste des liens `AssetSupplier` (tiers, rôle, contact avec téléphone et e-mail cliquables, notes) ; ajout et modification (tiers, rôle, contact parmi ceux du tiers) ; suppression avec confirmation.
  - `LocationTab` : emplacement actuel (fil d'ariane) ; bouton « Déplacer » → `MoveAssetDialog` (machine : nouvel emplacement du site ou « Non installée » ; composant : nouveau parent parmi les machines et sous-ensembles du site) avec motif ; historique des mouvements (date, de → vers, auteur, motif).
  - Explorateur (`LocationsPage`) : sous un emplacement, ses machines (`/assets/tree/?location=`) après ses sous-emplacements ; sous une machine ou un sous-ensemble, ses enfants ; nœuds d'actif avec badge de statut et de criticité ; sélection d'un actif → `AssetSummaryPanel` (code, désignation, statut, criticité, famille, constructeur, « Ouvrir la fiche »). Bouton « Installer une machine ici » sur un emplacement (ouvre `AssetCreateDialog` avec site et emplacement préremplis).
  - Fiche tiers : onglet « Machines » (`MachinesTab`) : code (lien), désignation, nature, site, statut, rôles du tiers.

- [ ] **Step 1: Écrire les tests**

```tsx
it("adds a component under a sub-assembly with the type's life", async () => { /* sélection GH01 ; type Moteur → durée de vie 40 000 Heures préremplie ; POST { parent: "<GH01>", node_type: "COMPONENT", asset_class, code: "PR-400-GH01-M1", expected_life_value: "40000", expected_life_unit: "HOURS" } */ });
it("links the after-sales with one of the company's contacts", async () => { /* POST /assets/<id>/suppliers/ { company, role: "AFTER_SALES", contact } */ });
it("moves a machine and shows the movement", async () => { /* POST …/move/ { location, reason: "Réimplantation" } ; la ligne « A-E1 → A-E2 » apparaît */ });
it("shows machines under a location in the explorer", async () => { /* déplier A-E1 → « PR-400 » avec « En service » ; sélection → « Ouvrir la fiche » */ });
it("lists the machines of a company with its roles", async () => { /* onglet Machines → « PR-400 », « Constructeur, SAV » */ });
```

- [ ] **Step 2: Lancer les tests et les voir échouer**

Run: `npx vitest run src/features/assets/asset-tabs.test.tsx src/features/locations src/features/companies`
Expected: FAIL (modules absents).

- [ ] **Step 3: Écrire les onglets, les dialogues et l'explorateur des actifs ; traductions, MSW**

- [ ] **Step 4: Lancer les tests et les contrôles**

Run: `npm run test -- --run`, `npm run lint`, `npm run typecheck`, `npx prettier --check src`, `npm run build`
Expected: PASS ; propres ; build OK.

---

### Task 15: Jeu de démonstration (emplacements, familles, machines et composants)

**Files:**
- Create: `backend/apps/locations/seed.py`, `backend/apps/assets/seed.py`, `backend/apps/locations/tests/test_seed.py`, `backend/apps/assets/tests/test_seed.py`
- Modify: `backend/apps/core/seed.py` (registre), `backend/apps/core/management/commands/seed_demo.py`, `backend/apps/locations/apps.py`, `backend/apps/assets/apps.py`

**Interfaces:**
- Produces:
  - `core.seed.register_seeder(fn: Callable[[Organisation], str]) -> None` ; `seed_demo` lance `seed_core`, puis chaque fonction enregistrée dans l'ordre des `INSTALLED_APPS` (`locations`, puis `assets`) et ajoute leur résumé à son message (« … 15 tiers, 27 emplacements, 39 machines (312 composants) »). `core` n'importe aucune autre app.
  - `seed_locations(org) -> str` et `seed_assets(org) -> str`, idempotents (codes comme clés), passant par les services.
  - Contenu pinné (le reste est libre et réaliste) :
    - **Emplacements** — Sfax : `BAT-A` « Bâtiment A — Emboutissage » › `A-N0` (niveau 0) › `A-EMB` « Atelier emboutissage » › `A-E1` « Ligne E1 — Presses lourdes » (postes `A-E1-P1` à `A-E1-P3`) et `A-E2` « Ligne E2 — Presses légères » ; `A-N0` › `A-UTL` « Local utilités » ; `A-N1` « Mezzanine » (niveau 1) › `A-MTH` « Bureau des méthodes ». `BAT-B` « Bâtiment B — Soudure et usinage » › `B-N0` › `B-SOU` « Atelier soudure » (lignes `B-S1`, `B-S2`) et `B-USI` « Atelier usinage » (ligne `B-U1` « Îlot U1 »). Sousse : `BAT-C` « Bâtiment C — Traitement et assemblage » › `C-N0` › `C-TTH` « Traitement thermique », `C-PEI` « Peinture », `C-ASM` « Assemblage » (ligne `C-A1`), `C-UTL` « Utilités » ; `C-N-1` « Sous-sol technique » (niveau −1). Soit 3 bâtiments (SPEC).
    - **Familles** : `PRS` Presse (attributs `force_t` nombre obligatoire « Force nominale (t) », `table_mm` texte) avec `PRS-H` Presse hydraulique et `PRS-M` Presse mécanique (`strokes_per_min` nombre) ; `ROB` Robot de soudure (`axes`, `payload_kg`, `reach_mm`, `process` choix MIG/MAG · Point · Laser) ; `CNC` Centre d'usinage (`axes`, `spindle` choix SK40 · HSK63 · BT40, `travel_x_mm`) ; `FOU` Four (`max_temp_c` obligatoire, `heating` choix Gaz · Électrique) ; `CNV` Convoyeur (`length_m`, `conveyor_type` choix Bande · Rouleaux · Chaîne) ; `CMP` Compresseur (`flow_m3_min`, `pressure_bar`, `compressor_type` choix Vis · Piston) ; `PNT` Cabine de peinture (`booth_type` choix Poudre · Liquide).
    - **Types de composants** (durée de vie par défaut) : `GRH` Groupe hydraulique, `GRM` Groupe moteur, `ARM` Armoire électrique (sous-ensembles, sans durée) ; `MOT` Moteur électrique 40 000 h ; `RED` Réducteur 30 000 h ; `ROU` Roulement 20 000 h ; `POM` Pompe hydraulique 15 000 h ; `VER` Vérin 5 000 000 cycles ; `VAR` Variateur 60 000 h ; `API` Automate ; `TOR` Torche de soudage 500 000 cycles ; `BRU` Brûleur 20 000 h.
    - **39 machines** — Sfax : presses `PR-400` (Schuler, hydraulique, 400 t, `A-E1-P1`, 850 TND/h d'arrêt), `PR-630` (`A-E1-P2`), `PR-250` (`A-E1-P3`), `PM-160`, `PM-110`, `PM-80` (mécaniques, `A-E2`) ; robots `RS-01` à `RS-08` (KUKA ou Fanuc, `B-S1`/`B-S2`) ; CNC `CU-01` à `CU-05` (`B-U1`) ; convoyeurs `CV-01`, `CV-02` ; compresseurs `CP-01`, `CP-02` (Atlas Copco, `A-UTL`). Sousse : fours `FO-01` à `FO-03` (`C-TTH`) ; cabines `CB-01`, `CB-02` (`C-PEI`) ; robots `RS-11` à `RS-16`, convoyeurs `CV-11` à `CV-13` (`C-A1`) ; compresseurs `CP-11`, `CP-12` (`C-UTL`). Caractéristiques et attributs remplis de valeurs plausibles.
    - **Composants** générés par une structure par famille (codes = code machine + suffixe) : presse hydraulique `-GH01` Groupe hydraulique (pompe, moteur de pompe, vérin principal) + `-AR01` Armoire (automate) ; presse mécanique `-GM01` Groupe moteur (moteur, réducteur, roulements) + `-AR01` (automate, variateur) ; robot : moteurs d'axes 1 à 3, réducteur, torche, `-AR01` contrôleur ; CNC `-GM01` Broche (moteur de broche, roulements) + `-AR01` (commande numérique, variateur) ; four : 2 brûleurs, moteur de recirculation, `-AR01` (automate) ; convoyeur : moteur, réducteur, roulements ; compresseur : moteur, roulements, `-AR01` (variateur) ; cabine : moteur d'extraction, `-AR01` (automate). Date de montage = date de mise en service de la machine.
    - **Statuts** : `PR-630` En panne (« Fuite sur le vérin principal »), `FO-02` En panne (« Brûleur 2 en défaut »), `RS-04` En maintenance, `CU-05` À l'arrêt (« Attente de commande client »), `PM-80` Réformée (« Remplacée par PM-110 »).
    - **Criticité** : une évaluation par machine (grille par défaut), donnant un mélange A (presses, fours), B (robots, CNC, compresseurs), C (convoyeurs, cabines).
    - **Fournisseurs** : Schuler constructeur des presses hydrauliques et SAV avec son contact ; KUKA et Fanuc constructeurs et SAV de leurs robots ; Atlas Copco constructeur et contrat de maintenance des compresseurs ; un prestataire local habilité sur les fours (un tiers tunisien du jeu existant).
    - **Mouvement** : `CV-02` déplacé de `A-E2` vers `B-S1` (« Réimplantation de la ligne S1 »), créé par `move_asset`.

- [ ] **Step 1: Écrire les tests**

```python
@pytest.fixture
def org():
    return seed_core("Demo-2026!")  # organisation, sites SFX et SOU, tiers de démonstration


def test_the_location_seed_builds_three_buildings_and_is_idempotent(org):
    seed_locations(org)
    seed_locations(org)
    assert Location.objects.filter(site__organisation=org, location_type="BUILDING").count() == 3
    assert Location.objects.get(site__organisation=org, code="A-E1-P1").ancestor_ids  # chemin complet


def test_the_asset_seed_creates_39_machines_with_components(org):
    seed_locations(org)
    seed_assets(org)
    seed_assets(org)
    machines = Asset.objects.filter(site__organisation=org, node_type="MACHINE")
    assert machines.count() == 39
    assert Asset.objects.filter(site__organisation=org).exclude(node_type="MACHINE").count() >= 200
    assert set(machines.values_list("criticality", flat=True)) == {"A", "B", "C"}
    assert machines.get(code="PR-630").status == "BROKEN_DOWN"
    assert AssetMovement.objects.filter(asset__code="CV-02").count() == 1


def test_seed_demo_reports_every_app(capsys, settings):
    settings.DEMO_PASSWORD = "Demo-2026!"
    call_command("seed_demo")
    assert "39 machines" in capsys.readouterr().out
```

(La fixture `org` locale remplace celle de `backend/conftest.py` dans ces deux fichiers : les jeux ont besoin des sites `SFX`/`SOU` et des tiers du lot 2.)

- [ ] **Step 2: Lancer les tests et les voir échouer**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/locations/tests/test_seed.py apps/assets/tests/test_seed.py -q`
Expected: FAIL (`ImportError` sur `seed`).

- [ ] **Step 3: Écrire le registre, les deux jeux et les enregistrer**

- [ ] **Step 4: Lancer les tests ; mesurer la durée du seed**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -q` puis, sur la pile : `docker compose exec backend python manage.py seed_demo`
Expected: PASS ; message « … 39 machines … » ; un second lancement ne crée rien de plus.

---

### Task 16: Documentation et vérification de bout en bout

**Files:**
- Modify: `docs/conception/00-synthese.md` (E26, tableau 5.2 : lots 3.1 et 3.2), `docs/conception/02-modele-de-donnees.md` (§ 5 et 6.1 : `floor_number`, champs retirés ou reportés, rôles d'`AssetSupplier`, grille unique, chemin maison), `docs/conception/03-api.md` (§ 6 et 7 : `/assets/?code=`, `/companies/{id}/machines/`, `/criticality-grid/`, phases réelles), `README.md` (écrans du lot, contrôles manuels), `CLAUDE.md` (état d'avancement)

- [ ] **Step 1: Consigner l'écart E26 et mettre la conception à jour**

E26 reprend les 10 points de la section « Écarts à la conception » de ce plan, avec leur justification.

- [ ] **Step 2: Vérification complète**

Run : backend `pytest -q`, `ruff check . && ruff format --check .`, `makemigrations --check --dry-run`, `spectacular --file schema.yml --validate --fail-on-warn` ; frontend `npm run test -- --run`, `npm run lint`, `npm run typecheck`, `npx prettier --check src`, `npm run build`.
Expected: tout vert ; aucun fichier de schéma modifié par la dernière génération.

- [ ] **Step 3: Pile de développement**

Run : `docker compose up -d --build`, `docker compose exec backend python manage.py migrate`, `docker compose exec backend python manage.py seed_demo` ; puis un script de contrôle par le proxy Vite (dans le dossier de travail temporaire) : connexion admin, `GET /locations/tree/?site=<SFX>`, `GET /assets/?node_type=MACHINE` (39), fiche `PR-400` (fil d'ariane complet), `PATCH` sans version (400) puis avec version (200), changement de statut, déplacement et `GET /movements/`, évaluation de criticité, `GET /companies/<Schuler>/machines/`, QR (SVG), planche de 3 étiquettes (PDF), recherche « pr-400 », export XLSX.
Expected: chaque appel renvoie le résultat attendu.

---

## Contrôles manuels (navigateur, http://localhost:5173, `admin@demo.gmao` / `Demo-2026!`)

1. Emplacements : déplier Usine de Sfax › Bâtiment A › Rez-de-chaussée › Atelier emboutissage › Ligne E1 → les postes, puis la presse `PR-400` et ses composants.
2. Ajouter un niveau « R+2 » au bâtiment B, puis essayer d'y placer un bâtiment (refusé, le type n'est pas proposé).
3. Machines : filtrer « En panne », ouvrir `PR-630`, la remettre en service avec un motif.
4. Fiche `PR-400` : modifier la force nominale ; ouvrir la même fiche dans un second onglet, modifier et enregistrer dans les deux → le second onglet signale le conflit et recharge.
5. Évaluer la criticité de `CV-01` ; vérifier l'aperçu, puis la pastille dans la liste.
6. Ajouter un composant sous le groupe hydraulique de `PR-400` ; déplacer `CU-04` vers l'îlot U1 → l'historique des mouvements s'affiche.
7. Onglet Fournisseurs & SAV : appeler le SAV Schuler (lien téléphone) ; fiche tiers Schuler › Machines.
8. QR code de `PR-400` : le scanner avec un téléphone (sur le même réseau, l'adresse de `FRONTEND_URL`) ouvre la fiche ; imprimer une planche de 3 étiquettes.
9. Administration › Familles et types : ajouter un attribut à « Four » ; Grille de criticité : changer un poids.
10. Se reconnecter en `technicien@demo.gmao` : arbre et fiches en lecture seule, aucun bouton d'édition ; en `acheteur@demo.gmao` : pas de menu Emplacements, machines en lecture.
