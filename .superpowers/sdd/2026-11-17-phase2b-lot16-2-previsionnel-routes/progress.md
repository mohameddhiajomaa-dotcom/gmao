# SDD ledger — plan: docs/superpowers/plans/2026-11-17-phase2b-lot16-2-previsionnel-routes.md
Lancé le 2026-11-17 (« Faire 16.2 ») ; spec : SPEC § 7, conception 02/03/04, E51.
Pre-flight: T1 forecast consomme PMPlan/schedule (16.1) ; T2 ajoute route → forecast target_code doit couvrir la route (T2 met à jour le sérialiseur) ; T3 consomme register_instantiation_extension (assets) ; T5 consomme T2/T3.
Task 1: complete (pas de commit ; tests: pytest apps/preventive/tests/test_forecast.py → 6 passed ; RED vu : ImportError forecast)
Task 1: Ruling: fixtures gamme, prev et make_plan déplacées de test_generation vers conftest — partagées par les nouveaux tests — aucun.
Task 2: complete (pas de commit ; tests: pytest apps/preventive → 34 passed ; RED vu : ImportError InspectionRoute ; migrations preventive/0002_routes, work/0015_routes)
Task 2: Ruling: route = machines seulement (pas d'emplacement par arrêt) et zone obligatoire (cible de l'OT, un OT exige une machine ou un emplacement) — 02 prévoyait asset ou location par arrêt — ajout simple plus tard.
Task 2: Ruling: suppression d'une route refusée (403) tant qu'un plan l'utilise — PROTECT en base — aucun.
Task 3: complete (pas de commit ; tests: pytest apps/preventive + assets/test_instantiate → 48 passed ; RED vu : ImportError templates ; migration preventive/0003_template_plans)
Task 3: Ruling: une ligne « heures de marche » crée le compteur d'heures de la machine s'il manque (code <machine>-H) — une machine neuve n'a pas de compteur, la ligne serait sinon toujours ignorée — un compteur créé sans relevé.
Task 3: Ruling: registre register_version_extension ajouté à assets (copie d'une nouvelle version) — assets n'importe pas preventive — aucun.
Task 4: complete (pas de commit ; tests: vitest --maxWorkers=2 → 393 passed ; lint, format OK ; typecheck et build OK après correction du type TFunction ; RED vu : 7 tests en échec avant les écrans)
Task 4: Ruling: vue calendrier faite main (grille du mois) — FullCalendar n'est pas encore installé, il arrivera avec le planning (lot 17) — à remplacer alors.
Task 4: Ruling: un délai dépassé de templates.test.tsx au lancement non limité (passe seul et avec --maxWorkers=2) — défaut connu de la suite — aucun.
Task 5: complete (pas de commit ; tests: pytest complet → 1423 passed ; ruff, format, makemigrations --check OK ; schéma identique ; frontend 393 passed, lint, typecheck, format, build OK ; seed_demo ×3 : passages 2 et 3 identiques, « 2 routes, 6 plans de modèles, 235 OT préventifs terminés ou sautés ; 307 OT au total » ; restart ; essai de bout en bout 15/15 ; docs E52, 01, 02, 03, 04, README, CLAUDE.md, graphe 396 notes)
Task 5: Ruling: OT d'historique écrits directement (statuts et historique antidatés), sans pièces ni passage par le circuit — comme la génération ; le stock historique reste celui du lot 8 — aucun coût d'exécution réel.
Task 5: Ruling: le jeu pose les plans sur les versions actives des modèles (écriture directe), seul le brouillon FOU-TT passe par le service — démonstration — aucun.
Task 5: Ruling: copy_tasks extrait de create_order pour être réutilisé par le jeu — aucun changement de comportement (tests de génération verts).
Final review: self-review (no subagent tool, règle du projet).
Final: minor (deferred): un plan calendaire à date fixe sans OT et dont la date de départ est passée projette toutes les échéances manquées en « en retard » (la génération n'en créera qu'une).
Final: minor (deferred): le prévisionnel fait quelques requêtes par plan (environ 5) — à surveiller au-delà de quelques centaines de plans.
Final: minor (deferred): les OT d'historique sont numérotés sur l'année en cours (OT-2026-…) même pour 2025, comme l'historique du lot 6.2.
Final: minor (deferred): un paramètre « start » invalide est ignoré silencieusement (retour à la fenêtre par défaut).
Final: minor (deferred): une route garde ses arrêts même si une machine est mise au rebut (la tâche est encore générée).
