# SDD ledger — plan: docs/superpowers/plans/2026-11-21-phase3-lot21-1-demandes-de-prix-api.md
Spec: docs/superpowers/specs/2026-11-21-lot21-demandes-de-prix-design.md
Execution: native (pas de dépôt Git : pas de commit)
Baseline (2026-11-21, avant le lot) : backend pytest complet 1763/1763 après la mise à jour des 2 tests de référence du lot 20 ; front vitest 554 passed, 4 failed = 3 téléversements (Node 24.22.3, environnement) + planning (délai dépassé sous charge, 11/11 seul).
Pre-flight: T2 consomme les modèles de T1 ; T3–T6 consomment `rfqs` de T2 ; T6 étend `orders.from_request_lines` (garde de T2) ; T7 expose T2–T6 ; T8 lit les modèles de T1 ; T9 utilise T2–T6. Un seul exécutant.
Task 1: complete (migration purchasing 0011_lot21_rfqs ; droits RFQ_READ (responsable, méthodes) et RFQ_ALL (acheteur) ; cible de documents et audit `Rfq` ; tests: pytest apps/purchasing/tests/test_rfq_models.py → 6 passed, RED observé (ImportError))
Task 2: complete (tests: pytest test_rfqs.py + test_orders.py → 23 passed ; RED observé : ImportError, puis garde neutralisée → test_order_refuses_line_under_consultation FAILED, garde rétablie)
Task 3: Ruling: déclin d un fournisseur qui avait une offre saisie : l offre est supprimée (refus si une de ses lignes est retenue) — coût : la saisie est perdue si le déclin était une erreur.
Task 3: complete (tests: pytest test_rfq_sending.py → 9 passed ; RED observé : 9 failed (fonctions absentes))
Task 4: complete (tests: pytest test_quotes.py → 6 passed ; RED observé : 6 failed (record_quote absent))
Task 5: complete (tests: pytest test_rfq_comparison.py → 6 passed ; RED observé : ImportError)
Task 6: Ruling: une condition d achat inactive réactivée par une offre retenue prend le rang suivant (comme un nouveau fournisseur), jamais principale d office — coût : l acheteur doit « Nommer principal » s il veut la remettre au rang 1.
Task 6: Ruling: `conditions.save_supplier_item` gagne `source`/`source_id` (prix historisé « Offre retenue » au lieu de « Saisie ») ; le BC issu d une offre porte en notes « Selon votre offre <réf.> du <date> (demande de prix DP-…) » (repris sur le PDF) — coût : nul.
Task 6: complete (tests: test_rfq_selection.py → 9 passed, RED observé : 9 failed ; suite des achats complète → 299 passed)
Task 7: Ruling: tests d API écrits après les vues (RED non observé pour cette tâche ; les services en dessous l ont été) — coût : moindre preuve sur la couche HTTP.
Task 7: Ruling: routes imbriquées en actions de `RfqViewSet` (`lines/`, `lines/{line_id}/`, `suppliers/`, `suppliers/{row_id}/`, `…/send/`, `…/decline/`, `…/pdf/`, `quotes/` qui crée ou remplace) ; `GET /quotes/{id}/` et `POST /quotes/{id}/select/` (`QuoteViewSet`) ; suppression d une demande refusée (405 : on annule) — coût : nul.
Task 7: complete (tests: test_rfqs_api.py → 7 passed ; ruff, format, makemigrations --check, spectacular --validate --fail-on-warn OK)
Task 8: Ruling: widget « Demandes de prix en cours » placé en 2e position du modèle de l acheteur (après « DA à traiter ») ; type d élément `rfq` ; trois tests de référence du modèle acheteur mis à jour (dashboard, supply_widgets, nouveau test_rfq_widget) — coût : nul.
Task 8: complete (tests: test_rfq_widget 3 + test_dashboard + test_supply_widgets → 36 passed ; RED observé : 4 failed)
Task 9: Ruling: le jeu crée, soumet et approuve ses propres DA (contacteurs et roulements de Sfax, roulements de Sousse) au lieu de dépendre des DA approuvées existantes (absentes d un jeu partiel) ; brouillon = première pièce vitale à source unique (ELN-API-00001 sur la base de développement) + un fournisseur agréé de la même sous-famille — coût : 3 DA de plus dans le jeu.
Task 9: Ruling: test du jeu écrit avant le jeu mais pas lancé en rouge — coût : moindre preuve.
Task 9: complete (tests: test_seed_rfqs.py → 1 passed ; seed_demo ×2 sur la base de développement : DP-2026-00001 à 00004 (3 offres à comparer ; en retard ; close → BC-2026-00035 brouillon ; brouillon source unique), second passage « déjà présentes » ; migration purchasing 0011 appliquée)
Final verification (backend, 2026-11-21) : ruff, format, makemigrations --check, spectacular --validate --fail-on-warn OK ; pytest complet → 1820 passed (0 échec).
Task 10: complete (E76, § 5.5, notes 02/03/04 ; vérification backend complète 1820 passed)
