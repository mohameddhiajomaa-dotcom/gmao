# Phase 1 — Lot 2.1 : Administration et référentiels — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Choix de l'utilisateur :** exécution native (une seule session, relecture globale à la fin) ; **aucun commit** : ce plan n'a pas d'étape `git` (l'utilisateur commite lui-même). Le lot 2 est découpé en deux plans (décision du 2026-11-08) : ce plan (2.1), puis le lot 2.2 « Services transverses ».

**Goal:** Un administrateur gère, depuis l'interface, les utilisateurs et leurs rôles par site, les rôles et leurs permissions, les paramètres de l'organisation, les listes de valeurs, les unités, les centres de coût, la numérotation et les tiers (fournisseurs, constructeurs…) avec leurs contacts ; chaque modification est tracée dans un journal d'audit ; chacun peut réinitialiser ou changer son mot de passe.

**Architecture:** Tout vit dans l'app `core` (modèles en paquet, un fichier par agrégat ; règles dans `services/` ; vues fines dans `api/`). Les référentiels communs à l'organisation passent par une vue de base `OrganisationScopedViewSet` : lecture avec la permission sur au moins un site, écriture seulement avec un rôle valable sur tous les sites. Le journal d'audit repose sur des signaux `pre_save`/`post_save`/`post_delete` enregistrés modèle par modèle, l'auteur étant lu sur la requête en cours (middleware + `ContextVar`).

**Tech Stack:** existant du lot 1 (Django 5.2, DRF, SimpleJWT, drf-spectacular, django-filter, django-countries, Celery, PostgreSQL 16 ; React 19, TanStack Router/Query/Table, React Hook Form + Zod 4, shadcn/ui, openapi-fetch ; pytest + factory_boy, Vitest + Testing Library + MSW). Aucune nouvelle dépendance Python ou npm ; deux composants shadcn à ajouter (`tabs`, `textarea`).

**Spec:** [docs/SPEC.md](../../SPEC.md) (fait foi) et conception v0.5 : [01-architecture](../../conception/01-architecture.md) § 2.2, 2.4, 3 et 3.1 ; [02-modele-de-donnees](../../conception/02-modele-de-donnees.md) § 4.1 et `AuditLogEntry` (§ 4.2) ; [03-api](../../conception/03-api.md) § 1 à 4 ; [04-ecrans](../../conception/04-ecrans.md) § 2, 3.10 (fiche fournisseur) et 3.14.

## Global Constraints

- « Listes de valeurs paramétrables : types d'OT, priorités, métiers, codes de défaillance, unités, familles. » (SPEC § 1 ; métiers, codes de défaillance et familles arrivent avec leurs lots : 5, 6, 3 et 4.)
- « Numérotation automatique paramétrable (ex. OT-2026-00001, DI-…, DA-…, BC-…). »
- « Journal d'audit sur les objets principaux : qui, quand, ancienne et nouvelle valeur. »
- Fiche fournisseur (SPEC § 11.1) : « Coordonnées : raison sociale, identifiant fiscal, adresse, pays (local ou import). » ; « Contacts multiples avec leur rôle : commercial, technique, SAV. » ; « Délai total d'approvisionnement : fabrication + transport + dédouanement pour l'import. » ; « Statut : agréé / en évaluation / bloqué. »
- Règle 18 : « Les permissions sont contrôlées dans l'API, pas seulement dans l'interface. Un utilisateur ne voit que les données de ses sites. »
- Sécurité (01-architecture § 3) : « Réinitialisation du mot de passe par lien e-mail à usage unique, valable 1 h. » ; « Limitation de débit : […] réinitialisation 3/h ».
- Matrice des rôles : 01-architecture § 3.1, lignes « Administration », « Listes de valeurs, numérotation, workflow » et « Fournisseurs, conditions d'achat ».
- Montants en `Decimal(14,3)` (TND à 3 décimales), jamais de `float`.
- Conventions du lot 1 : UUID v7, suppression logique, format d'erreur `{type, code, detail, errors}`, messages en français (gettext), code et URL en anglais, interface FR/EN.
- Commandes backend : `docker compose run --rm -e RUN_MIGRATIONS=0 backend <commande>` (Docker Desktop démarré) ; commandes frontend sur l'hôte, dans `frontend/`.
- Après tout changement d'API : `python manage.py spectacular --file schema.yml --validate --fail-on-warn` (backend), puis `npm run api:types` (frontend).

## Review Focus

- **Se verrouiller dehors** : un administrateur qui se désactive, ou qui retire le dernier rôle « Administrateur, tous les sites » de l'organisation → refus 400 (`cannot_deactivate_self`, `last_admin`) → tests dans la tâche 4.
- **Fuite entre organisations** : référencer un site, un rôle, un utilisateur ou un tiers d'une autre organisation (rôle attribué, site par défaut, centre de coût, contact) → 400 ou 404, jamais appliqué → tests dans les tâches 4, 5, 6 et 8.
- **Administrateur limité à un site** : il lit les référentiels de l'organisation mais ne peut ni créer ni modifier un utilisateur, un rôle, une valeur de liste, la numérotation ou un tiers → 403 ; l'interface masque les boutons → tests dans les tâches 2, 4, 9 et 10.
- **Lien de réinitialisation** : adresse inconnue ou compte désactivé → même réponse 204 sans e-mail ; lien réutilisé → 400 `invalid_token` ; après réinitialisation, les sessions ouvertes sont révoquées → tests dans la tâche 3.
- **Journal d'audit** : il n'enregistre jamais un hachage de mot de passe, et une suppression logique y apparaît comme une suppression → tests dans la tâche 1.

## Hors périmètre de ce lot

- Notifications, documents, commentaires, vues sauvegardées, recherche Ctrl+K, imports et exports : **lot 2.2**.
- Configuration du workflow des OT (`/work-order-statuses/`) : lot 6, avec les OT.
- Clés d'API des intégrations (`/integration-clients/`) : phase 3. Alertes : phase 2A.
- Fiche fournisseur : onglets Machines (lot 3), Articles et prix, Contrats, Suivi des commandes (2A), Évaluation (3) ; champs `score` et `reminder_policy` ajoutés par ces phases.
- Clés propres à d'autres modules dans `Organisation.settings` (contrôle des habilitations, seuil de fin de vie…) : ajoutées par les lots qui s'en servent.
- Journal des accès aux données personnelles : lot 5 (personnel).
- Séquences de numérotation propres à un site : le modèle et le service les gèrent, mais aucun écran ne les crée.

## Écarts à la conception (consignés à la tâche 17)

- `AuditLogEntry` reçoit `organisation` (cloisonnement du journal) et `object_repr` (libellé lisible) ; les filtres de date s'appellent `date_from` et `date_to` (`from` est un mot réservé de Python).
- L'aperçu de numérotation est un champ `preview` de la séquence, au lieu d'un endpoint `/preview/`.
- Les contacts d'un tiers suivent les permissions du tiers (`core.view_company`, `core.change_company`).
- Écrire dans un référentiel de l'organisation exige un rôle valable sur tous les sites.
- Numérotation : type d'objet `COMPANY` (code des tiers) ajouté.
- Une valeur de liste porteuse d'une catégorie système ne peut pas être supprimée (seulement désactivée).
- **Type de site** (usine, entrepôt ou zone de stockage, siège ou centre administratif, centre de maintenance, autre), demandé par l'utilisateur le 2026-11-08 (complète E23).

## Structure des fichiers

```text
backend/
├── config/settings/base.py            # middleware d'audit, FRONTEND_URL, débit « password_reset », PASSWORD_RESET_TIMEOUT, ENUM_NAME_OVERRIDES
├── config/api_v1.py                   # nouvelles routes
└── apps/core/
    ├── models/                        # remplace models.py (un fichier par agrégat)
    │   ├── __init__.py                # réexporte tous les modèles
    │   ├── organisation.py            # Organisation, Site, Governorate, TUNISIA
    │   ├── users.py                   # UserManager, User, Role, SiteMembership
    │   ├── audit.py                   # AuditAction, AuditLogEntry
    │   ├── reference.py               # LookupValue, QuantityKind, UnitOfMeasure, CostCenter
    │   ├── numbering.py               # ObjectType, ResetPolicy, NumberingSequence
    │   └── companies.py               # CompanyType, CompanyStatus, ContactRole, Incoterm, Company, CompanyContact
    ├── lookup_domains.py              # registre des listes de valeurs et valeurs par défaut
    ├── middleware.py                  # AuditContextMiddleware
    ├── services/
    │   ├── audit.py                   # register, log, history_for
    │   ├── passwords.py               # liens, e-mails, réinitialisation, changement, révocation des sessions
    │   ├── users.py                   # création, désactivation, garde « dernier administrateur »
    │   ├── roles.py                   # catalogue des permissions, permissions d'un rôle, duplication
    │   ├── reference_data.py          # valeurs par défaut d'une organisation (listes, unités, séquences)
    │   ├── numbering.py               # format, validation, next_code, peek_code
    │   └── companies.py               # création (code, import), statut, contact principal
    ├── api/
    │   ├── base.py                    # + HistoryMixin, HasOrganisationPermission, OrganisationScopedViewSet, restriction du site à l'écriture
    │   ├── audit.py  organisation.py  passwords.py  users.py  memberships.py  roles.py
    │   ├── lookups.py  units.py  cost_centers.py  numbering.py  companies.py
    ├── tasks.py                       # + send_password_email_task
    ├── seed.py                        # + centres de coût, 15 tiers avec contacts
    └── tests/
        ├── conftest.py                # fixtures org, admin, make_member
        ├── test_audit.py  test_organisation_api.py  test_passwords.py  test_users_api.py
        ├── test_roles_api.py  test_reference_api.py  test_numbering.py  test_companies_api.py
frontend/src/
├── components/data-table/DataTable.tsx     # tableau paginé générique
├── components/ConfirmDialog.tsx
├── components/form/Field.tsx               # libellé + champ + erreur (extrait de SiteFormDialog)
├── components/ui/{tabs,textarea}.tsx       # ajoutés par shadcn
├── lib/auth/permissions.ts                 # + hasOrgPerm, useOrgPermission
├── router.tsx                              # + requirePermission, nouvelles routes
├── features/auth/{ForgotPasswordPage,ResetPasswordPage,ChangePasswordDialog}.tsx
├── features/users/   features/roles/   features/audit/   features/companies/
└── features/reference/{organisation,lookups,units,cost-centers,numbering}/
```

---

### Task 1: Modèles en paquet et journal d'audit

**Files:**
- Modify: `backend/apps/core/models.py` → `backend/apps/core/models/{__init__,organisation,users}.py` (déplacement sans changement)
- Create: `backend/apps/core/models/audit.py`, `backend/apps/core/services/__init__.py`, `backend/apps/core/services/audit.py`, `backend/apps/core/middleware.py`, `backend/apps/core/api/audit.py`, `backend/apps/core/tests/conftest.py`, `backend/apps/core/tests/test_audit.py`
- Modify: `backend/apps/core/apps.py`, `backend/apps/core/api/base.py`, `backend/apps/core/admin.py`, `backend/config/settings/base.py`, `backend/config/api_v1.py`, `backend/schema.yml`
- Create (généré): `backend/apps/core/migrations/0004_audit_log.py`

**Interfaces:**
- Consumes: `BaseModel`, `SoftDeleteModel` (`apps.common.models`) ; `SiteScopedViewSet`, `HasSitePermission`, `has_perm_somewhere` (lot 1).
- Produces:
  - `AuditAction(TextChoices)` : `CREATE`, `UPDATE`, `DELETE`.
  - `AuditLogEntry` : `id` (BigAutoField), `organisation` (FK nullable), `content_type`, `object_pk: str`, `object_repr: str`, `action`, `changes: dict[str, [old, new]]`, `actor` (FK nullable), `remote_addr`, `timestamp`.
  - `apps.core.services.audit.register(model, *, organisation: str, exclude: Iterable[str] = ()) -> None` — `organisation` est un chemin d'attributs pointé (`"pk"`, `"organisation_id"`, `"site.organisation_id"`, `"user.organisation_id"`, `"company.organisation_id"`).
  - `audit.log(instance, action: str, changes: dict[str, list]) -> AuditLogEntry` — entrée explicite (modèle enregistré obligatoire), même auteur et même organisation que les signaux.
  - `audit.history_for(instance) -> QuerySet[AuditLogEntry]`.
  - `AuditLogEntrySerializer` : `id, timestamp, action, target_type ("core.site"), object_pk, object_repr, changes: list[{field, label, old, new}], actor: {id, full_name} | null, remote_addr`.
  - `HistoryMixin` : action `GET /<ressource>/{id}/history/` (paginée), permission = celle de `retrieve`. `SiteScopedViewSet` l'hérite.
  - Fixtures de test (`apps/core/tests/conftest.py`) : `org`, `admin` (rôle `admin` sur tous les sites de `org`), `make_member(role_code, site=None) -> User`.

- [ ] **Step 1: Déplacer les modèles dans un paquet**

`models/organisation.py` reçoit `TUNISIA`, `Governorate`, `Organisation`, `Site` ; `models/users.py` reçoit `UserManager`, `User`, `Role`, `SiteMembership` ; `models/__init__.py` réexporte tout (`from .organisation import *` interdit : imports nommés et `__all__`). Supprimer `models.py`.

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend sh -c "python manage.py makemigrations --check --dry-run && pytest -q"`
Expected: `No changes detected`, puis `70 passed`.

- [ ] **Step 2: Écrire les fixtures partagées et les tests du journal**

`apps/core/tests/conftest.py` :

```python
import pytest

from apps.core.tests.factories import OrganisationFactory, UserFactory, grant


@pytest.fixture
def org():
    return OrganisationFactory()


@pytest.fixture
def admin(org):
    user = UserFactory(organisation=org)
    grant(user, "admin")
    return user


@pytest.fixture
def make_member(org):
    def make(role_code: str, site=None):
        user = UserFactory(organisation=org)
        grant(user, role_code, site=site)
        return user

    return make
```

`apps/core/tests/test_audit.py` :

```python
import pytest
from django.contrib.contenttypes.models import ContentType

from apps.core.models import AuditLogEntry, Site
from apps.core.tests.factories import OrganisationFactory, SiteFactory, UserFactory

pytestmark = pytest.mark.django_db

SITES = "/api/v1/sites/"
AUDIT = "/api/v1/audit-log/"


def entries_for(obj):
    return AuditLogEntry.objects.filter(
        content_type=ContentType.objects.get_for_model(obj), object_pk=str(obj.pk)
    )


def test_creating_a_site_records_the_author_and_the_initial_values(api_client, org, admin):
    api_client.force_authenticate(admin)

    body = api_client.post(SITES, {"code": "SFX", "name": "Usine de Sfax"}, format="json").json()

    entry = entries_for(Site.objects.get(pk=body["id"])).get()
    assert entry.action == "CREATE"
    assert entry.actor == admin
    assert entry.organisation_id == org.id
    assert entry.remote_addr == "127.0.0.1"
    assert entry.changes["code"] == [None, "SFX"]
    assert "updated_at" not in entry.changes


def test_updating_a_site_records_only_the_changed_fields(api_client, org, admin):
    site = SiteFactory(organisation=org, name="Ancien nom")
    api_client.force_authenticate(admin)

    api_client.patch(f"{SITES}{site.id}/", {"name": "Nouveau nom"}, format="json")

    assert entries_for(site).get(action="UPDATE").changes == {"name": ["Ancien nom", "Nouveau nom"]}


def test_a_soft_delete_is_recorded_as_a_deletion(api_client, org, admin):
    site = SiteFactory(organisation=org)
    api_client.force_authenticate(admin)

    api_client.delete(f"{SITES}{site.id}/")

    entry = entries_for(site).get(action="DELETE")
    assert entry.actor == admin
    assert list(entry.changes) == ["deleted_at"]


def test_saving_an_unchanged_object_records_nothing(org):
    site = SiteFactory(organisation=org)
    site.save()
    assert not entries_for(site).filter(action="UPDATE").exists()


def test_password_hashes_are_never_recorded(org):
    user = UserFactory(organisation=org)
    user.set_password("Nouveau-mot-2026")
    user.save()
    assert all("password" not in entry.changes for entry in entries_for(user))


def test_changes_made_outside_a_request_have_no_author(org):
    site = SiteFactory(organisation=org)
    assert entries_for(site).get(action="CREATE").actor is None


def test_the_audit_log_only_lists_entries_of_the_user_organisation(api_client, org, admin):
    SiteFactory(organisation=org, code="AAA")
    SiteFactory(organisation=OrganisationFactory(), code="XXX")
    api_client.force_authenticate(admin)

    labels = [e["object_repr"] for e in api_client.get(AUDIT, {"page_size": 200}).json()["results"]]

    assert any(label.startswith("AAA") for label in labels)
    assert not any(label.startswith("XXX") for label in labels)


def test_the_audit_log_filters_by_target_and_labels_the_fields(api_client, org, admin):
    site = SiteFactory(organisation=org)
    SiteFactory(organisation=org)
    api_client.force_authenticate(admin)

    results = api_client.get(AUDIT, {"target": f"core.site:{site.id}"}).json()["results"]

    assert {r["object_pk"] for r in results} == {str(site.id)}
    assert results[0]["target_type"] == "core.site"
    name = next(c for c in results[0]["changes"] if c["field"] == "name")
    assert name["label"] == "nom"
    assert name["old"] is None


def test_the_audit_log_requires_its_view_permission(api_client, org, make_member):
    api_client.force_authenticate(make_member("technician", site=SiteFactory(organisation=org)))
    assert api_client.get(AUDIT).status_code == 403


def test_site_history_lists_only_that_site(api_client, org, admin):
    site = SiteFactory(organisation=org)
    SiteFactory(organisation=org)
    api_client.force_authenticate(admin)

    results = api_client.get(f"{SITES}{site.id}/history/").json()["results"]

    assert results
    assert {r["object_pk"] for r in results} == {str(site.id)}
```

- [ ] **Step 3: Vérifier que les tests échouent**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -q apps/core/tests/test_audit.py`
Expected: FAIL, `ImportError: cannot import name 'AuditLogEntry'`.

- [ ] **Step 4: Créer le modèle `AuditLogEntry` dans `models/audit.py`**

Champs de l'interface ; `organisation` et `actor` en `SET_NULL`, `content_type` en `PROTECT`, `object_pk` `CharField(64)`, `object_repr` `CharField(200)`, `remote_addr` `GenericIPAddressField(null=True)`, `timestamp` `default=timezone.now, db_index=True`. Meta : `ordering = ["-timestamp", "-id"]`, `default_permissions = ("view",)`, index `(content_type, object_pk)`, `verbose_name = _("entrée du journal d'audit")`. Puis `makemigrations core -n audit_log`.

- [ ] **Step 5: Écrire `services/audit.py` et `middleware.py`**

`AuditContextMiddleware` place la requête dans un `ContextVar` pour la durée de la requête (remise à zéro dans un `finally`) ; à l'enregistrement, l'auteur est `request.user` s'il est authentifié (DRF recopie l'utilisateur JWT sur la requête Django), l'adresse est `REMOTE_ADDR` (jamais `X-Forwarded-For`, cohérent avec `NUM_PROXIES = 0`). Hors requête (tâche Celery, commande, test direct) : auteur et adresse vides.

`register()` branche trois signaux (`dispatch_uid` par modèle) :

- `pre_save` : si l'objet existe déjà, relit ses valeurs suivies avec `type(instance)._base_manager.filter(pk=…).values(*attnames)` et les garde sur l'instance ;
- `post_save` : création → `CREATE` avec `{champ: [None, valeur]}` pour chaque valeur non vide ; modification → `{champ: [avant, après]}` pour les seuls champs changés, rien si aucun ; si `deleted_at` passe de vide à rempli → `DELETE` avec le seul champ `deleted_at` ;
- `post_delete` : `DELETE` sans changements.

Champs suivis : tous les champs concrets sauf `id`, `created_at`, `updated_at`, `created_by`, `updated_by`, `deleted_by` et `exclude` ; clés = `field.name` (`site`, pas `site_id`). Valeurs rendues sérialisables en JSON : `Decimal`, `UUID`, `Country` → `str` ; dates → ISO 8601 ; listes élément par élément. `object_repr = str(instance)[:200]`. Les mises à jour en masse (`QuerySet.update()`) ne sont pas journalisées : les services passent par `save()`, sauf mention contraire.

Dans `CoreConfig.ready()` : `register(Organisation, organisation="pk")`, `register(Site, organisation="organisation_id")`, `register(User, organisation="organisation_id", exclude=("password", "last_login", "date_joined"))`, `register(Role, organisation="organisation_id")`, `register(SiteMembership, organisation="user.organisation_id")`. Middleware ajouté juste après `AuthenticationMiddleware`.

- [ ] **Step 6: Écrire l'API du journal**

`api/audit.py` : `AuditLogEntrySerializer` (libellé = `verbose_name` du champ du modèle cible, ou le nom brut si le champ n'existe plus) ; `AuditLogFilter` (`target` au format `<app_label>.<model>:<pk>`, `actor`, `action`, `date_from`, `date_to`) ; `AuditLogViewSet(ReadOnlyModelViewSet)` avec `HasSitePermission`, permission `core.view_auditlogentry`, entrées de l'organisation de l'utilisateur (toutes pour un super-administrateur sans organisation), `select_related("actor", "content_type")`. Route `audit-log`.

`HistoryMixin` dans `api/base.py` : `get_required_permission()` renvoie la permission de `retrieve` pour l'action `history` ; la réponse est paginée et documentée (`extend_schema(responses=AuditLogEntrySerializer(many=True))`). Admin Django : `AuditLogEntryAdmin` en lecture seule. `SPECTACULAR_SETTINGS["ENUM_NAME_OVERRIDES"] = {"AuditActionEnum": "apps.core.models.audit.AuditAction"}`.

- [ ] **Step 7: Vérifier**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend sh -c "pytest -q && ruff format . && ruff check . && python manage.py makemigrations --check --dry-run && python manage.py spectacular --file schema.yml --validate --fail-on-warn"`
Expected: `80 passed` (70 + 10), ruff propre, `No changes detected`, schéma généré sans avertissement.

---

### Task 2: Paramètres de l'organisation et permission « tous les sites »

**Files:**
- Create: `backend/apps/core/api/organisation.py`, `backend/apps/core/tests/test_organisation_api.py`
- Modify: `backend/apps/core/api/base.py`, `backend/apps/core/system_roles.py`, `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Consumes: `site_access`, `has_perm_somewhere` (lot 1) ; fixtures `org`, `admin`, `make_member` (tâche 1).
- Produces:
  - `HasOrganisationPermission(BasePermission)` : méthode sûre (`GET`, `HEAD`, `OPTIONS`) → permission sur au moins un site ; sinon → `site_access(user, perm).all_sites`. La vue fournit `get_required_permission()`.
  - `GET · PATCH /api/v1/organisation/` : `OrganisationSettingsSerializer` = `id, code (lecture), name, country (lecture), currency, timezone, default_language`. Permissions : `core.view_organisation`, `core.change_organisation`.

- [ ] **Step 1: Écrire les tests**

```python
import pytest

from apps.core.tests.factories import SiteFactory

pytestmark = pytest.mark.django_db

URL = "/api/v1/organisation/"


def test_admin_reads_the_organisation_settings(api_client, org, admin):
    api_client.force_authenticate(admin)
    body = api_client.get(URL).json()
    assert (body["code"], body["currency"], body["timezone"]) == (org.code, "TND", "Africa/Tunis")


def test_admin_changes_the_currency_and_the_default_language(api_client, org, admin):
    api_client.force_authenticate(admin)

    response = api_client.patch(URL, {"currency": "eur", "default_language": "en"}, format="json")

    assert response.status_code == 200
    org.refresh_from_db()
    assert (org.currency, org.default_language) == ("EUR", "en")


def test_an_invalid_currency_code_is_rejected(api_client, admin):
    api_client.force_authenticate(admin)
    body = api_client.patch(URL, {"currency": "EURO"}, format="json").json()
    assert body["errors"]["currency"] == ["Code de devise à trois lettres attendu (ex. TND)."]


def test_an_unknown_timezone_is_rejected(api_client, admin):
    api_client.force_authenticate(admin)
    body = api_client.patch(URL, {"timezone": "Mars/Base"}, format="json").json()
    assert body["errors"]["timezone"] == ["Fuseau horaire inconnu."]


def test_the_organisation_code_is_read_only(api_client, org, admin):
    api_client.force_authenticate(admin)
    api_client.patch(URL, {"code": "AUTRE"}, format="json")
    org.refresh_from_db()
    assert org.code != "AUTRE"


def test_a_site_limited_admin_reads_but_cannot_change_the_organisation(api_client, org, make_member):
    api_client.force_authenticate(make_member("admin", site=SiteFactory(organisation=org)))
    assert api_client.get(URL).status_code == 200
    assert api_client.patch(URL, {"name": "X"}, format="json").status_code == 403


def test_a_technician_cannot_read_the_organisation_settings(api_client, org, make_member):
    api_client.force_authenticate(make_member("technician", site=SiteFactory(organisation=org)))
    assert api_client.get(URL).status_code == 403
```

- [ ] **Step 2: Vérifier l'échec**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -q apps/core/tests/test_organisation_api.py`
Expected: FAIL, 404 sur `/api/v1/organisation/`.

- [ ] **Step 3: Implémenter**

`HasOrganisationPermission` dans `api/base.py` ; `OrganisationView(RetrieveUpdateAPIView)` (`http_method_names = ["get", "patch", "head", "options"]`, `get_object()` = organisation de l'utilisateur, sinon 404). `currency` : majuscules puis `[A-Z]{3}` ; `timezone` : même contrôle que les sites ; `default_language` : `fr` ou `en`. Route `path("organisation/", …)`. Rôles système : ajouter `core.view_organisation` au responsable maintenance et au planificateur (01-architecture § 3.1 : « Administration … L »).

- [ ] **Step 4: Vérifier**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend sh -c "pytest -q && ruff check . && python manage.py spectacular --file schema.yml --validate --fail-on-warn"`
Expected: `87 passed`, aucun avertissement.

---

### Task 3: Mot de passe : réinitialisation par e-mail, invitation et changement

**Files:**
- Create: `backend/apps/core/services/passwords.py`, `backend/apps/core/api/passwords.py`, `backend/apps/core/tests/test_passwords.py`
- Modify: `backend/apps/core/tasks.py`, `backend/config/settings/base.py`, `backend/config/api_v1.py`, `.env.example`, `backend/schema.yml`

**Interfaces:**
- Consumes: `PublicAuthView` (`apps/core/api/auth.py`, lot 1).
- Produces:
  - `services.passwords.reset_link(user) -> str` : `f"{settings.FRONTEND_URL}/password-reset/confirm?uid=<uidb64>&token=<jeton>"` (`urlsafe_base64_encode(force_bytes(user.pk))`, `default_token_generator`).
  - `send_password_email(user, purpose: Literal["reset", "invite"]) -> None` (envoi immédiat, dans la langue de l'utilisateur).
  - `request_reset(email: str) -> None` : utilisateur actif trouvé sans tenir compte de la casse → `transaction.on_commit(lambda: send_password_email_task.delay(str(user.pk), "reset"))`.
  - `confirm_reset(uid: str, token: str, new_password: str) -> User` ; `change_password(user, current_password: str, new_password: str) -> None`.
  - `revoke_refresh_tokens(user) -> int` : met en liste noire tous les refresh encore valides de l'utilisateur.
  - Tâche Celery `send_password_email_task(user_id: str, purpose: str)` (nom `core.send_password_email`).
  - Routes : `POST /auth/password/reset/` → 204 ; `POST /auth/password/reset/confirm/` `{uid, token, new_password}` → 204 ; `POST /auth/password/change/` `{current_password, new_password}` → 204.

- [ ] **Step 1: Écrire les tests**

```python
import re
from urllib.parse import parse_qs, urlparse

import pytest
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.services.passwords import send_password_email
from apps.core.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

RESET = "/api/v1/auth/password/reset/"
CONFIRM = "/api/v1/auth/password/reset/confirm/"
CHANGE = "/api/v1/auth/password/change/"
LOGIN = "/api/v1/auth/login/"
NEW = "Maintenance-2026!"


def link_params(body: str) -> dict[str, str]:
    query = parse_qs(urlparse(re.search(r"https?://\S+", body).group(0)).query)
    return {"uid": query["uid"][0], "token": query["token"][0]}


@pytest.fixture
def request_reset(api_client, django_capture_on_commit_callbacks):
    def send(email: str):
        with django_capture_on_commit_callbacks(execute=True):
            return api_client.post(RESET, {"email": email}, format="json")

    return send


def test_a_reset_request_emails_a_one_time_link(request_reset, mailoutbox, settings):
    settings.FRONTEND_URL = "http://gmao.test"
    UserFactory(email="amine@demo.gmao")

    response = request_reset("Amine@Demo.GMAO")

    assert response.status_code == 204
    assert [m.to for m in mailoutbox] == [["amine@demo.gmao"]]
    assert mailoutbox[0].subject == "Réinitialisation de votre mot de passe"
    assert "http://gmao.test/password-reset/confirm?uid=" in mailoutbox[0].body


def test_an_unknown_address_gets_the_same_answer_and_no_email(request_reset, mailoutbox):
    assert request_reset("inconnu@demo.gmao").status_code == 204
    assert mailoutbox == []


def test_a_deactivated_user_receives_no_reset_email(request_reset, mailoutbox):
    UserFactory(email="parti@demo.gmao", is_active=False)
    assert request_reset("parti@demo.gmao").status_code == 204
    assert mailoutbox == []


def test_reset_requests_are_limited_to_three_per_hour(request_reset):
    statuses = [request_reset("amine@demo.gmao").status_code for _ in range(4)]
    assert statuses == [204, 204, 204, 429]


def test_confirming_sets_the_password_and_revokes_open_sessions(api_client, request_reset, mailoutbox):
    user = UserFactory(email="amine@demo.gmao")
    session = RefreshToken.for_user(user)
    request_reset(user.email)

    response = api_client.post(CONFIRM, {**link_params(mailoutbox[0].body), "new_password": NEW}, format="json")

    assert response.status_code == 204
    assert BlacklistedToken.objects.filter(token__jti=session["jti"]).exists()
    login = api_client.post(LOGIN, {"email": user.email, "password": NEW}, format="json")
    assert login.status_code == 200


def test_a_reset_link_works_only_once(api_client, request_reset, mailoutbox):
    user = UserFactory(email="amine@demo.gmao")
    request_reset(user.email)
    params = link_params(mailoutbox[0].body)
    api_client.post(CONFIRM, {**params, "new_password": NEW}, format="json")

    body = api_client.post(CONFIRM, {**params, "new_password": "Autre-mot-2026!"}, format="json").json()

    assert body["code"] == "invalid_token"
    assert body["detail"] == "Ce lien n'est plus valide. Demandez-en un nouveau."


def test_a_weak_new_password_is_rejected(api_client, request_reset, mailoutbox):
    user = UserFactory(email="amine@demo.gmao")
    request_reset(user.email)
    body = api_client.post(CONFIRM, {**link_params(mailoutbox[0].body), "new_password": "123"}, format="json").json()
    assert "new_password" in body["errors"]


def test_changing_the_password_requires_the_current_one(api_client):
    api_client.force_authenticate(UserFactory())
    body = api_client.post(CHANGE, {"current_password": "faux", "new_password": NEW}, format="json").json()
    assert body["errors"]["current_password"] == ["Mot de passe actuel incorrect."]


def test_a_user_changes_their_password(api_client):
    user = UserFactory(password="Ancien-mot-2026")
    api_client.force_authenticate(user)

    response = api_client.post(CHANGE, {"current_password": "Ancien-mot-2026", "new_password": NEW}, format="json")

    assert response.status_code == 204
    user.refresh_from_db()
    assert user.check_password(NEW)


def test_the_invitation_uses_the_activation_wording(mailoutbox):
    send_password_email(UserFactory(email="nouveau@demo.gmao"), "invite")
    assert mailoutbox[0].subject == "Activez votre compte GMAO Project"
```

- [ ] **Step 2: Vérifier l'échec**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -q apps/core/tests/test_passwords.py`
Expected: FAIL, `ModuleNotFoundError: apps.core.services.passwords`.

- [ ] **Step 3: Implémenter**

Réglages : `PASSWORD_RESET_TIMEOUT = 3600`, `FRONTEND_URL = env("FRONTEND_URL", default="http://localhost:5173")`, `"password_reset": "3/hour"` dans `DEFAULT_THROTTLE_RATES` ; `.env.example` documente `FRONTEND_URL`. `PasswordResetRateThrottle` = même clé (IP, e-mail en minuscules) que `LoginRateThrottle`, portée `password_reset`.

Textes exacts : objets « Réinitialisation de votre mot de passe » (reset) et « Activez votre compte GMAO Project » (invite) ; le corps contient le lien et « Ce lien est valable une heure et ne peut servir qu'une fois. » ; lien invalide, expiré, déjà utilisé ou compte désactivé → `BusinessRuleError("Ce lien n'est plus valide. Demandez-en un nouveau.", code="invalid_token")` ; mauvais mot de passe actuel → erreur de champ `current_password` « Mot de passe actuel incorrect. ». Le nouveau mot de passe passe par `validate_password(new, user)`, erreurs sur `new_password`. `confirm_reset` appelle `revoke_refresh_tokens` ; `change_password` ne révoque pas les autres sessions (choix : l'utilisateur garde sa session ouverte). Vues de réinitialisation : `PublicAuthView` ; vue de changement : authentifiée.

- [ ] **Step 4: Vérifier**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend sh -c "pytest -q && ruff check . && python manage.py spectacular --file schema.yml --validate --fail-on-warn"`
Expected: `97 passed`, aucun avertissement.

---

### Task 4: Utilisateurs et rôles par site (API)

**Files:**
- Create: `backend/apps/core/services/users.py`, `backend/apps/core/api/users.py`, `backend/apps/core/api/memberships.py`, `backend/apps/core/tests/test_users_api.py`
- Modify: `backend/apps/core/api/base.py`, `backend/apps/core/system_roles.py`, `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Consumes: `HasOrganisationPermission`, `HistoryMixin` (tâches 1-2) ; `send_password_email_task`, `revoke_refresh_tokens` (tâche 3).
- Produces:
  - `OrganisationScopedViewSet(HistoryMixin, ModelViewSet)` dans `api/base.py` : `permission_map`, `organisation_lookup = "organisation"`, `sets_organisation = True` ; `get_queryset()` filtre sur l'organisation de l'utilisateur (tout pour un super-administrateur sans organisation) ; `perform_create()` renseigne `organisation_id` (si `sets_organisation`), `created_by`, `updated_by`, et lève `BusinessRuleError(code="no_organisation")` sans organisation ; `perform_update()` renseigne `updated_by` ; `perform_destroy()` : suppression logique si le modèle hérite de `SoftDeleteModel`, physique sinon.
  - `services.users.create_user(*, organisation, email, first_name="", last_name="", language="fr", default_site=None) -> User` : mot de passe inutilisable, invitation envoyée après validation de la transaction.
  - `deactivate_user(user, *, by) -> User`, `reactivate_user(user) -> User`.
  - `ensure_not_last_admin(organisation_id, *, excluding_user_id=None, excluding_membership_id=None) -> None` : lève `BusinessRuleError(code="last_admin")` s'il ne resterait aucun utilisateur actif avec le rôle système `admin` sur tous les sites.
  - `/users/` : `GET` liste et fiche, `POST`, `PATCH` ; pas de `DELETE` (405) ; actions `POST /users/{id}/deactivate/`, `/reactivate/`, `/send-password-reset/` ; `history`. `UserSerializer` = `id, email, first_name, last_name, full_name, language, default_site, is_active, last_login, date_joined, memberships: [{id, site: {id, code, name} | null, role: {id, code, name}}]` (les cinq derniers en lecture). Filtres `is_active`, recherche `email, first_name, last_name`, tri `last_name, email`.
  - `/site-memberships/` : `GET`, `POST {user, site | null, role}`, `DELETE`. Filtre `user`.
  - Permissions : `core.view_user`, `core.add_user`, `core.change_user` (actions comprises) ; `core.view_sitemembership`, `core.add_sitemembership`, `core.delete_sitemembership`.

- [ ] **Step 1: Écrire les tests**

```python
import pytest
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.models import Role, SiteMembership, User
from apps.core.tests.factories import OrganisationFactory, SiteFactory, UserFactory, grant

pytestmark = pytest.mark.django_db

USERS = "/api/v1/users/"
MEMBERSHIPS = "/api/v1/site-memberships/"


def system_role(code: str) -> Role:
    return Role.objects.get(code=code, organisation__isnull=True)


def test_admin_creates_a_user_who_receives_an_invitation(
    api_client, admin, mailoutbox, django_capture_on_commit_callbacks
):
    api_client.force_authenticate(admin)

    with django_capture_on_commit_callbacks(execute=True):
        response = api_client.post(
            USERS, {"email": "Sami@Demo.GMAO", "first_name": "Sami", "last_name": "Feki"}, format="json"
        )

    assert response.status_code == 201
    user = User.objects.get(email="sami@demo.gmao")
    assert user.organisation_id == admin.organisation_id
    assert not user.has_usable_password()
    assert mailoutbox[0].subject == "Activez votre compte GMAO Project"


def test_an_email_already_used_is_rejected_whatever_its_case(api_client, admin):
    UserFactory(email="sami@demo.gmao")
    api_client.force_authenticate(admin)
    body = api_client.post(USERS, {"email": "SAMI@demo.gmao"}, format="json").json()
    assert body["errors"]["email"] == ["Un utilisateur avec cette adresse e-mail existe déjà."]


def test_a_default_site_of_another_organisation_is_rejected(api_client, admin):
    foreign = SiteFactory(organisation=OrganisationFactory())
    api_client.force_authenticate(admin)
    body = api_client.post(USERS, {"email": "a@demo.gmao", "default_site": str(foreign.id)}, format="json").json()
    assert "default_site" in body["errors"]


def test_the_list_only_contains_users_of_the_organisation(api_client, org, admin):
    UserFactory(organisation=org, email="collegue@demo.gmao")
    UserFactory(organisation=OrganisationFactory(), email="ailleurs@autre.tn")
    api_client.force_authenticate(admin)

    emails = {u["email"] for u in api_client.get(USERS).json()["results"]}

    assert "collegue@demo.gmao" in emails
    assert "ailleurs@autre.tn" not in emails


def test_a_site_limited_admin_reads_users_but_cannot_create_one(api_client, org, make_member):
    api_client.force_authenticate(make_member("admin", site=SiteFactory(organisation=org)))
    assert api_client.get(USERS).status_code == 200
    assert api_client.post(USERS, {"email": "x@demo.gmao"}, format="json").status_code == 403


def test_users_are_never_deleted(api_client, org, admin):
    user = UserFactory(organisation=org)
    api_client.force_authenticate(admin)
    assert api_client.delete(f"{USERS}{user.id}/").status_code == 405


def test_deactivating_a_user_revokes_their_sessions(api_client, org, admin):
    user = UserFactory(organisation=org)
    session = RefreshToken.for_user(user)
    api_client.force_authenticate(admin)

    response = api_client.post(f"{USERS}{user.id}/deactivate/")

    assert response.status_code == 200
    user.refresh_from_db()
    assert not user.is_active
    assert BlacklistedToken.objects.filter(token__jti=session["jti"]).exists()


def test_an_admin_cannot_deactivate_themselves(api_client, admin):
    api_client.force_authenticate(admin)
    body = api_client.post(f"{USERS}{admin.id}/deactivate/").json()
    assert body["code"] == "cannot_deactivate_self"


def test_the_last_organisation_admin_cannot_be_deactivated(api_client, org, admin):
    api_client.force_authenticate(UserFactory(organisation=org, is_superuser=True))
    body = api_client.post(f"{USERS}{admin.id}/deactivate/").json()
    assert body["code"] == "last_admin"


def test_a_deactivated_user_can_be_reactivated(api_client, org, admin):
    user = UserFactory(organisation=org, is_active=False)
    api_client.force_authenticate(admin)
    api_client.post(f"{USERS}{user.id}/reactivate/")
    user.refresh_from_db()
    assert user.is_active


def test_admin_sends_a_reset_link_to_a_user(api_client, org, admin, mailoutbox, django_capture_on_commit_callbacks):
    user = UserFactory(organisation=org)
    api_client.force_authenticate(admin)

    with django_capture_on_commit_callbacks(execute=True):
        response = api_client.post(f"{USERS}{user.id}/send-password-reset/")

    assert response.status_code == 204
    assert mailoutbox[0].to == [user.email]


def test_admin_grants_a_role_on_a_site(api_client, org, admin):
    user, site = UserFactory(organisation=org), SiteFactory(organisation=org)
    api_client.force_authenticate(admin)

    body = {"user": str(user.id), "site": str(site.id), "role": str(system_role("technician").id)}
    response = api_client.post(MEMBERSHIPS, body, format="json")

    assert response.status_code == 201
    assert SiteMembership.objects.filter(user=user, site=site, role__code="technician").exists()


def test_a_role_of_another_organisation_cannot_be_granted(api_client, org, admin):
    foreign_role = Role.objects.create(organisation=OrganisationFactory(), code="custom", name="Autre")
    api_client.force_authenticate(admin)
    body = {"user": str(UserFactory(organisation=org).id), "site": None, "role": str(foreign_role.id)}
    assert "role" in api_client.post(MEMBERSHIPS, body, format="json").json()["errors"]


def test_the_same_role_cannot_be_granted_twice_on_a_site(api_client, org, admin):
    user, site = UserFactory(organisation=org), SiteFactory(organisation=org)
    grant(user, "technician", site=site)
    api_client.force_authenticate(admin)
    body = {"user": str(user.id), "site": str(site.id), "role": str(system_role("technician").id)}
    errors = api_client.post(MEMBERSHIPS, body, format="json").json()["errors"]
    assert errors["non_field_errors"] == ["Ce rôle est déjà attribué à cet utilisateur sur ce site."]


def test_the_last_organisation_admin_role_cannot_be_removed(api_client, admin):
    membership = admin.memberships.get()
    api_client.force_authenticate(admin)
    body = api_client.delete(f"{MEMBERSHIPS}{membership.id}/").json()
    assert body["code"] == "last_admin"
```

- [ ] **Step 2: Vérifier l'échec**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -q apps/core/tests/test_users_api.py`
Expected: FAIL, 404 sur `/api/v1/users/`.

- [ ] **Step 3: Implémenter**

`OrganisationScopedViewSet` (interface ci-dessus). Messages exacts : e-mail déjà pris « Un utilisateur avec cette adresse e-mail existe déjà. » (comparaison sans casse, e-mail enregistré en minuscules) ; site par défaut hors organisation ou supprimé → erreur de champ par le `queryset` restreint du champ ; doublon de rôle « Ce rôle est déjà attribué à cet utilisateur sur ce site. » (contrôle explicite dans `validate()`, avec `Meta.validators = []` : le validateur automatique de DRF ne gère pas `nulls_distinct=False` et son message n'est pas celui-ci) ; auto-désactivation `BusinessRuleError("Vous ne pouvez pas désactiver votre propre compte.", code="cannot_deactivate_self")` ; dernier administrateur `BusinessRuleError("L'organisation doit garder au moins un administrateur actif sur tous les sites.", code="last_admin")`. `deactivate` renvoie l'utilisateur sérialisé et appelle `revoke_refresh_tokens`. Rôles attribuables : rôles système et rôles de l'organisation de l'utilisateur ciblé ; sites : sites vivants de cette organisation. `SiteMembershipViewSet` : `organisation_lookup = "user__organisation"`, `sets_organisation = False`, `http_method_names = ["get", "post", "delete", "head", "options"]`, `ensure_not_last_admin(excluding_membership_id=…)` avant la suppression. Rôles système : ajouter `core.view_sitemembership` au planificateur.

- [ ] **Step 4: Vérifier**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend sh -c "pytest -q && ruff check . && python manage.py spectacular --file schema.yml --validate --fail-on-warn"`
Expected: `112 passed`, aucun avertissement.

---

### Task 5: Rôles et catalogue des permissions (API)

**Files:**
- Create: `backend/apps/core/services/roles.py`, `backend/apps/core/api/roles.py`, `backend/apps/core/tests/test_roles_api.py`
- Modify: `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Consumes: `OrganisationScopedViewSet` (tâche 4) ; `audit.log` (tâche 1) ; `MANAGED_APPS` (`system_roles.py`).
- Produces:
  - `services.roles.permission_catalog() -> list[dict]` : `[{"app_label", "app_name", "models": [{"model", "name", "permissions": [{"code": "core.view_site", "action": "view" | "add" | "change" | "delete" | <codename>, "name"}]}]}]`, limité aux `MANAGED_APPS`, trié par module puis par nom de modèle ; `name` du modèle = `verbose_name_plural`, `app_name` = `verbose_name` de l'app.
  - `set_role_permissions(role, codes: Iterable[str]) -> None` : refuse un code absent du catalogue (`ValueError`) ; écrit une entrée d'audit `UPDATE` `{"permissions": [anciens triés, nouveaux triés]}` si la liste change.
  - `duplicate_role(role, *, organisation, code, name) -> Role`.
  - `/roles/` : liste (rôles système + rôles de l'organisation), fiche, `POST`, `PATCH`, `DELETE`, `POST /roles/{id}/duplicate/ {code, name}` → 201. `RoleSerializer` = `id, code, name, is_system (lecture), permissions: list[str], members_count (lecture)`.
  - `GET /permissions/` → catalogue (permission `core.view_role`).
  - Permissions : `core.view_role`, `core.add_role` (création et duplication), `core.change_role`, `core.delete_role`.

- [ ] **Step 1: Écrire les tests**

```python
import pytest

from apps.core.models import AuditLogEntry, Role, SiteMembership
from apps.core.tests.factories import OrganisationFactory, SiteFactory, UserFactory

pytestmark = pytest.mark.django_db

ROLES = "/api/v1/roles/"
CATALOG = "/api/v1/permissions/"


def system_role(code: str) -> Role:
    return Role.objects.get(code=code, organisation__isnull=True)


def test_the_list_shows_system_roles_and_the_organisation_roles_only(api_client, org, admin):
    Role.objects.create(organisation=org, code="controleur", name="Contrôleur")
    Role.objects.create(organisation=OrganisationFactory(), code="autre", name="Autre")
    api_client.force_authenticate(admin)

    codes = {r["code"] for r in api_client.get(ROLES, {"page_size": 50}).json()["results"]}

    assert {"admin", "technician", "controleur"} <= codes
    assert "autre" not in codes


def test_the_catalog_groups_permissions_by_module_and_model(api_client, admin):
    api_client.force_authenticate(admin)

    catalog = api_client.get(CATALOG).json()

    assert [module["app_label"] for module in catalog] == ["core"]
    site = next(m for m in catalog[0]["models"] if m["model"] == "site")
    assert {p["code"] for p in site["permissions"]} == {
        "core.view_site",
        "core.add_site",
        "core.change_site",
        "core.delete_site",
    }
    assert {p["action"] for p in site["permissions"]} == {"view", "add", "change", "delete"}


def test_admin_creates_a_custom_role_with_its_permissions(api_client, org, admin):
    api_client.force_authenticate(admin)

    body = {"code": "controleur", "name": "Contrôleur", "permissions": ["core.view_site", "core.view_user"]}
    response = api_client.post(ROLES, body, format="json")

    assert response.status_code == 201
    role = Role.objects.get(organisation=org, code="controleur")
    codes = sorted(f"{p.content_type.app_label}.{p.codename}" for p in role.permissions.all())
    assert codes == ["core.view_site", "core.view_user"]


def test_an_unknown_permission_is_rejected(api_client, admin):
    api_client.force_authenticate(admin)
    body = {"code": "x_role", "name": "X", "permissions": ["auth.add_group"]}
    errors = api_client.post(ROLES, body, format="json").json()["errors"]
    assert errors["permissions"] == ["Permission inconnue : auth.add_group."]


def test_a_system_code_is_reserved(api_client, admin):
    api_client.force_authenticate(admin)
    errors = api_client.post(ROLES, {"code": "admin", "name": "Copie"}, format="json").json()["errors"]
    assert errors["code"] == ["Ce code est réservé à un rôle système."]


def test_a_system_role_cannot_be_modified(api_client, admin):
    api_client.force_authenticate(admin)
    url = f"{ROLES}{system_role('technician').id}/"
    assert api_client.patch(url, {"name": "Autre"}, format="json").json()["code"] == "system_role_readonly"


def test_duplicating_a_system_role_copies_its_permissions(api_client, org, admin):
    technician = system_role("technician")
    api_client.force_authenticate(admin)

    response = api_client.post(
        f"{ROLES}{technician.id}/duplicate/",
        {"code": "technicien_plus", "name": "Technicien +"},
        format="json",
    )

    assert response.status_code == 201
    copy = Role.objects.get(organisation=org, code="technicien_plus")
    assert not copy.is_system
    assert set(copy.permissions.all()) == set(technician.permissions.all())


def test_a_role_in_use_cannot_be_deleted(api_client, org, admin):
    role = Role.objects.create(organisation=org, code="controleur", name="Contrôleur")
    SiteMembership.objects.create(user=UserFactory(organisation=org), role=role, site=None)
    api_client.force_authenticate(admin)
    assert api_client.delete(f"{ROLES}{role.id}/").json()["code"] == "role_in_use"


def test_permission_changes_are_audited(api_client, org, admin):
    role = Role.objects.create(organisation=org, code="controleur", name="Contrôleur")
    api_client.force_authenticate(admin)

    api_client.patch(f"{ROLES}{role.id}/", {"permissions": ["core.view_site"]}, format="json")

    entry = AuditLogEntry.objects.filter(object_pk=str(role.id), action="UPDATE").latest("timestamp")
    assert entry.changes["permissions"] == [[], ["core.view_site"]]
    assert entry.actor == admin


def test_a_site_limited_admin_cannot_create_a_role(api_client, org, make_member):
    api_client.force_authenticate(make_member("admin", site=SiteFactory(organisation=org)))
    assert api_client.post(ROLES, {"code": "x_role", "name": "X"}, format="json").status_code == 403
```

- [ ] **Step 2: Vérifier l'échec**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -q apps/core/tests/test_roles_api.py`
Expected: FAIL, 404 sur `/api/v1/roles/`.

- [ ] **Step 3: Implémenter**

`RoleViewSet(OrganisationScopedViewSet)` : `get_queryset()` = `Q(organisation=org) | Q(organisation__isnull=True)`, annoté `members_count=Count("memberships")`, `prefetch_related("permissions__content_type")`. Code : `^[a-z][a-z0-9_]{1,49}$` (« Code en minuscules : lettres, chiffres et « _ ». »), réservé si un rôle système le porte, unique dans l'organisation (« Un rôle avec ce code existe déjà. »). Modifier ou supprimer un rôle système → `BusinessRuleError("Un rôle système ne se modifie pas : dupliquez-le.", code="system_role_readonly")` ; supprimer un rôle attribué → `BusinessRuleError("Ce rôle est attribué à des utilisateurs : retirez-le d'abord.", code="role_in_use")` ; permission inconnue → erreur de champ « Permission inconnue : <code>. ». `perform_create` et `perform_update` appellent `set_role_permissions` dans la même transaction. `PermissionCatalogView(APIView)` avec `HasOrganisationPermission`, documentée par `extend_schema(responses=PermissionCatalogModuleSerializer(many=True))` (sérialiseurs imbriqués `PermissionCatalogModule` → `PermissionCatalogModel` → `PermissionCatalogEntry`) pour que le frontend dispose du type.

- [ ] **Step 4: Vérifier**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend sh -c "pytest -q && ruff check . && python manage.py spectacular --file schema.yml --validate --fail-on-warn"`
Expected: `122 passed`, aucun avertissement.

---

### Task 6: Listes de valeurs, unités et centres de coût (API et valeurs par défaut)

**Files:**
- Create: `backend/apps/core/models/reference.py`, `backend/apps/core/lookup_domains.py`, `backend/apps/core/services/reference_data.py`, `backend/apps/core/api/lookups.py`, `backend/apps/core/api/units.py`, `backend/apps/core/api/cost_centers.py`, `backend/apps/core/tests/test_reference_api.py`
- Modify: `backend/apps/core/models/__init__.py`, `backend/apps/core/apps.py`, `backend/apps/core/rbac.py`, `backend/apps/core/api/base.py`, `backend/apps/core/system_roles.py`, `backend/apps/core/admin.py`, `backend/config/api_v1.py`, `backend/config/settings/base.py`, `backend/schema.yml`
- Create (généré): `backend/apps/core/migrations/0005_reference_data.py`

**Interfaces:**
- Consumes: `OrganisationScopedViewSet`, `SiteScopedViewSet`, `audit.register`.
- Produces:
  - `LookupValue(BaseModel, SoftDeleteModel)` : `organisation`, `domain` (`CharField(40)`, choix du registre), `code` (`CharField(30)`), `label_fr` (`CharField(100)`), `label_en` (`CharField(100)`, facultatif), `system_category` (`CharField(30)`, facultatif), `rank` (`PositiveSmallIntegerField`, défaut 0), `color` (`CharField(7)`, facultatif), `is_active`. Unique parmi les vivants : `(organisation, domain, code)`. Tri : `domain, rank, label_fr`.
  - `QuantityKind(TextChoices)` : `COUNT` « Dénombrement », `MASS` « Masse », `VOLUME` « Volume », `LENGTH` « Longueur », `TIME` « Durée », `PRESSURE` « Pression », `TEMPERATURE` « Température », `OTHER` « Autre ».
  - `UnitOfMeasure(BaseModel, SoftDeleteModel)` : `organisation`, `code` (`CharField(20)`), `label` (`CharField(100)`), `quantity_kind`. Unique parmi les vivants : `(organisation, code)`.
  - `CostCenter(BaseModel, SoftDeleteModel)` : `site`, `code` (`CharField(30)`), `name` (`CharField(200)`), `is_active`. Unique parmi les vivants : `(site, code)`.
  - `lookup_domains.DOMAINS: dict[str, LookupDomain]`, `LookupDomain(code, label, categories: tuple[tuple[str, str], ...], defaults: tuple[LookupDefault, ...])`, `LookupDefault(code, label_fr, label_en, system_category="", color="", rank=0)`, `DOMAIN_CHOICES`.
  - `services.reference_data.ensure_reference_data(organisation) -> None` : crée les valeurs par défaut absentes (recherche sur `all_objects` : une valeur supprimée n'est jamais recréée, une valeur existante n'est jamais écrasée). Appelée à la création d'une organisation (`post_save`) et après chaque `migrate` pour toutes les organisations (`post_migrate`, comme les rôles système).
  - `rbac.writable_sites(user, perm) -> QuerySet[Site]` : sites vivants de l'organisation de l'utilisateur où il détient `perm`.
  - `SiteScopedViewSet.get_serializer()` : en création et modification, le champ `site` du sérialiseur (s'il existe) est restreint à `writable_sites(user, permission de l'action)`.
  - `/lookups/` (CRUD, filtres `domain`, `is_active`, recherche `code, label_fr, label_en`) et `GET /lookups/domains/` → `[{code, label, categories: [{code, label}]}]` ; `/units/` (CRUD, filtre `quantity_kind`) ; `/cost-centers/` (CRUD, filtres `site`, `is_active`, recherche `code, name`).
  - Permissions : `core.{view,add,change,delete}_lookupvalue`, `…_unitofmeasure`, `…_costcenter`.

Valeurs par défaut (registre `DOMAINS`, rang de 10 en 10 dans l'ordre) :

| Domaine | Libellé | Catégories | Valeurs (code — libellé FR / EN — catégorie — couleur) |
|---|---|---|---|
| `wo_type` | Types d'OT | `CORRECTIVE` Correctif, `PREVENTIVE` Préventif, `IMPROVEMENT` Amélioration, `INSPECTION` Inspection | `CORR` Correctif / Corrective — CORRECTIVE ; `PREV` Préventif / Preventive — PREVENTIVE ; `AMEL` Amélioration / Improvement — IMPROVEMENT ; `INSP` Inspection / Inspection — INSPECTION |
| `priority` | Priorités | `P1` à `P5` (« Priorité 1 » … « Priorité 5 ») | `P1` Urgente / Urgent — P1 — `#dc2626` ; `P2` Haute / High — P2 — `#ea580c` ; `P3` Normale / Normal — P3 — `#d97706` ; `P4` Basse / Low — P4 — `#2563eb` ; `P5` Planifiable / Deferrable — P5 — `#6b7280` |
| `ppe` | Équipements de protection individuelle | — | `GANTS` Gants de protection / Protective gloves ; `LUNETTES` Lunettes de sécurité / Safety glasses ; `CASQUE` Casque / Helmet ; `CHAUSSURES` Chaussures de sécurité / Safety shoes ; `AUDITIF` Protection auditive / Hearing protection |
| `tool` | Outillage | — | `CLE_DYN` Clé dynamométrique / Torque wrench ; `MULTIMETRE` Multimètre / Multimeter ; `CAMERA_TH` Caméra thermique / Thermal camera ; `NACELLE` Nacelle élévatrice / Aerial work platform |
| `measure_type` | Types de mesure | — | `TEMP` Température / Temperature ; `VIB` Vibration / Vibration ; `PRESS` Pression / Pressure ; `COURANT` Courant électrique / Electric current |
| `removal_reason` | Motifs de dépose | — | `USURE` Usure / Wear ; `CASSE` Casse / Breakage ; `PREVENTIF` Remplacement préventif / Preventive replacement ; `AMELIORATION` Amélioration / Improvement |
| `scrap_reason` | Motifs de mise au rebut | — | `HORS_USAGE` Hors d'usage / Worn out ; `OBSOLETE` Obsolète / Obsolete ; `NON_REPARABLE` Non réparable / Beyond repair |

Unités par défaut : `pce` Pièce (COUNT), `boîte` Boîte (COUNT), `kg` Kilogramme (MASS), `L` Litre (VOLUME), `m` Mètre (LENGTH), `h` Heure (TIME), `cycle` Cycle (COUNT), `bar` Bar (PRESSURE), `°C` Degré Celsius (TEMPERATURE).

- [ ] **Step 1: Écrire les tests**

```python
import pytest

from apps.core.models import CostCenter, LookupValue, UnitOfMeasure
from apps.core.services.reference_data import ensure_reference_data
from apps.core.tests.factories import OrganisationFactory, SiteFactory

pytestmark = pytest.mark.django_db

LOOKUPS = "/api/v1/lookups/"
UNITS = "/api/v1/units/"
COST_CENTERS = "/api/v1/cost-centers/"


def test_a_new_organisation_receives_the_default_reference_data(org):
    priorities = LookupValue.objects.filter(organisation=org, domain="priority").order_by("rank")
    assert [p.code for p in priorities] == ["P1", "P2", "P3", "P4", "P5"]
    assert (priorities[0].label_fr, priorities[0].color) == ("Urgente", "#dc2626")
    assert UnitOfMeasure.objects.filter(organisation=org, code="pce").exists()


def test_a_deleted_default_value_is_not_recreated(org):
    LookupValue.objects.get(organisation=org, domain="tool", code="NACELLE").delete()
    ensure_reference_data(org)
    assert not LookupValue.objects.filter(organisation=org, domain="tool", code="NACELLE").exists()


def test_lookups_are_filtered_by_domain(api_client, admin):
    api_client.force_authenticate(admin)
    results = api_client.get(LOOKUPS, {"domain": "wo_type"}).json()["results"]
    assert {r["code"] for r in results} == {"CORR", "PREV", "AMEL", "INSP"}


def test_the_domains_endpoint_lists_each_list_and_its_categories(api_client, admin):
    api_client.force_authenticate(admin)
    domains = {d["code"]: d for d in api_client.get(f"{LOOKUPS}domains/").json()}
    assert domains["wo_type"]["label"] == "Types d'OT"
    assert [c["code"] for c in domains["priority"]["categories"]] == ["P1", "P2", "P3", "P4", "P5"]


def test_a_category_outside_the_domain_is_rejected(api_client, admin):
    api_client.force_authenticate(admin)
    body = {"domain": "tool", "code": "PALAN", "label_fr": "Palan", "system_category": "CORRECTIVE"}
    errors = api_client.post(LOOKUPS, body, format="json").json()["errors"]
    assert errors["system_category"] == ["Catégorie inconnue pour cette liste."]


def test_a_lookup_code_is_unique_within_its_domain(api_client, admin):
    api_client.force_authenticate(admin)
    body = {"domain": "tool", "code": "nacelle", "label_fr": "Doublon"}
    errors = api_client.post(LOOKUPS, body, format="json").json()["errors"]
    assert errors["code"] == ["Ce code existe déjà dans cette liste."]


def test_a_value_carrying_a_system_category_cannot_be_deleted(api_client, org, admin):
    corrective = LookupValue.objects.get(organisation=org, domain="wo_type", code="CORR")
    api_client.force_authenticate(admin)
    assert api_client.delete(f"{LOOKUPS}{corrective.id}/").json()["code"] == "system_lookup"


def test_a_maintenance_manager_adds_but_cannot_delete_a_value(api_client, make_member):
    api_client.force_authenticate(make_member("maintenance_manager"))

    body = {"domain": "tool", "code": "PALAN", "label_fr": "Palan"}
    created = api_client.post(LOOKUPS, body, format="json")

    assert created.status_code == 201
    assert api_client.delete(f"{LOOKUPS}{created.json()['id']}/").status_code == 403


def test_a_unit_code_is_unique_in_the_organisation(api_client, admin):
    api_client.force_authenticate(admin)
    body = {"code": "kg", "label": "Kilo", "quantity_kind": "MASS"}
    assert api_client.post(UNITS, body, format="json").json()["errors"]["code"] == ["Cette unité existe déjà."]


def test_cost_centers_are_limited_to_the_user_sites(api_client, org, make_member):
    sfx, sou = SiteFactory(organisation=org), SiteFactory(organisation=org)
    CostCenter.objects.create(site=sfx, code="CC-PROD", name="Production")
    CostCenter.objects.create(site=sou, code="CC-PROD", name="Production")
    api_client.force_authenticate(make_member("maintenance_manager", site=sfx))

    sites = {c["site"] for c in api_client.get(COST_CENTERS).json()["results"]}

    assert sites == {str(sfx.id)}


def test_a_cost_center_cannot_be_created_on_a_site_outside_the_scope(api_client, org, make_member):
    sfx, sou = SiteFactory(organisation=org), SiteFactory(organisation=org)
    api_client.force_authenticate(make_member("admin", site=sfx))
    body = {"site": str(sou.id), "code": "CC-X", "name": "X"}
    assert "site" in api_client.post(COST_CENTERS, body, format="json").json()["errors"]


def test_a_cost_center_cannot_be_created_on_a_site_of_another_organisation(api_client, admin):
    foreign = SiteFactory(organisation=OrganisationFactory())
    api_client.force_authenticate(admin)
    body = {"site": str(foreign.id), "code": "CC-X", "name": "X"}
    assert "site" in api_client.post(COST_CENTERS, body, format="json").json()["errors"]
```

- [ ] **Step 2: Vérifier l'échec**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -q apps/core/tests/test_reference_api.py`
Expected: FAIL, `ImportError: cannot import name 'CostCenter'`.

- [ ] **Step 3: Créer les modèles, le registre et les valeurs par défaut**

Modèles et contraintes de l'interface, `makemigrations core -n reference_data`. `ensure_reference_data` et ses deux branchements (`post_save` d'`Organisation` avec `created=True`, `post_migrate` sans `sender`). `audit.register` pour `LookupValue` et `UnitOfMeasure` (`organisation="organisation_id"`) et `CostCenter` (`organisation="site.organisation_id"`). Admin Django : un `ModelAdmin` simple par modèle.

- [ ] **Step 4: Écrire les API**

Messages exacts : code de valeur `^[A-Z0-9_]{1,30}$` après mise en majuscules (« Lettres majuscules, chiffres et « _ » uniquement. ») ; doublon « Ce code existe déjà dans cette liste. » ; catégorie « Catégorie inconnue pour cette liste. » ; couleur `^#[0-9a-fA-F]{6}$` (« Couleur au format #RRGGBB. ») ; unité en double « Cette unité existe déjà. » ; centre de coût en double « Ce code existe déjà sur ce site. ». Supprimer une valeur qui porte une catégorie système → `BusinessRuleError("Cette valeur est utilisée par l'application : désactivez-la plutôt.", code="system_lookup")`. `domain` d'une valeur existante en lecture seule. L'action `domains` est documentée par `extend_schema(responses=LookupDomainSerializer(many=True))`. `writable_sites` dans `rbac.py`, restriction du champ `site` dans `SiteScopedViewSet.get_serializer()`. `ENUM_NAME_OVERRIDES` : `LookupDomainEnum` → `apps.core.lookup_domains.DOMAIN_CHOICES`, `QuantityKindEnum` → `apps.core.models.reference.QuantityKind`.

Rôles système (01-architecture § 3.1) : `core.view_lookupvalue` et `core.view_unitofmeasure` pour tous les rôles (lecture des référentiels, nécessaire aux formulaires des lots suivants) ; `add` et `change` sur ces deux modèles, plus `core.view_costcenter`, pour le responsable maintenance et le planificateur ; `core.view_costcenter` pour le magasinier et l'acheteur.

- [ ] **Step 5: Vérifier**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend sh -c "pytest -q && ruff format . && ruff check . && python manage.py makemigrations --check --dry-run && python manage.py spectacular --file schema.yml --validate --fail-on-warn"`
Expected: `134 passed`, `No changes detected`, aucun avertissement.

---

### Task 7: Numérotation paramétrable

**Files:**
- Create: `backend/apps/core/models/numbering.py`, `backend/apps/core/services/numbering.py`, `backend/apps/core/api/numbering.py`, `backend/apps/core/tests/test_numbering.py`
- Modify: `backend/apps/core/models/__init__.py`, `backend/apps/core/services/reference_data.py`, `backend/apps/core/apps.py`, `backend/apps/core/system_roles.py`, `backend/apps/core/admin.py`, `backend/config/api_v1.py`, `backend/config/settings/base.py`, `backend/schema.yml`
- Create (généré): `backend/apps/core/migrations/0006_numbering.py`

**Interfaces:**
- Consumes: `ensure_reference_data` (tâche 6) ; `OrganisationScopedViewSet`.
- Produces:
  - `ObjectType(TextChoices)` : `WO` « Ordre de travail », `WR` « Demande d'intervention », `PR` « Demande d'achat », `PO` « Bon de commande », `RFQ` « Demande de prix », `RCPT` « Réception », `ITEM` « Article », `PM` « Plan préventif », `COMPANY` « Tiers ». `ResetPolicy(TextChoices)` : `NEVER` « Jamais », `YEARLY` « Chaque année ».
  - `NumberingSequence(BaseModel)` : `organisation`, `site` (FK nullable), `object_type`, `scope_key` (`CharField(50)`, facultatif), `pattern` (`CharField(100)`), `reset_policy`, `current_period` (`PositiveIntegerField`, nullable), `next_value` (`PositiveIntegerField`, défaut 1). Unique `(organisation, site, object_type, scope_key)` avec `nulls_distinct=False`.
  - `services.numbering.validate_pattern(pattern: str) -> None` (lève `django.core.exceptions.ValidationError`).
  - `format_code(pattern: str, *, value: int, at: date, site_code: str = "", tokens: Mapping[str, str] | None = None) -> str` — jetons `{YYYY}`, `{YY}`, `{SITE}`, `{SEQ:n}` (n de 1 à 9, complété par des zéros, jamais tronqué), `{FAM}`, `{SFAM}` (fournis par `tokens`).
  - `next_code(organisation_id: UUID, object_type: str, *, site: Site | None = None, scope_key: str = "", tokens: Mapping[str, str] | None = None, at: date | None = None) -> str`.
  - `peek_code(sequence: NumberingSequence, *, at: date | None = None) -> str` : prochain code sans le consommer (jetons d'exemple `FAM`, `SFAM`, `SITE`).
  - Séquences par défaut (`ensure_reference_data`, niveau organisation, `scope_key` vide) : `WO` `OT-{YYYY}-{SEQ:5}` YEARLY ; `WR` `DI-{YYYY}-{SEQ:5}` YEARLY ; `PR` `DA-{YYYY}-{SEQ:5}` YEARLY ; `PO` `BC-{YYYY}-{SEQ:5}` YEARLY ; `RFQ` `DP-{YYYY}-{SEQ:5}` YEARLY ; `RCPT` `REC-{YYYY}-{SEQ:5}` YEARLY ; `ITEM` `{FAM}-{SFAM}-{SEQ:5}` NEVER ; `PM` `PM-{SEQ:5}` NEVER ; `COMPANY` `TI-{SEQ:5}` NEVER.
  - `/numbering-sequences/` : `GET` liste et fiche, `PATCH {pattern, reset_policy, next_value}`. `NumberingSequenceSerializer` = `id, object_type, object_label, site, scope_key, pattern, reset_policy, next_value, preview` (`object_type`, `object_label`, `site`, `scope_key`, `preview` en lecture). Permissions `core.view_numberingsequence`, `core.change_numberingsequence`.

- [ ] **Step 1: Écrire les tests**

```python
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pytest
from django.core.exceptions import ValidationError
from django.db import connection

from apps.common.exceptions import BusinessRuleError
from apps.core.models import NumberingSequence, ObjectType
from apps.core.services.numbering import format_code, next_code, validate_pattern
from apps.core.tests.factories import OrganisationFactory, SiteFactory

DAY = date(2026, 11, 8)
URL = "/api/v1/numbering-sequences/"


def test_format_code_fills_the_year_the_site_and_the_padded_number():
    assert format_code("OT-{YYYY}-{SEQ:5}", value=42, at=DAY) == "OT-2026-00042"
    assert format_code("{SITE}-{YY}-{SEQ:3}", value=7, at=DAY, site_code="SFX") == "SFX-26-007"
    tokens = {"FAM": "PNE", "SFAM": "VER"}
    assert format_code("{FAM}-{SFAM}-{SEQ:5}", value=1, at=DAY, tokens=tokens) == "PNE-VER-00001"


def test_a_number_wider_than_its_width_is_not_truncated():
    assert format_code("PM-{SEQ:2}", value=123, at=DAY) == "PM-123"


@pytest.mark.parametrize(
    "pattern", ["OT-{YYYY}", "{SEQ:3}-{SEQ:2}", "OT-{FOO}-{SEQ:3}", "OT-{SEQ:0}", "OT-{SEQ:3"]
)
def test_invalid_patterns_are_rejected(pattern):
    with pytest.raises(ValidationError):
        validate_pattern(pattern)


@pytest.mark.django_db
def test_next_code_hands_out_consecutive_numbers():
    org = OrganisationFactory()
    codes = [next_code(org.id, ObjectType.WO, at=DAY) for _ in range(2)]
    assert codes == ["OT-2026-00001", "OT-2026-00002"]


@pytest.mark.django_db
def test_yearly_sequences_restart_in_january():
    org = OrganisationFactory()
    next_code(org.id, ObjectType.WO, at=date(2026, 12, 31))
    assert next_code(org.id, ObjectType.WO, at=date(2027, 1, 1)) == "OT-2027-00001"


@pytest.mark.django_db
def test_scoped_sequences_count_separately_from_each_other():
    org = OrganisationFactory()

    def item(fam: str, sfam: str) -> str:
        tokens = {"FAM": fam, "SFAM": sfam}
        return next_code(org.id, ObjectType.ITEM, scope_key=f"{fam}-{sfam}", tokens=tokens, at=DAY)

    assert [item("PNE", "VER"), item("PNE", "JNT"), item("PNE", "VER")] == [
        "PNE-VER-00001",
        "PNE-JNT-00001",
        "PNE-VER-00002",
    ]


@pytest.mark.django_db
def test_a_site_sequence_takes_precedence_over_the_organisation_one():
    org = OrganisationFactory()
    site = SiteFactory(organisation=org, code="SFX")
    NumberingSequence.objects.create(
        organisation=org,
        site=site,
        object_type=ObjectType.WR,
        pattern="DI-{SITE}-{SEQ:4}",
        reset_policy="NEVER",
    )
    assert next_code(org.id, ObjectType.WR, site=site, at=DAY) == "DI-SFX-0001"
    assert next_code(org.id, ObjectType.WR, at=DAY) == "DI-2026-00001"


@pytest.mark.django_db
def test_a_missing_sequence_is_a_business_error():
    org = OrganisationFactory()
    NumberingSequence.objects.filter(organisation=org, object_type=ObjectType.PO).delete()
    with pytest.raises(BusinessRuleError) as error:
        next_code(org.id, ObjectType.PO, at=DAY)
    assert error.value.code == "numbering_missing"


@pytest.mark.django_db(transaction=True)
def test_concurrent_calls_never_hand_out_the_same_code():
    org = OrganisationFactory()

    def take(_):
        try:
            return next_code(org.id, ObjectType.WO, at=DAY)
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=8) as pool:
        codes = list(pool.map(take, range(8)))

    assert len(set(codes)) == 8


@pytest.mark.django_db
def test_admin_changes_a_pattern_and_sees_the_new_preview(api_client, org, admin):
    sequence = NumberingSequence.objects.get(organisation=org, object_type=ObjectType.WO)
    api_client.force_authenticate(admin)

    url = f"{URL}{sequence.id}/"
    body = api_client.patch(url, {"pattern": "MNT-{YY}-{SEQ:4}"}, format="json").json()

    assert body["preview"].startswith("MNT-")
    assert body["preview"].endswith("-0001")


@pytest.mark.django_db
def test_an_invalid_pattern_is_rejected_with_its_reason(api_client, org, admin):
    sequence = NumberingSequence.objects.get(organisation=org, object_type=ObjectType.WO)
    api_client.force_authenticate(admin)
    url = f"{URL}{sequence.id}/"
    errors = api_client.patch(url, {"pattern": "OT-{YYYY}"}, format="json").json()["errors"]
    assert errors["pattern"] == ["Le modèle doit contenir exactement un compteur {SEQ:n}."]


@pytest.mark.django_db
def test_the_next_number_cannot_go_down(api_client, org, admin):
    next_code(org.id, ObjectType.WO, at=DAY)
    next_code(org.id, ObjectType.WO, at=DAY)
    sequence = NumberingSequence.objects.get(organisation=org, object_type=ObjectType.WO)
    api_client.force_authenticate(admin)
    url = f"{URL}{sequence.id}/"
    errors = api_client.patch(url, {"next_value": 1}, format="json").json()["errors"]
    assert errors["next_value"] == ["Le prochain numéro ne peut pas descendre sous 3."]


@pytest.mark.django_db
def test_a_technician_cannot_read_the_numbering(api_client, org, make_member):
    api_client.force_authenticate(make_member("technician", site=SiteFactory(organisation=org)))
    assert api_client.get(URL).status_code == 403
```

- [ ] **Step 2: Vérifier l'échec**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -q apps/core/tests/test_numbering.py`
Expected: FAIL, `ImportError: cannot import name 'NumberingSequence'`.

- [ ] **Step 3: Implémenter le modèle et le service**

Messages de `validate_pattern` : « Le modèle doit contenir exactement un compteur {SEQ:n}. » ; « Élément inconnu dans le modèle : {<jeton>}. » ; « La largeur du compteur va de 1 à 9 chiffres. » ; « Accolade non fermée dans le modèle. ». Jeton absent de `tokens` au moment du formatage → `BusinessRuleError(code="numbering_token_missing")` ; séquence absente → `BusinessRuleError("Aucune numérotation n'est définie pour ce type d'objet.", code="numbering_missing")`.

`next_code`, dans une transaction :

1. verrouiller (`select_for_update`) la séquence `(organisation, object_type, scope_key)` du site demandé, sinon celle de l'organisation (`site` vide) ;
2. si aucune et `scope_key` non vide : lire la séquence de base (`scope_key` vide) et créer la séquence de cette portée avec le même modèle et la même règle de remise à zéro (`get_or_create` dans un point de sauvegarde ; sur `IntegrityError`, relire avec verrou) ;
3. `at = at or timezone.localdate()` ; si la règle est `YEARLY` et `current_period != at.year`, le numéro vaut 1, sinon `next_value` ;
4. enregistrer `next_value = numéro + 1` et `current_period` par `QuerySet.update()` (pas de signal : la consommation d'un numéro ne remplit pas le journal d'audit) ;
5. renvoyer `format_code(...)`.

`audit.register(NumberingSequence, organisation="organisation_id", exclude=("current_period",))` : les changements faits depuis l'écran sont journalisés.

- [ ] **Step 4: Écrire l'API**

`PATCH` : `pattern` passé à `validate_pattern` (erreur de champ) ; `next_value` inférieur à la valeur actuelle → « Le prochain numéro ne peut pas descendre sous {actuel}. ». `preview` = `peek_code(sequence)` ; `object_label` = libellé du type. `ENUM_NAME_OVERRIDES` : `ObjectTypeEnum`, `ResetPolicyEnum`. Rôles système : `core.view_numberingsequence` et `core.change_numberingsequence` pour le responsable maintenance et le planificateur (« M » dans la matrice).

- [ ] **Step 5: Vérifier**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend sh -c "pytest -q && ruff format . && ruff check . && python manage.py makemigrations --check --dry-run && python manage.py spectacular --file schema.yml --validate --fail-on-warn"`
Expected: `151 passed`, `No changes detected`, aucun avertissement.

---

### Task 8: Tiers, contacts et jeu de démonstration (API)

**Files:**
- Create: `backend/apps/core/models/companies.py`, `backend/apps/core/services/companies.py`, `backend/apps/core/api/companies.py`, `backend/apps/core/tests/test_companies_api.py`
- Modify: `backend/apps/core/models/__init__.py`, `backend/apps/core/apps.py`, `backend/apps/core/system_roles.py`, `backend/apps/core/admin.py`, `backend/apps/core/seed.py`, `backend/apps/core/management/commands/seed_demo.py`, `backend/apps/core/tests/test_seed.py`, `backend/config/api_v1.py`, `backend/config/settings/base.py`, `backend/schema.yml`
- Create (généré): `backend/apps/core/migrations/0007_companies.py`

**Interfaces:**
- Consumes: `next_code`, `ObjectType.COMPANY` (tâche 7) ; `OrganisationScopedViewSet` ; `CountryField`, `CountryFieldMixin` (lot 1, E23).
- Produces:
  - `CompanyType(TextChoices)` : `MACHINE_BUILDER` « Constructeur de machines », `COMPONENT_MANUFACTURER` « Fabricant de composants », `DISTRIBUTOR` « Distributeur », `REPAIRER` « Réparateur », `SERVICE_PROVIDER` « Prestataire de services », `CARRIER` « Transporteur », `FORWARDER` « Transitaire ».
  - `CompanyStatus(TextChoices)` : `APPROVED` « Agréé », `UNDER_EVALUATION` « En évaluation », `BLOCKED` « Bloqué ». `ContactRole(TextChoices)` : `COMMERCIAL` « Commercial », `TECHNICAL` « Technique », `AFTER_SALES` « SAV », `ACCOUNTING` « Comptabilité », `OTHER` « Autre ». `Incoterm(TextChoices)` : les 11 Incoterms 2020 (`EXW`, `FCA`, `FAS`, `FOB`, `CFR`, `CIF`, `CPT`, `CIP`, `DAP`, `DPU`, `DDP`).
  - `Company(BaseModel, SoftDeleteModel)` : `organisation`, `code` (`CharField(30)`, unique parmi les vivants de l'organisation), `name` (`CharField(200)`), `types` (`ArrayField(CharField(30, choices=CompanyType))`), `tax_id` (`CharField(50)`), `country` (`CountryField`, défaut TN), `is_import` (bool, non modifiable, calculé par le service), `address`, `phone` (`CharField(30)`), `email`, `website`, `status` (défaut `UNDER_EVALUATION`), `status_reason` (texte), `payment_terms` (`CharField(100)`), `currency` (`CharField(3)`), `incoterm` (facultatif), `min_order_amount` et `shipping_fee` (`Decimal(14,3)`, nullables), `manufacturing_days`, `transport_days`, `customs_days` (`PositiveSmallIntegerField`, défaut 0), `total_lead_time_days` (`GeneratedField` = somme des trois, `db_persist=True`).
  - `CompanyContact(BaseModel)` : `company` (FK, `related_name="contacts"`), `full_name` (`CharField(150)`), `role`, `phone`, `mobile` (`CharField(30)`), `email`, `is_primary`. Au plus un contact principal par tiers (`UniqueConstraint(fields=["company"], condition=Q(is_primary=True))`).
  - `services.companies.create_company(*, organisation, data: dict) -> Company` (code `next_code(..., ObjectType.COMPANY)` si vide, devise de l'organisation par défaut, `is_import = country != organisation.country`) ; `update_company(company, data: dict) -> Company` (recalcule `is_import`) ; `change_status(company, status: str, *, reason: str = "") -> Company` ; `save_contact(contact: CompanyContact) -> CompanyContact` (retire le statut principal aux autres contacts avant d'enregistrer).
  - `/companies/` : CRUD (suppression logique), filtres `types` (contient la valeur), `status`, `country`, `is_import`, recherche `code, name, tax_id`, tri `code, name` ; actions `POST /companies/{id}/approve/`, `/start-evaluation/`, `/block/ {reason}` ; `history`. `CompanySerializer` = `id, code, name, types, tax_id, country, is_import, address, phone, email, website, status, status_reason, payment_terms, currency, incoterm, min_order_amount, shipping_fee, manufacturing_days, transport_days, customs_days, total_lead_time_days, created_at, updated_at` ; `status`, `status_reason`, `is_import`, `total_lead_time_days` et les dates en lecture ; `code` facultatif. `CompanyContactSerializer` = `id, full_name, role, phone, mobile, email, is_primary`.
  - `/companies/{company_pk}/contacts/` : CRUD (suppression physique). Lecture avec `core.view_company`, écriture avec `core.change_company` (rôle sur tous les sites).
  - Permissions : `core.{view,add,change,delete}_company`.

- [ ] **Step 1: Écrire les tests**

```python
import pytest

from apps.core.models import AuditLogEntry, Company, CompanyContact
from apps.core.tests.factories import OrganisationFactory

pytestmark = pytest.mark.django_db

URL = "/api/v1/companies/"
SCHULER = {"name": "Schuler Pressen GmbH", "types": ["MACHINE_BUILDER"], "country": "DE"}


def contacts_url(company_id) -> str:
    return f"{URL}{company_id}/contacts/"


@pytest.fixture
def buyer(api_client, make_member):
    user = make_member("buyer")
    api_client.force_authenticate(user)
    return user


def create(api_client, **overrides):
    return api_client.post(URL, {**SCHULER, **overrides}, format="json")


def test_a_company_without_code_receives_the_next_number(api_client, buyer):
    codes = [create(api_client, name=name).json()["code"] for name in ("A", "B")]
    assert codes == ["TI-00001", "TI-00002"]


def test_a_foreign_company_is_flagged_as_import(api_client, buyer):
    foreign = create(api_client).json()
    local = create(api_client, name="SKF Tunisie", country="TN").json()
    assert (foreign["is_import"], local["is_import"]) == (True, False)


def test_moving_a_company_abroad_updates_the_import_flag(api_client, buyer):
    local = create(api_client, name="SKF Tunisie", country="TN").json()
    moved = api_client.patch(f"{URL}{local['id']}/", {"country": "IT"}, format="json").json()
    assert moved["is_import"] is True


def test_the_total_lead_time_adds_manufacturing_transport_and_customs(api_client, buyer):
    body = create(api_client, manufacturing_days=60, transport_days=12, customs_days=7).json()
    assert body["total_lead_time_days"] == 79


def test_at_least_one_type_is_required(api_client, buyer):
    assert create(api_client, types=[]).json()["errors"]["types"] == ["Choisissez au moins un type."]


def test_companies_are_filtered_by_type(api_client, buyer):
    create(api_client)
    create(api_client, name="Hydraulique Sfax Services", types=["REPAIRER"], country="TN")
    names = [c["name"] for c in api_client.get(URL, {"types": "REPAIRER"}).json()["results"]]
    assert names == ["Hydraulique Sfax Services"]


def test_a_new_company_starts_under_evaluation_and_its_status_is_read_only(api_client, buyer):
    company = create(api_client).json()
    assert company["status"] == "UNDER_EVALUATION"
    patched = api_client.patch(f"{URL}{company['id']}/", {"status": "APPROVED"}, format="json").json()
    assert patched["status"] == "UNDER_EVALUATION"


def test_blocking_requires_a_reason(api_client, buyer):
    company = create(api_client).json()
    errors = api_client.post(f"{URL}{company['id']}/block/", {}, format="json").json()["errors"]
    assert errors["reason"] == ["Indiquez le motif du blocage."]


def test_blocking_keeps_the_reason_and_is_audited(api_client, buyer):
    company = create(api_client).json()

    url = f"{URL}{company['id']}/block/"
    body = api_client.post(url, {"reason": "Livraisons non conformes."}, format="json").json()

    assert (body["status"], body["status_reason"]) == ("BLOCKED", "Livraisons non conformes.")
    entry = AuditLogEntry.objects.filter(object_pk=company["id"], action="UPDATE").latest("timestamp")
    assert entry.changes["status"] == ["UNDER_EVALUATION", "BLOCKED"]
    assert entry.actor == buyer


def test_a_storekeeper_reads_companies_but_cannot_create_one(api_client, make_member):
    api_client.force_authenticate(make_member("storekeeper"))
    assert api_client.get(URL).status_code == 200
    assert create(api_client).status_code == 403


def test_companies_of_another_organisation_are_hidden(api_client, buyer):
    other = Company.objects.create(
        organisation=OrganisationFactory(), code="TI-00001", name="Ailleurs", types=["CARRIER"]
    )
    assert api_client.get(f"{URL}{other.id}/").status_code == 404
    assert api_client.get(contacts_url(other.id)).status_code == 404


def test_contacts_are_managed_under_their_company(api_client, buyer):
    company = create(api_client).json()
    contact = {"full_name": "Jürgen Weber", "role": "AFTER_SALES", "email": "sav@schuler.example"}

    assert api_client.post(contacts_url(company["id"]), contact, format="json").status_code == 201

    names = [c["full_name"] for c in api_client.get(contacts_url(company["id"])).json()["results"]]
    assert names == ["Jürgen Weber"]


def test_a_company_keeps_a_single_primary_contact(api_client, buyer):
    company = create(api_client).json()
    for name, role in (("Anis Gharbi", "COMMERCIAL"), ("Mehdi Sassi", "TECHNICAL")):
        body = {"full_name": name, "role": role, "is_primary": True}
        api_client.post(contacts_url(company["id"]), body, format="json")

    primaries = CompanyContact.objects.filter(company_id=company["id"], is_primary=True)

    assert list(primaries.values_list("full_name", flat=True)) == ["Mehdi Sassi"]
```

Ajouter à `apps/core/tests/test_seed.py` :

```python
from apps.core.models import Company, CostCenter


def test_seed_adds_cost_centers_and_fifteen_companies_with_contacts():
    call_command("seed_demo")

    org = Organisation.objects.get(code="DEMO")
    assert CostCenter.objects.filter(site__organisation=org).count() == 6
    companies = Company.objects.filter(organisation=org)
    assert companies.count() == 15
    assert all(company.contacts.filter(is_primary=True).exists() for company in companies)
    assert companies.filter(status="BLOCKED").exclude(status_reason="").count() == 1
    assert companies.filter(status="UNDER_EVALUATION").exists()
    assert companies.filter(is_import=True).exists()


def test_seeding_twice_creates_no_duplicate_company():
    call_command("seed_demo")
    call_command("seed_demo")
    assert Company.objects.filter(organisation__code="DEMO").count() == 15
```

- [ ] **Step 2: Vérifier l'échec**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -q apps/core/tests/test_companies_api.py apps/core/tests/test_seed.py`
Expected: FAIL, `ImportError: cannot import name 'Company'`.

- [ ] **Step 3: Créer les modèles et le service**

Modèles de l'interface, `makemigrations core -n companies`. `audit.register(Company, organisation="organisation_id", exclude=("total_lead_time_days",))`, `audit.register(CompanyContact, organisation="company.organisation_id")`. `change_status` : `BLOCKED` exige un motif (enregistré dans `status_reason`) ; `APPROVED` et `UNDER_EVALUATION` vident le motif ; enregistrement par `save()` (journalisé). `save_contact` retire le statut principal aux autres contacts par `QuerySet.update()` avant d'enregistrer le contact.

- [ ] **Step 4: Écrire l'API**

Messages exacts : « Choisissez au moins un type. » (types dédoublonnés) ; code fourni : `^[A-Z0-9][A-Z0-9_-]{0,29}$` après mise en majuscules, doublon « Un tiers avec ce code existe déjà. » ; blocage sans motif : `BlockSerializer` (`reason` obligatoire, non vide, message « Indiquez le motif du blocage. »). Filtre `types` : `types__contains=[valeur]`. `CompanyContactViewSet` enregistré sur le préfixe `r"companies/(?P<company_pk>[^/.]+)/contacts"` ; tiers absent, supprimé ou d'une autre organisation → 404 ; paramètre de chemin documenté (`extend_schema_view` + `OpenApiParameter("company_pk", OpenApiTypes.UUID, OpenApiParameter.PATH)`) pour que `--fail-on-warn` passe. `ENUM_NAME_OVERRIDES` : `CompanyTypeEnum`, `CompanyStatusEnum`, `ContactRoleEnum`, `IncotermEnum`.

Rôles système (01-architecture § 3.1, « Fournisseurs, conditions d'achat ») : acheteur `core.{view,add,change,delete}_company` ; responsable maintenance, planificateur et magasinier `core.view_company`.

- [ ] **Step 5: Compléter le jeu de démonstration**

`seed_core` appelle `ensure_reference_data(org)` puis crée, par code et sans écraser l'existant : sur chaque site, les centres de coût `CC-PROD` « Production », `CC-MAINT` « Maintenance », `CC-UTIL` « Utilités » ; puis les 15 tiers ci-dessous, retrouvés par leur raison sociale (création par `create_company`, donc codes `TI-00001` à `TI-00015`), chacun avec un contact principal (nom fictif, téléphone au format du pays, e-mail en `@<nom-court>.example`). Le message final de `seed_demo` mentionne les tiers.

| Raison sociale | Types | Pays | Statut | Délais (fabrication, transport, douane) |
|---|---|---|---|---|
| Schuler Pressen GmbH | MACHINE_BUILDER | DE | APPROVED | 90, 12, 7 |
| KUKA Deutschland GmbH | MACHINE_BUILDER | DE | APPROVED | 60, 12, 7 |
| Atlas Copco | MACHINE_BUILDER, SERVICE_PROVIDER | SE | APPROVED | 45, 14, 7 |
| Fanuc Europe | COMPONENT_MANUFACTURER | LU | APPROVED | 30, 10, 7 |
| Bosch Rexroth | COMPONENT_MANUFACTURER | DE | APPROVED | 30, 12, 7 |
| Siemens | COMPONENT_MANUFACTURER, DISTRIBUTOR | DE | APPROVED | 21, 12, 7 |
| SKF Tunisie | DISTRIBUTOR | TN | APPROVED | 0, 2, 0 |
| Festo Tunisie | DISTRIBUTOR | TN | APPROVED | 0, 2, 0 |
| Schneider Electric Tunisie | DISTRIBUTOR | TN | APPROVED | 0, 3, 0 |
| Lubrifiants du Centre | DISTRIBUTOR | TN | BLOCKED (« Livraisons non conformes répétées (3 en 2026). ») | 0, 2, 0 |
| Hydraulique Sfax Services | REPAIRER | TN | APPROVED | 5, 1, 0 |
| Usinage de Précision Monastir | REPAIRER | TN | UNDER_EVALUATION | 10, 1, 0 |
| Électro-Maintenance du Sahel | SERVICE_PROVIDER, REPAIRER | TN | UNDER_EVALUATION | 3, 1, 0 |
| Transports Ben Ammar | CARRIER | TN | APPROVED | 0, 2, 0 |
| Transit Méditerranée | FORWARDER | TN | APPROVED | 0, 1, 3 |

- [ ] **Step 6: Vérifier**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend sh -c "pytest -q && ruff format . && ruff check . && python manage.py makemigrations --check --dry-run && python manage.py spectacular --file schema.yml --validate --fail-on-warn"`
Expected: `166 passed`, `No changes detected`, aucun avertissement.

---

### Task 9: Frontend : briques partagées et types de l'API

**Files:**
- Create: `frontend/src/components/data-table/DataTable.tsx`, `frontend/src/components/data-table/DataTable.test.tsx`, `frontend/src/components/ConfirmDialog.tsx`, `frontend/src/components/form/Field.tsx`, `frontend/src/lib/auth/permissions.test.ts`
- Modify: `frontend/src/lib/api/schema.ts` (généré), `frontend/src/lib/auth/permissions.ts`, `frontend/src/router.tsx`, `frontend/src/components/layout/Sidebar.tsx`, `frontend/src/features/sites/SitesPage.tsx`, `frontend/src/features/sites/SiteFormDialog.tsx`, `frontend/src/features/sites/SitesPage.test.tsx`, `frontend/src/test/fixtures.ts`, `frontend/src/test/render.tsx`, `frontend/src/locales/{fr,en}/common.json`

**Interfaces:**
- Consumes: API des tâches 1 à 8 (`backend/schema.yml`).
- Produces:
  - `DataTable<T>({ columns: ColumnDef<T>[], data: T[] | undefined, isPending: boolean, emptyLabel: string, pagination?: { page: number, count: number, hasNext: boolean, hasPrevious: boolean, onPageChange(page: number): void } })` : en-têtes, lignes, ligne vide (« Chargement… » pendant le chargement, sinon `emptyLabel`), pied de pagination (« {{count}} au total », boutons « Page précédente » / « Page suivante »).
  - `ConfirmDialog({ open, onOpenChange, title, description?, confirmLabel, destructive?, onConfirm(): Promise<void> | void })` : bouton de confirmation désactivé pendant l'exécution.
  - `Field({ id, label, error?, children })` (déplacé de `SiteFormDialog`).
  - `hasOrgPerm(me, perm): boolean` (super-administrateur, ou `perm` dans `permissions["*"]`) et `useOrgPermission(perm)`.
  - `requirePermission(perm: string)` dans `router.tsx` : `beforeLoad` qui renvoie vers `/` sans la permission (remplace le garde écrit à la main de la route des sites).
  - `NavItem.to` : union des routes de l'application ; chaque tâche suivante y ajoute la sienne.
  - Fixtures de test : `page(results)`, `ADMIN_PERMISSIONS` (toutes les permissions `core` du lot), `meFixture.permissions = { "*": ADMIN_PERMISSIONS }`, `siteAdminFixture` (administrateur limité au site SFX : mêmes permissions, sous la clé `SITE_SFX`). `renderWithRouter` monte aussi `<Toaster />`, pour que les tests vérifient les messages.

- [ ] **Step 1: Régénérer les types de l'API**

Run: `cd frontend; npm run api:types; npm run typecheck`
Expected: `schema.ts` contient `"/api/v1/users/"` et `"/api/v1/companies/"` ; typage OK.

- [ ] **Step 2: Écrire les tests**

`src/components/data-table/DataTable.test.tsx` :

```tsx
import type { ColumnDef } from "@tanstack/react-table";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { DataTable } from "./DataTable";

type Row = { id: string; name: string };
const columns: ColumnDef<Row>[] = [{ accessorKey: "name", header: "Nom" }];
const rows: Row[] = [{ id: "1", name: "Presse PR-400" }];

describe("DataTable", () => {
  it("affiche une ligne par élément", () => {
    render(<DataTable columns={columns} data={rows} isPending={false} emptyLabel="Rien." />);
    expect(screen.getByRole("cell", { name: "Presse PR-400" })).toBeInTheDocument();
  });

  it("affiche le libellé vide", () => {
    render(<DataTable columns={columns} data={[]} isPending={false} emptyLabel="Rien." />);
    expect(screen.getByText("Rien.")).toBeInTheDocument();
  });

  it("demande la page suivante", async () => {
    const onPageChange = vi.fn();
    render(
      <DataTable
        columns={columns}
        data={rows}
        isPending={false}
        emptyLabel="Rien."
        pagination={{ page: 1, count: 30, hasNext: true, hasPrevious: false, onPageChange }}
      />,
    );

    await userEvent.click(screen.getByRole("button", { name: "Page suivante" }));

    expect(onPageChange).toHaveBeenCalledWith(2);
  });
});
```

`src/lib/auth/permissions.test.ts` :

```ts
import { describe, expect, it } from "vitest";
import { meFixture, siteAdminFixture } from "@/test/fixtures";
import { hasOrgPerm, hasPerm } from "./permissions";

describe("permissions de l'organisation", () => {
  it("exigent un rôle valable sur tous les sites", () => {
    expect(hasOrgPerm(meFixture, "core.add_user")).toBe(true);
    expect(hasOrgPerm(siteAdminFixture, "core.add_user")).toBe(false);
    expect(hasPerm(siteAdminFixture, "core.add_user")).toBe(true);
  });
});
```

Dans `SitesPage.test.tsx` (importer `within`, et `page` et `siteAdminFixture` depuis les fixtures ; retirer le `page` local) :

```tsx
it("supprime un site après confirmation", async () => {
  let deleted = false;
  server.use(
    http.get("*/api/v1/sites/", () => HttpResponse.json(page([sfx]))),
    http.delete("*/api/v1/sites/:id/", () => {
      deleted = true;
      return new HttpResponse(null, { status: 204 });
    }),
  );
  const { user } = renderWithRouter("/administration/sites");

  await user.click(await screen.findByRole("button", { name: "Supprimer" }));
  await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Supprimer" }));

  await waitFor(() => expect(deleted).toBe(true));
});
```

Et, dans le même fichier (corrige le point mineur reporté du lot 1) :

```tsx
it("masque « Nouveau site » à un administrateur limité à un site", async () => {
  server.use(
    http.get("*/api/v1/me/", () => HttpResponse.json(siteAdminFixture)),
    http.get("*/api/v1/sites/", () => HttpResponse.json(page([sfx]))),
  );
  renderWithRouter("/administration/sites");
  expect(await screen.findByText("Usine de Sfax")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Nouveau site" })).not.toBeInTheDocument();
});
```

- [ ] **Step 3: Vérifier l'échec**

Run: `cd frontend; npx vitest run src/components src/lib/auth src/features/sites`
Expected: FAIL : `./DataTable` introuvable, `hasOrgPerm` absent ; le test de suppression échoue (`window.confirm` au lieu d'une boîte de dialogue) ; « Nouveau site » reste visible pour l'administrateur limité à un site.

- [ ] **Step 4: Implémenter**

`DataTable` reprend le tableau et la pagination de `SitesPage` (avec le commentaire et la désactivation ESLint `react-hooks/incompatible-library` déjà justifiés au lot 1). `SitesPage` utilise `DataTable` et `ConfirmDialog` (titre « Supprimer le site {{code}} ? », description « Il restera dans l'historique. », bouton « Supprimer ») ; `SiteFormDialog` importe `Field` ; « Nouveau site » n'apparaît qu'avec `hasOrgPerm(me, "core.add_site")` (l'API exige déjà un rôle sur tous les sites). Routeur : `requirePermission("core.change_site")` sur la route des sites. Nouvelles clés i18n (fr et en) pour les textes ci-dessus.

- [ ] **Step 5: Vérifier**

Run: `cd frontend; npm test; npm run lint; npm run typecheck`
Expected: `40 passed` (34 + 6), lint et typage OK.

---

### Task 10: Frontend : utilisateurs, rôles par site et mot de passe

**Files:**
- Create: `frontend/src/features/users/{api.ts,schema.ts,UsersPage.tsx,UserFormDialog.tsx,MembershipsEditor.tsx,UsersPage.test.tsx}`, `frontend/src/features/auth/{ForgotPasswordPage.tsx,ResetPasswordPage.tsx,ChangePasswordDialog.tsx,passwords.test.tsx}`
- Modify: `frontend/src/router.tsx`, `frontend/src/components/layout/{Sidebar,Topbar}.tsx`, `frontend/src/features/auth/LoginPage.tsx`, `frontend/src/locales/{fr,en}/common.json`

**Interfaces:**
- Consumes: `DataTable`, `ConfirmDialog`, `Field`, `NativeSelect`, `hasOrgPerm`, `requirePermission`, fixtures (tâche 9) ; API des tâches 3 et 4.
- Produces:
  - Route `/administration/users` (garde `core.view_user`), entrée « Utilisateurs » de la section Administration (icône `Users`).
  - Routes publiques, filles de la racine (hors zone connectée) : `/password-reset` et `/password-reset/confirm` (paramètres de recherche `uid`, `token`).
  - Hooks `useUsers({ page, search })`, `useSaveUser()`, `useUserAction()` (`deactivate`, `reactivate`, `send-password-reset`), `useRoleOptions()` (`GET /roles/?page_size=200`), `useGrantRole()`, `useRevokeRole()`.

Textes vérifiés par les tests (fr) : titre « Utilisateurs », bouton « Nouvel utilisateur », champs « Adresse e-mail », « Prénom », « Nom », « Langue », « Site par défaut » ; message « Utilisateur créé. Une invitation lui a été envoyée. » ; boutons de ligne « Modifier », « Désactiver » / « Réactiver », « Lien de réinitialisation » ; confirmation « Désactiver {{name}} ? » avec bouton « Désactiver » ; rôles affichés « Technicien (SFX) » ou « Administrateur (tous les sites) » ; section « Accès » du formulaire de modification : listes « Site de l'accès » (« Tous les sites » + sites de `me.sites`) et « Rôle de l'accès », bouton « Ajouter l'accès », bouton de retrait « Retirer l'accès {{role}} — {{site}} ». Page de connexion : lien « Mot de passe oublié ? ». Page `/password-reset` : « Mot de passe oublié », champ « Adresse e-mail », bouton « Envoyer le lien », message « Si un compte existe pour cette adresse, un e-mail vient de lui être envoyé. ». Page `/password-reset/confirm` : champs « Nouveau mot de passe » et « Confirmation », bouton « Enregistrer le mot de passe », erreur « Les deux mots de passe ne correspondent pas. », succès → `/login` avec le message « Mot de passe enregistré. Vous pouvez vous connecter. ». Menu utilisateur : « Changer mon mot de passe » (boîte avec « Mot de passe actuel », « Nouveau mot de passe », « Confirmation », bouton « Enregistrer », message « Mot de passe modifié. »).

- [ ] **Step 1: Écrire les tests**

`src/features/users/UsersPage.test.tsx` :

```tsx
import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, siteAdminFixture, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import type { RoleOption, User } from "./api";

const ROLE_TECH = "0193a1b2-0000-7000-8000-0000000000c1";
const amine: User = {
  id: "0193a1b2-0000-7000-8000-0000000000d1",
  email: "amine@demo.gmao",
  first_name: "Amine",
  last_name: "Mansour",
  full_name: "Amine Mansour",
  language: "fr",
  default_site: SITE_SFX,
  is_active: true,
  last_login: null,
  date_joined: "2026-11-07T08:00:00Z",
  memberships: [
    {
      id: "0193a1b2-0000-7000-8000-0000000000e1",
      site: { id: SITE_SFX, code: "SFX", name: "Usine de Sfax" },
      role: { id: ROLE_TECH, code: "technician", name: "Technicien" },
    },
  ],
};
const technicianRole: RoleOption = {
  id: ROLE_TECH,
  code: "technician",
  name: "Technicien",
  is_system: true,
  permissions: ["core.view_site"],
  members_count: 1,
};

describe("administration des utilisateurs", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/users/", () => HttpResponse.json(page([amine]))),
      http.get("*/api/v1/roles/", () => HttpResponse.json(page([technicianRole]))),
    );
  });

  it("liste les utilisateurs avec leurs rôles par site", async () => {
    renderWithRouter("/administration/users");
    expect(await screen.findByRole("cell", { name: "Amine Mansour" })).toBeInTheDocument();
    expect(screen.getByText("Technicien (SFX)")).toBeInTheDocument();
  });

  it("invite un nouvel utilisateur", async () => {
    let sent: unknown;
    server.use(
      http.post("*/api/v1/users/", async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json(amine, { status: 201 });
      }),
    );
    const { user } = renderWithRouter("/administration/users");

    await user.click(await screen.findByRole("button", { name: "Nouvel utilisateur" }));
    await user.type(screen.getByLabelText("Adresse e-mail"), "sami@demo.gmao");
    await user.type(screen.getByLabelText("Prénom"), "Sami");
    await user.type(screen.getByLabelText("Nom"), "Feki");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    await waitFor(() =>
      expect(sent).toMatchObject({ email: "sami@demo.gmao", first_name: "Sami", last_name: "Feki" }),
    );
    expect(
      await screen.findByText("Utilisateur créé. Une invitation lui a été envoyée."),
    ).toBeInTheDocument();
  });

  it("désactive un utilisateur après confirmation", async () => {
    let called = false;
    server.use(
      http.post("*/api/v1/users/:id/deactivate/", () => {
        called = true;
        return HttpResponse.json({ ...amine, is_active: false });
      }),
    );
    const { user } = renderWithRouter("/administration/users");

    await user.click(await screen.findByRole("button", { name: "Désactiver" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Désactiver" }));

    await waitFor(() => expect(called).toBe(true));
  });

  it("attribue un rôle sur un site", async () => {
    let sent: unknown;
    server.use(
      http.post("*/api/v1/site-memberships/", async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json({ id: "0193a1b2-0000-7000-8000-0000000000e2", ...(sent as object) }, { status: 201 });
      }),
    );
    const { user } = renderWithRouter("/administration/users");

    await user.click(await screen.findByRole("button", { name: "Modifier" }));
    await user.selectOptions(screen.getByLabelText("Site de l'accès"), SITE_SFX);
    await user.selectOptions(screen.getByLabelText("Rôle de l'accès"), ROLE_TECH);
    await user.click(screen.getByRole("button", { name: "Ajouter l'accès" }));

    await waitFor(() => expect(sent).toEqual({ user: amine.id, site: SITE_SFX, role: ROLE_TECH }));
  });

  it("masque la création à un administrateur limité à un site", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(siteAdminFixture)));
    renderWithRouter("/administration/users");
    expect(await screen.findByRole("cell", { name: "Amine Mansour" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Nouvel utilisateur" })).not.toBeInTheDocument();
  });
});
```

`src/features/auth/passwords.test.tsx` :

```tsx
import { screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const NEW = "Maintenance-2026!";

function capture(path: string, response: Response = new HttpResponse(null, { status: 204 })) {
  const calls: unknown[] = [];
  server.use(
    http.post(`*/api/v1/${path}`, async ({ request }) => {
      calls.push(await request.json());
      return response.clone();
    }),
  );
  return calls;
}

describe("mot de passe", () => {
  beforeEach(() => {
    tokenStore.set(null);
    server.use(http.post("*/api/v1/auth/refresh/", () => HttpResponse.json({}, { status: 401 })));
  });

  it("demande un lien depuis la page de connexion", async () => {
    const calls = capture("auth/password/reset/");
    const { user } = renderWithRouter("/login");

    await user.click(await screen.findByRole("link", { name: "Mot de passe oublié ?" }));
    await user.type(await screen.findByLabelText("Adresse e-mail"), "amine@demo.gmao");
    await user.click(screen.getByRole("button", { name: "Envoyer le lien" }));

    expect(
      await screen.findByText("Si un compte existe pour cette adresse, un e-mail vient de lui être envoyé."),
    ).toBeInTheDocument();
    expect(calls).toEqual([{ email: "amine@demo.gmao" }]);
  });

  it("enregistre le nouveau mot de passe depuis le lien", async () => {
    const calls = capture("auth/password/reset/confirm/");
    const { user, router } = renderWithRouter("/password-reset/confirm?uid=MQ&token=abc-123");

    await user.type(await screen.findByLabelText("Nouveau mot de passe"), NEW);
    await user.type(screen.getByLabelText("Confirmation"), NEW);
    await user.click(screen.getByRole("button", { name: "Enregistrer le mot de passe" }));

    await waitFor(() => expect(router.state.location.pathname).toBe("/login"));
    expect(calls).toEqual([{ uid: "MQ", token: "abc-123", new_password: NEW }]);
  });

  it("refuse deux saisies différentes", async () => {
    const { user } = renderWithRouter("/password-reset/confirm?uid=MQ&token=abc-123");

    await user.type(await screen.findByLabelText("Nouveau mot de passe"), NEW);
    await user.type(screen.getByLabelText("Confirmation"), "Autre-chose-2026!");
    await user.click(screen.getByRole("button", { name: "Enregistrer le mot de passe" }));

    expect(await screen.findByText("Les deux mots de passe ne correspondent pas.")).toBeInTheDocument();
  });

  it("explique qu'un lien expiré n'est plus valable", async () => {
    const detail = "Ce lien n'est plus valide. Demandez-en un nouveau.";
    capture(
      "auth/password/reset/confirm/",
      HttpResponse.json({ type: "business_rule", code: "invalid_token", detail, errors: {} }, { status: 400 }),
    );
    const { user } = renderWithRouter("/password-reset/confirm?uid=MQ&token=perime");

    await user.type(await screen.findByLabelText("Nouveau mot de passe"), NEW);
    await user.type(screen.getByLabelText("Confirmation"), NEW);
    await user.click(screen.getByRole("button", { name: "Enregistrer le mot de passe" }));

    expect(await screen.findByText(detail)).toBeInTheDocument();
  });

  it("change son mot de passe depuis le menu utilisateur", async () => {
    tokenStore.set("token");
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)));
    const calls = capture("auth/password/change/");
    const { user } = renderWithRouter("/");

    await user.click(await screen.findByRole("button", { name: "Nadia Ben Salah" }));
    await user.click(await screen.findByRole("menuitem", { name: "Changer mon mot de passe" }));
    await user.type(await screen.findByLabelText("Mot de passe actuel"), "Demo-2026!");
    await user.type(screen.getByLabelText("Nouveau mot de passe"), NEW);
    await user.type(screen.getByLabelText("Confirmation"), NEW);
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => expect(calls).toEqual([{ current_password: "Demo-2026!", new_password: NEW }]));
  });
});
```

- [ ] **Step 2: Vérifier l'échec**

Run: `cd frontend; npx vitest run src/features/users src/features/auth`
Expected: FAIL : `./api` introuvable dans `UsersPage.test.tsx` ; lien « Mot de passe oublié ? » absent.

- [ ] **Step 3: Implémenter les pages et les hooks**

`User` et `RoleOption` sont les types générés (`components["schemas"]["User"]`, `["Role"]`), réexportés par `features/users/api.ts`. « Nouvel utilisateur », « Désactiver » et « Réactiver » n'apparaissent qu'avec `hasOrgPerm` (`core.add_user`, `core.change_user`) ; la section « Accès » n'apparaît qu'en modification (l'utilisateur doit exister) et exige `core.add_sitemembership` sur tous les sites. Les erreurs de l'API passent par `applyFieldErrors` ; une erreur de règle (`last_admin`, `cannot_deactivate_self`) s'affiche en message d'erreur (`toast.error(detail)`). Le formulaire de nouveau mot de passe valide la confirmation avec Zod (`refine` sur `confirmation`).

- [ ] **Step 4: Vérifier**

Run: `cd frontend; npm test; npm run lint; npm run typecheck`
Expected: `50 passed` (40 + 10), lint et typage OK.

---

### Task 11: Frontend : rôles et matrice des permissions

**Files:**
- Create: `frontend/src/features/roles/{api.ts,RolesPage.tsx,RolePage.tsx,PermissionMatrix.tsx,RoleFormDialog.tsx,roles.test.tsx}`
- Modify: `frontend/src/router.tsx`, `frontend/src/components/layout/Sidebar.tsx`, `frontend/src/locales/{fr,en}/common.json`

**Interfaces:**
- Consumes: `DataTable`, `ConfirmDialog`, `Field`, `hasOrgPerm`, `requirePermission` (tâche 9) ; API de la tâche 5.
- Produces:
  - Routes `/administration/roles` et `/administration/roles/$roleId` (garde `core.view_role`), entrée « Rôles » (icône `ShieldCheck`).
  - `PermissionMatrix({ catalog, value: string[], readOnly: boolean, onChange(codes: string[]): void })` : un bloc par module (`app_name`), une ligne par modèle (`name`), colonnes « Consulter », « Créer », « Modifier », « Supprimer » ; les permissions propres (autre `action`) s'ajoutent en cases libellées par leur `name` au bout de la ligne. Chaque case a pour nom accessible `"{{action}} — {{model}}"` (ex. « Consulter — sites »).
  - Hooks `useRoles()`, `useRole(id)`, `usePermissionCatalog()`, `useSaveRole()`, `useDuplicateRole()`, `useDeleteRole()`.

Textes vérifiés par les tests (fr) : titre « Rôles », badge « Système », boutons « Nouveau rôle », « Dupliquer », « Enregistrer », « Supprimer » ; boîte « Dupliquer le rôle » avec « Code », « Nom » et bouton « Dupliquer ».

- [ ] **Step 1: Écrire les tests**

```tsx
import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import type { PermissionCatalog, Role } from "./api";

const ROLE_TECH = "0193a1b2-0000-7000-8000-0000000000c1";
const ROLE_CUSTOM = "0193a1b2-0000-7000-8000-0000000000c2";
const ROLE_COPY = "0193a1b2-0000-7000-8000-0000000000c3";
const actions = ["view", "add", "change", "delete"] as const;
const catalog: PermissionCatalog = [
  {
    app_label: "core",
    app_name: "Socle",
    models: [
      {
        model: "site",
        name: "sites",
        permissions: actions.map((action) => ({ code: `core.${action}_site`, action, name: `Can ${action} site` })),
      },
    ],
  },
];
const technician: Role = {
  id: ROLE_TECH, code: "technician", name: "Technicien", is_system: true, permissions: ["core.view_site"], members_count: 3,
};
const controller: Role = {
  id: ROLE_CUSTOM, code: "controleur", name: "Contrôleur", is_system: false, permissions: ["core.view_site"], members_count: 0,
};
const byId: Record<string, Role> = { [ROLE_TECH]: technician, [ROLE_CUSTOM]: controller };

describe("rôles", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/roles/", () => HttpResponse.json(page([controller, technician]))),
      http.get("*/api/v1/roles/:id/", ({ params }) => HttpResponse.json(byId[params.id as string])),
      http.get("*/api/v1/permissions/", () => HttpResponse.json(catalog)),
    );
  });

  it("distingue les rôles système", async () => {
    renderWithRouter("/administration/roles");
    const row = (await screen.findByRole("cell", { name: "Technicien" })).closest("tr")!;
    expect(within(row).getByText("Système")).toBeInTheDocument();
  });

  it("présente la matrice d'un rôle système en lecture seule", async () => {
    renderWithRouter(`/administration/roles/${ROLE_TECH}`);
    const view = await screen.findByRole("checkbox", { name: "Consulter — sites" });
    expect(view).toBeChecked();
    expect(view).toBeDisabled();
  });

  it("enregistre les permissions cochées d'un rôle personnalisé", async () => {
    let sent: { permissions: string[] } | undefined;
    server.use(
      http.patch("*/api/v1/roles/:id/", async ({ request }) => {
        sent = (await request.json()) as { permissions: string[] };
        return HttpResponse.json({ ...controller, ...sent });
      }),
    );
    const { user } = renderWithRouter(`/administration/roles/${ROLE_CUSTOM}`);

    await user.click(await screen.findByRole("checkbox", { name: "Créer — sites" }));
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => expect(sent?.permissions.sort()).toEqual(["core.add_site", "core.view_site"]));
  });

  it("duplique un rôle système puis ouvre la copie", async () => {
    let sent: unknown;
    const copy: Role = { ...technician, id: ROLE_COPY, code: "technicien_plus", name: "Technicien +", is_system: false };
    byId[ROLE_COPY] = copy;
    server.use(
      http.post("*/api/v1/roles/:id/duplicate/", async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json(copy, { status: 201 });
      }),
    );
    const { user, router } = renderWithRouter(`/administration/roles/${ROLE_TECH}`);

    await user.click(await screen.findByRole("button", { name: "Dupliquer" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Code"), "technicien_plus");
    await user.type(within(dialog).getByLabelText("Nom"), "Technicien +");
    await user.click(within(dialog).getByRole("button", { name: "Dupliquer" }));

    await waitFor(() => expect(router.state.location.pathname).toBe(`/administration/roles/${ROLE_COPY}`));
    expect(sent).toEqual({ code: "technicien_plus", name: "Technicien +" });
  });
});
```

- [ ] **Step 2: Vérifier l'échec**

Run: `cd frontend; npx vitest run src/features/roles`
Expected: FAIL, `./api` introuvable.

- [ ] **Step 3: Implémenter**

`PermissionCatalog = components["schemas"]["PermissionCatalogModule"][]` (documenté à la tâche 5) ; `Role = components["schemas"]["Role"]`. « Nouveau rôle » ouvre `RoleFormDialog` (code, nom), crée le rôle sans permission puis ouvre sa page. Sur un rôle système, la matrice est en lecture seule, « Enregistrer » et « Supprimer » sont absents ; « Dupliquer » exige `core.add_role` sur tous les sites. Suppression par `ConfirmDialog` ; l'erreur `role_in_use` s'affiche en message d'erreur.

- [ ] **Step 4: Vérifier**

Run: `cd frontend; npm test; npm run lint; npm run typecheck`
Expected: `54 passed`, lint et typage OK.

---

### Task 12: Frontend : listes de valeurs, unités et centres de coût

**Files:**
- Create: `frontend/src/features/reference/lookups/{api.ts,LookupsPage.tsx,LookupFormDialog.tsx}`, `frontend/src/features/reference/units/{api.ts,UnitsPage.tsx,UnitFormDialog.tsx}`, `frontend/src/features/reference/cost-centers/{api.ts,CostCentersPage.tsx,CostCenterFormDialog.tsx}`, `frontend/src/features/reference/reference.test.tsx`
- Modify: `frontend/src/lib/current-site.ts` (exporter `setCurrentSite`), `frontend/src/router.tsx`, `frontend/src/components/layout/Sidebar.tsx`, `frontend/src/locales/{fr,en}/common.json`

**Interfaces:**
- Consumes: briques de la tâche 9 ; `useCurrentSite` (lot 1) ; API de la tâche 6.
- Produces:
  - Routes et entrées d'administration : `/administration/lookups` « Listes de valeurs » (garde `core.change_lookupvalue`, icône `ListTree`), `/administration/units` « Unités » (garde `core.change_unitofmeasure`, icône `Ruler`), `/administration/cost-centers` « Centres de coût » (garde `core.view_costcenter`, icône `Landmark`). Les gardes des deux premières portent sur `change` : tous les rôles lisent ces référentiels, mais seuls ceux qui les modifient voient les écrans.
  - `setCurrentSite(id: string | null): void` exporté par `lib/current-site.ts`.

Textes vérifiés par les tests (fr) : « Listes de valeurs », liste « Liste » (domaines de `/lookups/domains/`, premier domaine choisi par défaut), « Nouvelle valeur », champs « Code », « Libellé (français) », « Libellé (anglais) », « Catégorie système » (catégories du domaine, plus « Aucune »), « Rang », « Couleur », « Active » ; « Unités », « Nouvelle unité », champs « Code », « Libellé », « Nature » (libellés de `QuantityKind`) ; « Centres de coût », « Nouveau centre de coût », champs « Site », « Code », « Nom », « Actif ».

- [ ] **Step 1: Écrire les tests**

```tsx
import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import type { Me } from "@/lib/auth/session";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page, SITE_SFX, SITE_SOU } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const domains = [
  { code: "wo_type", label: "Types d'OT", categories: [{ code: "CORRECTIVE", label: "Correctif" }] },
  { code: "priority", label: "Priorités", categories: [{ code: "P1", label: "Priorité 1" }] },
];
const urgent = {
  id: "0193a1b2-0000-7000-8000-0000000000f1",
  domain: "priority",
  code: "P1",
  label_fr: "Urgente",
  label_en: "Urgent",
  system_category: "P1",
  rank: 10,
  color: "#dc2626",
  is_active: true,
  created_at: "2026-11-08T08:00:00Z",
  updated_at: "2026-11-08T08:00:00Z",
};

function capturePost(path: string) {
  const calls: unknown[] = [];
  server.use(
    http.post(`*/api/v1/${path}`, async ({ request }) => {
      const body = (await request.json()) as object;
      calls.push(body);
      return HttpResponse.json({ ...urgent, ...body }, { status: 201 });
    }),
  );
  return calls;
}

describe("référentiels", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/lookups/domains/", () => HttpResponse.json(domains)),
      http.get("*/api/v1/lookups/", ({ request }) => {
        const domain = new URL(request.url).searchParams.get("domain");
        return HttpResponse.json(page(domain === "priority" ? [urgent] : []));
      }),
      http.get("*/api/v1/units/", () => HttpResponse.json(page([]))),
    );
  });

  afterEach(() => setCurrentSite(null));

  it("affiche les valeurs de la liste choisie", async () => {
    const { user } = renderWithRouter("/administration/lookups");
    await user.selectOptions(await screen.findByLabelText("Liste"), "priority");
    expect(await screen.findByRole("cell", { name: "Urgente" })).toBeInTheDocument();
  });

  it("crée une valeur dans la liste affichée", async () => {
    const calls = capturePost("lookups/");
    const { user } = renderWithRouter("/administration/lookups");

    await user.selectOptions(await screen.findByLabelText("Liste"), "priority");
    await user.click(screen.getByRole("button", { name: "Nouvelle valeur" }));
    await user.type(screen.getByLabelText("Code"), "P6");
    await user.type(screen.getByLabelText("Libellé (français)"), "Très basse");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => expect(calls[0]).toMatchObject({ domain: "priority", code: "P6", label_fr: "Très basse" }));
  });

  it("crée une unité", async () => {
    const calls = capturePost("units/");
    const { user } = renderWithRouter("/administration/units");

    await user.click(await screen.findByRole("button", { name: "Nouvelle unité" }));
    await user.type(screen.getByLabelText("Code"), "t");
    await user.type(screen.getByLabelText("Libellé"), "Tonne");
    await user.selectOptions(screen.getByLabelText("Nature"), "MASS");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => expect(calls[0]).toMatchObject({ code: "t", label: "Tonne", quantity_kind: "MASS" }));
  });

  it("filtre les centres de coût sur le site choisi dans la barre du haut", async () => {
    const sites: (string | null)[] = [];
    server.use(
      http.get("*/api/v1/cost-centers/", ({ request }) => {
        sites.push(new URL(request.url).searchParams.get("site"));
        return HttpResponse.json(page([]));
      }),
    );
    setCurrentSite(SITE_SFX);

    renderWithRouter("/administration/cost-centers");

    await waitFor(() => expect(sites).toContain(SITE_SFX));
  });

  it("ne propose que les sites où l'utilisateur peut créer un centre de coût", async () => {
    const manager: Me = {
      ...meFixture,
      permissions: {
        [SITE_SFX]: ["core.view_costcenter", "core.add_costcenter"],
        [SITE_SOU]: ["core.view_costcenter"],
      },
    };
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(manager)),
      http.get("*/api/v1/cost-centers/", () => HttpResponse.json(page([]))),
    );
    const { user } = renderWithRouter("/administration/cost-centers");

    await user.click(await screen.findByRole("button", { name: "Nouveau centre de coût" }));
    const options = within(screen.getByLabelText("Site")).getAllByRole("option");

    expect(options.map((option) => option.textContent)).toEqual(["SFX — Usine de Sfax"]);
  });
});
```

- [ ] **Step 2: Vérifier l'échec**

Run: `cd frontend; npx vitest run src/features/reference`
Expected: FAIL, `setCurrentSite` n'est pas exporté.

- [ ] **Step 3: Implémenter**

Chaque page suit le modèle de `SitesPage` : `DataTable`, formulaire en boîte de dialogue (React Hook Form + Zod, erreurs de l'API sous les champs), suppression par `ConfirmDialog`. Valeurs de liste : la catégorie système et le domaine ne se modifient pas après création ; une pastille montre la couleur ; l'erreur `system_lookup` s'affiche en message d'erreur. Centres de coût : `GET /cost-centers/?site=<site courant>` quand un site est choisi, sinon tous les sites autorisés ; le formulaire propose les sites de `me.sites` où `hasPerm(me, "core.add_costcenter", site.id)`. Boutons de création et de modification selon `hasOrgPerm` (listes, unités) ou `hasPerm` (centres de coût).

- [ ] **Step 4: Vérifier**

Run: `cd frontend; npm test; npm run lint; npm run typecheck`
Expected: `59 passed`, lint et typage OK.

---

### Task 13: Frontend : organisation et numérotation

**Files:**
- Create: `frontend/src/features/reference/organisation/{api.ts,OrganisationPage.tsx}`, `frontend/src/features/reference/numbering/{api.ts,NumberingPage.tsx,SequenceFormDialog.tsx}`, `frontend/src/features/reference/organisation-numbering.test.tsx`
- Modify: `frontend/src/router.tsx`, `frontend/src/components/layout/Sidebar.tsx`, `frontend/src/locales/{fr,en}/common.json`

**Interfaces:**
- Consumes: briques de la tâche 9 ; API des tâches 2 et 7.
- Produces: routes et entrées `/administration/organisation` « Organisation » (garde `core.view_organisation`, icône `Factory`, en tête de la section Administration) et `/administration/numbering` « Numérotation » (garde `core.view_numberingsequence`, icône `Hash`).

Textes vérifiés par les tests (fr) : « Organisation », champs « Nom », « Devise », « Fuseau horaire », « Langue par défaut », bouton « Enregistrer » ; « Numérotation », colonnes « Objet », « Modèle », « Remise à zéro », « Prochain numéro », « Aperçu », bouton de ligne « Modifier », formulaire « Modèle » (aide : « Éléments : {YYYY}, {YY}, {SITE}, {SEQ:n}, {FAM}, {SFAM}. »), « Remise à zéro » (« Jamais », « Chaque année »), « Prochain numéro ».

- [ ] **Step 1: Écrire les tests**

```tsx
import { screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, siteAdminFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const organisation = {
  id: "0193a1b2-0000-7000-8000-0000000000bb",
  code: "DEMO",
  name: "Équipementier Démo SA",
  country: "TN",
  currency: "TND",
  timezone: "Africa/Tunis",
  default_language: "fr",
};
const wo = {
  id: "0193a1b2-0000-7000-8000-000000000101",
  object_type: "WO",
  object_label: "Ordre de travail",
  site: null,
  scope_key: "",
  pattern: "OT-{YYYY}-{SEQ:5}",
  reset_policy: "YEARLY",
  next_value: 1,
  preview: "OT-2026-00001",
};

describe("organisation et numérotation", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/organisation/", () => HttpResponse.json(organisation)),
    );
  });

  it("enregistre la devise et le fuseau de l'organisation", async () => {
    let sent: unknown;
    server.use(
      http.patch("*/api/v1/organisation/", async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json({ ...organisation, ...(sent as object) });
      }),
    );
    const { user } = renderWithRouter("/administration/organisation");

    const currency = await screen.findByLabelText("Devise");
    await user.clear(currency);
    await user.type(currency, "EUR");
    await user.clear(screen.getByLabelText("Fuseau horaire"));
    await user.type(screen.getByLabelText("Fuseau horaire"), "Europe/Paris");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => expect(sent).toMatchObject({ currency: "EUR", timezone: "Europe/Paris" }));
  });

  it("présente les paramètres en lecture seule sans droit de modification", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(siteAdminFixture)));
    renderWithRouter("/administration/organisation");
    expect(await screen.findByLabelText("Devise")).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Enregistrer" })).not.toBeInTheDocument();
  });

  it("modifie un modèle de numérotation et affiche le nouvel aperçu", async () => {
    let current = wo;
    let sent: unknown;
    server.use(
      http.get("*/api/v1/numbering-sequences/", () => HttpResponse.json(page([current]))),
      http.patch("*/api/v1/numbering-sequences/:id/", async ({ request }) => {
        sent = await request.json();
        current = { ...current, ...(sent as object), preview: "MNT-26-0001" };
        return HttpResponse.json(current);
      }),
    );
    const { user } = renderWithRouter("/administration/numbering");

    expect(await screen.findByRole("cell", { name: "OT-2026-00001" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Modifier" }));
    const pattern = screen.getByLabelText("Modèle");
    await user.clear(pattern);
    await user.click(pattern);
    await user.paste("MNT-{YY}-{SEQ:4}");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    expect(await screen.findByRole("cell", { name: "MNT-26-0001" })).toBeInTheDocument();
    expect(sent).toMatchObject({ pattern: "MNT-{YY}-{SEQ:4}" });
  });

  it("affiche sous le champ l'erreur de modèle renvoyée par l'API", async () => {
    const message = "Le modèle doit contenir exactement un compteur {SEQ:n}.";
    server.use(
      http.get("*/api/v1/numbering-sequences/", () => HttpResponse.json(page([wo]))),
      http.patch("*/api/v1/numbering-sequences/:id/", () =>
        HttpResponse.json(
          { type: "validation_error", code: "invalid", detail: "x", errors: { pattern: [message] } },
          { status: 400 },
        ),
      ),
    );
    const { user } = renderWithRouter("/administration/numbering");

    await user.click(await screen.findByRole("button", { name: "Modifier" }));
    await user.clear(screen.getByLabelText("Modèle"));
    await user.click(screen.getByLabelText("Modèle"));
    await user.paste("OT-{YYYY}");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    expect(await screen.findByText(message)).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Vérifier l'échec**

Run: `cd frontend; npx vitest run src/features/reference/organisation-numbering.test.tsx`
Expected: FAIL, routes inconnues (la page d'accueil s'affiche, « Devise » introuvable).

- [ ] **Step 3: Implémenter**

Organisation : formulaire pleine page, code et pays affichés en lecture ; champs désactivés et bouton « Enregistrer » absent sans `hasOrgPerm(me, "core.change_organisation")`. Numérotation : `DataTable` sans pagination visible (une dizaine de séquences, `page_size=200`) ; aperçu en police à chasse fixe ; formulaire en boîte de dialogue ; « Modifier » selon `hasOrgPerm(me, "core.change_numberingsequence")`.

- [ ] **Step 4: Vérifier**

Run: `cd frontend; npm test; npm run lint; npm run typecheck`
Expected: `63 passed`, lint et typage OK.

---

### Task 14: Frontend : journal d'audit et historique d'un objet

**Files:**
- Create: `frontend/src/features/audit/{api.ts,AuditLogPage.tsx,ChangesList.tsx,HistoryList.tsx,audit.test.tsx}`
- Modify: `frontend/src/router.tsx`, `frontend/src/components/layout/Sidebar.tsx`, `frontend/src/locales/{fr,en}/common.json`

**Interfaces:**
- Consumes: `DataTable` (tâche 9) ; API de la tâche 1.
- Produces:
  - Route `/administration/audit-log` (garde `core.view_auditlogentry`), entrée « Journal d'audit » (icône `History`, en fin de section).
  - `ChangesList({ changes })` : une ligne par champ, « {{label}} : {{old}} → {{new}} » (valeur vide affichée « — »).
  - `HistoryList({ path })` : historique paginé d'un objet (`path` = chemin `…/{id}/history/` de l'API), date dans le fuseau de l'organisation, auteur, action, `ChangesList`. Utilisé par la fiche d'un tiers (tâche 15).
  - Hooks `useAuditLog({ page, action, dateFrom, dateTo })`, `useHistory(path, page)`.

Textes vérifiés par les tests (fr) : « Journal d'audit », filtres « Action » (« Toutes », « Création », « Modification », « Suppression »), « Du », « Au » ; colonnes « Date », « Utilisateur », « Action », « Objet », « Modifications » ; auteur absent → « Système ».

- [ ] **Step 1: Écrire les tests**

```tsx
import { screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import type { AuditEntry } from "./api";

const entry: AuditEntry = {
  id: 1,
  timestamp: "2026-11-08T09:30:00Z",
  action: "UPDATE",
  target_type: "core.site",
  object_pk: SITE_SFX,
  object_repr: "SFX — Usine de Sfax",
  changes: [{ field: "name", label: "nom", old: "Ancien nom", new: "Nouveau nom" }],
  actor: { id: meFixture.id, full_name: "Nadia Ben Salah" },
  remote_addr: "127.0.0.1",
};

describe("journal d'audit", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)));
  });

  it("liste les entrées avec leur auteur et leurs modifications", async () => {
    server.use(http.get("*/api/v1/audit-log/", () => HttpResponse.json(page([entry]))));
    renderWithRouter("/administration/audit-log");

    expect(await screen.findByRole("cell", { name: "Nadia Ben Salah" })).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "Modification" })).toBeInTheDocument();
    expect(screen.getByText("nom : Ancien nom → Nouveau nom")).toBeInTheDocument();
  });

  it("indique « Système » quand l'entrée n'a pas d'auteur", async () => {
    server.use(http.get("*/api/v1/audit-log/", () => HttpResponse.json(page([{ ...entry, actor: null }]))));
    renderWithRouter("/administration/audit-log");
    expect(await screen.findByRole("cell", { name: "Système" })).toBeInTheDocument();
  });

  it("filtre par action", async () => {
    const actions: (string | null)[] = [];
    server.use(
      http.get("*/api/v1/audit-log/", ({ request }) => {
        actions.push(new URL(request.url).searchParams.get("action"));
        return HttpResponse.json(page([entry]));
      }),
    );
    const { user } = renderWithRouter("/administration/audit-log");

    await user.selectOptions(await screen.findByLabelText("Action"), "DELETE");

    await waitFor(() => expect(actions).toContain("DELETE"));
  });
});
```

- [ ] **Step 2: Vérifier l'échec**

Run: `cd frontend; npx vitest run src/features/audit`
Expected: FAIL, `./api` introuvable.

- [ ] **Step 3: Implémenter**

`AuditEntry` = `components["schemas"]["AuditLogEntry"]`. Dates formatées avec `Intl.DateTimeFormat(langue, { dateStyle: "short", timeStyle: "short", timeZone: me.organisation.timezone })`. Filtres de date envoyés en `date_from` et `date_to` (format `YYYY-MM-DD`) ; changer un filtre revient à la page 1. Objet affiché : `object_repr`.

- [ ] **Step 4: Vérifier**

Run: `cd frontend; npm test; npm run lint; npm run typecheck`
Expected: `66 passed`, lint et typage OK.

---

### Task 15: Frontend : tiers, fiche et contacts

**Files:**
- Create: `frontend/src/features/companies/{api.ts,schema.ts,labels.ts,CompaniesPage.tsx,CompanyCreateDialog.tsx,CompanyPage.tsx,CompanyForm.tsx,BlockDialog.tsx,ContactsTab.tsx,ContactFormDialog.tsx,companies.test.tsx}`, `frontend/src/components/ui/{tabs,textarea}.tsx` (`npx shadcn@latest add tabs textarea`)
- Modify: `frontend/src/router.tsx`, `frontend/src/components/layout/Sidebar.tsx`, `frontend/src/locales/{fr,en}/common.json`

**Interfaces:**
- Consumes: briques de la tâche 9 ; `countryName`, `countryOptions` (`lib/geo.ts`, lot 1) ; `HistoryList` (tâche 14) ; API de la tâche 8.
- Produces:
  - Routes `/companies` et `/companies/$companyId` (garde `core.view_company`), entrée « Fournisseurs et tiers » de la section principale (icône `Truck`).
  - `labels.ts` : libellés i18n des types, statuts, rôles de contact ; couleurs de statut (04-ecrans § 2.5 : agréé vert, en évaluation ambre, bloqué rouge).
  - Fiche : en-tête (code, raison sociale, badge de statut, actions « Agréer », « Mettre en évaluation », « Bloquer » selon le statut courant et `hasOrgPerm(me, "core.change_company")`), onglets « Général » (`CompanyForm`, tous les champs modifiables), « Contacts » (`ContactsTab`), « Historique » (`HistoryList` sur `/api/v1/companies/{id}/history/`).

Textes vérifiés par les tests (fr) : « Fournisseurs et tiers », « Nouveau tiers », filtres « Statut » et « Type », colonnes « Code », « Raison sociale », « Types », « Pays », « Statut », « Délai total » (« {{count}} j ») ; statuts « Agréé », « En évaluation », « Bloqué » ; types (dont « Réparateur ») en cases à cocher dans le formulaire ; boîte de blocage « Motif du blocage » avec bouton « Bloquer » ; onglets « Général », « Contacts », « Historique » ; « Nouveau contact », champs « Nom complet », « Rôle » (dont « SAV »), « Téléphone », « Mobile », « Adresse e-mail », « Contact principal ».

- [ ] **Step 1: Écrire les tests**

```tsx
import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import type { Me } from "@/lib/auth/session";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import type { Company } from "./api";

const COMPANY_ID = "0193a1b2-0000-7000-8000-000000000201";
const NEW_ID = "0193a1b2-0000-7000-8000-000000000202";
const schuler: Company = {
  id: COMPANY_ID,
  code: "TI-00001",
  name: "Schuler Pressen GmbH",
  types: ["MACHINE_BUILDER"],
  tax_id: "",
  country: "DE",
  is_import: true,
  address: "",
  phone: "",
  email: "",
  website: "",
  status: "APPROVED",
  status_reason: "",
  payment_terms: "",
  currency: "EUR",
  incoterm: "",
  min_order_amount: null,
  shipping_fee: null,
  manufacturing_days: 90,
  transport_days: 12,
  customs_days: 7,
  total_lead_time_days: 109,
  created_at: "2026-11-08T08:00:00Z",
  updated_at: "2026-11-08T08:00:00Z",
};

function capture(method: "post" | "patch", path: string, reply: object) {
  const calls: unknown[] = [];
  server.use(
    http[method](`*/api/v1/${path}`, async ({ request }) => {
      calls.push(await request.json());
      return HttpResponse.json(reply, { status: method === "post" ? 201 : 200 });
    }),
  );
  return calls;
}

describe("tiers", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([schuler]))),
      http.get("*/api/v1/companies/:id/", ({ params }) =>
        HttpResponse.json({ ...schuler, id: params.id as string }),
      ),
      http.get("*/api/v1/companies/:id/contacts/", () => HttpResponse.json(page([]))),
    );
  });

  it("liste les tiers avec leur statut et leur pays", async () => {
    renderWithRouter("/companies");
    const row = (await screen.findByRole("cell", { name: "Schuler Pressen GmbH" })).closest("tr")!;
    expect(within(row).getByText("Agréé")).toBeInTheDocument();
    expect(within(row).getByRole("cell", { name: "Allemagne" })).toBeInTheDocument();
  });

  it("crée un tiers puis ouvre sa fiche", async () => {
    const calls = capture("post", "companies/", { ...schuler, id: NEW_ID });
    const { user, router } = renderWithRouter("/companies");

    await user.click(await screen.findByRole("button", { name: "Nouveau tiers" }));
    await user.type(screen.getByLabelText("Raison sociale"), "Hydraulique Sfax Services");
    await user.click(screen.getByRole("checkbox", { name: "Réparateur" }));
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => expect(router.state.location.pathname).toBe(`/companies/${NEW_ID}`));
    expect(calls[0]).toMatchObject({ name: "Hydraulique Sfax Services", types: ["REPAIRER"], country: "TN" });
  });

  it("bloque un tiers avec un motif", async () => {
    const calls = capture("post", "companies/:id/block/", { ...schuler, status: "BLOCKED" });
    const { user } = renderWithRouter(`/companies/${COMPANY_ID}`);

    await user.click(await screen.findByRole("button", { name: "Bloquer" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Motif du blocage"), "Livraisons non conformes.");
    await user.click(within(dialog).getByRole("button", { name: "Bloquer" }));

    await waitFor(() => expect(calls).toEqual([{ reason: "Livraisons non conformes." }]));
  });

  it("ajoute un contact principal", async () => {
    const calls = capture("post", "companies/:id/contacts/", { id: "c1", full_name: "Jürgen Weber" });
    const { user } = renderWithRouter(`/companies/${COMPANY_ID}`);

    await user.click(await screen.findByRole("tab", { name: "Contacts" }));
    await user.click(await screen.findByRole("button", { name: "Nouveau contact" }));
    await user.type(screen.getByLabelText("Nom complet"), "Jürgen Weber");
    await user.selectOptions(screen.getByLabelText("Rôle"), "AFTER_SALES");
    await user.click(screen.getByRole("checkbox", { name: "Contact principal" }));
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    await waitFor(() =>
      expect(calls[0]).toMatchObject({ full_name: "Jürgen Weber", role: "AFTER_SALES", is_primary: true }),
    );
  });

  it("affiche l'historique du tiers", async () => {
    server.use(
      http.get("*/api/v1/companies/:id/history/", () =>
        HttpResponse.json(
          page([
            {
              id: 7,
              timestamp: "2026-11-08T08:00:00Z",
              action: "CREATE",
              target_type: "core.company",
              object_pk: COMPANY_ID,
              object_repr: "TI-00001 — Schuler Pressen GmbH",
              changes: [],
              actor: null,
              remote_addr: null,
            },
          ]),
        ),
      ),
    );
    const { user } = renderWithRouter(`/companies/${COMPANY_ID}`);

    await user.click(await screen.findByRole("tab", { name: "Historique" }));

    expect(await screen.findByText("Création")).toBeInTheDocument();
  });

  it("ne propose pas la création à un magasinier", async () => {
    const storekeeper: Me = { ...meFixture, permissions: { "*": ["core.view_company"] } };
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(storekeeper)));
    renderWithRouter("/companies");
    expect(await screen.findByRole("cell", { name: "Schuler Pressen GmbH" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Nouveau tiers" })).not.toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Vérifier l'échec**

Run: `cd frontend; npx vitest run src/features/companies`
Expected: FAIL, `./api` introuvable.

- [ ] **Step 3: Implémenter**

`Company` = `components["schemas"]["Company"]`. Création en boîte de dialogue (raison sociale, types, pays — Tunisie par défaut —, code facultatif), puis navigation vers la fiche. Statuts : « Agréer » visible si le statut n'est pas `APPROVED`, « Mettre en évaluation » si ce n'est pas `UNDER_EVALUATION`, « Bloquer » si ce n'est pas `BLOCKED` ; le motif d'un blocage s'affiche sous l'en-tête. Délais en nombres entiers ; montants en texte décimal (`Decimal(14,3)` côté API, jamais converti en `number`). Filtres de liste `status` et `types` ; recherche par code, raison sociale ou identifiant fiscal. Contacts : un contact principal porte une étoile ; suppression par `ConfirmDialog`.

- [ ] **Step 4: Vérifier**

Run: `cd frontend; npm test; npm run lint; npm run typecheck`
Expected: `72 passed`, lint et typage OK.

---

### Task 16: Type de site (API et interface)

**Files:**
- Modify: `backend/apps/core/models/organisation.py`, `backend/apps/core/api/sites.py`, `backend/apps/core/admin.py`, `backend/apps/core/tests/test_sites_api.py`, `backend/config/settings/base.py`, `backend/schema.yml`, `frontend/src/lib/api/schema.ts` (généré), `frontend/src/features/sites/{schema.ts,SiteFormDialog.tsx,SitesPage.tsx,SitesPage.test.tsx}`, `frontend/src/locales/{fr,en}/common.json`
- Create (généré): `backend/apps/core/migrations/0008_site_type.py`

**Interfaces:**
- Consumes: `Site` (lot 1, E23), `NativeSelect`, `DataTable` (tâche 9).
- Produces:
  - `SiteType(TextChoices)` : `PLANT` « Usine », `WAREHOUSE` « Entrepôt ou zone de stockage », `HEADQUARTERS` « Siège ou centre administratif », `MAINTENANCE_CENTER` « Centre de maintenance », `OTHER` « Autre ».
  - `Site.site_type` (`CharField(30)`, choix `SiteType`, défaut `PLANT`) ; champ `site_type` du `SiteSerializer` (après `name`) ; filtre `site_type`. Le type décrit le site entier : une zone de stockage à l'intérieur d'une usine reste un emplacement (lot 3).

- [ ] **Step 1: Écrire les tests**

Dans `apps/core/tests/test_sites_api.py` :

```python
def test_a_new_site_is_a_plant_by_default(api_client, org):
    api_client.force_authenticate(make_user(org, "admin"))
    body = api_client.post(URL, {"code": "SFX", "name": "Usine de Sfax"}, format="json").json()
    assert body["site_type"] == "PLANT"


def test_an_unknown_site_type_is_rejected(api_client, org):
    api_client.force_authenticate(make_user(org, "admin"))
    response = api_client.post(URL, {"code": "A", "name": "A", "site_type": "CASTLE"}, format="json")
    assert "site_type" in response.json()["errors"]


def test_sites_are_filtered_by_type(api_client, org):
    SiteFactory(organisation=org, code="SFX")
    SiteFactory(organisation=org, code="DEP", site_type="WAREHOUSE")
    api_client.force_authenticate(make_user(org, "admin"))

    codes = [s["code"] for s in api_client.get(URL, {"site_type": "WAREHOUSE"}).json()["results"]]

    assert codes == ["DEP"]
```

Dans `frontend/src/features/sites/SitesPage.test.tsx` (`sfx` reçoit `site_type: "PLANT"`) :

```tsx
it("affiche le type de site", async () => {
  server.use(http.get("*/api/v1/sites/", () => HttpResponse.json(page([sfx]))));
  renderWithRouter("/administration/sites");
  expect(await screen.findByRole("cell", { name: "Usine" })).toBeInTheDocument();
});

it("envoie le type de site choisi", async () => {
  let sent: unknown;
  server.use(
    http.get("*/api/v1/sites/", () => HttpResponse.json(page([]))),
    http.post("*/api/v1/sites/", async ({ request }) => {
      sent = await request.json();
      return HttpResponse.json(sfx, { status: 201 });
    }),
  );
  const { user } = renderWithRouter("/administration/sites");

  await user.click(await screen.findByRole("button", { name: "Nouveau site" }));
  await user.type(screen.getByLabelText("Code"), "DEP");
  await user.type(screen.getByLabelText("Nom"), "Dépôt de Sfax");
  await user.selectOptions(screen.getByLabelText("Type de site"), "WAREHOUSE");
  await user.click(screen.getByRole("button", { name: "Enregistrer" }));

  await waitFor(() => expect(sent).toMatchObject({ site_type: "WAREHOUSE" }));
});
```

- [ ] **Step 2: Vérifier l'échec**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -q apps/core/tests/test_sites_api.py`
Expected: FAIL, `site_type` absent de la réponse (`KeyError`) et filtre ignoré.

- [ ] **Step 3: Implémenter côté serveur**

Champ, migration `makemigrations core -n site_type`, sérialiseur, filtre, admin (colonne et filtre), `ENUM_NAME_OVERRIDES` (`SiteTypeEnum` → `apps.core.models.organisation.SiteType`). Les sites de démo restent des usines (valeur par défaut).

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend sh -c "pytest -q && ruff check . && python manage.py makemigrations --check --dry-run && python manage.py spectacular --file schema.yml --validate --fail-on-warn"`
Expected: `169 passed`, `No changes detected`, aucun avertissement.

- [ ] **Step 4: Implémenter côté interface et vérifier**

`npm run api:types` ; `site_type` dans le schéma Zod (`z.enum(siteTypeEnumValues)`), `toFormValues` (défaut `PLANT`) et `toSiteInput` ; liste « Type de site » dans le formulaire (libellés i18n des cinq types) ; colonne « Type » dans la liste.

Run: `cd frontend; npm test; npm run lint; npm run typecheck`
Expected: `74 passed`, lint et typage OK.

---

### Task 17: Documentation et vérification de bout en bout

**Files:**
- Modify: `README.md`, `CLAUDE.md`, `docs/conception/00-synthese.md`, `docs/conception/02-modele-de-donnees.md`, `docs/conception/03-api.md`

**Interfaces:**
- Consumes: tout le lot.
- Produces: documentation à jour et lot vérifié dans la pile Docker de développement.

- [ ] **Step 1: Mettre la documentation à jour**

`00-synthese.md` : un écart E24 regroupant les « Écarts à la conception » de ce plan (dont le type de site). `02-modele-de-donnees.md` : `AuditLogEntry` (+ `organisation`, `object_repr`), `NumberingSequence.object_type` (+ `COMPANY`), `Company` (+ `status_reason`). `03-api.md` : filtres `date_from`/`date_to` du journal, champ `preview` au lieu de `/preview/`, droits des contacts. `README.md` : écrans d'administration, réinitialisation du mot de passe (e-mail visible dans Mailpit, http://localhost:8025), variable `FRONTEND_URL`, enrichissement d'une base existante par `docker compose exec backend python manage.py seed_demo` (le démarrage ne relance le seed que sur une base vide). `CLAUDE.md` : état d'avancement.

- [ ] **Step 2: Vérifier les deux suites complètes**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend sh -c "pytest -q && ruff format --check . && ruff check . && python manage.py makemigrations --check --dry-run && python manage.py spectacular --file schema.yml --validate --fail-on-warn"`
Expected: `169 passed`, formatage et lint OK, `No changes detected`, aucun avertissement, et `schema.yml` identique à sa copie faite avant la commande.

Run: `cd frontend; npm run api:types; npm test; npm run lint; npm run typecheck; npx prettier --check .; npm run build`
Expected: `schema.ts` inchangé, `74 passed`, lint, typage et formatage OK, build réussi.

- [ ] **Step 3: Vérifier dans la pile de développement**

Run: `docker compose up -d --build; docker compose exec backend python manage.py migrate; docker compose exec backend python manage.py seed_demo`
Expected: migrations `0004` à `0007` appliquées ; « Jeu de démonstration prêt : … 2 sites, 10 comptes, 15 tiers. »

Puis, par l'API derrière le relais Vite (`http://localhost:5173/api/v1/`), avec le jeton de `admin@demo.gmao` : `GET /users/` → 10 utilisateurs ; `GET /companies/` → 15 tiers ; `GET /cost-centers/` → 6 ; `GET /numbering-sequences/` → 9 séquences, aperçu `OT-<année>-00001` ; `POST /auth/password/reset/ {"email": "technicien@demo.gmao"}` → 204 et un message dans Mailpit (`GET http://localhost:8025/api/v1/messages`) dont le lien commence par `http://localhost:5173/password-reset/confirm?uid=` ; `GET /audit-log/?target=core.company:<id>` → l'entrée de création.

- [ ] **Step 4: Liste des vérifications manuelles dans le navigateur (pour l'utilisateur)**

Connexion `admin@demo.gmao` ; Administration › Utilisateurs : inviter un utilisateur, lui donner « Technicien » sur SFX, le désactiver ; Rôles : dupliquer « Technicien », cocher une permission, enregistrer ; Listes de valeurs, Unités, Centres de coût, Numérotation, Organisation ; Fournisseurs et tiers : bloquer un tiers avec un motif, ajouter un contact, voir l'historique ; Journal d'audit ; « Mot de passe oublié ? » depuis la page de connexion, avec le lien reçu dans Mailpit ; connexion `technicien@demo.gmao` : aucun écran d'administration, pas d'entrée « Fournisseurs et tiers ».
