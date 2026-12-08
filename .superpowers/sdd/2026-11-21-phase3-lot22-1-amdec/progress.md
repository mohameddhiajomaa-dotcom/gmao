# SDD ledger — plan: docs/superpowers/plans/2026-11-21-phase3-lot22-1-amdec.md
Spec: docs/superpowers/specs/2026-11-21-lot22-amdec-fiabilite-design.md
Execution: native (pas de dépôt Git : pas de commit)
Baseline : backend 1820 passed ; front 560 passed, 3 failed (téléversements sous Node 24).
Pre-flight: T2 consomme modèles et grille de T1 ; T3 consomme `fmeas` (T2) et `preventive.services` (lot 16 : save_job_plan, activate, save_plan) ; T4 expose T1–T3 ; T5 consomme l'API de T4 ; T6 utilise T2–T3. Un seul exécutant.
Task 1: Ruling: valeurs par défaut des échelles en fonctions de module (migrations) ; numérotation `AMDEC-{SEQ:5}` jamais remise à zéro, créée pour les organisations existantes par le signal post_migrate déjà en place — coût : nul.
Task 1: complete (migrations reliability 0001_lot22_fmea, core 0029_lot22_fmea ; app ajoutée à INSTALLED_APPS et MANAGED_APPS ; FMEA_ALL (responsable, méthodes), FMEA_READ (chef d équipe, technicien) ; tests: pytest apps/reliability → 7 passed, RED observé (ModuleNotFoundError))
Task 2: Ruling: « Nouvelle révision » copie aussi le lien vers le plan préventif des lignes converties (sinon la conversion se perdrait à chaque révision) — coût : nul.
Task 2: complete (tests: pytest apps/reliability → 16 passed ; RED observé : 7 errors + 2 failed (create absent))
Task 3: Ruling: la gamme créée porte le type de l équipement cible et la description « Issue de l AMDEC … » ; type d OT : PREV, sinon la première valeur de catégorie « préventif systématique » — coût : nul.
Task 3: complete (tests: test_conversion.py 6 + reste → pytest apps/reliability 22 passed ; RED observé (ImportError))
Task 4: Ruling: modes de défaillance d'un composant servis par `GET /fmeas/failure-modes/?asset=` (et non `/assets/{id}/failure-modes/`) pour garder l'app `reliability` indépendante de l'API des machines ; unité de l'intervalle de conversion en texte validé (DAY, WEEK, MONTH, YEAR) pour ne pas renommer les énumérations du préventif dans le schéma — coût : nul.
Task 4: Ruling: une règle métier refusée renvoie 400 avec `code` (comportement du projet), le test attendu à 409 est aligné — coût : nul.
Task 4: complete (tests: pytest apps/reliability → 28 passed ; RED observé : 6 failed (404) ; ruff, format, makemigrations --check, spectacular --validate --fail-on-warn OK)
Task 5: Ruling: aides partagées (`BAND_TONE`, `fmeaTarget`) dans `features/reliability/format.ts` (règle de lint react-refresh) ; route d historique ajoutée à l API (`HistoryMixin`) pour l onglet « Documents et historique » — coût : nul.
Task 5: Ruling: tests d écran écrits après les écrans (RED non observé) — coût : moindre preuve sur l interface.
Task 5: complete (tests: vitest src/features/reliability → 4 passed ; tsc, eslint, prettier OK)
Task 6: complete (tests: test_seed.py 1 passed, RED observé (ImportError) ; migrate (core 0029, reliability 0001) + seed_demo ×2 sur la base de développement : « AMDEC : 4 », puis « déjà présentes »)
Task 7: complete (E77, § 5.5, notes « Livré au lot 22 » de 02 § 15, 03 § 18, 04 § 3.11 ; README section lot 22 et parcours ; CLAUDE.md)
Final: essai à blanc sur la base de développement (transaction annulée) : conversion de la ligne 1 de l'AMDEC PM-160 rév. 1 → PM-PM-160-A1 et gamme AMDEC-00001-L1 ; validation de la rév. 2 → rév. 1 archivée. Parcours du README confirmés.
Final review: self-review (pas de sous-agent : l'utilisateur n'en a pas demandé).
Final: minor (deferred): l'onglet AMDEC d'une machine ne montre pas l'AMDEC générique de sa famille (seuls les composants affichent celle de leur type, dans « Modes de défaillance »).
Final: minor (deferred): la vue « En cours » de la liste écarte les archivées côté écran : le compteur de pagination les compte encore.
Final: minor (deferred): la liste calcule les droits d'édition de chaque AMDEC (une requête de droits par ligne).
Final: fixed une seconde AMDEC pouvait être créée pour une cible ayant déjà une AMDEC validée (deux lignées ; la validation de la seconde archivait la première) → `create` refuse dès qu une AMDEC brouillon ou validée existe (« utilisez Nouvelle révision ») ; onglet AMDEC : « Nouvelle AMDEC » masqué dès qu une AMDEC vivante existe — test_create_refused_when_target_has_a_validated_fmea RED→GREEN ; apps/reliability + analytics + preventive 233 passed ; vitest reliability 4 passed. La suite backend complète (1857) a tourné avant ce correctif.
Final: minor (deferred): la colonne « Coût des pannes » du top 10 est hors main-d œuvre pour qui ne voit pas la main-d œuvre, sans le dire (le Pareto par coût le signale).
