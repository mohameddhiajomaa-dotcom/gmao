# SDD ledger — plan: docs/superpowers/plans/2026-11-22-phase4-lot27-1-mesures-alertes.md

Spec: docs/superpowers/specs/2026-11-22-lot27-mesures-alertes-design.md
Execution: native (inline), no git.
Task 1: complete (tests: pytest apps/monitoring/tests/test_models.py → 8 passed ; RED non vu : modèles écrits avant le premier lancement ; migrations monitoring 0001, work 0027)
Task 2: complete (tests: test_measurements + test_alerts → 13 passed ; RED vu : ImportError ; pytest apps/monitoring → 21 passed)
Task 2: Ruling: acquitter et clore mettent à jour l'objet reçu (verrou puis relecture) — sans coût.
Task 3: complete (tests: test_api 7 + test_widgets_phase4 2 → RED vu 9 failed ; avec monitoring, dashboard, widgets figés, core → 285 passed (monitoring, dashboard, widgets figés, core) ; schéma --fail-on-warn propre après renommage des sérialiseurs)
Task 3: Ruling: tests figeant les widgets par rôle mis à jour dans la même tâche (open_alerts) — sans coût.
Task 4: complete (tests: vitest monitoring-tab 3 + monitoring-page 3 + home-4 1 → 7 passed ; RED vu avant les écrans (4 échecs, modules absents) ; assets, integrations, home → 94 passed ; tsc, eslint propres)
Task 4: Ruling: permissions de surveillance ajoutées au jeu de permissions administrateur des tests (fixtures) — sans coût.
Final: fixed un crochet d'alerte (préventif conditionnel) ou une DI en échec faisait perdre le relevé — points de sauvegarde et journal — test_a_failing_hook_does_not_lose_the_measurement RED→GREEN, monitoring + conditionnel 45 passed
Suite backend complète (avant ce correctif) : 2033 passed.
Final: fixed un relevé arrivé en retard ouvrait ou « clôturait » l'alerte — seul le relevé le plus récent du point mène l'alerte — test_late_normal_does_not_clear_a_newer_alarm et test_late_alarm_after_a_newer_normal_opens_no_alert RED→GREEN, 47 passed
Final: Ruling: une courte alarme reçue en retard, après un relevé normal, ne lève pas d'alerte (reste visible sur la courbe) — coût : alerte manquée sur une passerelle très en retard.
Final: vérifié : onglet Maintenance de PR-400, prévisionnel, synthèse, fenêtre d'opportunité et filtres des plans répondent avec le plan conditionnel réel (200) ; libellés des nouvelles valeurs (test enum-labels) ; débit des capteurs documenté.
Final: minor (deferred): /monitoring?alert=… (widget, notification) n'isole ni ne surligne l'alerte
Final: minor (deferred): un point inactif répond « Capteur inconnu » à l'API des capteurs
Final: minor (deferred): le jeu enregistre les derniers relevés de Sousse au nom du technicien de Sfax
Final: minor (deferred): test de concurrence des alertes séquentiel (la garantie repose sur la contrainte et le verrou du point, non testée sous vraie concurrence)
