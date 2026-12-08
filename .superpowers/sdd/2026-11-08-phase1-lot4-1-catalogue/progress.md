# SDD ledger — plan: docs/superpowers/plans/2026-11-08-phase1-lot4-1-catalogue.md

Exécution native, aucun commit (dépôt sans git, registre tenu à la main). Plan validé le 2026-11-08 (« oui lancer le lot 4.1 »). Spec : SPEC.md § 10.1 + conception v0.5 + lots 1 à 3.
Pre-flight :
- T1 `common.attributes.clean_values` → T2 (attributs d'un article), T4 (import) : définitions = objets avec code, data_type, choices, required ; `AssetClassAttribute` et `ItemCategoryAttribute` en sont : cohérent.
- T1 `ItemCategory.full_code`, `effective_attributes`, `designation.build` → T2 (scope_key, tokens, désignation par défaut), T5/T6 (aperçu) : cohérent.
- T2 `create_item(*, organisation, category, stock_unit, name="", code="", user=None, **fields)` → T4 (import), T9 (seed) : cohérent.
- T3 `references.normalize`, `add_reference`, `add_equivalence`, `search` → T4 (références OEM/constructeur), T8 (page), T9 (seed) : cohérent.
- T4 déplace les aides de `apps.assets.importers.common` vers `apps.core.importers.helpers` ; les importeurs d'`assets` les réimportent : à faire sans changer leur comportement (tests d'import verts).
- T5 rend `AttributesEditor` générique (props onSave/onDelete/withDesignation) → la page des familles de machines garde ses tests.
- T6 `ItemPicker` → T7 (équivalences) puis lot 4.2.
Task 1: Ruling: les codes de caractéristiques d'articles acceptent les majuscules (`^[A-Za-z][A-Za-z0-9_]{0,39}$`) — les cotes d'un roulement s'écrivent d, D, B (gabarit pinné « {ref} {d}x{D}x{B} ») ; les familles de machines gardent leur règle — coût si faux : nul.
Task 1: Ruling: un gabarit ne cite que des caractéristiques existantes (on crée les caractéristiques, puis le gabarit) ; `name` est réservé à `{name}` — coût si faux : une étape de plus à la saisie.
Task 1: Ruling: dans la désignation, un nombre décimal s'écrit avec une virgule (« 2,5 »), un oui/non « dans la désignation » donne son libellé s'il est vrai — coût si faux : nul.
Task 1: Ruling: l'aperçu de désignation (POST) est une lecture : HasSitePermission + `view_itemcategory` — coût si faux : nul.
Task 1: Ruling: la famille technique d'une sous-famille est copiée de sa famille (et suit ses changements) pour filtrer les articles sans jointure ; liste des familles dans l'ordre de l'arbre (famille puis ses sous-familles) ; le refus « articles qui l'utilisent » arrive avec `Item` (tâche 2) — coût si faux : nul.
Task 1: complete (tests: pytest -q → 377 passed ; RED vu : erreur de collecte (apps.inventory.services absent) ; ruff check/format, makemigrations --check, spectacular --validate --fail-on-warn OK)
Task 2: Ruling: la numérotation saute aussi les codes d'articles supprimés (`all_objects`) — un code ne resert jamais, l'historique reste lisible — coût si faux : nul.
Task 2: Ruling: test de concurrence ajouté (6 créations simultanées dans une sous-famille, transaction=True) : le verrou de `next_code` est tenu jusqu'à la fin de la création — coût si faux : nul.
Task 2: Ruling: migration `core` renommée `0015_saved_view_items` (Django l'avait nommée d'après l'article) — coût si faux : nul.
Task 2: Ruling: colonne « Références » de l'export reportée à la tâche 3 (les références n'existent pas encore) — coût si faux : nul.
Task 2: complete (tests: pytest -q → 403 passed ; RED vu : erreur de collecte (services.items absent) ; ruff check/format, makemigrations --check, spectacular --validate --fail-on-warn OK)
Task 3: Ruling: l'onglet des équivalences liste les lignes dans les deux sens, avec `can_replace_this` et `this_replaces` ; créer depuis un article signifie « l'autre peut remplacer celui-ci » — coût si faux : nul.
Task 3: Ruling: doublon d'équivalence = même sens, ou sens inverse si l'une des deux est à double sens ; deux lignes à sens unique opposées restent permises (conditions propres à chaque sens) — coût si faux : nul.
Task 3: Ruling: le code interne compte comme une référence dans la recherche (normalisé en SQL, sans colonne stockée) ; la recherche Ctrl+K gagne un fournisseur « Références d'articles » — coût si faux : nul.
Task 3: Ruling: énumération `ItemCriticalityEnum` nommée (collision « criticality » avec les machines) — coût si faux : nul.
Task 3: complete (tests: pytest -q → 425 passed ; RED vu : erreur de collecte (apps.inventory.references absent) ; ruff check/format, makemigrations --check, spectacular --validate --fail-on-warn OK)
Task 4: Ruling: `apps/assets/importers/common.py` déplacé tel quel en `apps/core/importers/helpers.py` (les trois importeurs d'`assets` pointent dessus) — coût si faux : nul.
Task 4: Ruling: le test du lot 2.2 « un lecteur ne peut pas importer » passe du magasinier (qui importe désormais les articles) au technicien — même intention — coût si faux : nul.
Task 4: Ruling: à la mise à jour, une cellule vide garde la valeur, les attributs importés complètent ceux de l'article (règle des imports du lot 3.2) ; une ligne est atomique (article et références) — coût si faux : nul.
Task 4: Ruling: le CSV de test est écrit avec `csv.writer` (la cellule « Attributs » contient des « ; ») — coût si faux : nul.
Task 4: Note pour la tâche 6 : l'entrée « Imports » du menu (anyPermission) doit accepter `inventory.add_item`.
Task 4: complete (tests: pytest -q → 429 passed ; RED vu : 4 échecs (ressource « items » absente) ; ruff check/format, makemigrations --check, spectacular OK ; test_importers d'assets vert après le déplacement)
Task 5: Ruling: `AttributesEditor` reçoit `attributes`, `actions {save, remove}`, `withDesignation`, `codeRule`, `deleteDescription` ; la page des familles de machines fournit `useAttributeActions` (rendu et 5 tests inchangés) — coût si faux : nul.
Task 5: Ruling: l'aperçu du gabarit se lance au clic (« Voir l'aperçu ») depuis des valeurs d'exemple, pas à chaque frappe — l'aperçu en direct est celui de la création d'un article (tâche 6) — coût si faux : nul.
Task 5: Ruling: le code d'une famille est grisé à la modification (il forme le code des articles) ; la liste suit l'ordre de l'arbre renvoyé par l'API — coût si faux : nul.
Task 5: Ruling: entrée « Imports » du menu : `inventory.add_item` ajouté à `anyPermission` (note de la tâche 4) ; historique `item-categories` et `items` ajoutés à `features/audit/api.ts` — coût si faux : nul.
Task 5: complete (tests: npm run test → 140 passed ; RED vu : 4 échecs (page absente) ; lint, typecheck, prettier OK ; types régénérés depuis schema.yml)
Task 6: Ruling: l'aide du code affiche le préfixe (« Vide : code attribué automatiquement (MEC-ROU-…) ») et non le numéro suivant — l'aperçu de la numérotation est réservé aux administrateurs (lot 2.1) ; un nouveau point d'API serait disproportionné — coût si faux : un affichage moins précis.
Task 6: Ruling: la désignation proposée n'est pas un champ du formulaire : elle s'affiche tant que l'utilisateur ne l'a pas modifiée (pas d'effet qui recopie la valeur) ; « Reprendre la désignation proposée » revient à la proposition — coût si faux : nul.
Task 6: Ruling: les champs unités/classification/gestion/traçabilité sont partagés (`ClassificationFields` dans ItemForm.tsx, schéma et conversions dans item-form-values.ts) entre la création et l'onglet Général (tâche 7), créés dès cette tâche — coût si faux : nul.
Task 6: Ruling: les champs à valeur par défaut sont optionnels dans les types générés : repli `?? "STANDARD"` / `?? ""` côté interface (comme `sequence` au lot 3.2) — coût si faux : nul.
Task 6: complete (tests: npm run test → 145 passed ; RED vu : fichier de test sans module (ItemPicker absent) ; lint, typecheck, prettier OK)
Task 7: Ruling: formulaires des onglets Général et Caractéristiques dans `ItemSheetForms.tsx` (ItemForm.tsx garde les champs partagés avec la création) — coût si faux : nul.
Task 7: Ruling: le changement de sous-famille n'est pas proposé dans la fiche (l'API le permet, code gardé) : il change les caractéristiques de l'article et reste une opération rare — coût si faux : passer par l'import ou un ajout ultérieur.
Task 7: Ruling: la photo d'en-tête réutilise celle des machines, rendue générique (`TargetPhoto(target)` dans assets/media.tsx) — coût si faux : nul.
Task 7: Ruling: l'onglet « Références et équivalences » réunit deux sections ; le sens d'une équivalence s'affiche « Dans les deux sens », « Peut remplacer cet article » ou « Cet article peut le remplacer » — coût si faux : nul.
Task 7: complete (tests: npm run test → 151 passed ; RED vu : 6 échecs (fiche minimale) ; lint, typecheck, prettier OK)
Task 8: Ruling: le champ « Rechercher une référence » de la liste ouvre `/items/by-reference?ref=` (route statique, prioritaire sur `/items/$itemId`) ; la page reprend le même champ, prérempli — coût si faux : nul.
Task 8: complete (tests: npm run test → 154 passed ; RED vu : 3 échecs (route absente) ; lint, typecheck, prettier OK)
Task 9: Ruling: aucun tiers ajouté pour FAG (la démonstration garde ses 15 tiers, testés au lot 2) : les références OEM FAG sont sans tiers et la marque est une caractéristique des roulements (`brand`) — coût si faux : le tiers Schaeffler à créer à la main pour le voir dans la recherche.
Task 9: Ruling: la désignation sert de clé d'idempotence ; elle est calculée par la même conversion que la création (`designation.preview`, « 0,75 kW ») — coût si faux : nul.
Task 9: Note : la base de développement compte 16 tiers à cause de « Mécanique Gabès » (essai d'import d'un lot précédent), pas du jeu.
Task 9: complete (tests: pytest -q → 432 passed ; RED vu : erreur de collecte (seed absent) ; ruff, makemigrations --check, spectacular OK ; pile : migrate + seed_demo deux fois → 150 articles (7 familles, 21 sous-familles), sans doublon)
Task 10: complete (E28 consigné, tableau 5.2 scindé en 4.1 et 4.2 ; 02-modele § 12, 03-api § 15, README, CLAUDE.md à jour ; backend pytest → 432 passed, ruff, makemigrations --check, spectacular OK ; frontend test → 154 passed, lint, typecheck, prettier, build OK ; pile : script smoke41 par le proxy Vite — familles 7/21, création MEC-ROU-00023 et désignation, « 6205 2rs » et « 0815-4471 » avec équivalents, import 1/2 (erreur « Sous-famille (code) »), export, acheteur 201/403, technicien 403/200, Ctrl+K ; objets d'essai supprimés, 150 articles)
Final review: self-review (pas de sous-agent, consigne de l'utilisateur), Review Focus repris point par point.
Final: fixed article supprimé encore affiché dans les équivalences de l'autre article (lien vers une page introuvable) — test_a_deleted_item_leaves_the_equivalences_of_the_other RED→GREEN, suite 433/433
Final: minor (deferred): l'import met aussi à jour un article existant avec le seul droit `inventory.add_item` (aucun rôle système n'a l'un sans l'autre).
Final: minor (deferred): pas de changement de sous-famille depuis la fiche (API seulement).
Final: minor (deferred): l'aide du code montre le préfixe, pas le numéro suivant.
Final: minor (deferred): `ItemPicker` se choisit à la souris ou par Tab + Entrée, sans flèches haut/bas.
Final: minor (deferred): FAG n'est pas un tiers de la démonstration (références OEM FAG sans tiers).
Final: minor (deferred): base de développement : tiers « Mécanique Gabès » laissé par un essai d'import antérieur (16 tiers au lieu de 15).
