# SDD ledger — plan: docs/superpowers/plans/2026-11-18-bloc6-4-planning-onglets.md
Spec: docs/superpowers/specs/2026-11-18-bloc6-2-planning-filtres-design.md (§ D)
Execution: native (pas de dépôt Git : pas de commit, BASE sans objet)
Pre-flight: T1 (champs API) → T2 (fields.ts, synthesis.ts) → T3–T5 (onglets) ; consomme `FilterBar`, `evaluate`, `useUrlFilter` (6.3) et `useAssign` (6.2) — noms alignés.
Task 1: Ruling: champs d'OT regroupés dans `_wo_fields` ; machine = `{id, code, name}` (racine de l'arbre de la cible) et `locations` = chaîne `[{id, name}]` dans chaque ligne (au lieu de `location_ids` + un dictionnaire séparé) : le backlog est une liste et doit porter ses libellés — coût : noms répétés dans la réponse.
Task 1: Ruling: champ `wo_type` (id) ajouté pour le filtre « Type d'OT » — coût : aucun.
Task 2: Ruling: « Métier de l'OT » filtre sur le code du métier (les affectations n'exposent que `trade_code`) — coût : deux métiers de même code seraient confondus.
Task 2: Ruling: les alertes sont rendues par l'onglet à partir d'objets structurés (`synthesis` ne traduit pas) — coût : aucun.
Task 2: complete (tests: vitest fields.test.ts → 7 passed)
Task 3: Ruling: l'onglet est mémorisé dans `?tab=` du navigateur (lu au montage) ; le filtre dans `?f=` ; la page charge le backlog et les événements sans filtre d'équipe côté serveur (le filtre s'applique dans le navigateur) — coût : un chef d'équipe reste limité par le serveur à son équipe (inchangé).
Task 3: complete (tests: vitest planning.test.tsx → 11 passed)
Task 4: Ruling: mode Équipes = lignes d'équipe seules ; un clic sur l'équipe ajoute ses personnes (ressources enfants) sans recréer le calendrier ; mode Personnes = tout déplié ; les boutons « Tout replier / Tout déplier » et le stockage local sont supprimés — coût : le dépliage par équipe n'est pas gardé au rechargement.
Task 4: Ruling: la plage horaire se cale sur les postes de toutes les personnes visibles, même repliées — coût : aucun.
Task 4: complete (tests: vitest planning-gantt.test.ts → 5 passed)
Task 5: Ruling: un clic sur une case « Synthèse par équipe » ou sur « Voir … dans le Gantt » ajoute la règle d'équipe, déplie l'équipe et ouvre le Gantt jour sur ce jour — coût : aucun.
Task 5: complete (tests: vitest src/features/planning → 39 passed ; eslint 0 ; tsc OK)
Final review: self-review (no subagent tool — consigne de la session : pas de sous-agent sans demande de l'utilisateur) — relecture des Review Focus des plans 6.2, 6.3, 6.4.
Final: fixed un chef d'équipe remplissait la fiche hors semaine puis recevait 403 — `can_confirm` dans la 409, message « à faire confirmer par le planificateur » et « Confirmer » désactivé — test « un chef d'équipe est prévenu… » RED→GREEN (+ assertion backend `can_confirm`), vitest planning 40/40.
Final: fixed une valeur supprimée d'une vue enregistrée s'affichait en identifiant brut (Review Focus 6.3 n° 5) — « (supprimé) » sur les listes, « (hors période) » sur le Planning — test « une valeur supprimée… » RED→GREEN, vitest filters 14/14.
Final: minor (deferred): un préventif déjà placé hors de sa semaine redemande la confirmation à chaque déplacement ou redimensionnement (même s'il reste hors semaine).
Final: minor (deferred): au dépôt depuis le backlog, une ligne de besoin qui avait déjà une personne sans créneau n'est pas comptée comme « personne d'avant » pour le changement d'équipe (on compare à l'équipe de l'OT).
Final: minor (deferred): le dépliage d'une équipe dans le Gantt et le mode masqué / grisé ne sont pas gardés au rechargement (le filtre et l'onglet le sont).
Final: minor (deferred): le choix du champ dans le constructeur est une liste déroulante groupée sans recherche.
Final: minor (deferred): « Métier de l'OT » du Planning filtre par code de métier.
Task 6: e2e (base de dev, lecture ; la 409 n'écrit rien) : migrations core 0026 et work 0021 appliquées ; GET /planning/events/ → 200, 12 personnes, champs out_of_week, due_week_start, machine, locations, wo_category, métiers des personnes ; backlog 10 OT dont un préventif ; POST hors semaine (+28 j, sem. 47) → 409 sans écriture ; GET /work-orders/?where=P1 → 16 sur 247 ; GET /filters/work_orders/suggest/?q=PR → compresseurs ; schéma personnel 8 champs ; GET /assets/{id}/maintenance/ → parts.
Task 6: seed_demo ×2 → sorties identiques.
Task 1: complete (tests: pytest apps/work apps/preventive apps/purchasing apps/analytics apps/locations → 831 passed, dont test_events_carry_filter_fields et test_backlog_carries_filter_fields ; ruff check + format OK ; makemigrations --check « No changes detected » ; spectacular --validate --fail-on-warn OK)
Task 6: complete (tests: backend core/assets/inventory/people/work/common → 1152 passed avant 6.4, puis work/preventive/purchasing/analytics/locations → 831 passed après ; frontend vitest 105 fichiers → 499 passed ; eslint 0 ; prettier OK ; tsc OK ; E63, README, CLAUDE.md à jour)
