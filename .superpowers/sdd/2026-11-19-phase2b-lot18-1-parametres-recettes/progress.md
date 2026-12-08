# SDD ledger — plan: docs/superpowers/plans/2026-11-19-phase2b-lot18-1-parametres-recettes.md
Spec: docs/superpowers/specs/2026-11-19-lot18-parametrage-machine-design.md (« lancer le lot 18 », 2026-11-19)
Execution: native (pas de dépôt Git : pas de commit)
Task 1: Ruling: une seule migration `assets/0012_lot18_parameters` pour les plans 18.1 et 18.2 (modèles écrits ensemble) — coût : aucun.
Task 1: Ruling: droits : lecture avec ASSET_READ ; création, approbation, recettes et programmes avec ASSET_ALL (responsable, méthodes, administrateur) ; demande de modification et relevé aussi pour chef d équipe et technicien — coût : un rôle personnalisé doit recevoir ces droits à la main.
Task 1: complete (migration créée ; rôles resynchronisés après migration)
Task 2: Ruling: une demande sur une recette ne vise qu une recette active ; un brouillon se modifie directement — coût : aucun.
Task 2: complete (tests: pytest test_parameters.py → 8 passed)
Task 3: Ruling: routes à plat filtrées par `?asset=` (`/machine-parameters/`, `/recipes/`, `/parameter-changes/`, `/controller-programs/`) au lieu des routes imbriquées `/assets/{id}/…` de 03-api § 9 — même usage, moins de code — coût : écart de chemin avec la conception.
Task 3: complete (tests: pytest test_parameters_api.py → 3 passed ; spectacular OK)
Task 4: Ruling: pas de widget d'accueil dédié : la notification « Approbation requise » et le menu « Paramètres à approuver » suffisent — coût : pas de carte sur l'accueil (un widget sur mesure du bloc 4 ne couvre pas cette source).
Task 4: Ruling: la fiche machine s'ouvre sur un onglet par l'adresse (`/assets/{id}?tab=parameters`, lien des alertes) — coût : aucun.
Task 4: complete (tests: vitest src/features/parameters → 3 passed ; frontend complet 113 fichiers → 531 passed ; eslint, prettier, tsc OK)
Task 5: complete (seed_parameters idempotent, test_seed_parameters.py → 1 passed ; base de dev : migration appliquée, 3 produits, 8 paramètres dont 5 critiques, 1 demande, 20 relevés ; E70)
