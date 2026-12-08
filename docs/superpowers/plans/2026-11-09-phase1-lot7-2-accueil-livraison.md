# Phase 1 — Lot 7.2 : Accueil par rôle et livraison de la phase 1 — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Choix de l'utilisateur :** exécution native, **aucun commit**. Choix du 2026-11-09 : lot 7 en deux plans ; widgets de l'accueil **masquables et réordonnables par boutons** (↑ ↓, Masquer, Afficher, Rétablir), modèle par rôle, pas de glisser-déposer. Ce plan suit le lot 7.1 (`2026-11-09-phase1-lot7-1-indicateurs.md`), dont il consomme l'app `analytics` et ses calculs, et clôt la phase 1 de SPEC.

**Goal:** Remplacer l'accueil provisoire par un tableau de bord par rôle (mes OT, mon chronomètre, OT de mon équipe, OT en retard, approbations, DI à trier, mes demandes, machines en panne, OT par statut, backlog, pièces à préparer, indicateurs et coûts du mois, machines les plus en panne), personnalisable par chacun ; puis livrer la phase 1 : jeu de démonstration vérifié, README de fin de phase, vérification complète et liste de ce qui reste.

**Architecture:** Dans `analytics` : un registre de widgets en code (code, titre, condition d'accès, fonction de données) et des modèles par rôle ; un modèle `DashboardLayout` garde, par utilisateur, l'ordre et les widgets masqués ; l'accueil lit la disposition (`GET /dashboard/`) puis charge chaque widget séparément (`GET /dashboard/widgets/{code}/`) au format commun `{code, total, items, values}`, pour qu'un widget lent ou en erreur n'empêche pas les autres de s'afficher.

**Tech Stack:** existant.

**Spec:** [docs/SPEC.md](../../SPEC.md) § 14 (« Écran d'accueil personnalisé par rôle, avec des widgets : mes OT, OT en retard, approbations en attente, stock bas, PM de la semaine, habilitations à renouveler, commandes en retard »), « Méthode de travail » point 4 (fin de phase) ; conception : [04-ecrans](../../conception/04-ecrans.md) § 3.1 (widgets par défaut par rôle) ; [03-api](../../conception/03-api.md) § 19 ; [02-modele-de-donnees](../../conception/02-modele-de-donnees.md) § 17 (`DashboardLayout`) ; [00-synthese](../../conception/00-synthese.md) § 5.1 (seed de la phase 1).

## Global Constraints

- SPEC « Méthode de travail » 4 : « À la fin de chaque phase, fournis : le code fonctionnel, les migrations et les tests ; le seed mis à jour ; les instructions pour lancer et tester ; la liste de ce qui reste à faire. »
- Conception 04 § 3.1 : « Accueil : widgets selon le rôle, déplaçables et masquables. »
- Un widget ne montre que ce que l'utilisateur peut lire (droits par site du lot 2, droits d'exécution du lot 6.1) ; un widget dont il n'a pas le droit n'est ni proposé ni servi (403).
- Conventions des lots précédents (tests, ruff, schéma, types, i18n FR/EN, dates à l'heure du site).

## Review Focus

- **Rôles multiples et droits** : un utilisateur responsable sur SFX et demandeur sur SOU reçoit l'union des deux modèles, et chaque widget ne compte que les sites où il a le droit correspondant (« DI à trier » : SFX seulement) → tests tâches 1 et 2.
- **Disposition enregistrée périmée** : un widget enregistré auquel l'utilisateur n'a plus droit disparaît sans erreur ; un nouveau widget de son rôle apparaît à la fin ; un code inconnu envoyé est refusé → tests tâche 1.
- **Utilisateur sans fiche du personnel** : « Mes OT », « Mon temps » et « OT de mon équipe » ne lui sont pas proposés (pas d'erreur 500) → test tâche 1.
- **Rôle sans widget en phase 1** (Acheteur, RH) : l'accueil affiche un message qui l'explique et garde le lien vers ses sites et rôles → tests tâches 1 et 3.
- **Un widget en erreur** : les autres s'affichent ; le widget en erreur montre « Indisponible » avec « Réessayer » → test tâche 3.

## Hors périmètre de ce lot

- **Phase 2A** : stock bas, réservations à préparer, arrivées attendues, DA à traiter, commandes en retard. **Phase 2B** : PM de la semaine, planning et charge de l'équipe, habilitations à renouveler, astreinte, backlog en semaines. **Phase 3** : feuilles de temps à valider, livraisons fournisseurs à temps, risques d'approvisionnement, top 10 des machines critiques (score), taille et filtres par widget, modèles par rôle modifiables par l'administrateur.

## Écarts à la conception (consignés à la tâche 4, écart E35)

1. Modèles par rôle définis dans le code (`analytics.widgets.ROLE_DEFAULTS`) ; `DashboardLayout` n'a qu'un utilisateur (pas de `role_id`) et une liste ordonnée `{code, visible}` ; plusieurs rôles → union des modèles dans l'ordre des rôles.
2. Personnalisation par boutons (monter, descendre, masquer, afficher, rétablir), sans taille ni filtres par widget.
3. Widgets livrés en phase 1 : `my_work_orders`, `my_time`, `team_work_orders`, `overdue_work_orders`, `unassigned_work_orders`, `pending_approvals`, `requests_to_triage`, `my_requests`, `stopped_machines`, `wo_by_status`, `backlog`, `parts_to_prepare`, `site_kpis`, `month_costs`, `top_machines` ; backlog en heures (la capacité arrive en 2B) ; « pièces à préparer » (pièces prévues non consommées des OT approuvés ou planifiés) tient lieu de « réservations à préparer » jusqu'au stock (2A).
4. API : `GET /dashboard/` (disposition et catalogue), `PUT /dashboard/layout/`, `DELETE /dashboard/layout/` (rétablir), `GET /dashboard/widgets/{code}/` au format commun.

## Structure des fichiers

```text
backend/apps/analytics/
├── models.py                      # DashboardLayout
├── widgets.py                     # registre, modèles par rôle, données des widgets
├── services/dashboard.py          # disposition
├── api/dashboard.py
└── tests/{test_dashboard,test_widgets}.py
frontend/src/features/home/
├── dashboard-api.ts
├── HomePage.tsx                   # réécrit
├── WidgetCard.tsx                 # rendu commun (liste, valeurs, compteurs)
└── home.test.tsx
```

---

### Task 1: Disposition de l'accueil : modèles par rôle et personnalisation

**Files:**
- Create: `backend/apps/analytics/models.py`, `backend/apps/analytics/migrations/0001_initial.py`, `backend/apps/analytics/widgets.py` (registre et modèles ; les fonctions de données à la tâche 2), `backend/apps/analytics/services/dashboard.py`, `backend/apps/analytics/api/dashboard.py`, `backend/apps/analytics/tests/test_dashboard.py`
- Modify: `backend/config/api_v1.py`, `backend/schema.yml`

**Interfaces:**
- Consumes: `core.rbac.has_perm_somewhere`, `writable_sites` ; `SiteMembership` (rôles de l'utilisateur, avec `role.code`) ; `user.employee` (lot 5.1) ; `Team.leader`.
- Produces:
  - `DashboardLayout(BaseModel)` : `user` (OneToOne, CASCADE), `widgets` (JSON : liste ordonnée `{code, visible}`).
  - `widgets.Widget` (dataclass) : `code`, `title` (libellé traduisible), `available(user) -> bool`, `data(user) -> dict` ; `widgets.REGISTRY: dict[str, Widget]` ; `widgets.ROLE_DEFAULTS` dans l'ordre des rôles : `admin` [`wo_by_status`, `requests_to_triage`, `overdue_work_orders`, `stopped_machines`, `site_kpis`] ; `maintenance_manager` [`requests_to_triage`, `pending_approvals`, `overdue_work_orders`, `stopped_machines`, `site_kpis`, `month_costs`] ; `planner` [`backlog`, `unassigned_work_orders`, `overdue_work_orders`, `wo_by_status`] ; `team_leader` [`team_work_orders`, `my_work_orders`, `my_time`, `overdue_work_orders`] ; `technician` [`my_work_orders`, `my_time`] ; `storekeeper` [`parts_to_prepare`] ; `buyer` [] ; `hr` [] ; `requester` [`my_requests`] ; `management` [`site_kpis`, `month_costs`, `top_machines`, `stopped_machines`].
  - Conditions d'accès : `my_work_orders`, `my_time` → fiche du personnel liée ; `team_work_orders` → chef d'une équipe vivante ; `my_requests` → `work.add_workrequest` quelque part ; `requests_to_triage` → `work.triage_workrequest` ; `pending_approvals` → `work.approve_workorder` ; `stopped_machines` → `assets.view_asset` ; `parts_to_prepare` → `work.view_workorder` et `inventory.view_item` ; les autres → `work.view_workorder`.
  - `services.dashboard.layout_for(user) -> list[dict]` : `{code, title, visible}` ; sans disposition enregistrée : union des modèles des rôles de l'utilisateur (ordre des rôles ci-dessus, sans doublon), visibles, puis les autres widgets accessibles, masqués ; avec disposition : ordre enregistré, codes inaccessibles ou inconnus retirés, widgets accessibles absents ajoutés à la fin (visibles s'ils sont dans un modèle de ses rôles, sinon masqués).
  - `services.dashboard.save_layout(user, widgets: list[dict]) -> list[dict]` (codes inconnus ou inaccessibles : `widgets` « Widget inconnu : <code>. » ; doublons refusés) ; `reset_layout(user)`.
  - API : `GET /dashboard/` → `{widgets: [{code, title, visible}]}` ; `PUT /dashboard/layout/` `{widgets: [{code, visible}]}` → même réponse ; `DELETE /dashboard/layout/` → 204.
- [ ] **Step 1: Écrire les tests** — `test_dashboard.py` : le technicien reçoit `my_work_orders`, `my_time` visibles ; un technicien sans fiche ne les reçoit pas ; le demandeur reçoit `my_requests` ; l'acheteur reçoit une liste vide de visibles ; responsable sur SFX + demandeur sur SOU → union sans doublon ; `PUT` masque `site_kpis` et place `overdue_work_orders` en tête, `GET` le rend ; code inconnu → 400 ; doublon → 400 ; widget enregistré devenu inaccessible (rôle retiré) → absent ; `DELETE` → modèle du rôle.
- [ ] **Step 2: Les voir échouer** (`ImportError` sur `DashboardLayout`).
- [ ] **Step 3: Écrire modèle, migration, registre, service, vues ; schéma ; types.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; `makemigrations --check` ; spectacular.**

---

### Task 2: Données des widgets

**Files:**
- Create: `backend/apps/analytics/tests/test_widgets.py`
- Modify: `backend/apps/analytics/widgets.py`, `backend/apps/analytics/api/dashboard.py` (`GET /dashboard/widgets/{code}/`), `backend/schema.yml`

**Interfaces:**
- Consumes: `WorkOrder`, `WorkRequest`, `TimeEntry`, `WorkOrderPart`, `Asset` ; filtre `involving(employee_id)` (lot 6.1) ; `reliability.metrics`, `reliability.top_assets`, `costs.totals` (lot 7.1) ; `breakdowns.stopped_machines` (lot 6.2).
- Produces:
  - Format commun : `{code, total: int, items: [{id, kind ("work_order" | "work_request" | "asset" | "item"), code, title, detail, state, state_label, color, date, overdue: bool}], values: [{key, label, value: float | null, unit ("h" | "%" | "TND" | "")}]}` ; `items` limité à 10, `total` = nombre complet.
  - Widgets : `my_work_orders` (OT ouverts où je suis responsable, prévu ou ai pointé ; en retard d'abord, puis échéance, puis priorité) ; `my_time` (`values` : heures pointées cette semaine (lundi, heure du site) ; `items` : pointage en cours → son OT) ; `team_work_orders` (OT ouverts des équipes que je dirige ; `values` : du jour, en retard, sans intervenant) ; `overdue_work_orders` (échéance dépassée, ouverts, sites lisibles) ; `unassigned_work_orders` (approuvés ou planifiés sans responsable ni intervenant prévu) ; `pending_approvals` (`WAITING_APPROVAL` des sites où j'approuve) ; `requests_to_triage` (DI `SUBMITTED` des sites où je trie, urgentes d'abord) ; `my_requests` (mes DI, ouvertes d'abord) ; `stopped_machines` (machines « En panne » des sites lisibles, avec le motif et la date) ; `wo_by_status` (`values` : un compteur par statut des OT ouverts) ; `backlog` (`values` : heures prévues restantes des OT approuvés à en cours, nombre d'OT) ; `parts_to_prepare` (lignes de pièces des OT approuvés ou planifiés dont la quantité utilisée est inférieure à la quantité prévue : article, quantité restante, OT) ; `site_kpis` (`values` : disponibilité, MTBF, MTTR du mois en cours et des 12 derniers mois, perte de production du mois) ; `month_costs` (`values` : MO, pièces, sous-traitance, total, perte de production du mois en cours et du mois précédent) ; `top_machines` (12 mois, 5 machines).
  - `GET /dashboard/widgets/{code}/` : 404 code inconnu ; 403 widget inaccessible.
- [ ] **Step 1: Écrire les tests** — `test_widgets.py` : un test par widget sur un jeu connu (au moins : `my_work_orders` ne montre pas l'OT d'un autre ; `my_time` compte la semaine en cours seulement ; `team_work_orders` du chef d'équipe ; `overdue_work_orders` ignore les sites non lisibles ; `pending_approvals` limité aux sites où j'approuve ; `requests_to_triage` urgentes d'abord ; `wo_by_status` ; `backlog` = Σ heures prévues restantes ; `parts_to_prepare` ignore les lignes consommées ; `site_kpis` et `month_costs` égaux aux calculs du lot 7.1 ; `top_machines` limité à 5) ; 404 et 403 de l'API ; `items` limité à 10 avec `total` complet.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire les fonctions de données et la vue ; schéma ; types.**
- [ ] **Step 4: Les voir passer ; suite complète ; ruff ; spectacular.**

---

### Task 3: Frontend : accueil par rôle

**Files:**
- Create: `frontend/src/features/home/dashboard-api.ts`, `WidgetCard.tsx`, `home.test.tsx`
- Modify: `frontend/src/features/home/HomePage.tsx` (réécrit), `frontend/src/features/home/HomePage.test.tsx` (remplacé par `home.test.tsx`), `frontend/src/router.tsx` et `frontend/src/features/work-orders/WorkOrdersPage.tsx` (la liste des OT lit ses filtres initiaux dans l'URL : `overdue`, `mine`, `open`, `state`), `frontend/src/locales/{fr,en}/common.json`

**Interfaces:**
- Consumes: `GET /dashboard/`, `PUT|DELETE /dashboard/layout/`, `GET /dashboard/widgets/{code}/` (tâches 1 et 2).
- Produces:
  - `useDashboard()`, `useSaveLayout()`, `useResetLayout()`, `useWidget(code)` (rafraîchi toutes les 60 s, et au retour sur l'onglet).
  - `HomePage` : salutation ; grille des widgets visibles (2 colonnes sur grand écran, 1 sur téléphone) ; bouton « Personnaliser » : chaque widget montre « Monter », « Descendre », « Masquer » (boutons avec `aria-label` « Monter <titre> »…) ; la liste des widgets masqués avec « Afficher » ; « Rétablir » ; « Terminer » ; chaque action enregistre aussitôt (`PUT`) ; sans widget visible : « Aucun widget pour votre rôle pour l'instant : ils arrivent avec les achats, le stock et le personnel (phase 2). » ; les sites et rôles de l'utilisateur restent visibles sous la salutation.
  - `WidgetCard({code, title})` : charge son widget ; affiche `values` en chiffres clés (« 98,0 % », « 12,5 h », « 1 234,500 TND », « — » si vide) puis `items` en liste (code, titre, détail, pastille d'état à la couleur du statut, « En retard ») avec un lien vers l'OT, la DI ou la machine ; « Voir tout (<total>) » mène à la liste filtrée correspondante (ex. `/work-orders?overdue=true`, `/requests/triage`) ; `my_requests` ajoute « Nouvelle demande » ; erreur → « Indisponible » + « Réessayer ».
- [ ] **Step 1: Écrire les tests** — `home.test.tsx` : le technicien voit « Mes OT » et « Mon temps » avec leurs lignes ; « Personnaliser » puis « Masquer Mon temps » envoie le `PUT` et range le widget parmi les masqués ; « Monter » change l'ordre ; « Rétablir » envoie le `DELETE` ; l'acheteur voit le message sans widget ; un widget en erreur affiche « Indisponible » pendant que les autres s'affichent ; le lien d'un OT mène à sa fiche ; « Voir tout » de « OT en retard » ouvre la liste des OT filtrée sur les OT en retard.
- [ ] **Step 2: Les voir échouer.**
- [ ] **Step 3: Écrire hooks, `WidgetCard`, `HomePage` ; libellés FR/EN.**
- [ ] **Step 4: Les voir passer ; `npm run test`, `lint`, `typecheck`, `prettier --check`, `build`.**

---

### Task 4: Livraison de la phase 1

**Files:**
- Modify: `README.md` (réorganisé pour la fin de phase 1), `docs/conception/00-synthese.md` (E35 ; § 5.2 : phase 1 livrée), `03-api.md` § 19, `04-ecrans.md` § 3.1, `02-modele-de-donnees.md` § 17, `CLAUDE.md`, éventuellement `backend/apps/*/seed.py` (écarts du jeu constatés à l'étape 1)

**Interfaces:**
- Consumes: tout le lot 7 et les lots 1 à 6.
- Produces: la phase 1 livrable, documentée et vérifiée.
- [ ] **Step 1: Jeu de démonstration de la phase 1** — comparer le résumé de `seed_demo` à la ligne « Phase 1 » de 00-synthese § 5.1 (organisation, 2 sites, 3 bâtiments et l'arbre des emplacements, familles, ~60 machines avec composants dont une partie depuis des modèles, 150 articles avec nomenclatures, 15 fournisseurs, 25 personnes, équipes, métiers, coûts horaires, un compte par rôle, DI et OT correctifs sur 18 mois) ; tout écart est corrigé dans le jeu (avec un test) ou consigné comme décision.
- [ ] **Step 2: README de fin de phase 1** — présentation ; lancement (Docker, migrations, jeu de démonstration, frontend) ; les 10 comptes de démonstration et un parcours par rôle (ce que chacun voit à l'accueil et ce qu'il peut faire) ; tests et contrôles (commandes backend et frontend) ; modules livrés ; « Ce qui reste » : phases 2A, 2B, 3 et 4 de 00-synthese § 5, et les éléments reportés pendant la phase 1 (relevés dans les registres `.superpowers/sdd/*/progress.md` : « minor (deferred) »).
- [ ] **Step 3: Documentation** — E35 (les 4 points ci-dessus, justifiés) ; § 5.2 « Phase 1 livrée le … » ; 03 § 19 tel que livré ; 04 § 3.1 : widgets livrés par rôle ; 02 § 17 : `DashboardLayout` livré ; CLAUDE.md : lot 7.2 exécuté, phase 1 en attente de validation.
- [ ] **Step 4: Vérification complète** — backend (pytest, ruff check + format --check, makemigrations --check, spectacular) ; frontend (test, lint, typecheck, prettier, build) ; pile : `migrate`, `seed_demo` deux fois (idempotent), `docker compose restart worker beat`.
- [ ] **Step 5: Essai de bout en bout** (proxy Vite) : pour chacun des 10 comptes de démonstration, `GET /dashboard/` puis chaque widget visible → 200 ; un widget non proposé → 403 ; `PUT` puis `DELETE` de la disposition du technicien.

## Contrôles manuels (navigateur)

1. `technicien@demo.gmao` : accueil « Mes OT » (PR-630 en cours) et « Mon temps » ; « Personnaliser » : masquer « Mon temps », le réafficher, « Rétablir ».
2. `responsable@demo.gmao` : « DI à trier » (dont la DI urgente de PR-400), « Machines en panne » (PR-400, PR-630, FO-02), « Indicateurs du site », « Coûts du mois » ; trier la DI de PR-400 depuis le widget.
3. `methodes@demo.gmao` : « Backlog », « OT sans intervenant » ; `magasinier@demo.gmao` : « Pièces à préparer ».
4. `direction@demo.gmao` : indicateurs, coûts, machines les plus en panne ; `acheteur@demo.gmao` : message « Aucun widget pour votre rôle pour l'instant ».
5. `demandeur@demo.gmao` : « Mes demandes » et « Nouvelle demande ».
