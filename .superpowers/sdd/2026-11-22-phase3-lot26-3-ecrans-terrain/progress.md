# SDD ledger — plan: docs/superpowers/plans/2026-11-22-phase3-lot26-3-ecrans-terrain.md

Spec: docs/superpowers/specs/2026-11-22-lot26-pwa-hors-ligne-livraison-3-design.md
Execution: native (inline), no git (folder is not a repository).
Task 1: complete (tests: vitest terrain/my-work-orders.test.tsx → 4 passed)
Task 2: complete (tests: vitest terrain/work-order.test.tsx → 6 passed)
Task 3: complete (tests: vitest terrain/request + scan + sync-page → 7 passed ; vitest src/features/terrain → 38 passed ; tsc, eslint, prettier propres)
Ruling: écrans écrits avant leurs tests (comme aux lots 24-25 pour les écrans) — moins de preuve sur l'interface ; le moteur et l'API ont eu leurs tests d'abord.
Ruling: la clé "original" d'une saisie de tâche ou de clôture est la valeur affichée (instantané + saisies en file), pas celle de l'instantané seul : deux saisies successives hors-ligne du même champ ne font pas de faux conflit — sans coût.
Ruling: la déconnexion du bureau ne vide pas la base terrain ; seule « Se déconnecter » du terrain l'efface (avec avertissement) — une base par utilisateur, un autre compte n'y accède pas — coût : données d'un technicien gardées sur un poste partagé jusqu'à sa déconnexion du terrain.
Ruling: le moteur de synchro avale les erreurs (base fermée, réponse inattendue) : le passage suivant reprend, rien n'est perdu — sans coût.
