# Bloc 3.2 « Gamme de maintenance et fenêtre d'opportunité » — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (exécution native, choix de l'utilisateur). Pas de commit (le dossier n'est pas un dépôt Git).

**Goal:** onglet « Gamme de maintenance » de la fiche machine (échéancier puis actions : métier, outillage, temps, priorité ; marge saisie par plan) ; quand une panne tombe dans la marge (ou après l'échéance), l'OT correctif affiche « Intervention préventive à réaliser maintenant » ; à l'acceptation, choix « Garder l'ancrage » (par défaut) ou « Recaler » ; l'échéance est comptée comme traitée.

**Architecture:** app `preventive` : champs `JobPlanTask.tool` et `priority`, `PMPlan.opportunity_days` et `opportunity_meter`, modèle `PMOpportunity` (OT correctif × plan × échéance) ; service `preventive.services.opportunity` ; l'échéance traitée entre dans `schedule.last_due` et l'anti-doublon de la génération ; crochets du workflow (clôture, annulation) ; API sous `/work-orders/{id}/opportunities/` et `/assets/{id}/maintenance/`.

**Tech Stack:** Django 5/DRF, React/TS, MSW/Vitest.

**Spec:** `docs/superpowers/specs/2026-11-17-bloc3-fiche-machine-design.md` (« Validé » 6, « Fenêtre d'opportunité », « Marge » ; lancé le 2026-11-18 : « lancer 3.2 »).

## Global Constraints

- Code en anglais, interface en français (i18n FR/EN) ; aucun commit ; écart E58 ; vitest `--maxWorkers=2`.
- Ressources des actions : **métiers**, jamais des noms de personnes.
- La marge est **saisie par l'utilisateur**, par plan ; vide = pas de fenêtre ; elle ne s'applique qu'avant l'échéance ; une échéance en retard déclenche toujours.
- Rien n'est ajouté d'office à l'OT correctif : l'utilisateur accepte.
- « Garder l'ancrage » est le choix par défaut, mis en avant.

## Review Focus

1. Échéance déjà traitée par un OT préventif commencé ou terminé : pas d'encadré.
2. Acceptation : le plan ne génère pas d'OT préventif pour la même échéance (anti-doublon), même si son anticipation arrive avant la clôture du correctif.
3. Correctif annulé : l'échéance redevient à faire (l'OT préventif pourra être généré).
4. Plan « Date fixe » + ancrage gardé : prochaine échéance inchangée (01/12 fait le 26/11 → 01/01) ; recaler → 26/12 et date de départ du plan déplacée.
5. Marge ≥ périodicité : refusée (400) ; marge vide : aucun encadré avant l'échéance.

---

### Task 1: Modèle, gammes, marge et onglet de la machine (API)

**Files:** `preventive/models.py` : `JobPlanTask.tool` (FK `core.LookupValue` domaine `tool`, null), `JobPlanTask.priority` (1 à 4, null) ; `PMPlan.opportunity_days` (entier positif, null), `PMPlan.opportunity_meter` (décimal, null) ; `PMOpportunity(work_order FK work.WorkOrder related_name="pm_opportunities", pm_plan FK related_name="opportunities", due_date, keep_anchor bool, accepted_by, accepted_at, applied_at null)` contrainte unique (pm_plan, due_date) ; migration ; `services/job_plans.py` (tool et priority enregistrés, outil de l'organisation et du domaine `tool`) ; `api.py` (`JobPlanTaskSerializer` : `tool`, `tool_label`, `priority`) ; `services/plans.py` : `set_opportunity(plan, *, days, meter, actor)` (refus : jours ≥ plus courte périodicité calendaire en jours — JOUR 1, SEMAINE 7, MOIS 30, AN 365 — ou compteur ≥ plus petit intervalle compteur) ; `PATCH /pm-plans/{id}/opportunity/` (droit `preventive.change_pmplan`) ; `services/generation.py` : outils des tâches recopiés dans l'OT (`WorkOrderTool`, un par outil) ; `preventive/selectors.py` : `machine_maintenance(machine) -> list[dict]` (plans actifs ou suspendus de la machine et de ses composants, hors routes : code, nom, cible, gamme, périodicité lisible, prochaine, dernière, marge, priorité, tâches de la gamme avec métier, outil, durée, effectif, priorité) ; `GET /assets/{id}/maintenance/` (lecture `preventive.view_pmplan` ; `can_edit` = `preventive.change_pmplan`) ; tests `preventive/tests/test_maintenance_tab.py`.

**Interfaces — Produces:** `GET /assets/{id}/maintenance/` → `{plans: [{id, code, name, target_code, job_plan_code, job_plan_name, periodicity, next_due_date, last_completed_on, opportunity_days, opportunity_meter, meter_unit, priority, status, tasks: [{sequence, description, trade_name, tool_label, duration_hours, headcount, priority}]}], can_edit}` ; `PATCH /pm-plans/{id}/opportunity/` `{opportunity_days, opportunity_meter}` → plan.

- [ ] Tests : gamme enregistrée avec outil et priorité ; outil d'un autre domaine refusé ; OT généré : outils de la gamme ; onglet : plans de la machine et de son composant, tâches avec métier et outil, route exclue ; marge 2 j sur un plan mensuel → OK ; 30 j sur un plan mensuel → 400 ; marge compteur ≥ intervalle → 400 ; technicien : lecture 200, PATCH 403.
- [ ] Échouer, implémenter, passer ; schéma.

### Task 2: Fenêtre d'opportunité (service et API)

**Files:** `preventive/services/opportunity.py` : `candidates(work_order, today=None) -> list[Opportunity]` (OT correctif non clôturé ni annulé, cible = machine ou composant ; plans actifs de l'arbre de la machine, hors routes ; échéance = `next_due_date` ; déclenche si en retard, ou si `opportunity_days` et échéance − marge ≤ aujourd'hui ; compteur : cible − valeur ≤ `opportunity_meter` ; exclut une échéance déjà acceptée ou dont l'OT préventif est commencé, terminé ou clôturé) ; `accept(work_order, plan, *, keep_anchor: bool, user) -> PMOpportunity` (droit : modifier ou exécuter l'OT ; ajoute tâches à la suite des tâches existantes — `copy_tasks` reçoit un rang de départ —, kit de pièces, compétences, outils ; trace dans l'historique de l'OT « Préventif PM-… ajouté (échéance du …, ancrage gardé|recalé) ») ; `on_closed(work_order)` : pour chaque opportunité non appliquée : ancrage gardé → `last_completed_on` = échéance, compteur réarmé à la cible ; recaler → `last_completed_on` = date de clôture, compteur réarmé à la valeur courante, plan « Date fixe » : `anchor_date` des déclencheurs calendaires = date de clôture ; OT préventif de la même échéance non commencé annulé avec le motif « Réalisé pendant OT-… » ; `applied_at` ; `plans.refresh` ; `on_cancelled(work_order)` : opportunités non appliquées supprimées ; `schedule.last_due` et `generation._due_today` / anti-doublon tiennent compte des opportunités acceptées ; crochets inscrits dans `preventive/apps.py` (CLOSED, CANCELLED) ; API `GET /work-orders/{id}/opportunities/` (candidats et acceptées), `POST /work-orders/{id}/opportunities/` `{pm_plan, keep_anchor}` ; tests `preventive/tests/test_opportunity.py`.

**Interfaces — Produces:** `GET /work-orders/{id}/opportunities/` → `{candidates: [{pm_plan, code, name, target_code, due_date, days_left, overdue, meter_left, schedule_mode, next_if_kept, next_if_reset}], accepted: [{pm_plan, code, name, due_date, keep_anchor, applied_at}], can_accept}`.

- [ ] Tests : plan mensuel échéance dans 2 j, marge 2 → candidat ; marge vide → non ; échéance dépassée, marge vide → candidat ; OT préventif de l'échéance commencé → non ; OT amélioratif → aucun ; accepter : tâches ajoutées après les existantes, kit, outils, historique ; génération du jour de l'anticipation → pas d'OT pour cette échéance ; clôture, ancrage gardé (Date fixe) : prochaine échéance = mois suivant l'échéance d'origine ; recaler : prochaine = clôture + 1 mois, `anchor_date` déplacée ; « Depuis la dernière réalisation » + ancrage → `last_completed_on` = échéance ; OT préventif non commencé de l'échéance annulé ; correctif annulé → opportunité supprimée, candidat de nouveau ; technicien de l'OT accepte ; demandeur → 403.
- [ ] Échouer, implémenter, passer ; schéma, `npm run api:types`.

### Task 3: Écrans, jeu, documentation

**Files:** `features/assets/MaintenanceTab.tsx` (onglet « Gamme de maintenance » de la fiche machine : ① échéancier — plan, gamme, cible, périodicité, prochaine, dernière, marge (saisie en ligne pour qui a le droit, aide « ex. 2 j pour un plan mensuel, 4 j pour un trimestriel », avertissement au-delà de 15 % de la périodicité), lien vers le plan ; ② actions de la gamme dépliables : action, métier, outillage, temps estimé, priorité) ; `AssetPage.tsx` (onglet pour une machine) ; `features/preventive/JobPlansPage.tsx` (outil et priorité de chaque tâche) ; `features/work-orders/OpportunityBanner.tsx` dans la fiche OT (encadré « Intervention préventive à réaliser maintenant », une ligne par candidat, « Réaliser pendant cet OT » → fenêtre : « Garder l'ancrage (recommandé) : prochaine le … » / « Recaler sur cette réalisation : prochaine le … », « Confirmer » ; préventives acceptées listées) ; i18n ; jeu : marges sur les plans de démonstration (2 j mensuels, 4 j trimestriels), outils et priorités sur les tâches des gammes, un correctif ouvert sur une machine dont un plan tombe dans sa marge ; README, E58 ; tests `features/assets/maintenance.test.tsx`, `features/work-orders/opportunity.test.tsx`.

- [ ] Tests : onglet (plans, actions dépliées avec métier et outil, marge modifiée → PATCH) ; avertissement au-delà de 15 % ; encadré : « Réaliser pendant cet OT » → « Garder l'ancrage » coché par défaut → POST `{keep_anchor: true}` ; choix « Recaler » → `false` ; sans candidat, pas d'encadré ; gamme : outil et priorité envoyés.
- [ ] Échouer, implémenter, passer ; vérifications complètes, seed ×2, redémarrage, e2e (correctif de démonstration : accepter avec ancrage, clôturer, vérifier la prochaine échéance).
