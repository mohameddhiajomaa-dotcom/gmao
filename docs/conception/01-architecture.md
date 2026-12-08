# 01 — Architecture et arborescence

> Proposition v0.5, à valider. Spécification de référence : [SPEC.md](../SPEC.md). Les décisions référencées (D…, E…) sont dans la [synthèse](00-synthese.md).

## 1. Vue d'ensemble

```mermaid
flowchart LR
  subgraph Clients
    W["Navigateur<br/>SPA React"]
    M["Mobile technicien<br/>PWA hors-ligne"]
    S["Capteurs / passerelle IoT<br/>(phase 4)"]
  end
  subgraph Compose["Docker Compose"]
    F["frontend<br/>Nginx : SPA + relais /api"]
    B["backend<br/>Django + DRF (Gunicorn)"]
    WK["worker<br/>Celery"]
    BT["beat<br/>Celery beat"]
    DB[("db<br/>PostgreSQL 16")]
    R[("redis<br/>broker, cache, limites de débit")]
    V[("volume media<br/>documents, plans, photos")]
    MP["mailpit<br/>SMTP de dev"]
  end
  T["Tuiles OpenStreetMap<br/>(carte multi-sites)"]
  W --> F
  M --> F
  W -.-> T
  S -->|"API REST + clé d'API"| F
  F -->|"/api"| B
  B --> DB
  B --> R
  B --> V
  BT -->|"planifie"| R
  R -->|"tâches"| WK
  WK --> DB
  WK --> V
  WK -->|"e-mails"| MP
```

Le navigateur et la PWA ne parlent qu'à Nginx (service `frontend`), qui sert l'application et relaie `/api` vers Django. Seule la carte multi-sites (phase 3) charge des tuiles externes ; les plans d'usine sont des images servies par l'application. Les traitements longs ou planifiés passent par Celery : génération des préventifs, alertes, calculs de réapprovisionnement, relances fournisseurs, e-mails, imports, conversion des plans PDF, rapports, ML.

### 1.1 Services Docker Compose

| Service | Rôle | Port (dev) |
|---|---|---|
| `db` | PostgreSQL 16 avec les extensions `pg_trgm` (recherche floue) et `unaccent`. | 5432 |
| `redis` | Broker Celery, cache, compteurs de limitation de débit. | 6379 |
| `backend` | Django + Gunicorn. Au démarrage : migrations, puis jeu de démonstration si la base est vide et que `SEED_DEMO=true`. | 8000 |
| `worker` | Même image, `celery worker`. | – |
| `beat` | Même image, `celery beat` ; planning stocké en base (django-celery-beat). | – |
| `frontend` | En dev : serveur Vite. En prod : build statique servi par Nginx, qui relaie `/api`. | 5173 / 80 |
| `mailpit` | Dev uniquement (E8). | 8025 |

Lancement en une commande : `docker compose up`. Un `docker-compose.override.yml` ajoute les montages de code et les ports de dev.

### 1.2 Versions

| Composant | Version | Remarque |
|---|---|---|
| Python | 3.13 | ≥ 3.12 exigé |
| Django | 5.2 LTS | Support étendu jusqu'en avril 2028 |
| PostgreSQL | 16 | Imposé |
| Redis | 7 | |
| Node.js | 24 LTS | Build du frontend uniquement |
| React | 19 | TypeScript en mode strict |

Dépendances figées par fichier de verrouillage : `uv.lock` côté Python, `package-lock.json` côté frontend.

## 2. Backend

### 2.1 Apps Django

Les 11 apps de domaine sont celles de SPEC.md (« Exigences non fonctionnelles »). `common` n'est pas une app de domaine : c'est un paquet Python technique, sans modèle ni migration (écart justifié E20).

| App | Responsabilité | Phases |
|---|---|---|
| `common` (paquet technique) | Briques sans modèle métier : modèles abstraits de base, permissions, pagination, filtres, format d'erreur, montants, fuseaux. | 1 |
| `core` | Organisation, sites, utilisateurs, rôles, listes de valeurs, unités, numérotation, centres de coût, **tiers** (fournisseurs, constructeurs…) et leurs contacts, **alertes**, audit, notifications, documents, commentaires, vues sauvegardées, imports, recherche globale, synchronisation mobile, clés d'API des intégrations (ERP, capteurs). | 1 ; alertes en 2A |
| `locations` | **Emplacements** (site → bâtiment → niveau → zone/atelier → ligne → poste), **plans d'usine** (import, calibrage), zones dessinées, points de sécurité ; carte multi-sites. | 1 ; 2B (plans) ; 3 (carte, cartes de chaleur) |
| `inventory` | **Catalogue** (familles, articles, références, équivalences, lots, unités sérialisées) ; **stock** (magasins, emplacements de rangement, soldes, mouvements, CUMP, réservations, inventaires, réapprovisionnement, ruptures, analyses). | 1 (catalogue) ; 2A ; 3 (analyses) |
| `assets` | **Machines** et familles, **composants**, nomenclatures, fournisseurs de la machine, **modèles de machine**, mouvements et positions sur le plan, poses et déposes ; compteurs et usage ; **paramétrage** (paramètres, recettes, gestion des modifications, programmes automates). | 1 ; 2A (remplacement) ; 2B (compteurs, paramétrage, positions) ; 3 (rotables) |
| `people` | **Personnel** : fiche, services, fonctions, équipes, métiers et coûts horaires ; calendriers, astreintes, absences ; compétences, formation machine, habilitations, aptitude ; formations, EPI, accueil sécurité, externes, feuilles de temps ; journal d'accès aux données sensibles. | 1 ; 2B ; 3 |
| `work` | DI, OT et toutes leurs lignes, workflow, codes de défaillance, permis, LOTO, remplacement de composants, réparations de rotables, incidents, PDF ; planning et affectation intelligente. | 1 ; 2A (remplacement) ; 2B (planning) ; 3 |
| `preventive` | Gammes et kits, routes d'inspection, plans PM, déclencheurs, génération, prévisionnel ; plans PM des modèles de machine. | 2B |
| `purchasing` | Conditions d'achat et historique des prix ; DA et approbations ; BC, suivi des commandes et relances ; réceptions, conformité et non-conformités ; contrats ; demandes de prix et offres ; évaluation des fournisseurs ; risque d'approvisionnement. | 2A ; 3 (demandes de prix, évaluation, risques) |
| `reliability` | AMDEC, Pareto, MTBF/MTTR (dont par type de composant) ; Weibull. | 3 ; 4 (Weibull) |
| `monitoring` | Points de mesure, mesures, ingestion IoT, score de santé, ML. | 4 |
| `analytics` | KPI, widgets du tableau de bord, rapports, instantanés. | 1 (base) ; 3 |

### 2.2 Organisation interne d'une app

```text
apps/work/
├── models/          # un fichier par agrégat : work_order.py, work_request.py, failure_code.py…
├── services/        # commandes : règles métier, transactions, audit
├── selectors/       # lectures optimisées (listes, agrégats, KPI)
├── api/             # serializers.py, views.py, filters.py, urls.py
├── workflow.py      # transitions et gardes du workflow OT
├── tasks.py         # tâches Celery (appellent des services, jamais de logique propre)
├── admin.py
├── migrations/
└── tests/           # factories.py, test_services_*.py, test_api_*.py
```

**Chemin d'une écriture :** vue → sérialiseur (validation de forme) → service (règles, transaction, journal) → modèles. Les effets asynchrones partent via `transaction.on_commit` → Celery.

Exemple de style pour un service (illustratif) :

```python
# apps/work/services/workflow.py
@transaction.atomic
def transition(*, work_order: WorkOrder, to_status: WorkOrderStatus, user: User, comment: str = "") -> WorkOrder:
    wo = WorkOrder.objects.select_for_update().get(pk=work_order.pk)
    rule = get_transition_or_raise(wo, to_status)                 # transition configurée pour ce type d'OT ?
    require_site_perm(user, rule.required_permission, wo.site_id) # RBAC (règle 18)
    for guard in GUARDS.get(to_status.base_state, ()):            # LOTO avant IN_PROGRESS, règle 1 avant CLOSED…
        guard(wo)                                                 # lève BusinessRuleError avec un message en français
    ...                                                           # met à jour le statut, écrit l'historique
    transaction.on_commit(lambda: notify_status_changed.delay(wo.pk))
    return wo
```

### 2.3 Dépendances entre apps

```mermaid
flowchart BT
  common
  core --> common
  locations --> core
  inventory --> locations
  assets --> inventory
  people --> assets
  work --> assets & people & inventory
  preventive --> work
  purchasing --> work
  reliability --> preventive
  monitoring --> preventive
  analytics --> purchasing & reliability & monitoring
```

- Une flèche signifie « importe les services de » (dépendance directe ou transitive). Une app n'écrit jamais directement dans les modèles d'une autre : elle passe par ses services.
- `inventory` dépend de `locations` parce qu'un magasin est placé sur un plan ; `assets` dépend de `locations` (emplacement d'une machine) et d'`inventory` (nomenclatures, pièce de remplacement). La position d'une machine sur le plan (`AssetPosition`) et le lien machine ↔ points de consignation vivent dans `assets`, pour que `locations` ne connaisse pas les machines.
- **Exception assumée** : quelques clés étrangères « vers le haut », déclarées par chaîne et sans import de code (ex. `StockMovement.work_order`, `MountingHistory.removal_work_order`, `Alert.asset`).
- **Inversion de dépendance pour les modèles de machine** : `assets` crée la machine, son arbre, ses nomenclatures et ses paramètres, puis appelle les *extensions* enregistrées au démarrage par `preventive` (plans PM) et `monitoring` (points de mesure), dans la même transaction. `assets` n'importe jamais ces apps. Même principe pour la copie d'une nouvelle version du modèle (`register_version_extension`, lot 16.2 : plans PM du modèle).
- **Orchestration** : les opérations qui touchent plusieurs domaines vivent dans l'app la plus haute concernée. Exemple : le remplacement d'un composant est dans `work`, qui appelle `inventory` (sortie, état de l'unité) et `assets` (pose, dépose, arbre).

### 2.4 Conventions transverses

- **Modèles de base** (`common`) : `BaseModel` (id UUID v7, dates et auteurs), `SoftDeleteModel`, `SiteScopedModel`, `VersionedModel` (verrou optimiste).
- **Cloisonnement** : `SiteScopedViewSet` filtre chaque `get_queryset()` sur les sites autorisés et vérifie le site à l'écriture. Un objet d'un site non autorisé renvoie 404.
- **Données sensibles** : jamais dans les sérialiseurs standard. Elles passent par des endpoints dédiés (`/employees/{id}/sensitive/`) protégés par une permission spécifique ; chaque lecture écrit une `PersonalDataAccessLog` (D24).
- **Alertes** : un service unique `raise_alert(type, source, severity, dedup_key, …)` crée l'alerte si aucune n'est ouverte pour la même clé, notifie les destinataires et déclenche l'action liée (DI, DA).
- **Montants** en `Decimal(14,3)` (TND à 3 décimales) ; quantités en `Decimal(12,3)` ; heures en `Decimal(8,2)`. Jamais de `float`. Calculs statistiques (réapprovisionnement, Weibull) avec NumPy et SciPy, résultats arrondis avant stockage.
- **Dates** : stockées en UTC, affichées dans le fuseau du site (défaut `Africa/Tunis`). Les heures ouvrées viennent des calendriers de travail du site.
- **i18n** : `gettext` ; messages d'erreur en français, avec un catalogue anglais.
- **Documents générés** : WeasyPrint (HTML/CSS → PDF) pour les bons de travail, BC, demandes de prix, étiquettes et rapports ; openpyxl pour Excel ; segno (QR) et python-barcode (Code 128) pour les étiquettes d'articles, d'emplacements et de machines.
- **Plans d'usine** : un PDF importé est converti en image par pypdfium2 dans une tâche Celery ; PNG, JPG et SVG sont servis tels quels.
- **Fichiers** : volume Docker, servis par une vue qui vérifie les droits puis délègue l'envoi à Nginx (`X-Accel-Redirect`). Pas d'accès public à `/media`.

## 3. Sécurité et protection des données

- **Authentification** : voir D11. Réinitialisation du mot de passe par lien e-mail à usage unique, valable 1 h.
- **Mots de passe** : Argon2 et validateurs Django.
- **CORS** : django-cors-headers, origines autorisées lues dans `.env`. Cookie de refresh accepté uniquement sur `/api/v1/auth/refresh/`, avec contrôle CSRF.
- **Limitation de débit** : connexion 5/min par IP et par identifiant ; réinitialisation 3/h ; API IoT par clé.
- **En-têtes** (Nginx) : HSTS, CSP stricte, `X-Content-Type-Options`, `Referrer-Policy`.
- **Fichiers envoyés** : taille maximale, liste blanche de types MIME vérifiée sur le contenu, noms régénérés.
- **Secrets** : uniquement dans `.env` (non versionné) ; `.env.example` documente chaque variable.
- **Données personnelles** (loi organique 2004-63, RGPD) :
  - minimisation : ni date de naissance, ni donnée médicale, types d'absence génériques, aptitude réduite à un statut et une date ;
  - accès restreint par rôle **et** journalisé pour les données sensibles (contact d'urgence, aptitude, taux individuel, indicateurs individuels) ;
  - export des données d'une personne (JSON + PDF lisible) ;
  - anonymisation sur demande : identité remplacée par un pseudonyme, photo et contact d'urgence effacés, historique technique conservé ;
  - indicateurs individuels réservés au responsable et présentés comme outil d'organisation et de formation (pas de classement entre personnes).

### 3.1 Matrice des rôles (rôles système, modifiables par copie)

L = lecture · C = création · M = modification · « Tout » = lecture, création, modification, suppression et actions.

Les 10 rôles de SPEC.md, dans l'ordre de la spécification, plus le rôle **Responsable HSE** (E57, 2026-11-17) : lecture des sites, emplacements, machines, OT et habilitations, création de DI, **modification de la sécurité des machines** (droit partagé avec le responsable maintenance et les méthodes ; lue par tout lecteur de la machine). Montants de main-d'œuvre des OT et des indicateurs (E56) : responsable maintenance, Direction et administrateur seulement.

| Domaine | Admin | Resp. maint. | Méthodes / Planif. | Chef d'équipe | Technicien | Magasinier | Acheteur | RH | Demandeur | Direction |
|---|---|---|---|---|---|---|---|---|---|---|
| Administration (sites, utilisateurs, rôles, paramètres) | Tout | L | L | – | – | – | – | – | – | L |
| Listes de valeurs, numérotation, workflow | Tout | M | M | – | – | – | – | – | – | L |
| Emplacements, plans d'usine | Tout | Tout | Tout (édition du plan) | L | L | L | – | – | L | L |
| Machines, composants, modèles, nomenclatures | Tout | Tout | Tout | L + relevés | L + relevés | L | L | – | L (sélection) | L |
| Paramètres, recettes, programmes automates | Tout | Tout + approuver (règle 4, Q16) | C, M (demandes) | C, M (demandes) + relevés réels | L + relevés réels | – | – | – | – | L |
| DI | Tout | Tout + tri | Tout + tri | C, L | C, L | C, L | C, L | C, L | C, L (les siennes) | L |
| OT | Tout | Tout + approuver + clôturer | C, M, planifier | L ; exécuter et réaffecter les OT de son équipe | L ; exécuter ses OT (Q8) | L ; sortir les pièces | L | – | – | L |
| Gammes, plans PM | Tout | Tout | Tout | L | L | – | – | – | – | L |
| Planning, affectation | Tout | Tout | Tout | L, M (son équipe) | L (son planning) | – | – | – | – | L |
| Personnel : fiche professionnelle | Tout | Tout | L | L (son équipe) | L (sa fiche) | – | – | Tout | – | L |
| Personnel : données sensibles | Tout (seul à voir le taux individuel) | L (contact d'urgence, aptitude, indicateurs individuels) | – | – | – | – | – | L, M (contact d'urgence, aptitude) | – | – |
| Coûts horaires standard (saisie, import contrats / ERP) | Tout | Tout | – | – | – | – | – | L | – | L |
| Compétences, habilitations, formations, EPI | Tout | Tout | L | L (son équipe) | L (les siennes) | – | – | Tout | – | L |
| Feuilles de temps | Tout | Tout | L | Valider (son équipe) | C (la sienne) | – | – | L | – | – |
| Catalogue de pièces | Tout | Tout | Tout | L | L | Tout | L ; M (références fournisseurs) | – | – | L |
| Stock, mouvements, inventaires | Tout | L + valider les écarts | L | L ; sorties sur les OT de son équipe | L ; sorties sur ses OT | Tout | L | – | – | L |
| Fournisseurs, conditions d'achat | Tout | L | L | – | – | L | Tout | – | – | L |
| DA | Tout | C + approuver (≤ seuil, Q6) | C | C | – | C | Tout | – | – | L |
| BC, réceptions, non-conformités | Tout | L | L | – | – | Réceptions, non-conformités | Tout | – | – | L |
| Suivi des commandes (accusés de réception, reports, expéditions, relances) | Tout | L | L | L | – | L ; expéditions | Tout | – | – | L |
| Demandes de prix, évaluation des fournisseurs | Tout | L | L | – | – | – | Tout | – | – | L |
| AMDEC, fiabilité | Tout | Tout | Tout | L | L | – | – | – | – | L |
| Surveillance, santé | Tout | Tout | Tout | Saisie, L | Saisie, L | – | – | – | – | L |
| KPI, rapports | Tout | Tout | Tout | Indicateurs de son équipe | Ses indicateurs | Stock | Achats | Personnel (agrégé) | – | L (tout) |

Droits liés à l'objet : « son équipe » = les membres des équipes dont la personne est chef (`Team.leader`). OT (lot 6.1, E32) : `work.execute_own_workorder` vaut pour les OT dont la fiche liée au compte est responsable ou intervenant prévu ; `work.execute_team_workorder` pour les OT d'une équipe dirigée ou dont un intervenant prévu en est membre ; le demandeur ne lit que ses DI (`work.view_own_workrequest`). Le chef d'équipe ne voit pas les données sensibles ni les indicateurs individuels (réservés au responsable, SPEC 9.10). Chacun lit sa propre fiche, ses habilitations, ses formations et son planning. Le frontend masque les actions non autorisées, mais seule l'API fait foi (règle 18).

## 4. Tâches asynchrones

Toutes les heures sont en `Africa/Tunis`. Chaque tâche est idempotente : la relancer ne crée ni doublon d'OT, ni double e-mail, ni double DA ou alerte.

| Tâche | Déclenchement | Phase |
|---|---|---|
| `send_notification_email` | À la création d'une notification (`on_commit`) | 1 |
| `run_import_job` | À l'envoi d'un fichier d'import | 1 |
| `check_stock_thresholds` | Après chaque mouvement qui baisse le disponible (`on_commit`), plus un contrôle chaque nuit : règles 9 et 10 | 2A |
| `recompute_replenishment_policies` | Le 1ᵉʳ du mois à 04:00 | 2A |
| `send_po_reminders` | Chaque jour à 08:00 : demandes de confirmation, rappels avant la date promise, relances après, escalade (règles du § 14.3 du modèle de données) | 2A |
| `refresh_order_risks` | Chaque jour à 06:30, et à chaque changement de date promise, d'arrivée prévue ou de date de besoin : lignes de BC « à risque » | 2A |
| `notify_expiring_contracts` | Chaque jour à 06:00 | 2A |
| `update_component_usage` | À chaque relevé de compteur | 2B |
| `check_component_life` | Chaque jour à 05:00 (contrôle de sécurité) | 2B |
| `evaluate_parameter_reading` | À chaque relevé de paramètre | 2B |
| `remind_pending_parameter_changes` | Chaque jour à 08:00 | 2B |
| `generate_preventive_work_orders` | Chaque jour à 02:00, plus un bouton « Générer maintenant » | 2B |
| `notify_overdue_pm` | Chaque jour à 07:00 | 2B |
| `notify_expiring_certifications` | Chaque jour à 06:00 : J-60 et J-30, à la personne et à son responsable | 2B |
| `notify_on_call` | À la création d'une DI urgente hors heures ouvrées | 2B |
| `flag_absence_impacts` | À la déclaration d'une absence | 2B |
| `check_single_holder_skills` | Chaque lundi à 06:00 | 2B |
| `convert_floor_plan` | À l'import d'un plan PDF | 2B |
| `compute_supplier_evaluations` | Le 1ᵉʳ du mois à 05:00 | 3 |
| `notify_ppe_renewals` / `notify_safety_induction_expiry` | Chaque jour à 06:00 | 3 |
| `refresh_kpi_snapshots` | Chaque nuit à 03:00 | 3 |
| `render_report_export` | À la demande | 3 |
| `evaluate_measurement` / `compute_health_scores` / `train_anomaly_models` / `score_anomalies` | Ingestion / nuit / semaine / heure | 4 |

## 5. Frontend

### 5.1 Choix

| Besoin | Choix |
|---|---|
| Routage | TanStack Router : paramètres d'URL typés, filtres de liste partageables par lien. |
| Données serveur | TanStack Query, sans store global ; un contexte React pour la session et le site courant. |
| Tables | TanStack Table dans un `DataTable` générique (pagination et tri serveur, colonnes configurables, sélection, actions groupées). La matrice de polyvalence et le tableau comparatif des offres utilisent la même base. |
| Formulaires | React Hook Form + Zod, messages d'erreur en français ; erreurs de l'API rattachées aux champs. |
| UI | shadcn/ui + Tailwind v4, icônes lucide, thème clair et sombre par variables CSS. |
| i18n | react-i18next (fr par défaut, en) ; date-fns dans le fuseau du site ; `Intl.NumberFormat` pour le TND à 3 décimales. |
| Graphiques | Recharts (KPI, courbes de prix, Pareto, charge/capacité). |
| Calendrier / Gantt | FullCalendar, y compris la vue chronologique par ressource (technicien, équipe) de FullCalendar Premium, utilisable gratuitement pour un projet personnel non commercial (Q2). À revoir si le projet devient commercial (licence payante ou SVAR React Gantt). |
| Carte et plans | Leaflet + react-leaflet (licence : E5) ; `CRS.Simple` pour les plans d'usine ; Leaflet-Geoman (version gratuite) pour dessiner zones et placer les machines ; leaflet.heat pour les cartes de chaleur. |
| Organigramme | React Flow avec mise en page automatique (dagre). |
| Scan | API `BarcodeDetector` (QR, Code 128, EAN) avec une librairie de repli pour Safari iOS ; utilisé pour les machines, articles, emplacements de rangement et unités sérialisées. |
| Client API | `openapi-fetch` + types générés (D12) ; intercepteur 401 → rafraîchissement → nouvel essai. |
| Droits | `usePermission("work.approve_workorder", siteId)` et `<PermissionGate>`. |

### 5.2 Composants partagés

`AppShell`, `Sidebar`, `CommandPalette` (Ctrl+K), `DataTable`, `FilterBuilder`, `SavedViewMenu`, `EntityHeader`, `EntityTabs`, `ActivityTimeline`, `StatusBadge`, `PriorityBadge`, `CriticalityBadge`, `TreeExplorer`, `FloorPlanViewer` (consultation et édition), `ScanButton`, `FileDropzone`, `SignaturePad`, `MoneyInput` / `Money`, `QuantityInput` (avec unité), `DateTimePicker` (fuseau du site), `SkillMatrix`, `ApprovalTimeline`, `ConfirmDialog`, `EmptyState`.

## 6. PWA hors-ligne

Livrée en phase 3, préparée dès la phase 1 : UUID créés côté client, champ `version`, endpoints idempotents.

- **Coquille** : vite-plugin-pwa (Workbox) met l'application en cache ; manifeste installable.
- **Données locales** (Dexie) : mes OT et leurs lignes, les machines concernées (arbre, nomenclature, stock disponible au dernier passage), l'image et les positions du plan de leur bâtiment, les listes de valeurs, les codes de défaillance, les articles du magasin de mon site, la file `outbox`.
- **Photos** : stockées en Blob dans IndexedDB, envoyées après les opérations.
- **Opérations hors-ligne** : pointage, résultats de tâches, pièces consommées, photos, clôture, DI ; sorties et comptages d'inventaire par scan.

```mermaid
sequenceDiagram
  participant UI as Écran OT (mobile)
  participant L as IndexedDB (Dexie)
  participant S as Moteur de synchro
  participant API as API backend
  UI->>L: enregistre l'opération (clé d'idempotence, version connue)
  UI->>UI: met l'écran à jour tout de suite
  Note over S: retour du réseau, ou toutes les 60 s
  S->>API: POST /mobile/sync/ (lot, ordre chronologique)
  API-->>S: résultat par opération (APPLIED, CONFLICT, REJECTED)
  S->>L: purge les opérations appliquées, marque les conflits
  S->>API: GET /mobile/bootstrap/?since=curseur
  API-->>S: changements depuis le curseur
  S->>L: met à jour le cache local
```

Le serveur garde les clés d'idempotence déjà traitées : rejouer un lot ne produit aucun effet. Un conflit (version périmée, stock insuffisant au moment de la synchro) s'affiche sur l'écran Synchro avec le choix à faire.

**Livré au lot 26 (E81)** : API dans l'app `work` (`/mobile/bootstrap/`, `/mobile/sync/`, `/mobile/photos/`) ; résultat de chaque saisie gardé par (utilisateur, clé) dans `SyncOperation` ; saisies datées de l'heure du téléphone (`apps.common.clock`) ; conflits détectés **champ par champ** (valeur connue au dernier passage) plutôt que par numéro de version ; saisies suivantes d'un même OT mises en attente (`HELD`) après une saisie non passée ; instantané complet à chaque appel (pas de curseur) ; photos en octets dans IndexedDB ; une base Dexie par utilisateur ; service worker limité à l'application (vite-plugin-pwa, `registerType: prompt`). Hors-ligne non couverts : sorties et inventaires par scan, plan du bâtiment.

## 7. Qualité et tests

| Niveau | Outils | Cible |
|---|---|---|
| Logique métier | pytest, pytest-django, factory_boy | Chaque règle (1 à 18 de SPEC.md, 19 à 22 de la conception) a ses propres tests, nommés `test_rule_NN_…`. Calculs testés sur des jeux de données connus : KPI, CUMP, stock de sécurité, point de commande normal et Poisson, Wilson, Weibull, notes fournisseurs. Transactions testées en échec partiel (remplacement de composant, réception, création depuis un modèle) : tout ou rien. Génération PM (fixe, glissante, compteur, combinée, anticipation, anti-doublon, kit réservé). Gestion des modifications des paramètres. Affectation intelligente (filtres et tri). Journalisation des accès sensibles. Couverture ≥ 85 % sur `services/` et `selectors/`. |
| API | pytest + client DRF | Matrice rôles × endpoints principaux ; cloisonnement par site sur toutes les listes ; données sensibles invisibles hors des rôles prévus ; format d'erreur. |
| Frontend | Vitest, Testing Library, MSW | Composants partagés, formulaires (Zod), droits, moteur de synchro, calibrage du plan (conversion pixels ↔ mètres). |
| Statique | ruff, ESLint, Prettier, `tsc --noEmit` | Bloquant en CI. |
| Contrat | Comparaison du schéma OpenAPI généré | Une modification d'API non régénérée côté frontend fait échouer la CI. |

## 8. Arborescence

```text
gamo/
├── backend/
│   ├── pyproject.toml            # dépendances (uv), configuration ruff et pytest
│   ├── uv.lock
│   ├── manage.py
│   ├── config/
│   │   ├── settings/             # base.py, dev.py, test.py, prod.py
│   │   ├── urls.py               # /api/v1/, /api/schema/, /api/docs/, /admin/
│   │   ├── celery.py
│   │   └── wsgi.py
│   ├── apps/
│   │   ├── common/               # modèles de base, permissions, pagination, erreurs, utilitaires
│   │   ├── core/                 # + alerts/, companies/
│   │   ├── locations/            # emplacements, plans d'usine, zones, points de sécurité, carte
│   │   ├── inventory/            # + catalog/, stock/, valuation.py (CUMP), replenishment.py
│   │   ├── assets/               # + machines/, components/, templates/, parameters/, positions
│   │   ├── people/               # + organisation/, availability/, skills/, sensitive/
│   │   ├── work/                 # + workflow.py, components.py, planning/, pdf/
│   │   ├── preventive/           # + triggers.py, generation.py, forecast.py
│   │   ├── purchasing/           # + rfq/, orders/, receipts/, evaluation.py
│   │   ├── reliability/          # + weibull.py
│   │   ├── monitoring/           # + health.py, ml/
│   │   └── analytics/            # + kpi.py, reports/
│   ├── seed/                     # commande `seed_demo`, enrichie à chaque phase (équipementier automobile)
│   ├── templates/                # gabarits PDF, étiquettes et e-mails
│   └── locale/                   # fr, en
├── frontend/
│   ├── package.json
│   ├── vite.config.ts            # + vite-plugin-pwa
│   ├── components.json           # shadcn/ui
│   ├── public/                   # icônes, manifeste
│   └── src/
│       ├── app/                  # providers, router, AppShell, CommandPalette
│       ├── components/
│       │   ├── ui/               # composants shadcn/ui
│       │   └── …                 # DataTable, TreeExplorer, FloorPlanViewer, SkillMatrix…
│       ├── features/             # un dossier par module : assets/, parts/, suppliers/, people/, work/…
│       │   └── work/             #   api.ts, hooks.ts, schemas.ts, components/, pages/, routes.tsx
│       ├── mobile/               # écrans terrain, base locale (Dexie), moteur de synchro
│       ├── lib/                  # client API, api-types.ts (généré), auth, i18n, formats, scan
│       ├── locales/              # fr/, en/
│       └── test/                 # configuration Vitest, handlers MSW
├── infra/
│   ├── docker/                   # backend.Dockerfile, frontend.Dockerfile, nginx.conf, entrypoint.sh
│   └── postgres/init.sql         # extensions pg_trgm, unaccent
├── docs/
│   ├── SPEC.md                   # spécification de référence (fait foi)
│   ├── 00-cahier-des-charges.md  # archive, remplacée par SPEC.md
│   ├── 00-cahier-des-charges-complement.md  # archive, remplacée par SPEC.md
│   ├── conception/               # ces documents
│   └── adr/                      # décisions d'architecture, une par fichier
├── docker-compose.yml
├── docker-compose.override.yml   # dev : montages de code, ports, mailpit
├── .env.example
├── .pre-commit-config.yaml
└── README.md
```
