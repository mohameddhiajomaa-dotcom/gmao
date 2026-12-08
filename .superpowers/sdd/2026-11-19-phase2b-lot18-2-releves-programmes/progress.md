# SDD ledger — plan: docs/superpowers/plans/2026-11-19-phase2b-lot18-2-releves-programmes.md
Spec: docs/superpowers/specs/2026-11-19-lot18-parametrage-machine-design.md
Execution: native (pas de dépôt Git : pas de commit)
Task 1: Ruling: modèles et migration communs avec 18.1 (voir ce registre) — coût : aucun.
Task 2: Ruling: destinataires de l alerte d écart : les détenteurs du droit d approbation du site (responsable, méthodes), sans le chef d équipe de la machine — la machine n a pas d équipe attitrée dans le modèle — coût : le chef d équipe n est pas prévenu.
Task 2: Ruling: pas de nouvelle DI tant qu une DI d écart du paramètre est encore « Soumise » — coût : une DI convertie en OT laisse en créer une nouvelle au prochain écart.
Task 2: complete (tests: pytest test_parameters.py — relevés, import, programmes — 8 passed avec 18.1)
Task 3: complete (tests: pytest test_parameters_api.py → 3 passed)
Task 4: Ruling: un programme peut être enregistré sans fichier de sauvegarde (version seule) ; la démonstration n'en joint pas — coût : pas d'empreinte sur ces versions.
Task 4: complete (sections Relevés, import, Programmes dans l'onglet ; tests front verts)
Task 5: complete (E71, README, CLAUDE.md)
Final review: self-review (pas de sous-agent).
Final: minor (deferred): pas de courbe des relevés d'un paramètre (tableau seulement).
Final: minor (deferred): le téléchargement d'une sauvegarde passe par l'onglet Documents (pas de bouton dans la ligne du programme).
Final verification (2026-11-19, reprise après arrêt de Docker) : backend ruff, format, makemigrations --check, spectacular --validate OK ; pytest complet 1632 passed (26 min) ; frontend tsc, eslint (1 avertissement ancien, MovementsTab), prettier OK, vitest 113 fichiers → 531 passed.
Fix (hors plan) : `apps/work/seed_cost_centers.py` (bloc 3.3) — la recopie du centre sur les OT faisait un UPDATE par machine avec sous-requête de jointure, exécuté en boucle imbriquée sur la base de test sans statistiques (~40 s par machine, suite bloquée plus de 3 h) ; remplacé par une recherche des actifs sous les machines puis un UPDATE par centre sur `asset_id__in` (test du seed : 4 s).
