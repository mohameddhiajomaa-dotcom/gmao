# Phase 1 — Lot 2.2 : Services transverses — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Choix de l'utilisateur :** exécution native, **aucun commit** (l'utilisateur commite lui-même). Plan validé d'avance avec tout le lot 2 (2026-11-08) ; l'utilisateur fera ses retours à la fin.

**Goal:** Les services communs à tous les modules : notifications (cloche et e-mail, préférences), documents et commentaires attachés à n'importe quel objet, vues de liste enregistrées, recherche globale Ctrl+K tolérante aux accents et aux fautes, export Excel/CSV des listes et import Excel/CSV avec rapport d'erreurs.

**Architecture:** Un registre de *cibles* (`apps/core/targets.py`) décrit, pour chaque type d'objet qui accepte documents et commentaires, ses droits de lecture et d'écriture et son site ; documents et commentaires se rattachent par `content_type` + `object_id` et vérifient les droits de la cible. Notifications, recherche, export et import suivent le même principe : un service générique dans `core`, des fournisseurs enregistrés par ressource (sites, utilisateurs, tiers au lot 2 ; machines, articles, personnel aux lots suivants).

**Tech Stack:** existant ; deux dépendances Python : `openpyxl` (Excel, prévu par 01-architecture § 2.4) et `filetype` (détection du type réel d'un fichier par son contenu). Aucune dépendance npm.

**Spec:** [docs/SPEC.md](../../SPEC.md) § 1 et « UX / UI » ; conception : [01-architecture](../../conception/01-architecture.md) § 2.4, 3 et 4 ; [02-modele-de-donnees](../../conception/02-modele-de-donnees.md) § 4.2 ; [03-api](../../conception/03-api.md) § 1 et 5 ; [04-ecrans](../../conception/04-ecrans.md) § 2.1 à 2.3. S'appuie sur le lot 2.1 (`OrganisationScopedViewSet`, `HasOrganisationPermission`, `audit`, `HistoryList`, `DataTable`, `ConfirmDialog`, `Field`).

## Global Constraints

- « Notifications in-app et par e-mail : OT affecté, approbation requise, stock bas, PM en retard, habilitation expirée, commande en retard. » (les événements métier arrivent avec leurs lots ; ce lot livre le mécanisme et un premier événement).
- « Import et export Excel/CSV : machines, composants, articles, nomenclatures, fournisseurs, personnel, historique. » (ce lot : cadre générique, import des fournisseurs, export des sites, utilisateurs et tiers).
- UX : « barre latérale par module et recherche globale (Ctrl+K) » ; « listes avec filtres avancés sauvegardables, colonnes configurables, actions groupées et export ».
- Sécurité (01-architecture § 3) : « Fichiers envoyés : taille maximale, liste blanche de types MIME vérifiée sur le contenu, noms régénérés. » ; pas d'accès public aux fichiers ; règle 18.
- Tâches Celery idempotentes (01-architecture § 4) : relancer `send_notification_email` n'envoie pas deux fois.
- Conventions des lots 1 et 2.1 (format d'erreur, i18n, UUID v7, suppression logique, commandes Docker, régénération du schéma et des types).

## Review Focus

- **Pièce jointe d'un objet invisible** : lire, télécharger ou commenter un document d'un tiers d'une autre organisation, ou d'un site hors périmètre → 404 → tests tâches 1 et 2.
- **Fichier déguisé** : un exécutable renommé `.pdf` → refusé (type vérifié sur le contenu) ; fichier trop gros → refusé → tests tâche 1.
- **E-mail en double** : relancer la tâche d'envoi d'une notification déjà envoyée → aucun second e-mail → test tâche 3.
- **Import partiellement faux** : une ligne invalide n'empêche pas les autres ; chaque erreur indique la ligne et la colonne ; un fichier illisible ou sans colonne obligatoire échoue proprement → tests tâche 7.
- **Recherche et droits** : la recherche ne renvoie jamais un objet que l'utilisateur ne peut pas lire → test tâche 5.

## Écarts à la conception (consignés à la tâche 13)

- Export : paramètre `?file_format=xlsx|csv` (au lieu de `?format=`, réservé par DRF à la négociation de contenu).
- Téléchargement : `FileResponse` de Django dans les deux variantes ; `X-Accel-Redirect` (Nginx) reporté au lot de déploiement.
- Notification : champ `in_app` (une notification e-mail seule n'apparaît pas dans la cloche) ; événement `ACCESS_GRANTED` (« Accès attribué ») ajouté comme premier producteur.
- Import : lignes valides enregistrées, lignes invalides listées (import partiel avec rapport) ; ressource `suppliers` seule à ce lot.
- `/scan/` reporté au lot 3 (machines) et au lot 4 (articles).

## Structure des fichiers

```text
backend/apps/core/
├── targets.py                      # registre des objets acceptant documents et commentaires
├── models/{documents,comments,notifications,saved_views,imports}.py
├── services/{documents,notifications,search,exports,imports}.py
├── importers/{__init__,suppliers}.py
├── api/{documents,comments,notifications,saved_views,search,exports,imports}.py
└── tests/test_{documents,comments,notifications,saved_views,search,exports,imports}.py
frontend/src/
├── lib/api/files.ts                # téléchargement (blob) et envoi multipart
├── features/notifications/         # cloche, liste, préférences
├── features/attachments/           # DocumentsPanel, CommentsPanel
├── features/search/CommandPalette.tsx
├── features/saved-views/SavedViewMenu.tsx
├── components/ExportMenu.tsx
└── features/imports/ImportsPage.tsx
```

---

### Task 1: Cibles génériques et documents (API)

**Files:**
- Create: `backend/apps/core/targets.py`, `backend/apps/core/models/documents.py`, `backend/apps/core/services/documents.py`, `backend/apps/core/api/documents.py`, `backend/apps/core/tests/test_documents.py`
- Modify: `backend/pyproject.toml` + `uv.lock` (`filetype`), `backend/apps/core/models/__init__.py`, `backend/apps/core/apps.py`, `backend/config/settings/base.py`, `backend/config/api_v1.py`, `docker-compose.yml` (volume `media`), `.gitignore` (`backend/media/`), `backend/schema.yml`

**Interfaces:**
- Produces:
  - `targets.register(model, *, view_perm: str, change_perm: str, site: str | None, organisation: str) -> None` (`site` / `organisation` : chemins pointés comme pour l'audit ; `site=None` pour un objet commun à l'organisation).
  - `targets.resolve(user, target: str, *, write: bool = False) -> Model` : `target` au format `app.modèle:uuid` ; objet absent, d'une autre organisation ou illisible → `Http404` ; lisible mais pas modifiable avec `write=True` → `PermissionDenied`. Lecture : permission de lecture sur le site de l'objet (ou sur au moins un site s'il n'a pas de site) ; écriture : permission de modification sur ce site (ou sur tous les sites s'il n'a pas de site).
  - `targets.key_for(instance) -> str` (`"core.company:<uuid>"`).
  - Cibles du lot : `core.site` (`core.view_site` / `core.change_site`, `site="pk"`), `core.company` (`core.view_company` / `core.change_company`, `site=None`).
  - `DocumentKind(TextChoices)` : les 17 types de 02-modele § 4.2 (`PHOTO` « Photo », `NAMEPLATE` « Plaque signalétique », `MANUAL` « Notice », `ELECTRICAL_DIAGRAM` « Schéma électrique », `PNEUMATIC_DIAGRAM` « Schéma pneumatique », `HYDRAULIC_DIAGRAM` « Schéma hydraulique », `DRAWING` « Plan », `CE_CERTIFICATE` « Certificat CE », `RISK_ASSESSMENT` « Analyse des risques », `DATASHEET` « Fiche technique », `CATALOGUE` « Catalogue », `CONTRACT` « Contrat », `CERTIFICATE` « Certificat », `PLC_BACKUP` « Sauvegarde automate », `FLOOR_PLAN` « Plan d'usine », `SIGNATURE` « Signature », `OTHER` « Autre »).
  - `Document(BaseModel, SoftDeleteModel)` : `organisation`, `site` (nullable), `content_type`, `object_id` (UUID), `kind`, `title` (`CharField(200)`), `file` (chemin `documents/<AAAA>/<MM>/<uuid7>.<ext>`), `original_name`, `mime_type`, `size_bytes`, `document_date` (nullable). Index `(content_type, object_id)`.
  - `services.documents.validate_upload(upload) -> tuple[str, str]` → `(mime_type, extension)` ; refuse au-delà de `DOCUMENT_MAX_SIZE` (réglage, 20 Mo par défaut) et hors liste blanche : PDF, PNG, JPEG, WEBP, GIF, DOCX, XLSX, PPTX (détectés par `filetype` sur le contenu), TXT et CSV (extension `.txt`/`.csv` et contenu décodable en UTF-8).
  - `/documents/` : `GET ?target=&kind=` (paramètre `target` obligatoire), `POST` multipart `{target, kind, title, file, document_date?}` → 201, `GET /documents/{id}/download/` (fichier en pièce jointe, nom d'origine), `DELETE /documents/{id}/` (suppression logique, droit de modification de la cible). `DocumentSerializer` = `id, kind, title, original_name, mime_type, size_bytes, document_date, created_at, created_by: {id, full_name} | null`.

- [ ] **Step 1: Écrire les tests**

```python
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.core.models import Company, Document
from apps.core.tests.factories import OrganisationFactory, SiteFactory

pytestmark = pytest.mark.django_db

URL = "/api/v1/documents/"
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
EXE = b"MZ\x90\x00\x03\x00\x00\x00\x04\x00\x00\x00\xff\xff\x00\x00" + b"\x00" * 64


@pytest.fixture
def company(org):
    return Company.objects.create(organisation=org, code="TI-00001", name="Schuler", types=["MACHINE_BUILDER"])


def upload(api_client, target, content=PDF, name="notice.pdf", **extra):
    file = SimpleUploadedFile(name, content, content_type="application/pdf")
    data = {"target": target, "kind": "CATALOGUE", "title": "Catalogue 2026", "file": file, **extra}
    return api_client.post(URL, data, format="multipart")


def test_a_buyer_attaches_a_pdf_to_a_company(api_client, company, make_member):
    api_client.force_authenticate(make_member("buyer"))

    response = upload(api_client, f"core.company:{company.id}")

    assert response.status_code == 201
    document = Document.objects.get()
    assert (document.mime_type, document.original_name) == ("application/pdf", "notice.pdf")
    assert document.file.name.endswith(".pdf") and "notice" not in document.file.name


def test_a_renamed_executable_is_refused(api_client, company, admin):
    api_client.force_authenticate(admin)
    response = upload(api_client, f"core.company:{company.id}", content=EXE, name="facture.pdf")
    assert response.json()["errors"]["file"] == ["Type de fichier non autorisé."]


def test_a_file_over_the_size_limit_is_refused(api_client, company, admin, settings):
    settings.DOCUMENT_MAX_SIZE = 10
    api_client.force_authenticate(admin)
    response = upload(api_client, f"core.company:{company.id}")
    assert response.json()["errors"]["file"] == ["Fichier trop volumineux (10 octets au maximum)."]


def test_documents_are_listed_for_their_target_only(api_client, org, company, admin):
    other = Company.objects.create(organisation=org, code="TI-00002", name="Autre", types=["CARRIER"])
    api_client.force_authenticate(admin)
    upload(api_client, f"core.company:{company.id}")
    upload(api_client, f"core.company:{other.id}", title="Autre")

    results = api_client.get(URL, {"target": f"core.company:{company.id}"}).json()["results"]

    assert [r["title"] for r in results] == ["Catalogue 2026"]


def test_a_document_of_another_organisation_is_hidden(api_client, admin):
    foreign = Company.objects.create(organisation=OrganisationFactory(), code="X", name="X", types=["CARRIER"])
    api_client.force_authenticate(admin)
    assert api_client.get(URL, {"target": f"core.company:{foreign.id}"}).status_code == 404
    assert upload(api_client, f"core.company:{foreign.id}").status_code == 404


def test_a_reader_cannot_attach_a_document(api_client, company, make_member):
    api_client.force_authenticate(make_member("storekeeper"))
    assert upload(api_client, f"core.company:{company.id}").status_code == 403


def test_a_site_document_needs_access_to_that_site(api_client, org, make_member):
    sfx, sou = SiteFactory(organisation=org), SiteFactory(organisation=org)
    api_client.force_authenticate(make_member("technician", site=sfx))
    assert api_client.get(URL, {"target": f"core.site:{sou.id}"}).status_code == 404


def test_the_download_returns_the_original_file(api_client, company, admin):
    api_client.force_authenticate(admin)
    document_id = upload(api_client, f"core.company:{company.id}").json()["id"]

    response = api_client.get(f"{URL}{document_id}/download/")

    assert response.status_code == 200
    assert b"".join(response.streaming_content) == PDF
    assert 'filename="notice.pdf"' in response["Content-Disposition"]


def test_deleting_a_document_is_a_soft_delete(api_client, company, admin):
    api_client.force_authenticate(admin)
    document_id = upload(api_client, f"core.company:{company.id}").json()["id"]

    assert api_client.delete(f"{URL}{document_id}/").status_code == 204
    assert Document.all_objects.get(pk=document_id).deleted_at is not None


def test_the_target_parameter_is_required(api_client, admin):
    api_client.force_authenticate(admin)
    assert api_client.get(URL).json()["errors"]["target"] == ["Précisez l'objet (target=app.modèle:id)."]
```

- [ ] **Step 2: Vérifier l'échec** — `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -q apps/core/tests/test_documents.py` → FAIL (`cannot import name 'Document'`).

- [ ] **Step 3: Dépendance** — `docker compose run --rm -e RUN_MIGRATIONS=0 backend uv add "filetype>=1.2" "openpyxl>=3.1"` puis `docker compose build backend worker beat`. Volume nommé `media` monté sur `/app/media` pour `backend` et `worker` dans `docker-compose.yml` ; `backend/media/` dans `.gitignore`.

- [ ] **Step 4: Implémenter** — registre, modèle (`makemigrations core -n documents`), service de validation (messages exacts : « Type de fichier non autorisé. », « Fichier trop volumineux (%(max)s octets au maximum). »), API (`target` manquant → `ValidationError({"target": ["Précisez l'objet (target=app.modèle:id)."]})`), audit du modèle `Document`, `DOCUMENT_MAX_SIZE = env.int("DOCUMENT_MAX_SIZE", default=20 * 1024 * 1024)`, `ENUM_NAME_OVERRIDES["DocumentKindEnum"]`. Le site et l'organisation du document viennent de la cible.

- [ ] **Step 5: Vérifier** — suite complète, ruff, `makemigrations --check`, schéma → `180 passed`.

---

### Task 2: Commentaires (API)

**Files:** Create `backend/apps/core/models/comments.py`, `backend/apps/core/api/comments.py`, `backend/apps/core/tests/test_comments.py` ; Modify `models/__init__.py`, `config/api_v1.py`, `schema.yml`.

**Interfaces:**
- Consumes: `targets.resolve`, `targets.key_for` (tâche 1).
- Produces: `Comment(BaseModel, SoftDeleteModel)` : `organisation`, `site` (nullable), `content_type`, `object_id` (UUID), `author` (FK), `body` (`TextField`, 5 000 caractères au plus) ; tri chronologique. `/comments/` : `GET ?target=` (lecture de la cible), `POST {target, body}` (lecture de la cible suffit : qui voit l'objet peut le commenter), `DELETE /comments/{id}/` (auteur seulement). `CommentSerializer` = `id, body, author: {id, full_name}, created_at, can_delete`.

- [ ] **Step 1: Écrire les tests**

```python
import pytest

from apps.core.models import Comment, Company
from apps.core.tests.factories import OrganisationFactory

pytestmark = pytest.mark.django_db

URL = "/api/v1/comments/"


@pytest.fixture
def target(org):
    company = Company.objects.create(organisation=org, code="TI-00001", name="Schuler", types=["MACHINE_BUILDER"])
    return f"core.company:{company.id}"


def test_a_reader_comments_an_object_and_sees_the_thread(api_client, target, make_member):
    storekeeper = make_member("storekeeper")
    api_client.force_authenticate(storekeeper)

    created = api_client.post(URL, {"target": target, "body": "Délai confirmé par téléphone."}, format="json")

    assert created.status_code == 201
    thread = api_client.get(URL, {"target": target}).json()["results"]
    assert [(c["body"], c["author"]["id"], c["can_delete"]) for c in thread] == [
        ("Délai confirmé par téléphone.", str(storekeeper.id), True)
    ]


def test_an_empty_comment_is_refused(api_client, target, admin):
    api_client.force_authenticate(admin)
    errors = api_client.post(URL, {"target": target, "body": "  "}, format="json").json()["errors"]
    assert "body" in errors


def test_only_the_author_deletes_a_comment(api_client, target, admin, make_member):
    api_client.force_authenticate(make_member("buyer"))
    comment_id = api_client.post(URL, {"target": target, "body": "À relancer."}, format="json").json()["id"]
    api_client.force_authenticate(admin)

    assert api_client.get(URL, {"target": target}).json()["results"][0]["can_delete"] is False
    assert api_client.delete(f"{URL}{comment_id}/").status_code == 403
    assert Comment.objects.filter(pk=comment_id).exists()


def test_comments_of_an_invisible_object_are_hidden(api_client, admin):
    foreign = Company.objects.create(organisation=OrganisationFactory(), code="X", name="X", types=["CARRIER"])
    api_client.force_authenticate(admin)
    assert api_client.get(URL, {"target": f"core.company:{foreign.id}"}).status_code == 404


def test_a_user_without_access_to_the_object_cannot_comment(api_client, target, make_member, org):
    from apps.core.tests.factories import SiteFactory

    api_client.force_authenticate(make_member("technician", site=SiteFactory(organisation=org)))
    assert api_client.post(URL, {"target": target, "body": "?"}, format="json").status_code == 404
```

- [ ] **Step 2: Vérifier l'échec** — FAIL (`cannot import name 'Comment'`).
- [ ] **Step 3: Implémenter** — modèle (`makemigrations core -n comments`), API ; suppression par un autre que l'auteur → `PermissionDenied("Seul l'auteur peut supprimer son commentaire.")` ; corps vide après `strip()` → erreur de champ « Ce champ ne peut être vide. » (message DRF).
- [ ] **Step 4: Vérifier** — `185 passed`, ruff, migrations, schéma.

---

### Task 3: Notifications et préférences (API et e-mail)

**Files:** Create `backend/apps/core/models/notifications.py`, `backend/apps/core/services/notifications.py`, `backend/apps/core/api/notifications.py`, `backend/apps/core/tests/test_notifications.py` ; Modify `models/__init__.py`, `tasks.py`, `api/memberships.py`, `config/api_v1.py`, `settings/base.py`, `seed.py`, `schema.yml`.

**Interfaces:**
- Produces:
  - `EventType(TextChoices)` : `WO_ASSIGNED` « OT affecté », `APPROVAL_REQUIRED` « Approbation requise », `LOW_STOCK` « Stock bas », `PM_OVERDUE` « Préventif en retard », `CERT_EXPIRING` « Habilitation à renouveler », `PO_LATE` « Commande en retard », `ON_CALL_URGENT_WR` « DI urgente (astreinte) », `ALERT_RAISED` « Alerte », `ACCESS_GRANTED` « Accès attribué ».
  - `Notification(BaseModel)` : `recipient` (FK), `event_type`, `title` (`CharField(200)`), `body`, `link` (route du frontend), `in_app` (bool), `read_at`, `emailed_at`. `NotificationPreference(BaseModel)` : `user`, `event_type`, `in_app`, `email` ; unique `(user, event_type)`. Sans préférence : `in_app=True`, `email=True`.
  - `services.notifications.notify(recipients: Iterable[User], event_type: str, *, title: str, body: str = "", link: str = "") -> list[Notification]` : un enregistrement par destinataire actif qui veut au moins un canal ; e-mail programmé après validation (`transaction.on_commit` → `send_notification_email.delay(id)`).
  - Tâche `send_notification_email(notification_id: str)` (nom `core.send_notification_email`) : verrouille la ligne, ne fait rien si `emailed_at` est rempli ou si l'e-mail n'est pas voulu, sinon envoie puis remplit `emailed_at`.
  - Producteur `ACCESS_GRANTED` : à la création d'un rôle sur un site (`/site-memberships/`), l'utilisateur reçoit « Nouvel accès : {rôle} — {site ou « tous les sites »} », lien `/`.
  - `/notifications/` (les siennes, `in_app=True`, plus récentes d'abord ; filtre `unread=true`), `GET /notifications/unread-count/` → `{count}`, `POST /notifications/{id}/read/`, `POST /notifications/read-all/` → `{updated}`, `GET · PUT /me/notification-preferences/` → `[{event_type, label, in_app, email}]` pour tous les événements.

- [ ] **Step 1: Écrire les tests**

```python
import pytest

from apps.core.models import EventType, Notification, Role
from apps.core.services.notifications import notify
from apps.core.tasks import send_notification_email
from apps.core.tests.factories import SiteFactory, UserFactory

pytestmark = pytest.mark.django_db

URL = "/api/v1/notifications/"
PREFS = "/api/v1/me/notification-preferences/"


def test_notify_creates_an_in_app_message_and_sends_one_email(
    org, mailoutbox, django_capture_on_commit_callbacks
):
    user = UserFactory(organisation=org, email="amine@demo.gmao")

    with django_capture_on_commit_callbacks(execute=True):
        [notification] = notify([user], EventType.WO_ASSIGNED, title="OT-2026-00042 vous est affecté", link="/")

    assert notification.in_app
    assert [m.subject for m in mailoutbox] == ["OT-2026-00042 vous est affecté"]


def test_sending_the_same_notification_twice_sends_a_single_email(org, mailoutbox):
    user = UserFactory(organisation=org)
    [notification] = notify([user], EventType.ALERT_RAISED, title="Alerte")

    send_notification_email(str(notification.id))
    send_notification_email(str(notification.id))

    assert len(mailoutbox) == 1


def test_preferences_can_switch_off_a_channel(api_client, org, mailoutbox, django_capture_on_commit_callbacks):
    user = UserFactory(organisation=org)
    api_client.force_authenticate(user)
    api_client.put(PREFS, [{"event_type": "LOW_STOCK", "in_app": True, "email": False}], format="json")

    with django_capture_on_commit_callbacks(execute=True):
        notify([user], EventType.LOW_STOCK, title="Stock bas")

    assert mailoutbox == []
    assert api_client.get(URL).json()["count"] == 1


def test_preferences_list_every_event_with_defaults(api_client, org):
    api_client.force_authenticate(UserFactory(organisation=org))
    prefs = {p["event_type"]: p for p in api_client.get(PREFS).json()}
    assert prefs["WO_ASSIGNED"] == {"event_type": "WO_ASSIGNED", "label": "OT affecté", "in_app": True, "email": True}


def test_a_user_only_sees_their_own_notifications_and_counts_unread_ones(api_client, org):
    user, other = UserFactory(organisation=org), UserFactory(organisation=org)
    notify([user], EventType.PM_OVERDUE, title="PM en retard")
    notify([other], EventType.PM_OVERDUE, title="Pas pour vous")
    api_client.force_authenticate(user)

    assert [n["title"] for n in api_client.get(URL).json()["results"]] == ["PM en retard"]
    assert api_client.get(f"{URL}unread-count/").json() == {"count": 1}


def test_marking_read_one_then_all(api_client, org):
    user = UserFactory(organisation=org)
    first, = notify([user], EventType.PM_OVERDUE, title="A")
    notify([user], EventType.PM_OVERDUE, title="B")
    api_client.force_authenticate(user)

    api_client.post(f"{URL}{first.id}/read/")
    assert api_client.get(f"{URL}unread-count/").json() == {"count": 1}
    assert api_client.post(f"{URL}read-all/").json() == {"updated": 1}
    assert api_client.get(URL, {"unread": "true"}).json()["count"] == 0


def test_granting_a_role_notifies_the_user(api_client, org, admin, django_capture_on_commit_callbacks):
    user, site = UserFactory(organisation=org), SiteFactory(organisation=org, code="SFX")
    role = Role.objects.get(code="technician", organisation__isnull=True)
    api_client.force_authenticate(admin)

    with django_capture_on_commit_callbacks(execute=True):
        api_client.post("/api/v1/site-memberships/", {"user": str(user.id), "site": str(site.id), "role": str(role.id)}, format="json")

    notification = Notification.objects.get(recipient=user)
    assert (notification.event_type, notification.title) == ("ACCESS_GRANTED", "Nouvel accès : Technicien — SFX")
```

- [ ] **Step 2: Vérifier l'échec** — FAIL (`cannot import name 'EventType'`).
- [ ] **Step 3: Implémenter** — modèles (`makemigrations core -n notifications`), service, tâche, API, producteur ; `ENUM_NAME_OVERRIDES["EventTypeEnum"]`. Corps de l'e-mail : titre, corps, lien complet `FRONTEND_URL + link`, et la phrase « Vous pouvez régler vos notifications depuis votre menu utilisateur. ». Le jeu de démo envoie à `admin@demo.gmao` une notification « Bienvenue dans GMAO Project » (une seule fois : recherche par titre).
- [ ] **Step 4: Vérifier** — `192 passed`, ruff, migrations, schéma.

---

### Task 4: Vues de liste enregistrées (API)

**Files:** Create `backend/apps/core/models/saved_views.py`, `backend/apps/core/api/saved_views.py`, `backend/apps/core/tests/test_saved_views.py` ; Modify `models/__init__.py`, `config/api_v1.py`, `schema.yml`.

**Interfaces:**
- Produces:
  - `SAVED_VIEW_RESOURCES` (choix) : `companies` « Tiers », `users` « Utilisateurs », `sites` « Sites », `audit_log` « Journal d'audit » ; chaque lot ajoute les siennes.
  - `SavedView(BaseModel)` : `organisation`, `user` (propriétaire), `resource`, `name` (`CharField(100)`), `filters` (JSON), `columns` (JSON, liste), `ordering` (`CharField(100)`), `is_shared`, `is_default`. Unique `(user, resource, name)`.
  - `/saved-views/?resource=` : liste = vues de l'utilisateur + vues partagées de son organisation ; `POST` (propriétaire = l'utilisateur) ; `PATCH`/`DELETE` par le propriétaire seul (sinon 403 « Seul le propriétaire peut modifier cette vue. ») ; une vue `is_default` retire ce statut aux autres vues du même utilisateur pour la même ressource. `SavedViewSerializer` = `id, resource, name, filters, columns, ordering, is_shared, is_default, owner: {id, full_name}, is_owner`.

- [ ] **Step 1: Écrire les tests**

```python
import pytest

from apps.core.models import SavedView
from apps.core.tests.factories import OrganisationFactory, UserFactory

pytestmark = pytest.mark.django_db

URL = "/api/v1/saved-views/"
BLOCKED = {"resource": "companies", "name": "Fournisseurs bloqués", "filters": {"status": "BLOCKED"}}


def test_a_user_saves_a_view_and_finds_it_again(api_client, org):
    user = UserFactory(organisation=org)
    api_client.force_authenticate(user)

    assert api_client.post(URL, BLOCKED, format="json").status_code == 201

    views = api_client.get(URL, {"resource": "companies"}).json()["results"]
    assert [(v["name"], v["filters"], v["is_owner"]) for v in views] == [("Fournisseurs bloqués", {"status": "BLOCKED"}, True)]


def test_shared_views_are_visible_to_colleagues_but_not_editable(api_client, org):
    owner, colleague = UserFactory(organisation=org), UserFactory(organisation=org)
    api_client.force_authenticate(owner)
    view_id = api_client.post(URL, {**BLOCKED, "is_shared": True}, format="json").json()["id"]
    api_client.force_authenticate(colleague)

    assert [v["id"] for v in api_client.get(URL, {"resource": "companies"}).json()["results"]] == [view_id]
    assert api_client.patch(f"{URL}{view_id}/", {"name": "X"}, format="json").status_code == 403


def test_private_views_and_other_organisations_stay_hidden(api_client, org):
    SavedView.objects.create(organisation=org, user=UserFactory(organisation=org), resource="companies", name="Privée")
    other_org = OrganisationFactory()
    SavedView.objects.create(organisation=other_org, user=UserFactory(organisation=other_org), resource="companies", name="Ailleurs", is_shared=True)
    api_client.force_authenticate(UserFactory(organisation=org))
    assert api_client.get(URL, {"resource": "companies"}).json()["count"] == 0


def test_a_single_default_view_per_resource(api_client, org):
    api_client.force_authenticate(UserFactory(organisation=org))
    api_client.post(URL, {**BLOCKED, "is_default": True}, format="json")
    api_client.post(URL, {**BLOCKED, "name": "Import", "filters": {"is_import": True}, "is_default": True}, format="json")

    defaults = [v["name"] for v in api_client.get(URL, {"resource": "companies"}).json()["results"] if v["is_default"]]

    assert defaults == ["Import"]


def test_an_unknown_resource_is_rejected(api_client, org):
    api_client.force_authenticate(UserFactory(organisation=org))
    assert "resource" in api_client.post(URL, {**BLOCKED, "resource": "rockets"}, format="json").json()["errors"]
```

- [ ] **Step 2: Vérifier l'échec** — FAIL (`cannot import name 'SavedView'`).
- [ ] **Step 3: Implémenter** — modèle (`makemigrations core -n saved_views`), API (authentification seule ; pas de permission de modèle), nom en double pour le même utilisateur → « Vous avez déjà une vue de ce nom. ».
- [ ] **Step 4: Vérifier** — `197 passed`.

---

### Task 5: Recherche globale (API)

**Files:** Create `backend/apps/core/services/search.py`, `backend/apps/core/api/search.py`, `backend/apps/core/tests/test_search.py` ; Modify `apps.py`, `config/api_v1.py`, `schema.yml`.

**Interfaces:**
- Produces:
  - `search.register(provider: SearchProvider)` ; `SearchProvider(type: str, label: str, permission: str, queryset(user) -> QuerySet, fields: tuple[str, ...], to_result(obj) -> dict)`.
  - `search.run(user, q: str, *, types: set[str] | None = None, limit: int = 5) -> list[dict]` : par fournisseur dont l'utilisateur a la permission, objets de son organisation (et de ses sites pour un objet de site) dont un champ contient `q` sans tenir compte des accents ni de la casse (`__unaccent__icontains`), ou dont le premier champ lui ressemble (`__unaccent__trigram_similar`, seuil par défaut de pg_trgm) ; tri par similarité décroissante ; `limit` résultats par type.
  - Fournisseurs du lot : `sites` (code, nom ; `core.view_site` sur le site ; lien `/administration/sites`), `companies` (raison sociale, code, identifiant fiscal ; `core.view_company` ; lien `/companies/<id>`), `users` (prénom, nom, e-mail ; `core.view_user` ; lien `/administration/users`).
  - `GET /search/?q=&types=` (au moins 2 caractères, sinon liste vide) → `[{type, type_label, id, code, label, sublabel, link}]`.

- [ ] **Step 1: Écrire les tests**

```python
import pytest

from apps.core.models import Company
from apps.core.tests.factories import OrganisationFactory, SiteFactory

pytestmark = pytest.mark.django_db

URL = "/api/v1/search/"


@pytest.fixture
def companies(org):
    for code, name in (("TI-00001", "Schuler Pressen GmbH"), ("TI-00002", "Électro-Maintenance du Sahel")):
        Company.objects.create(organisation=org, code=code, name=name, types=["REPAIRER"])


def labels(api_client, q, **params):
    return [r["label"] for r in api_client.get(URL, {"q": q, **params}).json()]


def test_search_ignores_accents_and_case(api_client, admin, companies):
    api_client.force_authenticate(admin)
    assert labels(api_client, "electro") == ["Électro-Maintenance du Sahel"]


def test_search_tolerates_a_typo(api_client, admin, companies):
    api_client.force_authenticate(admin)
    assert "Schuler Pressen GmbH" in labels(api_client, "Shuler Presen")


def test_search_finds_a_code(api_client, admin, companies):
    api_client.force_authenticate(admin)
    results = api_client.get(URL, {"q": "TI-00002"}).json()
    assert (results[0]["type"], results[0]["link"]) == ("companies", f"/companies/{Company.objects.get(code='TI-00002').id}")


def test_search_never_returns_what_the_user_cannot_read(api_client, org, companies, make_member):
    SiteFactory(organisation=org, code="SFX", name="Usine de Sfax")
    sou = SiteFactory(organisation=org, code="SOU", name="Usine de Sousse")
    Company.objects.create(organisation=OrganisationFactory(), code="Z", name="Schuler Ailleurs", types=["CARRIER"])
    api_client.force_authenticate(make_member("technician", site=sou))

    results = api_client.get(URL, {"q": "usine"}).json() + api_client.get(URL, {"q": "schuler"}).json()

    assert [(r["type"], r["label"]) for r in results] == [("sites", "Usine de Sousse")]


def test_a_too_short_query_returns_nothing(api_client, admin, companies):
    api_client.force_authenticate(admin)
    assert api_client.get(URL, {"q": "s"}).json() == []


def test_types_restrict_the_search(api_client, admin, companies):
    api_client.force_authenticate(admin)
    assert {r["type"] for r in api_client.get(URL, {"q": "schuler", "types": "users"}).json()} == set()
```

- [ ] **Step 2: Vérifier l'échec** — FAIL, 404 sur `/api/v1/search/`.
- [ ] **Step 3: Implémenter** — service et fournisseurs enregistrés dans `CoreConfig.ready()` ; réponse documentée par `SearchResultSerializer(many=True)`.
- [ ] **Step 4: Vérifier** — `203 passed`.

---

### Task 6: Export Excel et CSV des listes (API)

**Files:** Create `backend/apps/core/services/exports.py`, `backend/apps/core/api/exports.py`, `backend/apps/core/tests/test_exports.py` ; Modify `api/sites.py`, `api/users.py`, `api/companies.py`, `schema.yml`.

**Interfaces:**
- Produces:
  - `ExportColumn(header: str, value: Callable[[obj], object])` ; `services.exports.render(rows, columns, *, file_format: Literal["xlsx", "csv"], sheet: str) -> bytes` : XLSX (openpyxl, en-têtes en gras, largeur ajustée, volet figé sous les en-têtes) ou CSV (UTF-8 avec BOM, séparateur `;`, pour Excel en français) ; booléens « Oui » / « Non », listes jointes par « , », dates ISO.
  - `ExportMixin` : action `GET /<ressource>/export/?file_format=xlsx|csv` avec les filtres, la recherche et le tri de la liste ; 10 000 lignes au plus ; permission de la liste ; nom de fichier `<ressource>-<AAAAMMJJ>.<ext>`. La vue déclare `export_name` et `export_columns`.
  - Exports du lot : sites (code, nom, type, pays, gouvernorat, latitude, longitude, actif), utilisateurs (nom, e-mail, langue, actif, rôles « rôle (site) »), tiers (code, raison sociale, types, pays, import, statut, motif, téléphone, e-mail, délai total).

- [ ] **Step 1: Écrire les tests**

```python
import csv
import io

import openpyxl
import pytest

from apps.core.models import Company

pytestmark = pytest.mark.django_db


@pytest.fixture
def companies(org):
    Company.objects.create(organisation=org, code="TI-00001", name="Schuler Pressen GmbH", types=["MACHINE_BUILDER"], country="DE", is_import=True, status="APPROVED")
    Company.objects.create(organisation=org, code="TI-00002", name="Lubrifiants du Centre", types=["DISTRIBUTOR"], status="BLOCKED", status_reason="Livraisons non conformes.")


def test_companies_export_to_excel_with_the_list_filters(api_client, admin, companies):
    api_client.force_authenticate(admin)

    response = api_client.get("/api/v1/companies/export/", {"file_format": "xlsx", "status": "BLOCKED"})

    assert response.status_code == 200
    assert response["Content-Type"] == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    assert 'filename="companies-' in response["Content-Disposition"]
    sheet = openpyxl.load_workbook(io.BytesIO(response.content)).active
    rows = list(sheet.iter_rows(values_only=True))
    assert rows[0][:3] == ("Code", "Raison sociale", "Types")
    assert [row[1] for row in rows[1:]] == ["Lubrifiants du Centre"]


def test_csv_export_is_readable_by_a_french_excel(api_client, admin, companies):
    api_client.force_authenticate(admin)

    content = api_client.get("/api/v1/companies/export/", {"file_format": "csv"}).content

    assert content.startswith("﻿".encode())
    rows = list(csv.reader(io.StringIO(content.decode("utf-8-sig")), delimiter=";"))
    schuler = next(row for row in rows if row[0] == "TI-00001")
    assert "Constructeur de machines" in schuler and "Oui" in schuler


def test_an_unknown_file_format_is_refused(api_client, admin):
    api_client.force_authenticate(admin)
    assert "file_format" in api_client.get("/api/v1/sites/export/", {"file_format": "pdf"}).json()["errors"]


def test_the_export_follows_the_list_permission(api_client, make_member, org):
    from apps.core.tests.factories import SiteFactory

    api_client.force_authenticate(make_member("technician", site=SiteFactory(organisation=org)))
    assert api_client.get("/api/v1/companies/export/", {"file_format": "xlsx"}).status_code == 403


def test_users_export_lists_their_roles(api_client, admin):
    api_client.force_authenticate(admin)
    sheet = openpyxl.load_workbook(io.BytesIO(api_client.get("/api/v1/users/export/", {"file_format": "xlsx"}).content)).active
    assert any("Administrateur (tous les sites)" in str(cell) for row in sheet.iter_rows(values_only=True) for cell in row)
```

- [ ] **Step 2: Vérifier l'échec** — FAIL, 404 sur `/export/`.
- [ ] **Step 3: Implémenter** — service, mixin (paramètre invalide → `ValidationError({"file_format": ["Format attendu : xlsx ou csv."]})`), colonnes des trois ressources ; réponse documentée en `OpenApiTypes.BINARY` avec le paramètre `file_format`.
- [ ] **Step 4: Vérifier** — `208 passed`.

---

### Task 7: Import Excel et CSV avec rapport d'erreurs (API, Celery)

**Files:** Create `backend/apps/core/models/imports.py`, `backend/apps/core/importers/{__init__,suppliers}.py`, `backend/apps/core/services/imports.py`, `backend/apps/core/api/imports.py`, `backend/apps/core/tests/test_imports.py` ; Modify `models/__init__.py`, `tasks.py`, `apps.py`, `config/api_v1.py`, `schema.yml`.

**Interfaces:**
- Consumes: `create_company`, `update_company` (lot 2.1), `services.exports.render` (tâche 6).
- Produces:
  - `ImportStatus` : `PENDING` « En attente », `RUNNING` « En cours », `DONE` « Terminé », `FAILED` « Échec ». `ImportJob(BaseModel)` : `organisation`, `user`, `resource`, `file`, `original_name`, `status`, `rows_total`, `rows_ok`, `errors` (JSON : `[{row, column, message}]`), `finished_at`.
  - `importers.Importer` : `resource`, `label`, `permission` (rôle sur tous les sites exigé), `columns: list[ImportColumn(key, header, required=False, help="")]`, `import_row(values: dict[str, str], *, job) -> None` (lève `RowError(column, message)`). `importers.register(importer)`, `importers.get(resource)`.
  - `services.imports.read_rows(path, original_name) -> tuple[list[str], list[list[str]]]` (XLSX ou CSV `;` ou `,`, UTF-8 avec ou sans BOM) ; `run(job)` : en-têtes reconnus par libellé ou par clé, sans tenir compte des accents ni de la casse ; colonne obligatoire absente → `FAILED` avec l'erreur `{row: 1, column, message: "Colonne obligatoire absente."}` ; chaque ligne dans un point de sauvegarde ; lignes vides ignorées ; `DONE` sinon.
  - Tâche `run_import_job(job_id: str)` (nom `core.run_import_job`) : ne traite qu'un job `PENDING` (idempotente).
  - Importeur `suppliers` « Fournisseurs et tiers » (`core.add_company`) : colonnes `code` « Code », `name` « Raison sociale » (obligatoire), `types` « Types » (obligatoire ; codes ou libellés séparés par des virgules), `country` « Pays » (code ISO ou nom français), `tax_id` « Identifiant fiscal », `phone` « Téléphone », `email` « Adresse e-mail », `address` « Adresse », `manufacturing_days` « Fabrication (j) », `transport_days` « Transport (j) », `customs_days` « Dédouanement (j) ». Tiers retrouvé par code, sinon par raison sociale : mis à jour ; sinon créé (statut « En évaluation »).
  - `/imports/` : `POST` multipart `{resource, file}` → 201 (job `PENDING`, tâche lancée après validation), `GET` (les siens, plus récents d'abord), `GET /imports/{id}/`, `GET /imports/resources/` → `[{resource, label, columns: [{key, header, required, help}]}]` (seulement les ressources permises), `GET /imports/templates/{resource}/` → modèle XLSX (en-têtes + une ligne d'exemple).

- [ ] **Step 1: Écrire les tests**

```python
import io

import openpyxl
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.core.models import Company, ImportJob

pytestmark = pytest.mark.django_db

URL = "/api/v1/imports/"
HEADER = "Raison sociale;Types;Pays;Fabrication (j)\n"


def csv_file(body: str, name="tiers.csv"):
    return SimpleUploadedFile(name, ("﻿" + body).encode("utf-8"), content_type="text/csv")


@pytest.fixture
def run_import(api_client, django_capture_on_commit_callbacks):
    def send(content, resource="suppliers"):
        with django_capture_on_commit_callbacks(execute=True):
            response = api_client.post(URL, {"resource": resource, "file": content}, format="multipart")
        return response

    return send


def test_valid_rows_are_imported_and_invalid_ones_reported(api_client, admin, run_import):
    api_client.force_authenticate(admin)
    body = HEADER + "Hydraulique Sfax;Réparateur;TN;5\n;Distributeur;TN;0\nSKF Tunisie;Vendeur;TN;0\n"

    created = run_import(csv_file(body))

    job = api_client.get(f"{URL}{created.json()['id']}/").json()
    assert (job["status"], job["rows_total"], job["rows_ok"]) == ("DONE", 3, 1)
    assert job["errors"] == [
        {"row": 3, "column": "Raison sociale", "message": "Ce champ est obligatoire."},
        {"row": 4, "column": "Types", "message": "Type inconnu : Vendeur."},
    ]
    company = Company.objects.get(name="Hydraulique Sfax")
    assert (company.types, company.manufacturing_days, company.code) == (["REPAIRER"], 5, "TI-00001")


def test_an_existing_company_is_updated_rather_than_duplicated(api_client, admin, run_import):
    api_client.force_authenticate(admin)
    run_import(csv_file(HEADER + "Hydraulique Sfax;Réparateur;TN;5\n"))
    run_import(csv_file(HEADER + "hydraulique sfax;Réparateur;TN;9\n"))
    assert list(Company.objects.values_list("manufacturing_days", flat=True)) == [9]


def test_a_missing_required_column_fails_the_job(api_client, admin, run_import):
    api_client.force_authenticate(admin)
    job = run_import(csv_file("Pays;Types\nTN;Réparateur\n")).json()
    job = api_client.get(f"{URL}{job['id']}/").json()
    assert job["status"] == "FAILED"
    assert job["errors"] == [{"row": 1, "column": "Raison sociale", "message": "Colonne obligatoire absente."}]


def test_an_excel_file_is_accepted(api_client, admin, run_import):
    workbook = openpyxl.Workbook()
    workbook.active.append(["Raison sociale", "Types", "Pays"])
    workbook.active.append(["Siemens", "Fabricant de composants, Distributeur", "Allemagne"])
    buffer = io.BytesIO()
    workbook.save(buffer)
    api_client.force_authenticate(admin)

    run_import(SimpleUploadedFile("tiers.xlsx", buffer.getvalue()))

    company = Company.objects.get(name="Siemens")
    assert (sorted(company.types), str(company.country), company.is_import) == (["COMPONENT_MANUFACTURER", "DISTRIBUTOR"], "DE", True)


def test_running_a_job_twice_imports_once(admin, run_import, api_client):
    from apps.core.tasks import run_import_job

    api_client.force_authenticate(admin)
    job_id = run_import(csv_file(HEADER + "Festo;Distributeur;TN;0\n")).json()["id"]
    run_import_job(job_id)
    assert Company.objects.filter(name="Festo").count() == 1


def test_a_reader_cannot_import(api_client, make_member, run_import):
    api_client.force_authenticate(make_member("storekeeper"))
    assert run_import(csv_file(HEADER)).status_code == 403
    assert api_client.get(f"{URL}resources/").json() == []


def test_the_template_lists_the_columns(api_client, admin):
    api_client.force_authenticate(admin)
    response = api_client.get(f"{URL}templates/suppliers/")
    header = next(openpyxl.load_workbook(io.BytesIO(response.content)).active.iter_rows(values_only=True))
    assert header[:3] == ("Code", "Raison sociale", "Types")


def test_jobs_are_private_to_their_author(api_client, admin, make_member, run_import):
    api_client.force_authenticate(admin)
    job_id = run_import(csv_file(HEADER + "Festo;Distributeur;TN;0\n")).json()["id"]
    api_client.force_authenticate(make_member("admin"))
    assert api_client.get(f"{URL}{job_id}/").status_code == 404
    assert ImportJob.objects.count() == 1
```

- [ ] **Step 2: Vérifier l'échec** — FAIL (`cannot import name 'ImportJob'`).
- [ ] **Step 3: Implémenter** — modèle (`makemigrations core -n imports`), lecteur, service, importeur, tâche, API ; fichier ni XLSX ni CSV → erreur de champ « Fichier Excel (.xlsx) ou CSV attendu. » ; ressource inconnue ou non permise → 403 (ou 400 si inconnue : « Ressource d'import inconnue. ») ; `ENUM_NAME_OVERRIDES["ImportStatusEnum"]`.
- [ ] **Step 4: Vérifier** — `216 passed`, ruff, migrations, schéma.

---

### Task 8: Frontend : cloche des notifications et préférences

**Files:** Create `frontend/src/features/notifications/{api.ts,NotificationsMenu.tsx,NotificationPreferencesPage.tsx,notifications.test.tsx}` ; Modify `Topbar.tsx`, `router.tsx`, locales ; `npm run api:types`.

**Interfaces:**
- Produces: `NotificationsMenu` (bouton « Notifications » avec la pastille du nombre non lu, interrogé toutes les 30 s ; menu des 10 dernières, clic → marquée lue puis navigation vers son lien ; « Tout marquer comme lu » ; « Régler mes notifications » → `/account/notifications`). Page `/account/notifications` : tableau des événements (`label`) avec cases « Dans l'application » et « Par e-mail », bouton « Enregistrer » (`PUT`). Menu utilisateur : entrée « Mes notifications ».

- [ ] **Step 1: Écrire les tests** (`notifications.test.tsx`) :
  - « affiche le nombre de notifications non lues » : `GET unread-count/` → `{count: 3}` ; `expect(await screen.findByRole("button", { name: "Notifications (3 non lues)" })).toBeInTheDocument()`.
  - « ouvre une notification et la marque comme lue » : liste `[{id, title: "Nouvel accès : Technicien — SFX", link: "/administration/sites", read_at: null, …}]` ; clic sur le bouton puis sur l'élément de menu « Nouvel accès : Technicien — SFX » ; `POST …/{id}/read/` reçu et `router.state.location.pathname === "/administration/sites"`.
  - « marque tout comme lu » : clic sur « Tout marquer comme lu » → `POST read-all/` reçu.
  - « enregistre les préférences » : `/account/notifications`, décocher « Par e-mail — Stock bas », « Enregistrer » → corps `PUT` contenant `{event_type: "LOW_STOCK", in_app: true, email: false}`.
- [ ] **Step 2: Vérifier l'échec**, **Step 3: Implémenter**, **Step 4: Vérifier** — `npm test` → `78 passed`, lint, typage.

---

### Task 9: Frontend : documents et commentaires sur la fiche d'un tiers

**Files:** Create `frontend/src/lib/api/files.ts`, `frontend/src/features/attachments/{api.ts,DocumentsPanel.tsx,CommentsPanel.tsx,attachments.test.tsx}` ; Modify `features/companies/CompanyPage.tsx`, locales.

**Interfaces:**
- Produces:
  - `downloadFile(path: string, fallbackName: string): Promise<void>` (requête authentifiée par le client API, `parseAs: "blob"`, nom lu dans `Content-Disposition`) ; `uploadForm(path, fields: Record<string, string | Blob>)` (multipart).
  - `DocumentsPanel({ target, canEdit })` : liste (type, titre, nom, taille lisible, date, auteur), bouton de téléchargement « Télécharger {{title}} », suppression par `ConfirmDialog`, formulaire d'ajout (« Type », « Titre », « Fichier », bouton « Ajouter le document »).
  - `CommentsPanel({ target })` : fil chronologique (auteur, date, texte), zone « Votre commentaire » et bouton « Publier », suppression de ses propres commentaires.
  - Fiche d'un tiers : onglets « Documents » et « Commentaires » ajoutés.

- [ ] **Step 1: Écrire les tests** (`attachments.test.tsx`, sur `/companies/<id>`) :
  - « liste les documents du tiers » : onglet « Documents », ligne « Catalogue 2026 » visible ; la requête `GET /documents/` porte `target=core.company:<id>`.
  - « ajoute un document » : choisir « Catalogue » dans « Type », saisir « Catalogue 2026 » dans « Titre », `user.upload(screen.getByLabelText("Fichier"), new File(["%PDF"], "cat.pdf", { type: "application/pdf" }))`, « Ajouter le document » → la requête `POST /documents/` reçue est en `multipart/form-data` et contient `target` et `kind=CATALOGUE`.
  - « publie un commentaire » : onglet « Commentaires », saisir « Délai confirmé. », « Publier » → corps `{target: "core.company:<id>", body: "Délai confirmé."}`.
  - « ne propose la suppression que pour ses commentaires » : deux commentaires, `can_delete` vrai puis faux → un seul bouton « Supprimer le commentaire ».
- [ ] **Step 2 à 4** — `npm test` → `82 passed`, lint, typage.

---

### Task 10: Frontend : recherche globale Ctrl+K

**Files:** Create `frontend/src/features/search/{api.ts,CommandPalette.tsx,search.test.tsx}` ; Modify `Topbar.tsx`, `components/layout/AppShell.tsx`, locales.

**Interfaces:**
- Produces: `CommandPalette` monté dans `AppShell`, ouvert par Ctrl+K (ou Cmd+K) et par le bouton « Rechercher… Ctrl+K » de la barre du haut ; champ « Rechercher dans GMAO Project » ; requête `GET /search/?q=` après 250 ms sans frappe et à partir de 2 caractères ; résultats groupés par type (`type_label`), plus les pages de la barre latérale autorisées dont le libellé contient la saisie (groupe « Pages ») ; flèches haut/bas pour se déplacer, Entrée ou clic pour ouvrir le lien, Échap pour fermer.

- [ ] **Step 1: Écrire les tests** :
  - « s'ouvre avec Ctrl+K » : `await user.keyboard("{Control>}k{/Control}")` → `getByRole("dialog")` contient le champ « Rechercher dans GMAO Project ».
  - « affiche les résultats et ouvre le choisi » : réponse `[{type: "companies", type_label: "Tiers", label: "Schuler Pressen GmbH", link: "/companies/<id>", …}]` ; saisir « schuler », clic sur l'option « Schuler Pressen GmbH » → `pathname === "/companies/<id>"`.
  - « propose les pages autorisées » : saisir « util » → option « Utilisateurs » (groupe « Pages ») présente pour l'administrateur.
  - « navigue au clavier » : deux résultats, `{ArrowDown}` puis `{Enter}` → lien du second.
- [ ] **Step 2 à 4** — `npm test` → `86 passed`, lint, typage.

---

### Task 11: Frontend : vues enregistrées et export des listes

**Files:** Create `frontend/src/features/saved-views/{api.ts,SavedViewMenu.tsx}`, `frontend/src/components/ExportMenu.tsx`, `frontend/src/features/saved-views/saved-views.test.tsx` ; Modify `features/companies/CompaniesPage.tsx`, `features/sites/SitesPage.tsx`, `features/users/UsersPage.tsx`, locales.

**Interfaces:**
- Produces:
  - `SavedViewMenu({ resource, current: Record<string, unknown>, onApply(filters) })` : liste « Vue » (vues de l'utilisateur et vues partagées, « Vue par défaut » d'abord appliquée au chargement), bouton « Enregistrer la vue » (boîte : « Nom de la vue », « Partager avec l'organisation », « Vue par défaut »), suppression de ses vues.
  - `ExportMenu({ path, name, params })` : bouton « Exporter » avec « Excel (.xlsx) » et « CSV » → `downloadFile(path + "?file_format=…&" + filtres)`.
  - Liste des tiers : `SavedViewMenu` (filtres `status`, `type`, `search`) et `ExportMenu` ; listes des sites et des utilisateurs : `ExportMenu`.

- [ ] **Step 1: Écrire les tests** :
  - « enregistre la vue courante » : liste des tiers, filtre « Statut » = « Bloqué », « Enregistrer la vue », nom « Fournisseurs bloqués », « Enregistrer » → corps `{resource: "companies", name: "Fournisseurs bloqués", filters: {status: "BLOCKED"}}`.
  - « applique une vue enregistrée » : vue `{filters: {status: "BLOCKED"}}` choisie dans « Vue » → la requête suivante de `GET /companies/` porte `status=BLOCKED`.
  - « exporte la liste filtrée » : filtre « Statut » = « Agréé », « Exporter » puis « Excel (.xlsx) » → requête `GET /companies/export/` avec `file_format=xlsx` et `status=APPROVED` (`URL.createObjectURL` remplacé par un bouchon dans le test).
- [ ] **Step 2 à 4** — `npm test` → `89 passed`, lint, typage.

---

### Task 12: Frontend : écran des imports

**Files:** Create `frontend/src/features/imports/{api.ts,ImportsPage.tsx,imports.test.tsx}` ; Modify `router.tsx`, `Sidebar.tsx`, locales.

**Interfaces:**
- Produces: route `/administration/imports` (entrée « Imports », icône `FileUp`, visible si `GET /imports/resources/` n'est pas vide ; garde : utilisateur connecté, l'écran affiche « Aucun import autorisé. » sinon). Écran : liste « Données à importer », lien « Télécharger le modèle », colonnes attendues (obligatoires marquées), champ « Fichier », bouton « Importer » ; suivi du job (interrogé toutes les 2 s tant qu'il est « En attente » ou « En cours ») : « {{ok}} lignes importées sur {{total}} » et tableau des erreurs (« Ligne », « Colonne », « Erreur ») ; historique des derniers imports.

- [ ] **Step 1: Écrire les tests** :
  - « affiche les colonnes attendues » : ressource « Fournisseurs et tiers » avec la colonne « Raison sociale (obligatoire) ».
  - « importe un fichier et affiche le rapport » : `POST /imports/` → job `PENDING`, puis `GET /imports/{id}/` → `DONE`, `rows_total: 3`, `rows_ok: 1`, deux erreurs ; texte « 1 lignes importées sur 3 » et cellule « Type inconnu : Vendeur. ».
  - « indique l'absence d'import autorisé » : `resources` vide → « Aucun import autorisé. ».
- [ ] **Step 2 à 4** — `npm test` → `92 passed`, lint, typage.

---

### Task 13: Documentation et vérification de bout en bout

**Files:** Modify `README.md`, `CLAUDE.md`, `docs/conception/00-synthese.md` (écart E25), `02-modele-de-donnees.md`, `03-api.md`.

- [ ] **Step 1: Documentation** — écart E25 (« Écarts à la conception » de ce plan) ; README : cloche et préférences, documents et commentaires des tiers, Ctrl+K, vues enregistrées, export, imports (modèle et rapport), variable `DOCUMENT_MAX_SIZE` ; CLAUDE.md : état d'avancement (lot 2 terminé, en attente des retours de l'utilisateur).
- [ ] **Step 2: Suites complètes** — backend `216 passed`, ruff, `makemigrations --check`, schéma sans avertissement ; frontend `92 passed`, lint, typage, Prettier, build.
- [ ] **Step 3: Pile de développement** — `docker compose up -d --build` (nouvelles dépendances), `migrate`, `seed_demo` ; par l'API : notification de bienvenue de l'admin, recherche « schuler », export XLSX des tiers, import CSV de deux fournisseurs avec une ligne fausse, document PDF attaché à un tiers puis téléchargé.
- [ ] **Step 4: Vérifications manuelles (pour l'utilisateur)** — Ctrl+K ; cloche et préférences ; documents et commentaires d'un tiers ; vue enregistrée et export ; import avec le modèle téléchargé.
