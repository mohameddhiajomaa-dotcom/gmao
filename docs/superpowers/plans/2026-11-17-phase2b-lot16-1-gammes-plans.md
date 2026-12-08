# Phase 2B — Lot 16.1 : Gammes, plans préventifs et génération des OT — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Choix de l'utilisateur :** exécution native, **aucun commit**. Lot 16 lancé le 2026-11-17 (« Lancer lot 16 »), sans autre consigne : mes choix sont listés ci-dessous et repris dans le compte rendu. Deux plans : **16.1** (ce plan) puis **16.2** « Prévisionnel 12 mois, routes d'inspection, plans des modèles de machine et jeu de démonstration (OT préventifs sur 18 mois) ».

**Goal:** Gammes de maintenance (tâches, kit de pièces, compétences requises, consignes, consignation), plans préventifs sur une machine ou un emplacement avec déclencheurs calendaires (date fixe ou glissante) et compteurs (toutes les N heures ou N cycles), génération automatique des OT (tâche quotidienne et relevé de compteur), kit réservé à la génération, réarmement à la clôture, anti-doublon.

**Architecture:** nouvelle app `apps.preventive` (`JobPlan`, `JobPlanTask`, `JobPlanPart`, `JobPlanSkill`, `PMPlan`, `PMTrigger`) ; `WorkOrder` + `pm_plan` (FK chaîne vers `preventive.PMPlan`) et `pm_due_date`, unicité `(pm_plan, pm_due_date)`. Services `preventive/services/{job_plans,schedule,generation}.py`. `work` n'importe pas `preventive` : la clôture réarme le plan par `workflow.register_hook(CLOSED, …)` inscrit dans `PreventiveConfig.ready` ; un relevé de compteur prévient `preventive` par un registre d'écouteurs dans `assets.services.meters` (même principe que la règle 15).

**Spec:** SPEC 7 (gammes, plans PM, déclencheurs, génération, prévisionnel), règle « kits réservés à la génération » (synthèse, phase 2B) ; conception 02 § 9 (`JobPlan`, `JobPlanTask`, `JobPlanPart`, `JobPlanRequiredSkill`, `PMPlan`, `PMTrigger`, notes « Déclencheur combiné », « Anti-doublon », « Kit », « Échéance compteur »), 01 § 2.3 (app `preventive`), 03 (`/job-plans/`, `/pm-plans/`), 04 (Préventif).

## Décisions (mes choix)

1. **Gamme** : `code` unique dans l'organisation, `name`, `description`, famille de machines facultative (`asset_class`), `estimated_hours` (somme des tâches si vide), consignes de sécurité, `requires_loto`, `status` `DRAFT` / `ACTIVE` / `OBSOLETE`. **Pas de révisions** dans ce lot : une gamme se modifie (les OT déjà générés gardent leur copie) ; seule une gamme active sert à un plan. Tâches (ordre, description, durée, métier, effectif, type de résultat `CHECK` / `MEASURE` / `TEXT`, unité, mini, maxi), kit (article, quantité), compétences (niveau minimum). Pas d'outillage dans la gamme (l'outillage d'OT est saisi sur l'OT).
2. **Plan préventif** : `code` unique sur le site, `name`, gamme, cible machine **ou** emplacement (route : lot 16.2), type d'OT (catégorie `PREVENTIVE_TIME` par défaut, `PREVENTIVE_CONDITION` si un compteur), priorité, équipe, `lead_time_days` (anticipation, 7 par défaut), `skip_if_open` (vrai par défaut), `status` `ACTIVE` / `SUSPENDED`, `last_completed_on`, `next_due_date` (calculée).
3. **Déclencheurs** (un ou plusieurs ; le premier atteint génère, la clôture réarme tout) : `TIME` (`interval_value`, `interval_unit` `DAY` / `WEEK` / `MONTH` / `YEAR`, `schedule_mode` `FIXED` : échéances calées sur `anchor_date` ; `FLOATING` : depuis la dernière réalisation, sinon depuis `anchor_date`) ; `METER` (compteur de la cible ou de son arbre, `meter_interval`, `last_meter_value` = valeur au réarmement). Échéance compteur estimée en date avec la moyenne journalière du compteur (sinon : « à la valeur »).
4. **Génération** : tâche quotidienne 5 h 30 et à chaque relevé d'un compteur concerné. Un plan actif génère quand `échéance − anticipation ≤ aujourd'hui` (temps) ou quand la valeur du compteur atteint `last_meter_value + meter_interval − anticipation × moyenne` (compteur). Si `skip_if_open` et qu'un OT du plan est encore ouvert : rien. OT créé : titre = nom du plan, cible, type, priorité, équipe, `due_date` = échéance, `pm_plan`, `pm_due_date`, tâches, pièces prévues, compétences requises, `requires_loto`, consignes en description ; **directement « Approuvé »** (historique « Généré par le plan … ») ; le kit est **réservé** aussitôt (mécanisme de l'approbation). Anti-doublon : contrainte `(pm_plan, pm_due_date)`. L'échéance d'un déclencheur compteur est la date du jour de génération.
5. **Réarmement** à la clôture d'un OT du plan : `last_completed_on` = date de clôture ; déclencheurs compteurs : `last_meter_value` = valeur actuelle du compteur ; `next_due_date` recalculée. Un OT annulé ne réarme pas (l'échéance reste due ; il sera regénéré le lendemain s'il n'y a plus d'OT ouvert).
6. **Droits** : nouvelles permissions `preventive.*` ; Méthodes et Responsable maintenance : tout ; Chef d'équipe, Technicien, Direction : lecture.
7. **Écrans** : menu « Préventif » : « Gammes » (liste, éditeur : en-tête, tâches, kit, compétences ; « Activer », « Rendre obsolète ») et « Plans préventifs » (liste avec prochaine échéance, éditeur : cible, gamme, déclencheurs, anticipation ; « Suspendre », « Générer maintenant ») ; OT : lien vers le plan d'origine ; widget « PM de la semaine » (OT préventifs ouverts échus sous 7 jours ou en retard) pour méthodes, responsable, chef d'équipe.
8. **Jeu (16.1)** : 20 gammes actives (presses, robots, compresseurs, pompes, convoyeurs, moteurs…), un plan préventif par machine critique (A) et pour quelques machines B, déclencheurs calendaires et compteurs ; la génération tourne une fois (OT du mois). Les OT préventifs historiques sur 18 mois et l'objectif d'environ 300 OT sont au lot 16.2.

## Review Focus

- **Double génération** (tâche quotidienne et relevé le même jour) : un seul OT → test tâche 3.
- **Plan suspendu ou gamme obsolète** : pas de génération → test tâche 3.
- **Mois de 31 jours** (date fixe le 31) : échéance au dernier jour des mois courts → test tâche 2.
- **Compteur remis à zéro** : l'échéance compteur se recale (valeur de réarmement > valeur actuelle) → test tâche 2.
- **OT annulé** : ne réarme pas, le plan regénère → test tâche 3.

---

### Task 1: App, modèles et gammes

**Files:** Create `apps/preventive/{__init__,apps}.py`, `models.py`, migrations, `services/job_plans.py`, `tests/test_job_plans.py` ; Modify `config/settings/base.py` (INSTALLED_APPS, `MANAGED_APPS` si listé), `work/models/orders.py` (`pm_plan`, `pm_due_date`, contrainte), `core/system_roles.py`.

**Interfaces:** modèles (décisions 1 à 3) ; `job_plans.save_job_plan(plan, *, actor, tasks, parts, skills)` (remplace les lignes ; refus si non brouillon et non actif ? — modifiable dans tous les statuts sauf obsolète) ; `activate`, `make_obsolete` (refus si un plan actif l'utilise).

- [ ] Tests : code unique, heures estimées = somme des tâches, lignes remplacées, gamme obsolète non modifiable, obsolète refusée si un plan actif l'utilise, rôles.

### Task 2: Plans, déclencheurs et échéances

**Files:** Create `services/plans.py`, `services/schedule.py`, `tests/test_schedule.py`.

**Interfaces:** `plans.save_plan(plan, *, actor, triggers)` (cible unique, compteur de la cible ou de son arbre, gamme active, au moins un déclencheur) ; `schedule.next_time_due(trigger, *, last_completed_on, last_due) -> date` ; `schedule.meter_due(trigger) -> (value, estimated_date | None)` ; `schedule.next_due(plan) -> date | None` (la plus proche).

- [ ] Tests : `FIXED` mensuel calé sur l'ancre (31 → 28/29/30), `FLOATING` depuis la dernière réalisation, compteur (valeur cible et date estimée par la moyenne), compteur remis à zéro, combinaison (le premier gagne).

### Task 3: Génération et réarmement

**Files:** Create `services/generation.py`, `tasks.py`, `tests/test_generation.py` ; Modify `assets/services/meters.py` (registre `register_reading_listener`), `preventive/apps.py` (hook de clôture, écouteur de relevé), `config/settings/base.py` (beat 5 h 30).

**Interfaces:** `generation.generate_due(today=None, *, plans=None) -> list[WorkOrder]` ; `generation.generate_now(plan, *, user) -> WorkOrder` ; `on_closed(work_order, user, from_state)` ; `on_reading(meter, reading)`.

- [ ] Tests : OT généré approuvé avec tâches, pièces réservées, compétences, LOTO ; anticipation ; `skip_if_open` ; anti-doublon (deux appels) ; plan suspendu ; compteur atteint par un relevé → OT ; clôture → réarmement et prochaine échéance ; annulation → pas de réarmement, regénération.

### Task 4: API

**Files:** Create `preventive/api.py`, `preventive/tests/test_api.py` (ou `work/tests`) ; Modify `config/api_v1.py`, `work/api/orders.py` (`pm_plan`, `pm_plan_code`, `pm_due_date` en lecture), `schema.yml`.

**Interfaces:** `/job-plans/` (CRUD avec `tasks`, `parts`, `skills` imbriqués ; `activate`, `obsolete`) ; `/pm-plans/` (CRUD avec `triggers` imbriqués, `next_due_date` ; `suspend`, `resume`, `generate`) ; filtres site, statut, cible.

- [ ] Tests : création d'une gamme complète, activation, plan avec deux déclencheurs, génération manuelle, droits (technicien : lecture, 403 en écriture).

### Task 5: Widget « PM de la semaine »

**Files:** Modify `analytics/widgets.py`, `analytics/tests/test_dashboard.py` ; Create test du widget.

### Task 6: Écrans

**Files:** Create `frontend/src/features/preventive/{api.ts,JobPlansPage.tsx,JobPlanEditor.tsx,PmPlansPage.tsx,PmPlanEditor.tsx,preventive.test.tsx}` ; Modify `router.tsx`, `Sidebar.tsx` (section « Préventif »), fiche OT (lien vers le plan), `WidgetCard.tsx`, locales.

### Task 7: Jeu, documentation, vérifications

**Files:** Create `preventive/seed.py`, `preventive/tests/test_seed.py` ; Modify registre des seeders (après `seed_meters`), docs (E51, § 5.4 lot 16, 01 (app `preventive`), 02, 03, 04, README, CLAUDE.md, graphe).
