# SDD ledger — plan: docs/superpowers/plans/2026-11-16-phase2b-lot13-1-calendriers-absences.md
Spec: docs/superpowers/specs/2026-11-16-lot13-calendriers-absences-astreintes-design.md (validée le 2026-11-16).
Setup: pas de dépôt Git (CLAUDE.md : aucun commit) ; exécution native ; BASE = n/a.
Pre-flight: T2 consomme les modèles de T1 (ShiftType, WorkCalendar, CalendarAssignment, Holiday, Absence, Overtime) — cohérent. T3 consomme availability.capacity (T2) et WorkOrderAssignment.to_reassign (T1) — cohérent. T4 consomme absences.save_absence (retour (Absence, list)) et availability.PERIOD_MAX_DAYS — cohérent. T6 consomme on_shift (T2) — cohérent.
Task 1: complete (pas de commit ; tests: pytest apps/people apps/core apps/work → 505 passed ; ruff OK après format ; makemigrations --check OK)
Task 1: Ruling: migration core générée sous le nom 0024_calendars, renommée 0024_notification_absence_reassign (dépendance de people/0006 ajustée) — nom lisible — aucun coût.
Task 1: Ruling: la remarque d'absence est exclue du journal d'audit (exclude=("comment",)) — donnée personnelle libre, SPEC 9.12 — si l'utilisateur veut tracer la remarque, la réintégrer.
Task 1: Ruling: le code de poste « OFF » est refusé (réservé aux repos) et un poste utilisé par un calendrier ne se supprime pas — cohérence du motif — aucun.
Task 2: complete (pas de commit ; tests: pytest test_availability.py test_calendars.py → 21 passed ; ruff OK)
Task 3: complete (pas de commit ; tests: pytest apps/people apps/work → 315 passed ; ruff OK)
Task 3: Ruling: tests de la règle 15 placés dans apps/work/tests/test_rule_15_absences.py (et non people/tests) — ils ont besoin des fixtures d'OT de work — aucun coût.
Task 3: Ruling: les écouteurs de la règle 15 sont appelés dans la transaction de l'absence (pas en on_commit) — la réponse de création doit lister les affectations touchées et la marque reste atomique avec l'absence ; les notifications créent leurs lignes dans la transaction, l'e-mail part en on_commit comme partout — aucun.
Task 3: Ruling: les cas « clôturé » et « annulé » sont testés en posant base_state directement (sans passer par le workflow et ses gardes) — le test porte sur le filtre de la règle 15 — aucun.
Task 3: Ruling: replanifier une affectation sur une absence ne la remarque pas « à réaffecter » : le planificateur a choisi, il reçoit l'avertissement « Cette personne est absente sur ce créneau. » — décision explicite du planificateur — si l'utilisateur veut la marque, ajouter un appel à flag dans save_assignment.
Task 4: complete (pas de commit ; tests: pytest complet → 1288 passed ; spectacular --validate --fail-on-warn OK ; ruff OK)
Task 4: Ruling: test_absences_api.py placé dans apps/work/tests (fixtures d'OT et de personnes liées à des comptes) — aucun coût.
Task 4: Ruling: visible_employees / CanReadEmployees déplacés dans people/api/access.py (réexportés par employees.py) — sinon import circulaire employees ↔ absences — aucun.
Task 4: Ruling: pas de test de nombre de requêtes sur la liste du personnel : is_absent est une annotation Exists dans la même requête — si une requête par ligne apparaissait (détail via _respond), elle ne touche qu'une fiche — faible.
Task 4: Ruling: `country` de POST /holidays/fixed/ en texte validé (« Aucune fête fixe connue pour ce pays. ») au lieu d'un choix fermé — collision de nom d'énumération dans le schéma (Country956Enum) — aucun.
Task 4: Ruling: emploi du temps et capacité : période par défaut = mois en cours (from/to facultatifs) ; preview renvoie "" hors période d'affectation et "HOLIDAY" pour un férié — l'écran du mois en a besoin — aucun.
Task 5: complete (pas de commit ; tests: vitest --maxWorkers=2 → 367 passed ; lint (0 erreur), typecheck, format:check, build OK)
Task 5: Ruling: la suite frontend complète avec la configuration par défaut (maxWorkers 50 %) a échoué deux fois par dépassement du délai de 15 s sur des tests sans rapport (assets, companies, items, employees), différents à chaque passage et verts seuls ; avec --maxWorkers=2 tout passe — machine chargée (Docker) ; la configuration n'est pas modifiée — si ces dépassements persistent, baisser maxWorkers ou augmenter testTimeout dans vite.config.ts.
Task 5: Ruling: le test du badge « À réaffecter » (resources.test.tsx) a été écrit après le badge : il est passé du premier coup — ordre TDD non respecté pour ce seul test — faible (le test vérifie le texte et la raison en info-bulle).
Task 5: Ruling: l'affectation d'un calendrier depuis « Équipes et régimes » ne propose que les équipes (les affectations individuelles passent par l'API et le jeu de démonstration) — écran plus simple, conforme à la conception (« une ligne par équipe ») — si l'utilisateur veut affecter une personne depuis l'écran, ajouter le choix dans AssignDialog.
Task 5: Ruling: l'absence se déclare par journées entières depuis l'écran (Du / Au) ; l'API accepte des heures — saisie la plus courante — si besoin d'absences en heures dans l'écran, ajouter des champs d'heure.
Task 5: Ruling: entrée de menu « Jours fériés » visible avec people.change_holiday (administration) ; la page se lit avec people.view_holiday — aucun.
Task 6: complete (pas de commit ; tests: pytest complet → 1289 passed ; ruff check et format OK ; makemigrations --check OK ; spectacular OK, schéma identique ; frontend 367 passed (--maxWorkers=2), lint, typecheck, format:check, build OK ; migrate ; seed_demo deux passages identiques (md5) « calendriers : 4 calendriers, 12 affectations, 41 fériés, 13 absences, 6 heures sup. » ; restart backend worker beat ; essai de bout en bout 20/20 (e2e.py) ; conception E46, 02, 03, 04, README, CLAUDE.md, graphe Obsidian (379 notes))
Task 6: Ruling: seed_calendars dans people mais importe work à l'intérieur de la fonction (OT planifié de la règle 15) et s'inscrit après seed_components dans purchasing/apps.py — il a besoin des OT ; même placement que le lot 12.1 — aucun.
Task 6: Ruling: sous-traitants (M0024, M0025) et magasinière de Sousse (M0023), sans équipe, reçoivent le calendrier de journée de leur site — sinon pas de capacité — aucun.
Task 6: Ruling: résumé du jeu « heures supplémentaires » (et non « heures sup. », qui donnait « .. » en fin de phrase) — aucun.
Final review: self-review (no subagent tool, règle du projet).
Final: minor (deferred): on_shift calcule les créneaux personne par personne (environ 6 requêtes par technicien du site) — à surveiller quand la règle 16 l'appellera à chaque DI urgente (lot 13.2).
Final: minor (deferred): l'effacement des marques « à réaffecter » interroge les absences ligne par ligne (une requête par affectation marquée de la personne).
Final: minor (deferred): l'écran n'affecte un calendrier qu'à une équipe, et ne déclare les absences que par journées entières (l'API accepte personnes et heures).
Final: minor (deferred): la suite frontend complète dépasse parfois le délai de 15 s avec maxWorkers 50 % sur cette machine (tests verts seuls et avec --maxWorkers=2).
Final: minor (deferred): les filtres from/to de /absences/ et /overtime/ ne sont pas encore utilisés par les écrans (le calendrier lit /employees/{id}/schedule/).
