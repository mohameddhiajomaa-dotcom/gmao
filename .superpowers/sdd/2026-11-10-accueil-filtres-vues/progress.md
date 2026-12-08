# SDD ledger — plan: docs/superpowers/plans/2026-11-10-accueil-filtres-vues.md

Exécution native demandée (« oui », 2026-11-10) ; aucun commit (pas de dépôt git) : les plages de commits sont remplacées par les commandes de test.
Spec : docs/superpowers/specs/2026-11-10-accueil-filtres-vues-design.md (validée « valider ») ; lot 7.2 (E35).

## Pré-analyse (interfaces partagées)

| Tâches | Produit | Consommé | Constat |
|---|---|---|---|
| T1 → T2 | `WidgetFilters`, `parse`, `site_ids`, `machine_keys`, `bounds`, `previous_bounds`, `title`, `options`, `Scope.machine_keys` | widgets `(user, filters)`, API | Pas de conflit. |
| T1 → T3 | `sanitize`, `WidgetFilters.as_dict` | `layout_for` (filtres des vues) | Pas de conflit. |
| T2 → T3 | `Widget.fields` | entrées `{code, title, visible, fields, filters}` | Pas de conflit. |
| T2, T3 → T4 | `title` dans les données, `filter-options`, `fields`/`filters` de la disposition | `useWidget(code, filters)`, `WidgetFilter` | Clés `from`/`to` identiques côté API et React. |
| T3 → T5 | `/dashboard/views/`, `/dashboard/active-view/` | `ViewsBar`, hooks | Pas de conflit. |
| T4 → T5 | `WidgetCard` (`filters`, `onFilters`) | état de travail de `HomePage` | Pas de conflit. |
Task 1: Ruling: dans un même champ du titre, deux valeurs sont séparées par une virgule (« Usine de Sfax, Usine de Sousse · Presse ») ; « · » sépare les champs — coût si faux : une ligne.
Task 1: Ruling: aide `value_label(name, filters, previous=False)` ajoutée dans `filters.py` (libellés « MTBF (3 derniers mois) », « … (période précédente) ») pour que les cartes de la tâche 2 composent leurs libellés au même endroit — coût si faux : aucun.
Task 1: complete (pas de commit ; tests: pytest apps/analytics → 81 passed (RED observé : module absent ; 2 échecs de préparation de test corrigés) ; ruff OK)
Task 2: Ruling: le titre calculé est ajouté par `Widget.render` (pas par chaque fonction de carte) : un seul endroit compose le titre à partir du filtre — coût si faux : aucun.
Task 2: Ruling: « Indicateurs du site » sur une période : sept valeurs (disponibilité, MTBF, MTTR sur la période et la période précédente, perte de production sur la période) ; sans période, les sept valeurs d'aujourd'hui inchangées — coût si faux : une liste de valeurs.
Task 2: complete (pas de commit ; tests: pytest apps/analytics → 88 passed (RED observé : 7 échecs, `title` absent, filtres ignorés) ; suite complète → 1088 passed ; ruff OK ; spectacular OK)
Task 3: Ruling: un `DashboardLayout` est créé au premier choix d'une vue (même sans disposition personnelle) pour porter `active_view` ; ses `widgets` vides gardent le modèle des rôles ; « Rétablir » (suppression de la disposition) ramène aussi à la « Vue par défaut » — coût si faux : une ligne.
Task 3: Ruling: noms des sérialiseurs préfixés `Dashboard…` (le cœur a déjà un composant `SavedView` pour les vues de listes) ; paramètre d'adresse `{id}` (nom donné par le schéma) — coût si faux : aucun.
Task 3: complete (pas de commit ; tests: pytest apps/analytics → 99 passed (RED observé : routes et clés absentes) ; suite complète → voir ci-dessus ; ruff OK ; makemigrations --check : aucune ; spectacular OK)
Task 4: Ruling: les listes à cocher sont des cases natives (les composants Checkbox Radix ne portent pas le nom accessible du libellé dans les tests) ; onglets Radix `Tabs` sans panneaux ; « Voir tout » des cartes d'indicateurs vers `/indicators` avec `site`, `asset` et la période (préréglage ou `custom` + dates) — coût si faux : de l'apparence.
Task 4: complete (pas de commit ; tests: npx vitest run src/features/home → 16 passed (RED observé : 6 échecs ; le test « Mes OT sans bouton » passait déjà : il garde une absence) ; npm run test → 322 passed ; lint, typecheck, format:check, build OK)
Task 5: Ruling: « Renommer la vue » et « Supprimer la vue » sont des boutons de la barre (pas un menu) ; confirmations par la boîte du navigateur (`window.confirm`) pour abandonner des changements et supprimer une vue — coût si faux : de l'apparence.
Task 5: Ruling: dans la « Vue par défaut », réordonner ou masquer s'enregistre aussitôt (lot 7.2) et garde les filtres non enregistrés de l'état de travail — coût si faux : aucun.
Task 5: complete (pas de commit ; tests: npx vitest run src/features/home → 23 passed (RED observé : 7 échecs) ; npm run test → 329 passed ; lint, typecheck, format:check, build OK)
Task 6: Ruling: vues de démonstration : la famille « presses » de la vue de Sfax = les familles PRS* qui ont une machine à Sfax (Presse hydraulique, Presse mécanique dans la démo) ; aucune vue active après le jeu (chacun arrive sur sa « Vue par défaut ») — coût si faux : du contenu de démonstration.
Final review: self-review (pas de sous-agent : préférence de l'utilisateur, relecture globale par l'auteur)
Final: ajout du test manquant du Review Focus « réordonner dans une vue nommée » (home-views.test.tsx) — il passait d'emblée (comportement déjà écrit) ; vérifié en cassant la règle (échec), puis code rétabli ; frontend 330/330
Final: minor (deferred): une machine cochée reste choisie (et dans « Choisi : … ») après avoir décoché son site, alors qu'elle n'est plus dans la liste ; le calcul est alors vide pour elle.
Final: minor (deferred): « Rétablir » dans la « Vue par défaut » avec des filtres non enregistrés garde l'ordre de l'état de travail jusqu'à « Annuler les changements ».
Final: minor (deferred): confirmer un filtre identique au filtre enregistré marque quand même la vue « modifiée ».
Final: minor (deferred): titres et libellés calculés par le serveur restent en français pour l'interface anglaise (pas de catalogue de traduction du backend, comme les lots précédents).
Task 6: complete (pas de commit ; tests: pytest apps/analytics/tests/test_seed_views.py → 1 passed (RED observé : module absent) ; suite complète → 1100 passed in 625.78s (0:10:25) ; ruff check et format, makemigrations --check, spectacular OK ; frontend 330 passed, lint, typecheck, format:check, build OK ; migrate, seed_demo deux fois (3 vues) ; services redémarrés ; essai par Vite 26/26)
