# SDD ledger — plan: docs/superpowers/plans/2026-11-19-bloc5-2-stock-achats.md
Spec: docs/superpowers/specs/2026-11-19-bloc5-ecrans-encombres-design.md (lancé le 2026-11-19 « lancer le bloc 5 » ; règle « développe tout puis reviens »)
Execution: native (pas de dépôt Git : pas de commit, BASE sans objet)
Pre-flight: T1–T4 consomment le gabarit du plan 5.1 (`PageHeader`, `StatTiles`, `RowActions`, `StockNav`) ; T5 indépendante (DA).
Task 1: Ruling: la synthèse sert « entrées » et « sorties » hors ajustements, et l'ajustement net à part ; un transfert compte en sortie du magasin de départ et en entrée du magasin d'arrivée (le total de la pièce les voit tous deux) — coût : sur « tous magasins », un transfert gonfle entrées et sorties d'autant.
Task 1: Ruling: le filtre de période est un choix 30 j / 90 j / 12 mois / tout (90 j par défaut), sans dates libres — coût : pas de période sur mesure.
Task 1: complete (tests: pytest test_item_movements.py → 3 passed ; vitest src/features/items → 20 passed dont item-movements.test.tsx ; spectacular + api:types ; tsc OK)
Task 2: Ruling: les tuiles des propositions montrent le nombre de lignes par motif, sans montant estimé — les propositions ne portent pas de prix et en ajouter un demandait un calcul serveur de plus — coût : pas de montant total avant de créer les DA.
Task 2: Ruling: le filtre magasin est fait dans le navigateur sur toutes les propositions (au lieu du paramètre serveur `warehouse`), pour que les tuiles comptent toutes les lignes — coût : la liste entière est chargée (déjà le cas avant, sans filtre).
Task 2: complete (tests: vitest replenishment.test.tsx → 9 passed, dont « tuile par motif, Tout sélectionner, barre de sélection »)
Task 3: Ruling: le lien « Fournisseurs et prix » ouvre la fiche article sur l'onglet `purchasing` (onglet existant « Fournisseurs et prix ») — coût : aucun.
Task 3: complete (tests: vitest replenishment.test.tsx → 10 passed, dont « une pièce présente dans deux listes » ; home → OK)
Task 4: Ruling: un emplacement « contient » les lignes de stock dont c'est l'emplacement par défaut (le modèle ne range pas les lots par emplacement) ; le compteur ignore les lignes à zéro — coût : une pièce rangée physiquement ailleurs que son emplacement par défaut n'apparaît pas.
Task 4: Ruling: recherche d'emplacement faite dans le navigateur sur les 200 premiers emplacements du magasin (page de 100 portée à 200) — coût : un magasin de plus de 200 emplacements n'affiche pas les suivants.
Task 4: Ruling: le test écran du contenu a été écrit après l'écran (le test serveur, lui, a échoué d'abord) — coût : faible.
Task 4: complete (tests: pytest test_bin_contents.py + test_warehouses.py → 10 passed ; vitest src/features/stock → 34 passed ; spectacular + api:types)
Task 5: Ruling: un brouillon modifié garde le prix déjà connu de ses lignes (non affiché ni modifiable) ; une nouvelle ligne d'article part sans prix et le serveur le calcule (condition principale, sinon coût de référence) — coût : le demandeur ne peut plus corriger un prix faux ; l'acheteur le fait au BC.
Task 5: Ruling: le test `test_submission_needs_estimated_prices` (ancienne règle : refus sans prix) est remplacé par `test_submission_without_price_goes_through_every_level` — la demande de l'utilisateur change la règle — coût : aucun.
Task 5: complete (tests: pytest apps/purchasing → 235 passed dont test_requests_unpriced.py ; vitest src/features/purchasing → 33 passed ; spectacular + api:types)
Task 6: Ruling: vérification complète et écart E65 faits à la fin du bloc 5 (voir plan 5.1, tâche 7) — coût : idem.
