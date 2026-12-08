# SDD ledger — plan: docs/superpowers/plans/2026-11-08-phase1-lot2-1-administration-referentiels.md

Exécution native (executing-plans), aucun commit (choix de l'utilisateur). Pas de git : pas de task-start/task-done, registre tenu à la main.
Spec : docs/SPEC.md + conception v0.5. L'utilisateur a validé d'avance tout le lot 2 (2.1 puis 2.2) le 2026-11-08 et fera ses retours à la fin.

Pre-flight (interfaces partagées) :
- T1 → T2..T17 : fixtures org/admin/make_member, audit.register/log, HistoryMixin — cohérent.
- T2 HasOrganisationPermission → T4 OrganisationScopedViewSet, T5 PermissionCatalogView — cohérent.
- T3 send_password_email_task/revoke_refresh_tokens → T4 — cohérent.
- T6 ensure_reference_data → T7 (séquences) → T8 (seed, next_code COMPANY) — cohérent.
- T9 DataTable/ConfirmDialog/Field/hasOrgPerm/page/siteAdminFixture → T10..T16 — cohérent.
- T14 HistoryList → T15 — cohérent.
- T16 (type de site) ajouté à la demande de l'utilisateur ; T17 = documentation.

Task 1: Ruling: sérialiseurs du journal dans `api/audit_serializers.py` (et non `api/audit.py`) — `base.py` (HistoryMixin) et la vue du journal s'importeraient mutuellement — coût si faux : un fichier de plus.
Task 1: complete (tests: pytest -q → 80 passed ; ruff, makemigrations --check, spectacular --fail-on-warn OK)
Task 2: Ruling: `currency` déclaré en `CharField()` sans longueur dans le sérialiseur — sinon le contrôle de longueur du modèle (3) passe avant le message du test — coût si faux : nul.
Task 2: Ruling: `ENUM_NAME_OVERRIDES["LanguageEnum"] = LANGUAGES` — `language` (/me/) et `default_language` partagent les mêmes choix, sinon avertissement drf-spectacular — coût si faux : nul.
Task 2: complete (tests: pytest -q → 87 passed ; ruff, spectacular --fail-on-warn OK)
Task 3: Ruling: erreurs de champ (mot de passe faible, mot de passe actuel faux) levées par le service en `ValidationError` Django et traduites en 400 `validation_error` par la vue ; `BusinessRuleError` réservé au lien invalide — évite un message global en double dans l'interface — coût si faux : nul.
Task 3: Ruling: ajout de `schedule_password_email(user, purpose)` (on_commit + Celery), réutilisé par l'invitation et l'action admin de la tâche 4 — coût si faux : nul.
Task 3: complete (tests: pytest -q → 97 passed ; ruff, spectacular --fail-on-warn OK)
Task 4: Ruling: les classes de permission laissent passer une méthode absente de `http_method_names` pour que DRF réponde 405 (sinon 403, permissions vérifiées avant la méthode) — exigé par test_users_are_never_deleted — coût si faux : nul (aucun gestionnaire n'existe pour cette méthode).
Task 4: complete (tests: pytest -q → 112 passed ; ruff, spectacular --fail-on-warn OK)
Task 5: complete (tests: pytest -q → 122 passed ; ruff, spectacular --fail-on-warn OK ; composant PermissionCatalogModule présent)
Task 6: Ruling: libellés des catégories de priorité écrits en dur (« Priorité 1 » … « Priorité 5 ») au lieu d'un `%` sur une chaîne paresseuse, évalué à l'import — coût si faux : nul.
Task 6: Ruling: `system_roles.py` réorganisé en briques (SITE_READ, REFERENCE_READ, ADMIN_READ, REFERENCE_EDIT, COST_CENTER_READ) — mêmes droits, plus lisible pour les lots suivants — coût si faux : nul.
Task 6: complete (tests: pytest -q → 134 passed ; ruff, makemigrations --check, spectacular --fail-on-warn OK)
Task 7: complete (tests: pytest -q → 151 passed ; ruff, makemigrations --check, spectacular --fail-on-warn OK)
Task 7: complete (tests: pytest -q → 151 passed ; ruff, makemigrations --check, spectacular --fail-on-warn OK)
Task 8: complete (tests: pytest -q → 166 passed ; ruff format/check, makemigrations --check, spectacular --fail-on-warn OK)
Task 9: Incident: `src/lib/auth/permissions.test.ts` (4 tests du lot 1) écrasé par erreur par le nouveau test ; restauré depuis le plan du lot 1 (fichier inchangé pendant l'exécution du lot 1) et complété du nouveau test. Leçon : vérifier l'existence d'un fichier avant d'écrire depuis un script.
Task 9: Ruling: bouchon `window.matchMedia` dans `src/test/setup.ts` — le `<Toaster />` monté par `renderWithRouter` en a besoin sous jsdom — coût si faux : nul.
Task 9: Ruling: `Field` accepte un `hint` facultatif (aide sous le champ, utilisée par l'écran de numérotation) — coût si faux : nul.
Task 9: complete (tests: npm test → 40 passed ; lint, typecheck, prettier OK)
Task 10: Ruling: la fiche ouverte suit la liste (`userId` + recherche dans les résultats) et le formulaire garde la saisie en cours (`keepDirtyValues`), pour que les accès ajoutés s'affichent sans perdre une modification — coût si faux : nul.
Task 10: complete (tests: npm test → 50 passed ; lint, typecheck OK)
Task 11: complete (tests: npm test → 54 passed ; lint, typecheck OK)
Task 12: Ruling: test « ne propose que les sites… » : `getByLabelText("Site")` cherché dans la boîte de dialogue — la barre du haut porte aussi un sélecteur libellé « Site » (défaut du plan) — coût si faux : nul.
Task 12: Ruling: formulaires des unités et des centres de coût écrits dans le fichier de leur page (pas de `UnitFormDialog.tsx` / `CostCenterFormDialog.tsx` séparés) — coût si faux : un déplacement de code.
Task 12: Ruling: la page des listes attend les domaines avant d'afficher la liste « Liste » (sinon sélection impossible pendant le chargement) — coût si faux : nul.
Task 12: complete (tests: npm test → 59 passed ; lint, typecheck OK)
Task 13: complete (tests: npm test → 63 passed ; lint, typecheck OK)
Task 14: Ruling: `HistoryList` prend `resource` (companies, sites, users) + `id` au lieu d'un chemin libre — appel typé par openapi-fetch — coût si faux : une entrée à ajouter par nouvelle ressource.
Task 14: complete (tests: npm test → 66 passed ; lint, typecheck OK ; entrée Organisation placée en tête de l'administration)
Task 15: Ruling: filtre `types` envoyé en tableau à un élément — drf-spectacular documente le paramètre comme une liste (champ ArrayField) ; openapi-fetch le sérialise en `types=VALEUR` — coût si faux : nul.
Task 15: complete (tests: npm test → 72 passed ; lint, typecheck OK)
Task 16: complete (tests: pytest -q → 169 passed ; npm test → 74 passed ; lint, typecheck, makemigrations --check, spectacular OK)
Task 17: complete (pytest 169 → puis 170 avec le correctif final ; npm test 74 ; lint, typecheck, prettier, build OK ; dev : migrations 0004-0008 appliquées, seed « 15 tiers », API et e-mail de réinitialisation vérifiés via le proxy Vite et Mailpit)
Final review: self-review (pas d'agent : l'utilisateur n'a pas demandé de sous-agent)
Final: fixed collision entre un code de tiers saisi à la main et la numérotation automatique (500) — test_automatic_numbering_skips_a_code_already_taken_by_hand RED→GREEN, suite 170/170
Final: minor (deferred): un modèle de numérotation d'organisation peut contenir {SITE} ; un appel sans site lèvera `numbering_token_missing` (400) au lieu d'être refusé à la saisie.
Final: minor (deferred): `Company.is_import` n'est pas recalculé si le pays de l'organisation change.
Final: minor (deferred): un administrateur limité à un site lit la liste de tous les utilisateurs de l'organisation (choix de conception à confirmer).
Final: minor (deferred): les tests backend durent ~17 s (valeurs par défaut créées et journalisées pour chaque organisation de test).
