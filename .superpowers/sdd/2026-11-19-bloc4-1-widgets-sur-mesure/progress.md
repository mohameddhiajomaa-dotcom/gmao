# SDD ledger — plan: docs/superpowers/plans/2026-11-19-bloc4-1-widgets-sur-mesure.md
Spec: docs/superpowers/specs/2026-11-19-bloc4-accueil-indicateurs-design.md (« développer la prochaine partie », 2026-11-19)
Execution: native (pas de dépôt Git : pas de commit)
Pre-flight: T1 (modèle, `custom.compute`, `custom.validate`) → T2 (API, `custom_widgets`, codes `custom:<id>`) → T3/T4 (éditeur, carte, « Mes indicateurs ») ; consomme le moteur de filtres (E62) et `FilterBar` (bloc 5.1).
Task 1: Ruling: le filtre du widget s'applique par sous-requête (`pk__in`) pour éviter les doublons des relations multiples dans les agrégats — coût : une requête un peu plus lourde.
Task 1: Ruling: Répartition limitée aux 8 premières valeurs, Liste aux 5 premières lignes, Évolution 6 / 12 / 24 mois — coût : pas de « autres » agrégé.
Task 2: Ruling: un widget sur mesure entre dans l'accueil comme une carte du catalogue (`custom:<id>`), sans filtre de carte (il a déjà son filtre) ; un widget supprimé disparaît de la disposition (code inconnu ignoré) — coût : pas de filtre site / période par-dessus.
Task 2: Ruling: la carte d'accueil lit ses données sur `/custom-widgets/{id}/data/` (et non `/dashboard/widgets/custom:…/`), car le format diffère (courbe, total décimal) — coût : deux chemins de données pour l'accueil.
Task 3: Ruling: le filtre de l'éditeur réutilise la barre de filtres des listes (vues enregistrées comprises) — coût : la barre affiche aussi « Vues » dans l'éditeur.
Task 3: Ruling: un widget créé depuis l'accueil y entre visible en tête (la disposition est mise à jour aussitôt) — coût : aucun.
Task 3: complete (tests: vitest src/features/custom-widgets → 2 passed ; home + kpis → 42 passed ; tsc, eslint OK)
Task 4: complete (« Mes indicateurs » sous la page Indicateurs ; tests kpis verts)
Task 1: complete (tests: pytest test_custom_widgets.py → 5 passed)
Task 2: complete (tests: pytest test_custom_widgets_api.py → 3 passed ; analytics complet 130 + 11 corrigés → verts ; spectacular OK)
Task 5: complete (E67 ; migrations analytics 0003 appliquée ; e2e : aperçu Répartition et Évolution, carte sur l'accueil)
Final review: self-review (pas de sous-agent) — corrigé : filtres vides des cartes sur mesure au format du sérialiseur (500 sur /dashboard/), `is_home` manquant dans les réponses de création et de renommage de vue.
Final: minor (deferred): pas de regroupement « autres » au-delà des 8 premières valeurs d'une Répartition.
Final: minor (deferred): un widget partagé ne dit pas qui l'a créé sur la carte (seulement dans l'API).
