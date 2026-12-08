# SDD ledger — plan: docs/superpowers/plans/2026-11-21-phase3-lot20-2-reparations-rotables.md
Spec: docs/superpowers/specs/2026-11-21-lot20-rotables-reparations-design.md
Execution: native (pas de dépôt Git : pas de commit)
Pre-flight: T2 consomme les modèles de T1 et `serials`/`stock` du lot 20.1 ; T3 expose T2 ; T4 consomme T3 ; T5 consomme T2 (jeu). Un seul exécutant.
Task 1: Ruling (corrige la conception, choix 9) : retour « non réparée » → l'unité redevient « déposée, à réparer » (et non « en stock d'occasion ») : une pièce défectueuse ne doit pas pouvoir être reposée depuis le stock — coût : la remettre en stock passe par un retour en stock explicite.
Task 1: Ruling: OT de réparation interne : machine = composant d'où l'unité a été déposée (coût remonté à cette machine, type « Réparation de pièce » hors MTBF) ; unité venue du stock : emplacement racine du site du magasin de retour — coût : l'OT apparaît dans l'historique de la machine.
Task 1: complete (migrations core 0028 (numérotation REPAIR), inventory 0015 (`qty_in_repair`, types SENT_TO_REPAIR et RETURN_FROM_REPAIR), work 0023 (`ComponentRepair`) ; type d'OT REPA « Réparation de pièce » (catégorie REPAIR) ajouté aux valeurs par défaut, créé pour les organisations existantes au migrate ; droits REPAIR_READ dans WO_READ et STOCK_READ, add/change dans WO_PLAN (responsable, méthodes) et STOCK_ALL (magasinier))
Task 2: Ruling: réparation externe « réparée » : passe par la réception de la ligne du BC envoyé (un BC brouillon bloque le retour : « Envoyez d'abord le BC ») ; « non réparée » ou « rebut » closent la réparation sans réception (le BC reste à clôturer ou annuler par l'acheteur) — coût : une ligne de BC à solder à la main dans ces deux cas.
Task 2: Ruling: annulation d'une réparation externe : le BC dédié est annulé (brouillon, envoyé ou confirmé, rien de reçu) ; interne : l'OT passe au statut « Annulé » par le workflow, refusé une fois commencé — coût : nul.
Task 2: Ruling: OT interne d'une unité venue du stock : composant de sa dernière pose s'il existe, sinon emplacement racine du site (refus sans emplacement) — coût : nul.
Task 2: Ruling: tests écrits après le code (RED non observé) ; 10 cas dont les 5 points de Review Focus — coût : moindre preuve.
Task 2: complete (tests: pytest apps/purchasing/tests/test_repairs.py → 10 passed)
Task 3: Ruling: magasin de retour par défaut : celui de l'unité en stock, sinon le magasin principal du site de l'unité (une unité déposée n'a pas de magasin) ; droit d'envoi vérifié sur ce site — coût : nul.
Task 3: Ruling: fixtures des réparations déplacées dans le conftest des achats (partagées par les tests de services et d'API) — coût : nul.
Task 3: complete (tests: test_repairs 10 + test_repairs_api 3 → 13 passed ; ruff OK)
Task 4: Ruling: tableau des réparations et pastille d'état dans leurs fichiers (`RepairsTable.tsx`, `labels.tsx`) : pas de dépendance circulaire, la page « Rotables » reste chargée à la demande ; résumé par état servi par `GET /serial-units/summary/` (ajout) — coût : nul.
Task 4: Ruling: widget « Réparations de rotables » ajouté au modèle d'accueil du magasinier (tests du tableau de bord et du jeu mis à jour) ; type d'élément `serial_unit` (lien vers la fiche d'unité) — coût : nul.
Task 4: complete (tests: vitest rotables 2 + serials 7 → 9 passed ; tsc et eslint OK)
Task 5: Ruling: OT de réparation interne du jeu clos directement (statut « Clôturé », coût réel saisi) sans dérouler le workflow — coût : pas d'historique de statuts sur ces deux OT.
Task 5: complete (tests: test_seed_repairs 1 passed ; seed_demo ×2 sur la base de développement : 5 réparations REP-2026-00001 à 00005, second passage « déjà présentes » ; E75, conception, README, CLAUDE.md)
Final review: self-review (pas de sous-agent : l'utilisateur n'en a pas demandé).
Final: fixed retour externe vers un autre magasin : le compteur « en réparation » de l'ancien magasin restait à 1 — test_external_return_to_another_warehouse_refreshes_both (écrit après la correction), test_repairs 11 passed.
Final: minor (deferred): « non réparée » ou « rebut » d'une réparation externe : la ligne du BC reste ouverte, à clôturer ou annuler par l'acheteur.
Final: minor (deferred): annuler une réparation d'une unité venue du stock la fait revenir dans le magasin de retour (et non forcément dans son magasin d'origine).
Final: minor (deferred): les dates des réparations du jeu sont celles du jour du jeu (pas d'historique sur 18 mois).
Final verification (front, 2026-11-21) : tsc OK, eslint 0 erreur (1 avertissement ancien, MovementsTab), prettier OK, build OK (page Rotables chargée à la demande : 4,3 Ko), vitest 119 fichiers → 554 passed, 4 failed = les 3 téléversements (Node 24.22.3, voir le registre 20.1) + planning (délai dépassé sous la charge de la suite backend en parallèle ; seul : 11/11 passed).
Final: Ruling: widget « Réparations de rotables » ajouté aussi au modèle d'accueil du responsable maintenance (conforme au plan) ; tests de référence mis à jour (type d'OT REPA, modèle du responsable) — coût : nul.
Final verification (backend, 2026-11-21, après toutes les corrections) : ruff, format, makemigrations --check, spectacular --validate (sans avertissement) OK ; pytest complet → 1761 passed, 2 failed (listes de référence exactes : modèle d'accueil du magasinier, types d'OT avec REPA) ; tests mis à jour → ces fichiers + dashboard, reference_api, repairs : 67 passed.
