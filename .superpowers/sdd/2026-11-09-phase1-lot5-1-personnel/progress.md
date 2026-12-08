# SDD ledger — plan: docs/superpowers/plans/2026-11-09-phase1-lot5-1-personnel.md

Exécution native, aucun commit (dépôt sans git, registre tenu à la main). Plans du lot 5 validés le 2026-11-09 (« lancer lot b5.1 », lu « lot 5.1 »). Spec : SPEC.md § 9.1, 9.2, 9.12, règles 17-18 + conception v0.5 + lots 1 à 4.
Pre-flight :
- T1 `Department`, `JobTitle`, `Trade`, `EmployeeCategory` → T2 (fiche), T5 (import), T6 (interface), T10 (seed) : cohérent.
- T2 `Employee`, `Team`, `EmployeeTrade`, services `create_employee/update_employee/deactivate/reactivate/link_user/delete_employee/register_history_check` → T3 (API), T4 (organigramme), T5 (import), T10 (seed) : cohérent ; `Department.head` (FK vers Employee) ajouté à T2 (dépendance circulaire des modèles).
- T3 visibilité `visible_employees(user)` → T4 (organigramme filtré), T7-T9 (interface) : cohérent.
- T7 `EmployeePicker` → T6 (chef d'équipe) : T6 précède T7 dans le plan ; le choix du chef dans T6 utilisera un sélecteur simple ou sera rendu après T7 — à trancher à T6.
- Lot 6 consommera `register_history_check` (règle 17) et `EmployeePicker`.
Task 1: Ruling: `DepartmentSerializer` sans `head`, `head_name` ni `employee_count` à cette tâche (ils dépendent d'`Employee`) : ajoutés aux tâches 2-3 ; la liste des services est triée par code, l'arbre est construit par l'interface à partir de `parent` (comme les familles de machines) — coût si faux : nul.
Task 1: Ruling: permissions des équipes (`people.*_team`) déclarées dès cette tâche dans les rôles (rattachées quand le modèle `Team` existe, comme au lot 3) — coût si faux : nul.
Task 1: complete (tests: pytest -q → 489 passed ; RED vu : erreur de collecte (apps.people absente) ; ruff check/format, makemigrations --check, spectacular --validate --fail-on-warn OK)
Task 2: Ruling: dans les services du personnel, l'auteur d'une action s'appelle `actor` et `user` reste le compte lié (champ du modèle) — le plan employait `user` pour les deux — coût si faux : nul (les autres apps gardent `user`).
Task 2: Ruling: services des équipes dans `services/teams.py` (`save_team`, `delete_team`, refus si l'équipe a des membres) plutôt que dans `services/employees.py` — coût si faux : nul.
Task 2: Ruling: « historique » au sens de la règle 17 = responsable d'autres personnes, chef d'équipe, responsable de service, compte lié, ou un contrôle enregistré par une autre app (OT au lot 6) — coût si faux : une fiche supprimable que l'on aurait voulu garder.
Task 2: complete (tests: pytest -q → 502 passed ; RED vu : erreur de collecte (services.employees absent) ; ruff, makemigrations --check, spectacular OK)
Task 3: Ruling: en écriture, les métiers d'une fiche passent par `trade_ids` (identifiants) et `primary_trade` ; `trades` reste la liste lue (code, nom, principal) — un même champ aux types différents en lecture et en écriture brouillerait le schéma — coût si faux : un nom de champ à changer.
Task 3: Ruling: le matricule ne change plus après la création (lecture seule en modification, comme les codes) ; le compte lié ne se modifie que par `link-user` — coût si faux : nul.
Task 3: Ruling: la recherche Ctrl+K et les documents d'une fiche exigent `people.view_employee` (le chef d'équipe et le technicien passent par la liste du personnel) — coût si faux : un technicien ne voit pas les documents de sa fiche.
Task 3: Ruling: énumération `EmployeeCategoryEnum` nommée (catégorie de la fiche et catégorie par défaut de la fonction) — coût si faux : nul.
Task 3: complete (tests: pytest -q → 517 passed ; RED vu : 15 échecs ; ruff, makemigrations --check, spectacular OK)
Task 4: Ruling: tri des nœuds par fonction puis nom complet (« Prénom Nom ») ; dans le schéma, `reports` est une liste d'objets (pas de composant récursif) : l'interface type le nœud elle-même — coût si faux : nul.
Task 4: complete (tests: pytest -q → 523 passed ; RED vu : erreur de collecte (org_chart absent) ; ruff, makemigrations --check, spectacular OK)
Task 5: Ruling: une ligne d'import est atomique ; la mise à jour garde les cellules vides et reprend les métiers seulement si la colonne est remplie ; une erreur de service est rapportée sur sa colonne — coût si faux : nul.
Task 5: complete (tests: pytest -q → 527 passed ; RED vu : 4 échecs (ressource absente) ; ruff, makemigrations --check, spectacular OK)
Task 6: Ruling: `DepartmentSerializer` complété ici (`head`, `head_name`, `employee_count`, test API RED→GREEN) ; le chef d'équipe et le responsable de service se choisissent dans une liste du personnel actif (du site pour l'équipe), `EmployeePicker` arrivant à la tâche 7 — coût si faux : nul.
Task 6: Ruling: les trois dialogues (service, fonction, métier) dans `people-settings/ReferenceDialogs.tsx` ; `features/employees/api.ts` créé dès cette tâche (`useEmployeeOptions`) ; le test « pas de création d'équipe » porte sur un lecteur des équipes (un technicien ne les voit pas) — coût si faux : nul.
Task 6: complete (tests: npm run test → 180 passed ; RED vu : 7 échecs ; lint, typecheck, prettier OK ; backend people 51 passed)
Task 7: Ruling: champs de fiche factorisés dans EmployeeFields + employee-form-values (schéma Zod, valeurs par défaut, corps commun) — partagés par le dialogue de création et l'onglet Général de la tâche 8 — coût si faux : un composant à scinder.
Task 7: Ruling: garde de route requireAnyPermission(view_employee | view_team_employee | view_own_employee) pour /employees et /employees/$employeeId, entrée « Personnel » (IdCard) en anyPermission — le technicien doit pouvoir ouvrir sa fiche — coût si faux : liste visible mais réduite à sa propre fiche (le backend filtre).
Task 7: Ruling: catégorie vide = « Celle de la fonction » (champ omis du corps) — le service applique la catégorie par défaut de la fonction — coût si faux : aucun.
Task 7: complete (tests: npx vitest run src/features/employees → 5/5 ; npm run test → 185/185 ; lint, typecheck, prettier OK)
Task 8: Ruling: l'onglet Général envoie `trade_ids` + `primary_trade` (et non `trades`, champ imbriqué en lecture seule) — conforme au sérialiseur de la tâche 4 — coût si faux : aucun, le plan nommait le concept.
Task 8: Ruling: le site de rattachement n'est pas modifiable dans l'onglet Général (affiché dans l'en-tête) ; l'API l'accepte en PATCH — une mutation inter-sites touche équipe, chef et droits par site, à cadrer avec les mutations du lot 5.2/2B — coût si faux : un sélecteur à ajouter.
Task 8: Ruling: « Lier un compte » visible seulement avec people.change_employee sur le site ET core.view_user (exigé par l'API) ; liste de choix = 1re page de /users/?search — coût si faux : recherche à affiner au-delà de la 1re page.
Task 8: Ruling: « Ma fiche » n'interroge /employees/me/ que si l'utilisateur a l'une des trois permissions de lecture du personnel ; gestionnaire MSW par défaut 404 ajouté (src/test/server.ts) — coût si faux : aucun.
Task 8: complete (tests: npx vitest run src/features/employees → 12/12 ; npm run test → 192/192 ; lint, typecheck, prettier OK)
Task 9: Ruling: « repliable par niveau » = bouton par carte (aria-expanded) + « Tout replier » (ne laisse que les racines) / « Tout déplier » — couvre le repli par niveau sans sélecteur de profondeur — coût si faux : un sélecteur de profondeur à ajouter.
Task 9: Ruling: icône Workflow (Network est déjà prise par Emplacements) ; entrée « Organigramme » entre Personnel et Équipes, mêmes droits que Personnel — coût si faux : aucun.
Task 9: complete (tests: npx vitest run src/features/employees/org-chart.test.tsx → 4/4 ; npm run test → 196/196 ; lint, typecheck, prettier OK)
Task 10: Ruling: comptes de démonstration liés avec les noms de leurs comptes (Karim Trabelsi, Sonia Gharbi, Hichem Jlassi, Amine Mansour, Rim Ayari) ; responsables des services : DT → M0001, MAINT-SFX → M0003, MAINT-SOU → M0005, MAG → M0021 ; les magasiniers M0022/M0023 dépendent de M0021 ; sous-traitants sans service, rattachés au chef d'équipe de leur site — le plan ne fixait pas ces liens — coût si faux : données de démo à retoucher.
Task 10: Ruling: worker et beat redémarrés (docker compose restart) : le worker Celery ne recharge pas le code, l'importeur `employees` y était inconnu ; un job resté RUNNING (objet d'essai) supprimé — coût si faux : aucun.
Task 10: complete (tests: pytest → 532 passed ; ruff OK ; makemigrations --check OK ; spectacular --fail-on-warn OK ; npm run test → 196/196 ; lint, typecheck, prettier, build OK ; seed_demo ×2 identique ; smoke51 par le proxy Vite OK)
Final review: self-review (no subagent tool used — consigne de l'utilisateur : pas de sous-agent, relecture globale par l'auteur)
Final: fixed /employees/me/ renvoyait la fiche liée sans contrôle de lecture (magasinier : 200 alors que la matrice des rôles ne lui donne aucun accès) — test_me_respects_the_role_matrix RED→GREEN, suite 533/533 ; vérifié sur la pile (magasinier 404, technicien et chef d'équipe 200).
Final: Ruling: README — ajout de `docker compose restart worker beat` après une mise à jour du code — le worker avait gardé l'ancien code (importeur `employees` inconnu, job resté RUNNING) — coût si faux : aucun.
Final: Ruling: le scénario de bout en bout a été relancé une fois par erreur (import du script) ; contrôlé : aucun reste actif (fiches E2E supprimées, compte « demandeur » délié, 25 fiches) — coût si faux : aucun.
Final: minor (deferred): message d'import « Fonction inconnu(e) : INCONNUE. » (aide générique `_by_code`, accord approximatif).
Final: minor (deferred): imports (lot 2.2) — une exception inattendue dans le worker laisse le job « RUNNING » indéfiniment au lieu de « FAILED ».
Final: minor (deferred): onglet Général — choisir « Celle de la fonction » sur une fiche existante ne remet pas la catégorie par défaut (champ omis du corps).
Final: minor (deferred): « Lier un compte » ne propose que la première page de /users/?search (affiner la recherche au-delà).
Final: fixed la fiche montrait Documents, Commentaires et la photo au technicien et au chef d'équipe alors que l'API les refuse (404, `view_employee` exigé — décision de la tâche 3) — employee-sheet.test « montre sa fiche au technicien… » étendu RED→GREEN, suite frontend 196/196 ; vérifié sur la pile (technicien 404, RH 200, historique 200 pour les deux).
