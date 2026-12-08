# SDD ledger — plan: docs/superpowers/plans/2026-11-08-phase1-lot4-2-nomenclatures.md

Exécution native, aucun commit (dépôt sans git, registre tenu à la main). Plan validé le 2026-11-08 avec le lot 4 ; lancé par l'utilisateur après le 4.1 (« lancer 4.2 »). Spec : SPEC.md § 10.2, règle 12 + conception v0.5 + lots 1 à 4.1.
Pre-flight :
- Lot 4.1 → T1 : `Item`, `inventory.services.items.register_usage_check` (déjà livré au 4.1) et `delete_item` (refus `in_use`) : cohérent.
- T1 `BomLine`, `services.bom.add_line/update_line/delete_line`, `spare_parts`, `where_used`, `item_usage` → T2 (règle 12 lit lignes et pièces de remplacement), T3 (confirm crée des lignes `IMPORT`), T4 (importeur), T5 (`item_usage` compte aussi les modèles), T6/T8 (interface), T10 (seed) : cohérent.
- T2 `inventory.services.items.flag_for_review/mark_reviewed` (nouveaux) ; `change_status` appelle `bom.flag_orphan_items` : `assets` importe `inventory`, jamais l'inverse : cohérent.
- T3 consomme `apps.core.services.imports.read_rows/normalise/UnreadableFileError`, `inventory.references.normalize`, `create_item`, `add_reference` (4.1) : signatures vérifiées au 4.1.
- T5 `TemplateBomLine`, `TemplateNode.spare_item` ; `instantiate`/`new_version`/`save_as_template` du lot 3.2 recopient lignes et pièces : à vérifier sur les tests du lot 3.2.
- T6 réutilise `ItemPicker` (4.1) ; T7 consomme preview/confirm (T3) ; T9 consomme `/machine-templates/{id}/bom/` (T5).
Task 1: Ruling: le repère est comparé sans casse (« a-12 » = « A-12 ») et gardé tel que saisi — coût si faux : nul.
Task 1: Ruling: droits vérifiés dans `initial()` de la vue imbriquée (403 avant toute validation) ; une machine d'un site hors périmètre répond 404 (existence non révélée, règle des lots précédents) — coût si faux : nul.
Task 1: Ruling: l'usage d'un article (refus de suppression) compte les nœuds réformés mais pas les nœuds supprimés — coût si faux : nul.
Task 1: Ruling: « pièces de rechange » triées par code du nœud puis code de l'article, les pièces de remplacement après les lignes ; énumération `BomRowKindEnum` (collision « kind ») — coût si faux : nul.
Task 1: complete (tests: pytest -q → 451 passed ; RED vu : erreur de collecte (services.bom absent) ; ruff, makemigrations --check, spectacular --validate --fail-on-warn OK)
Task 2: Ruling: « Marquer comme revu » : la note remplace le motif (`review_reason`), l'historique garde l'ancien motif et la note — pas d'entrée d'audit séparée — coût si faux : nul.
Task 2: Ruling: `mark_reviewed` relit l'article sous verrou (une instance périmée ne fausse pas le contrôle « déjà à jour ») — coût si faux : nul.
Task 2: Ruling: règle 12 : candidats = lignes et pièces de remplacement de l'arbre réformé ; « encore utilisé » = ligne ou pièce de remplacement sur un nœud vivant non réformé (toutes machines de l'organisation) ; date du motif au format JJ/MM/AAAA, fuseau du serveur (Africa/Tunis) — coût si faux : nul.
Task 2: Note : durée de la suite passée de ~90 s à ~210 s ; les tests du catalogue, inchangés, ralentissent dans la même proportion (charge de la machine Docker), pas de régression du code.
Task 2: complete (tests: pytest -q → 456 passed ; RED vu : 4 échecs ; ruff, makemigrations --check, spectacular OK)
Task 3: Ruling: le service `confirm` résout lui-même les identifiants (article, sous-famille, unité) dans l'organisation de la machine — un seul endroit pour le cloisonnement ; les erreurs de l'article à créer vont sous `rows.<i>.create.<champ>`, les autres sous `rows.<i>.<champ>` — coût si faux : nul.
Task 3: Ruling: une ligne « À choisir » indique aussi `matched_by` (« REFERENCE ») : l'utilisateur sait d'où viennent les candidats (le plan disait null) — coût si faux : nul.
Task 3: Ruling: la référence du constructeur n'est pas ajoutée quand elle est le code interne de l'article ; tiers = constructeur de la machine racine (vide si la machine n'en a pas) — coût si faux : nul.
Task 3: Ruling: fichier d'exemple `docs/exemples/liste-constructeur.xlsx` produit par `bom_import.example_content()` (6 lignes pour PR-400, références du jeu de démonstration, dont « SCH-V-80-118 » inconnue) — coût si faux : nul.
Task 3: complete (tests: pytest -q → 463 passed ; RED vu : erreur de collecte (bom_import absent) ; ruff, makemigrations --check, spectacular OK)
Task 4: Ruling: une nomenclature figée (nœud réformé) est rapportée sur la colonne « Machine ou composant (code) » ; même article et même repère (sans casse) → quantité mise à jour, remarques gardées si la cellule est vide — coût si faux : nul.
Task 4: Ruling: l'export générique des nomenclatures est celui de `spare-parts/export` (tâche 1), par machine — coût si faux : un export global à ajouter.
Task 4: complete (tests: pytest -q → 467 passed ; RED vu : 4 échecs (ressource « bom » absente) ; ruff OK)
Task 5: Ruling: RED non observé avant l'écriture du code (base de test occupée par la suite de la tâche 4 en arrière-plan) ; compensé par une mutation : sans la recopie dans `instantiate`/`new_version`, 2 tests échouent ; code restauré — coût si faux : nul.
Task 5: Ruling: lecture de la nomenclature d'un modèle : `view_machinetemplate` + lecture du catalogue ; écriture : `change_machinetemplate` sur tous les sites (comme les nœuds), brouillon seulement — coût si faux : nul.
Task 5: Ruling: `save_as_template` ne reprend la pièce de remplacement que des composants ; refus de suppression d'un article : message distinct selon machines et/ou modèles — coût si faux : nul.
Task 5: complete (tests: pytest -q → 475 passed ; ruff, makemigrations --check, spectacular OK)
Task 6: Ruling: l'onglet « Pièces de rechange » montre tout l'arbre (lignes puis pièces de remplacement) ; seules les lignes propres au nœud courant se modifient ou se retirent ; colonne « Stock » vide (info-bulle « phase 2A ») — coût si faux : nul.
Task 6: Ruling: pièce de remplacement saisie dans l'onglet Général d'un composant et dans le dialogue de création d'un composant (ItemPicker) — coût si faux : nul.
Task 6: Ruling: tests frontend instables sous charge (délais de 5 s de Vitest, 1 s de `findBy`) : `testTimeout` porté à 15 s (vite.config.ts) et `asyncUtilTimeout` à 4 s (src/test/setup.ts) ; deux passages complets ensuite à 160/160 — coût si faux : une vraie lenteur se verrait plus tard.
Task 6: complete (tests: npm run test → 160 passed (deux fois) ; RED vu : 6 échecs (onglet absent) ; lint, typecheck, prettier OK ; types régénérés)
Task 7: Ruling: une décision par ligne dans une liste déroulante (« Prendre <code> », « Choisir un article », « Créer l'article », « Ignorer ») ; une ligne trouvée est prise d'office, une ligne en erreur n'est jamais envoyée ; « Valider l'import » reste inactif tant qu'une ligne n'est pas décidée — coût si faux : nul.
Task 7: Ruling: l'envoi du fichier passe par `uploadForm` (multipart du lot 2.2) ; clé `common.close` ajoutée (absente) — coût si faux : nul.
Task 7: complete (tests: npm run test → 164 passed ; RED vu : 4 échecs (dialogue vide) ; lint, typecheck, prettier OK)
Task 8: Ruling: le bandeau « Article à revoir » (rôle `status`) remplace la ligne de motif de l'en-tête (lot 4.1) ; il disparaît dès que l'API renvoie l'article à jour — coût si faux : nul.
Task 8: Ruling: le total de « Où utilisé » ne compte que les équipements non réformés, dans l'unité de sortie ; le raccourci « À revoir (n) » de la liste n'apparaît que s'il y a des articles à revoir — coût si faux : nul.
Task 8: Ruling: après une réforme, le dialogue de statut invalide les requêtes des articles (règle 12) — coût si faux : nul.
Task 8: complete (tests: npm run test → 169 passed ; RED vu : 5 échecs ; lint, typecheck, prettier OK)
Task 9: Ruling: onglet « Nomenclature » du modèle : lignes dans l'ordre de l'API (niveau machine, puis nœuds), choix du nœud par liste (« Machine » = niveau machine) ; la pièce de remplacement s'affiche aussi dans le détail d'un nœud de l'arbre — coût si faux : nul.
Task 9: Ruling: fixtures du test des nomenclatures de modèle propres au fichier (pas d'extraction des fixtures de templates.test.tsx) — coût si faux : une petite duplication.
Task 9: complete (tests: npm run test → 172 passed ; RED vu : 3 échecs ; lint, typecheck, prettier OK)
Task 10: Ruling: le jeu des nomenclatures écrit en masse (`bulk_create`, mises à jour directes) : ~600 lignes et ~240 pièces de remplacement, sans journal d'audit ; les règles ne produisent que des lignes valides ; un nœud ou un modèle qui a déjà des lignes est laissé tel quel — coût si faux : pas d'historique pour les données de démonstration.
Task 10: Ruling: test du jeu regroupé en un seul test (construction coûteuse) plutôt qu'un fixture de module avec `flush` (risque pour l'état des autres tests) — coût si faux : nul.
Task 10: complete (E29 consigné ; 02-modele § 6, 03-api § 7, 8 et 15, README, CLAUDE.md à jour ; backend pytest → 476 passed, ruff, makemigrations --check, spectacular OK ; frontend test → 172 passed, lint, typecheck, prettier, build OK ; pile : migrate + seed_demo deux fois (595 lignes sur 60 machines, 240 pièces de remplacement, 3 articles à revoir) ; script smoke42 par le proxy Vite : pièces de PR-400 (A-12), où utilisé, ajout/retrait d'une ligne, liste du constructeur (5 trouvées, 1 inconnue créée ; 1 article créé, 5 lignes ajoutées, 1 mise à jour), machine d'essai CNV-RLX (9 pièces copiées), réforme → article propre « à revoir » puis revu, ligne refusée sur machine réformée (400), import bom 1/2, technicien 403, demandeur 403 ; objets d'essai supprimés, 3 articles à revoir restants)
Final review: self-review (pas de sous-agent, consigne de l'utilisateur), Review Focus repris point par point.
Final: fixed la validation d'une liste du constructeur ajoutait la référence constructeur au catalogue même pour un rôle limité à un site (écriture dans un référentiel commun, E24) — test_a_site_limited_manager_leaves_the_catalogue_references_untouched RED→GREEN, suite 477/477
Final: minor (deferred): la lecture d'une seule ligne de nomenclature de modèle (`retrieve`) n'exige pas la lecture du catalogue (la liste, si).
Final: minor (deferred): l'import du constructeur met à jour les quantités de lignes existantes avec le seul droit `add_bomline` (le responsable et les méthodes ont les deux).
Final: minor (deferred): la date du motif de la règle 12 suit le fuseau du serveur (Africa/Tunis), pas celui saisi dans l'organisation.
Final: minor (deferred): pas d'export global des nomenclatures (export par machine, onglet « Pièces de rechange »).
Final: minor (deferred): données de démonstration des nomenclatures sans historique d'audit (écriture en masse).
