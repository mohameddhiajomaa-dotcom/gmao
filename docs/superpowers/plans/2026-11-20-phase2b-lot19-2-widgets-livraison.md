# Lot 19.2 « Widgets 2B et livraison de la phase 2B » — plan d'exécution

Conception : `docs/superpowers/specs/2026-11-20-lot19-plan-usine-livraison-2b-design.md` (choix 11, 12).
Écart : E73. Exécution native après 19.1 ; pas de commit.
Registre : `.superpowers/sdd/2026-11-20-phase2b-lot19-2-widgets-livraison/progress.md`.

## Tâche 1 — Widgets

- `apps/analytics/widgets_2b.py` : `parameter_approvals`, `parameter_alerts`,
  `assignments_to_reassign`, `week_load`, `training_needs` (format `{code, total, items, values}`),
  enregistrés dans `WIDGETS` ; `ROLE_DEFAULTS` mis à jour (responsable, méthodes, chef d'équipe,
  RH).
- Types d'éléments : `parameter_change` (fiche machine, onglet Paramètres), `parameter_reading`
  (idem), `assignment` (Planning), `employee` (fiche de la personne, onglet Compétences).
- Tests : droits, contenu, filtres de site.

## Tâche 2 — Accueil (frontend)

- `WidgetCard` : liens des nouveaux types, « Voir tout » des nouveaux widgets ; i18n ; tests.

## Tâche 3 — Jeu de démonstration de la phase 2B

- Vérifier les volumes (SPEC 17 : 2 sites, 3 bâtiments avec plan, ~60 machines, 25 personnes,
  150 articles, 15 fournisseurs, 20 gammes, ~300 OT) et que les nouveaux widgets ont des données
  (modifications en attente, relevés hors tolérance, affectations à réaffecter). Compléter si besoin.

## Tâche 4 — Livraison

- README : état, récapitulatif « Phase 2B » par lot, parcours par rôle, ce qui reste (phase 3,
  questions ouvertes, petits défauts reportés) ; 04-écrans § 3.1 ; synthèse E73 et § 5.4 ;
  CLAUDE.md. Vérification complète : ruff, format, `makemigrations --check`, `spectacular
  --validate`, pytest, tsc, eslint, prettier, vitest.
