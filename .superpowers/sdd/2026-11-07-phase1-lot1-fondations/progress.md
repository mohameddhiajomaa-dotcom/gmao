# SDD ledger — plan: docs/superpowers/plans/2026-11-07-phase1-lot1-fondations.md

Setup: pas de dépôt git (choix utilisateur : aucun commit) → pas de worktree, pas de BASE ; étapes « Commit » ignorées (consigne du plan). Ledger tenu à la main (les scripts task-start/task-done exigent git).
Setup: Ruling: `.superpowers/` ajouté au .gitignore — le registre ne doit pas être commité par l'utilisateur — coût si faux : une ligne à retirer.
Setup: Docker Desktop 4.98 / Engine 29.9.2, WSL 3.0.5 réparé (2026-11-07).
Setup: Spec = docs/SPEC.md (fait foi) + conception v0.5.

Pre-flight:
- T1→T2 : réglages (AUTH_USER_MODEL ajouté en T2) — cohérent.
- T2→T3 : Role/SiteMembership/User — cohérent.
- T3→T4 : site_access, permissions_by_site, grant — cohérent.
- T3→T5 : site_access, has_perm_somewhere — cohérent.
- T5/T4→T6 : routes → schema.yml — cohérent.
- T6→T7 : backend/schema.yml → types frontend — cohérent.
- T7→T8 : api, refreshAccessToken, tokenStore — cohérent.
- T8→T9 : T9 consomme technicianFixture, SITE_SFX absents du « Produces » de T8 — à vérifier dans fixtures.ts (T8 Step 1).
Task 1: Ruling: RED échoue sur ModuleNotFoundError config.urls au lieu de 404 — urls.py n'est créé qu'à l'étape 7, la cause (route absente) est la même ; accepté — coût si faux : nul
Task 1: Ruling: WHITENOISE_AUTOREFRESH = True ajouté à settings/test.py — supprime l'avertissement « No directory at /app/staticfiles/ » (sortie de test propre), sans effet hors tests — coût si faux : une ligne
Task 1: Ruling: pytest chargeait config.settings.dev (le .env injecté par env_file définit DJANGO_SETTINGS_MODULE, prioritaire sur l'ini) — ajout de --ds=config.settings.test dans addopts (pyproject.toml), prioritaire sur l'environnement — coût si faux : tests en réglages de dev (Celery non eager, Redis, Argon2)
Task 1: complete (pas de commit — consigne ; tests: docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/core/tests/test_health.py + ruff check + ruff format --check → 1 passed, lint OK)
Task 2: Ruling: lint — admin.py reformaté par ruff format (E501) ; '# noqa: N805' sur UserFactory.password (convention factory_boy obj) — coût si faux : nul
Task 2: complete (tests: pytest -q + makemigrations --check + ruff → 12 passed, No changes detected, lint OK)
Task 3: complete (tests: pytest + ruff → 23 passed, lint OK)
Task 4: Ruling: les vues login/refresh/logout (authentication_classes = []) renvoyaient 403 au lieu de 401 (DRF force 403 sans en-tête WWW-Authenticate) — classe de base PublicAuthView avec get_authenticate_header → 'Bearer realm="api"' ; 401 conforme au contrat T4 et au HTTP — coût si faux : nul (contrat du plan respecté)
Task 4: complete (tests: pytest -q + makemigrations --check + ruff → 38 passed, lint OK ; ruff format a recoupé get_cache_key)
Task 5: Ruling: deux chaînes gettext > 100 car. (sites.py) scindées par concaténation implicite pour ruff E501 — même msgid — coût si faux : nul
Task 5: complete (tests: pytest -q + makemigrations --check + ruff → 56 passed, lint OK)
Task 6: complete (tests: pytest -q + spectacular --validate --fail-on-warn + ruff → 62 passed, schema.yml sans avertissement ; pile up : santé ok, worker pong, login admin@demo.gmao → SFX, SOU ; /api/docs/ 200)
Task 7: Ruling: typescript@~5.9 au lieu de latest (7.0.2) — typescript-eslint 8.72 exige <6.1 et openapi-typescript 7.13 exige ^5.x (ERESOLVE) — coût si faux : montée de version plus tard
Task 7: Ruling: shadcn init -d produit désormais le style base-nova (Base UI), alors que le code des tâches 8-9 utilise l'API Radix (asChild) — réinitialisé avec 'init -b radix -p nova' (style radix-nova, couleur neutral) ; @base-ui/react désinstallé — coût si faux : régénérer les composants
Task 7: Ruling: client.ts — openapi-fetch fige globalThis.fetch à createClient(), avant que MSW ne le remplace (requêtes réelles vers localhost:3000, ECONNREFUSED) — ajout de 'fetch: (request) => globalThis.fetch(request)' (résolution à l'appel, sans effet en production) — coût si faux : nul
Task 7: complete (tests: npm test + typecheck + lint + format:check → 6 passed, OK)
Pre-flight T8→T9 : résolu — fixtures.ts (T8 Step 1) exporte technicianFixture et SITE_SFX.
Task 8: Ruling: avertissement ESLint react-refresh/only-export-components sur navItems (Sidebar.tsx) — export conservé (interface du plan) avec eslint-disable-next-line justifié — coût si faux : Fast Refresh recharge la page entière en modifiant Sidebar.tsx
Task 8: complete (tests: npm test + typecheck + lint + format:check → 18 passed, OK)
Task 9: Ruling: @tanstack/react-table fixé en ^8 au lieu de latest (9.x) — la v9 a supprimé getCoreRowModel/useReactTable v8 utilisés par SitesPage (TypeError) — coût si faux : migration v9 à faire plus tard
Task 9: Ruling: api.ts useSaveSite — 'result.error' typé never (aucune réponse d'erreur déclarée dans schema.yml, TS réduit result à never) → forme déstructurée { data, error } comme useSites, même comportement — coût si faux : nul
Task 9: Ruling: avertissement ESLint react-hooks/incompatible-library sur useReactTable (SitesPage) — eslint-disable-next-line commenté (limite connue de TanStack Table v8, pas de React Compiler dans le projet) — coût si faux : nul
Task 9: complete (tests: npm test + typecheck + eslint + prettier --check → 25 passed, OK)
Task 10: Ruling: la route SPA /admin/sites était captée par le relais Vite ('/admin' par préfixe) et Nginx (^/admin/) → admin Django au rechargement / accès direct (contrôle manuel n° 2 du plan impossible) ; route renommée /administration/sites (l'admin Django reste sur /admin/, conception 01-architecture) et clés du relais Vite '/api/', '/admin/', '/static/' ; test src/router.test.ts RED→GREEN — coût si faux : une URL à renommer
Task 10: Ruling: dev et prod partageaient l'image gmao-frontend ; après la variante prod, 'docker compose up -d' relançait Nginx dans le conteneur de dev (5173 muet, observé) — 'image: gmao-frontend-dev' ajouté dans docker-compose.override.yml — coût si faux : nul
Task 10: complete (tests: backend pytest/ruff/makemigrations/spectacular diff + frontend vitest/eslint/typecheck/build → 62 passed, 26 passed, build OK ; prod: page 200, santé ok via Nginx ; dev: Vite 200, relais OK)
Final review: self-review (outil de sous-agents réservé aux demandes explicites de l'utilisateur) — grille code-reviewer.md + contrôle de l'admin Django (création d'utilisateur OK).
Final: fixed limitation de débit de la connexion contournable en falsifiant X-Forwarded-For (DRF NUM_PROXIES=None) — test_login_throttle_ignores_a_spoofed_forwarded_for_header RED→GREEN, suite 63/63 ; REST_FRAMEWORK["NUM_PROXIES"] = env DRF_NUM_PROXIES (défaut 0)
Final: Ruling: la variante « proche de la production » tourne avec config.settings.dev (DEBUG=True), le .env injectant DJANGO_SETTINGS_MODULE dans tous les conteneurs — non corrigé : passer en prod exige collectstatic dans l'image et des cookies Secure incompatibles avec le HTTP local (admin Django inutilisable) ; à trancher avec l'utilisateur ou au lot de déploiement — coût si faux : DEBUG=True si cette variante est exposée
Final: Ruling: workspace .superpowers/ conservé (git-ignoré) au lieu d'être supprimé — aucun commit n'enregistre encore le travail (l'utilisateur commite lui-même) — coût si faux : un dossier à supprimer
Final: minor (deferred): ?redirect=//externe sur /login → SecurityError de pushState (pas de redirection ouverte, mais connexion qui semble bloquée)
Final: minor (deferred): accessible_sites — un non-superutilisateur sans organisation avec rôle « tous les sites » voit dans /me/ les sites de toutes les organisations (mauvaise configuration uniquement)
Final: minor (deferred): deux onglets rechargés au même instant → la rotation du refresh peut déconnecter l'un des deux
Final: minor (deferred): page Sites — recherche sans temporisation (une requête par frappe) ; suppression du dernier site de la dernière page → page invalide
Final: minor (deferred): admin limité à un site — bouton « Nouveau site » affiché alors que l'API exige des droits sur toute l'organisation (message d'erreur clair)
Final: minor (deferred): thème « système » ne suit pas les changements de l'OS en direct
Final: minor (deferred): build Vite — avertissement bundle > 500 kB (pas encore de découpage)
Final: minor (deferred): volume frontend_node_modules périmé quand package.json change (reconstruire ou docker compose down -v)
Final: minor (deferred): npm audit — 15 alertes (13 modérées, 2 faibles), toutes dans l'outillage de dev (eslint, shadcn CLI, minimatch)

## Après le plan (2026-11-08)
Post-plan: pays et gouvernorat des sites, validés par l'utilisateur (le type de site reste en discussion). django-countries 9.1 (CountryField + CountryFieldMixin), Governorate (24 codes ISO 3166-2:TN), CheckConstraint core_site_governorate_tunisia_only, migration 0003_site_governorate, seed SFX→TN-61 / SOU→TN-51, écart E23 consigné. Frontend : génération `schema.ts --enum-values` (au lieu de schema.d.ts) pour lire la liste des pays de l'API, lib/geo.ts (Intl.DisplayNames), composant shadcn native-select. Tests : backend 70 passed, frontend 34 passed ; lint, typecheck, prettier, build OK.
