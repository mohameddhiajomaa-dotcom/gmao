# SDD ledger — plan: docs/superpowers/plans/2026-11-17-correction-defauts-reportes.md
Lancé le 2026-11-17 (« Corrigé les écart et me auditer le project et m ajouter des piste d amélioration ») ; choix : tous les défauts reportés ; audit qualité/architecture + performance ; document dans docs/audit/.
Pre-flight: tâches indépendantes (backend, frontend, performance) ; T4 consomme les mesures de T3.
Task 1: complete (pas de commit ; tests: core 30, work/assets/inventory 199, preventive/analytics/purchasing/people 518 passed ; RED vu pour chaque défaut sauf 10 (WO) — défauts 43, 14, 15, 2, 10, 19, 50, 54, 55, 121, 37, 31, 38, 131, 134, 135, 60, 70, 96, 69, 47, 49 corrigés)
Task 1: Ruling: défaut 10 corrigé autrement que prévu : {SITE} refusé seulement pour les objets sans site (tiers, articles) ; les OT et DI passent désormais leur site à la numérotation (ils en ont un) — refuser {SITE} sur toute séquence d'organisation aurait empêché « OT-{SITE}-… » — aucun.
Task 1: Ruling: test du défaut 10 (OT) écrit après la correction (glissement TDD) ; il vérifie le code « OT-SFX-0001 » — aucun.
Task 1: Ruling: défaut 121 : un manque apparu après coup devient un avertissement (WARNING), jamais un refus ; un forçage motivé reste « forcé » — refuser a posteriori casserait des plannings déjà faits — à durcir si voulu.
Task 1: Ruling: défaut 69 : l'e-mail part avant l'enregistrement de la relance ; un échec n'enregistre rien et passe au BC suivant (la relance sera retentée le lendemain) — aucun.
Task 2: complete (pas de commit ; tests ciblés verts : employés 8, redirection 2, thème 1, sites 12, machines 6, accueil 33, demandes 9, planning 7+2, suivi 7, remplacement 4, modèles 6 ; lint sans avertissement ; types OK ; RED vu pour 1, 4, 6, 22, 26, 44, 62, 63, 65, 67, 72, 101, 104, 112, 139, 140)
Task 2: Ruling: défaut 5 déjà corrigé (bouton « Nouveau site » sous droit d'organisation) ; défaut 80 (classification) corrigé par le même crochet que les Sites, sans test propre — le crochet est testé sur les Sites — aucun.
Task 2: Ruling: défaut 44 a demandé une petite correction d'API (catégorie `null` = celle de la fonction) — l'écran seul ne pouvait pas la remettre — aucun.
Task 2: Ruling: défaut 139 : le dépôt FullCalendar n'est pas simulable en jsdom ; testé par la fonction du créneau proposé (`slot.ts`) — risque : câblage non couvert.
Task 2: Ruling: une clé de traduction écrasée par erreur (home.unavailable) détectée par la suite et restaurée ; nouvelle clé home.dashboardUnavailable — aucun.
Task 3: complete (pas de commit ; tests de nombre de requêtes RED puis verts : liste des OT (51), plans et prévisionnel (130, 132), classement (74) ; frontend 415 passed, lint, types, format ; paquet principal 2,69 Mo → 1,36 Mo, 52 pages chargées à la demande, FullCalendar dans le morceau du Planning)
Task 3: Ruling: défauts 46 et 100 déjà corrects à la mesure (28 requêtes pour 100 fiches, 14 pour 50 BC, constantes) — rien à faire — aucun.
Task 3: Ruling: défaut 103 (« DA à approuver ») reclassé en piste : l'accueil du responsable fait 66 requêtes en tout ; regrouper demande un cache des règles d'approbation — à faire si les DA soumises deviennent nombreuses.
Task 3: Ruling: défaut 130 traité par l'annotation du nombre d'OT ouverts (liste) ; la génération quotidienne garde ses quelques requêtes par plan (tâche de nuit, 75 plans) — piste au-delà de quelques milliers de plans.
Task 3: Ruling: pages d'authentification gardées dans le paquet principal (premier affichage) ; les autres pages des routes passent par lazyRouteComponent — aucun.
Task 4: complete (pas de commit ; pytest complet → 1469 passed (20 min 55) ; ruff, format, makemigrations --check OK ; schéma identique après correction ; frontend 415 passed, lint sans avertissement, types, format, build ; seed_demo ×2 identiques ; restart ; essais de bout en bout 16.2 15/15, 17 11/11, 16.1 9/11 (deux attentes dépassées par le 16.2 : 21 gammes avec GM-RONDE, OT préventifs d'historique clôturés — pas une régression) ; audit docs/audit/2026-11-17-audit.md ; E54, README, CLAUDE.md)
Task 4: Ruling: régression du schéma OpenAPI détectée en vérification finale (décorateur de `get_machine` déplacé par l'insertion de `_machine`) et corrigée ; schéma de nouveau identique — aucun.
Final review: self-review (no subagent tool, règle du projet).
Final: minor (deferred): planning (candidats, événements, charge) encore ≈ 6 requêtes par personne — piste « disponibilité groupée » de l'audit.
Final: minor (deferred): liste des machines à 65 requêtes pour 100 lignes, non analysée en détail.
Final: minor (deferred): paquet JavaScript principal encore à 1,36 Mo (bibliothèques partagées) ; avertissement de Vite toujours présent.
Final: minor (deferred): l'essai de bout en bout du lot 16.1 a deux attentes dépassées par le jeu du 16.2 (à mettre à jour s'il est rejoué).
