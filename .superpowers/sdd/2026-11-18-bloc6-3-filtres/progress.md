# SDD ledger — plan: docs/superpowers/plans/2026-11-18-bloc6-3-filtres.md
Spec: docs/superpowers/specs/2026-11-18-bloc6-2-planning-filtres-design.md
Execution: native (pas de dépôt Git : pas de commit, BASE sans objet)
Pre-flight: T1 (moteur) → T2 (schémas, API) : `Field`, `Schema`, `register`, `build_q`, `parse_where` ; T2 → T3/T4 : `/filters/{resource}/schema|options|suggest`, `where`, `is_pinned` ; T3 → T4 et 6.4 : `FieldSource`, `FilterBar`, `evaluate`, `useUrlFilter` — noms alignés dans le plan.
Task 1: Ruling: tests du moteur dans `apps/work/tests/test_conditions.py` (fixtures OT, équipes, machines de `apps/work/tests/conftest.py`) au lieu de `apps/common/tests` — coût : aucun.
Task 1: Ruling: `Context(user, site_id, now, zone)` avec `today` dérivé (au lieu de `today` seul) : les champs `datetime` ont besoin de l'instant et du fuseau — coût : aucun.
Task 1: complete (tests: pytest apps/work/tests/test_conditions.py → 15 passed)
Task 2: Ruling: filtre DRF dans un module séparé `apps/common/api/condition_filter.py` (import circulaire si les vues et le filtre sont dans le même module chargé par DEFAULT_FILTER_BACKENDS) ; schémas inscrits paresseusement (`ensure_registered`) au lieu de `ready()` — coût : aucun.
Task 2: Ruling: sérialiseurs nommés `Condition*Serializer` (collision de nom de composant OpenAPI avec `FilterOptionSerializer` de l'accueil) — coût : aucun.
Task 2: Ruling: champs `text` (code, titre) non proposés par la recherche intelligente ; la recherche plein texte passe par l'option « Rechercher « … » dans le texte » (paramètre `search` existant des listes) — coût : aucun.
Task 2: complete (tests: pytest test_conditions_api.py + test_conditions.py → 25 passed ; migration core 0026 ; ruff OK ; spectacular OK ; api:types)
Task 3: Ruling: le champ de la règle est choisi dans une liste déroulante groupée (optgroup), sans zone de recherche dédiée — coût : liste longue à parcourir au clavier (≈ 25 champs pour les OT).
Task 3: Ruling: « + groupe » crée un groupe OU (maquette) ; le premier ET / OU d'un groupe se choisit sur sa 2e ligne et vaut pour tout le groupe — coût : on ne mélange pas ET et OU au même niveau sans groupe.
Task 3: complete (tests: vitest src/features/filters → 11 passed ; eslint 0 ; tsc OK ; prettier)
Task 4: Ruling: sur les listes qui ont déjà le menu « Vue » (OT, machines, articles, personnel), la `FilterBar` n'applique pas la vue par défaut (`applyDefault={false}`) : le menu existant le fait et relit `filters.where` ; la DI (sans menu) l'applique — coût : aucun.
Task 4: Ruling: test d'intégration complet sur la liste des OT ; pour machines, articles et personnel, test de `listQuery` (le `where` part à l'API et à l'export) ; la DI est couverte par la compilation et les tests existants du tri — coût : un défaut d'affichage de la barre sur ces pages passerait les tests.
Task 4: complete (tests: vitest filters → 13 passed ; vitest work-orders, work-requests, assets, items, employees → 157 passed ; tsc, eslint OK)
Task 5: complete (E62 ajouté ; README à la livraison du bloc, plan 6.4)
