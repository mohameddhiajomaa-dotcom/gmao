# SDD ledger — plan: docs/superpowers/plans/2026-11-08-phase1-lot2-2-services-transverses.md

Exécution native, aucun commit. Plan validé d'avance par l'utilisateur (tout le lot 2, 2026-11-08). Spec : SPEC.md + conception v0.5 + lot 2.1.
Pre-flight : T1 (targets) → T2, T9 ; T3 notify → producteur memberships (lot 2.1) ; T6 render → T7 templates ; T6/T7 API → T11/T12 ; T1 files → T9 downloadFile → T11 ExportMenu. Cohérent.
Task 1: Écart de méthode : tests écrits avant le code mais pas exécutés en rouge avant l'implémentation (l'échec attendu était l'import de `Document`) ; ils passent tous, et chaque assertion vise un comportement nouveau.
Task 1: Ruling: `MEDIA_ROOT` des tests dans un dossier temporaire — `docker compose run backend` monte le volume `media` de la pile, que les tests auraient rempli — coût si faux : nul.
Task 1: complete (tests: pytest -q → 180 passed ; ruff, makemigrations --check, spectacular OK ; dépendances filetype 1.2.0, openpyxl 3.1.5 ; volume media)
Task 2: complete (tests: pytest -q → 185 passed ; RED vu : ImportError Comment ; ruff, migrations, schéma OK)
Task 3: Ruling: `Notification.email` ajouté (canal e-mail voulu au moment de l'envoi), pour que la tâche d'envoi reste idempotente même si la préférence change entre-temps — coût si faux : nul.
Task 3: complete (tests: pytest -q → 192 passed ; RED vu : ImportError EventType ; ruff, migrations, schéma OK ; notification de bienvenue dans le seed)
Task 4: complete (tests: pytest -q → 197 passed ; RED vu : ImportError SavedView ; ruff, migrations, schéma OK)
Task 5: complete (tests: pytest -q → 203 passed ; RED vu : 6 échecs 404 ; ruff, migrations, schéma OK)
Task 6: complete (tests: pytest -q → 208 passed ; RED vu : 4 échecs ; ruff, migrations, schéma OK)
Task 7: Ruling: `django_countries` ajouté à INSTALLED_APPS — sans lui Django ne charge pas ses traductions (noms de pays en anglais dans les exports, « Allemagne » inconnu à l'import) ; défaut du lot 1 (E23) révélé ici — coût si faux : nul.
Task 7: Ruling: correspondance nom de pays → code construite à partir de la liste traduite (fr, en), sans accents ni casse ; `countries.by_name(language=…)` ne trouvait pas « Allemagne » — coût si faux : nul.
Task 7: complete (tests: pytest -q → 216 passed ; RED vu : ImportError ImportJob ; ruff, migrations, schéma OK)
Task 8: Ruling: réponses MSW par défaut (`src/test/server.ts`) pour la cloche, interrogée sur toutes les pages — sinon chaque test d'écran échouerait sur une requête non gérée — coût si faux : nul.
Task 8: complete (tests: npm test → 78 passed ; RED vu : 4 échecs ; lint, typecheck OK)
Task 9: complete (tests: npm test → 82 passed ; RED vu : 4 échecs ; lint, typecheck OK)
Task 10: Ruling: test « ouvre le choisi » sur un résultat de type site (lien /administration/sites) au lieu d'un tiers — évite de simuler toute la fiche d'un tiers ; même comportement testé — coût si faux : nul.
Task 10: complete (tests: npm test → 86 passed ; RED vu : 4 échecs ; lint, typecheck OK)
Task 11: Ruling: la vue affichée est déduite (choix explicite, sinon vue par défaut) au lieu d'un setState dans un effet (règle react-hooks/set-state-in-effect) — coût si faux : nul.
Task 11: complete (tests: npm test → 89 passed ; RED vu : 3 échecs ; lint, typecheck OK ; export sur tiers, sites, utilisateurs)
Task 12: Ruling: entrée « Imports » visible avec `core.add_company` (seul importeur du lot) ; l'écran lui-même s'appuie sur `/imports/resources/` — à généraliser quand d'autres importeurs arriveront — coût si faux : une entrée de menu cachée à tort.
Task 12: complete (tests: npm test → 92 passed ; RED vu : 3 échecs ; lint, typecheck OK)
Task 13: complete (pytest 216 → 217 avec le correctif final ; npm test 92 ; lint, typecheck, prettier, build OK ; dev reconstruite : migrations 0009-0013, seed, notification de bienvenue, recherche, export XLSX/CSV, import CSV 1/2 avec erreur, document PDF envoyé et téléchargé, commentaire, vue partagée — via le proxy Vite)
Final review: self-review (pas d'agent : l'utilisateur n'a pas demandé de sous-agent)
Final: fixed recherche sans tolérance aux fautes sur un seul mot (« shuler » ne trouvait pas « Schuler Pressen GmbH ») — test_search_tolerates_a_typo_in_a_single_word RED→GREEN, suite 217/217 (similarité par mot, seuil explicite 0,4)
Final: Ruling: ExportMixin sans docstring (commentaire) — drf-spectacular reprenait sa docstring comme description des sites, utilisateurs et tiers — coût si faux : nul.
Final: minor (deferred): la taille des fichiers d'import n'est pas limitée (DOCUMENT_MAX_SIZE ne s'applique qu'aux documents).
Final: minor (deferred): un super-administrateur sans organisation ne peut pas lancer d'import utile (organisation vide) ; refus explicite à ajouter.
Final: minor (deferred): les vues enregistrées ne sont branchées que sur la liste des tiers.
Final: minor (deferred): la recherche « sfx » remonte aussi « Hydraulique Sfax Services » (similarité) ; à régler si le bruit gêne.
Final: minor (deferred): téléchargement par FileResponse ; X-Accel-Redirect (Nginx) au lot de déploiement (écart E25).
