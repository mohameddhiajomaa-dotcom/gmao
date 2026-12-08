# Lot 18.1 « Paramètres, recettes et gestion des modifications » Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Paramètres nominaux des machines, produits et recettes en révisions, modifications historisées avec approbation des paramètres critiques (règle 4), paramètres des modèles de machine.

**Architecture:** modèles dans `apps/assets/models/parameters.py` (`Product`, `MachineParameter`, `Recipe`, `RecipeValue`, `ParameterChange`, `TemplateParameter`) ; services `apps/assets/services/parameters.py` ; API `apps/assets/api/parameters.py` ; onglet « Paramètres et recettes », page « Modifications à approuver », référentiel « Produits ».

**Spec:** `docs/superpowers/specs/2026-11-19-lot18-parametrage-machine-design.md` (choix 1, 2, 3, 6, 7, 8) ; conception `02-modele-de-donnees.md` § 7, `03-api.md` § 9.

## Global Constraints

- `ParameterChange` immuable une fois décidée ; motif obligatoire ; approbateur ≠ demandeur.
- i18n FR/EN ; aucun commit ; commandes backend dans Docker.

## Review Focus

1. Deux demandes en attente sur le même paramètre et champ : la seconde est refusée.
2. Approuver une demande dont la valeur de base a changé entre-temps (autre champ) : l'ancienne valeur enregistrée reste celle du moment de la demande.
3. Tolérances incohérentes (min > nominal ou max < nominal) : refusées, à la création comme à la modification.
4. Activer une révision : l'ancienne active passe archivée, une seule active.
5. Un technicien voit le bouton « Modifier la valeur » mais pas « Approuver ».

---

### Task 1: Modèles, droits, migration
`apps/assets/models/parameters.py`, migration `assets/0012_lot18_parameters.py`, `apps/core/system_roles.py` (droits ci-dessus).

### Task 2: Services (règle 4, recettes, modèles)
`request_change`, `approve`, `reject`, `save_parameter`, `new_revision`, `activate_recipe`, copie des `TemplateParameter` dans `templates.instantiate`. Tests `apps/assets/tests/test_parameters.py`.

### Task 3: API
`/assets/{id}/parameters/`, `/parameters/{id}/change-requests/`, `/parameter-changes/` (+ approve, reject), `/parameters/{id}/history/`, `/products/`, `/assets/{id}/recipes/`, `/recipes/{id}/values/`, `/recipes/{id}/activate/`, `/recipes/{id}/new-revision/`. Tests `test_parameters_api.py`.

### Task 4: Écrans
Onglet « Paramètres et recettes » (paramètres, modification, historique, recettes), page « Modifications à approuver », « Produits ». Tests `parameters.test.tsx`.

### Task 5: Démonstration, vérification, écart E70
