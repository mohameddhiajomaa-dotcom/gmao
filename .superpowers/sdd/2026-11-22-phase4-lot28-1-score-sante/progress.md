# SDD ledger — plan: docs/superpowers/plans/2026-11-22-phase4-lot28-1-score-sante.md

Spec: docs/superpowers/specs/2026-11-22-lot28-sante-machines-design.md
Execution: native (inline), no git.
Task 1: complete (tests: test_health → 9 passed ; RED vu : ImportError ; migration monitoring 0003)
Task 1: Ruling: OT ouvert « à une date » reconstitué par la date de création et la fin (fin réelle, à défaut dernière modification) des OT clôturés ou annulés — approximation pour l'historique du jeu.
Task 2: complete (tests: test_health_api 4 + widgets phase 4 → RED vu (module tasks absent) ; monitoring, widgets, listes figées → 95 passed ; schéma propre)
Task 2: Ruling: tests figeant les listes de widgets par rôle mis à jour dans la même tâche (machine_health) — sans coût.
Task 1: Ruling: plafonds ajoutés après calibrage sur les 60 machines du jeu (sans eux : 0 machine rouge, PR-400 en panne et en alarme « à surveiller ») : point en alarme ou machine en panne → 39 au plus, point en alerte → 69 au plus ; répartition obtenue : 4 à traiter, 4 à surveiller, 51 en bon état — test test_alarm_or_breakdown_caps_the_score RED→GREEN.
Task 3: complete (tests: test_seed_health_twice → 1 passed ; RED vu : module absent ; pytest apps/monitoring → 57 passed ; migrate monitoring 0003 ; seed_demo : « 59 machines, 26 semaines d'historique reconstitué » ; rejoué : « déjà en place »)
Task 3: Ruling: à une date passée, le plafond « machine en panne » ne s'applique pas (statut passé inconnu) ; l'usure des composants est celle d'aujourd'hui — historique « reconstitué » (E83).
