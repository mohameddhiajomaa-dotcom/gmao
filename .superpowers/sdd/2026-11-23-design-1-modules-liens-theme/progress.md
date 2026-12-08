# SDD ledger — plan: docs/superpowers/plans/2026-11-23-design-1-modules-liens-theme.md

Spec: docs/superpowers/specs/2026-11-23-refonte-design-design.md
Execution: native (inline), no git ; règle « développer tout puis revenir ».
Task 1: complete (tests: vitest modules.test 5 → RED vu (module absent) ; layout + search → 12 passed ; tsc, eslint propres ; prettier appliqué)
Task 1: Ruling: la palette Ctrl+K passe sur `allPages(visibleModules(me))` — elle ignorait `anyPermission` (ex. Planning, Feuilles de temps proposés sans droit) ; corrigé au passage — coût si faux : nul.
Task 1: Ruling: libellé du module Stock « Stock et pièces » (la page « Stock » garde son nom) pour éviter « Stock › Stock » dans le fil d'Ariane — coût si faux : un libellé.
Task 2: complete (tests: vitest sidebar.test 6 → RED vu (5 échecs : pas de modules) ; suite complète → 662/665 : 3 téléversements connus sous Node 24 ; calendars, employees, layout → 54 passed ; tsc, eslint propres)
Task 2: Ruling: le test « technicien » du plan attendait un bouton « Machines » : le technicien du jeu de test ne voit qu'une page du module (pas la surveillance), donc un lien direct — comportement voulu (choix 3), test corrigé — coût si faux : nul.
Task 2: Ruling: tests calendars et oncall circonscrits au menu (le lien de la page courante y apparaît désormais aussi) ; test de l'organigramme réécrit pour le module Personnel — coût si faux : nul.
Task 2: Ruling: le module courant fermé à la main se rouvre dès qu'on change de page (fermeture retenue seulement sur l'adresse où elle a été faite) ; les autres modules ouverts sont retenus dans `gmao.nav.open` — coût si faux : un clic.
Task 3: complete (tests: vitest module-nav.test 6 → RED vu (5 échecs : pas de barre de module) ; suite complète puis fichiers touchés → 150/151 (téléversement connu Node 24) ; tsc, eslint propres ; prettier appliqué)
Task 3: Ruling: `StockNav`, `PreventiveNav`, `PeopleTabs` supprimés et retirés de 20 écrans ; tests du menu (failure-codes, kpi-page, work-requests) circonscrits au menu, et là où un module fermé rendait l'assertion vide, on vérifie l'absence du module (Administration, Pilotage) ; stock.test vise la barre « Stock et pièces » — coût si faux : nul.
Task 3: Ruling: fil d'Ariane en texte (« Machines › Santé des machines » ; Administration : « Administration › Référentiels › Unités ») ; onglets sur plusieurs lignes si besoin (SectionNav existant) plutôt qu'un défilement horizontal — coût si faux : une classe.
Task 4: complete (tests: asset-glance 2 + work-order-sheet « santé de la machine » + locations « plan d'usine » → RED vu (4 échecs) ; assets, work-orders, locations, health, monitoring, floor-plans → 146 passed ; tsc, eslint propres)
Task 4: Ruling: la bascule d'onglet est vérifiée par les tuiles Santé et Alertes de mesure (l'onglet Historique OT demande tout le jeu d'indicateurs dans le test) ; même mécanisme pour les autres tuiles — coût si faux : une tuile mal câblée non détectée.
Task 4: Ruling: tuiles « OT ouverts » et « Prochain préventif » seulement avec la lecture des OT et du préventif (leur onglet n'existe pas sans) ; « Sur le plan » seulement si la machine est placée ; la fiche machine a désormais des onglets pilotés (`?tab=` et tuiles) — coût si faux : nul.
Task 5: complete (tests: AppShell « la marque mène à l'accueil » → RED vu ; suite complète → 673/676 (3 téléversements connus sous Node 24) ; tsc, prettier propres ; eslint : 1 avertissement antérieur (items/MovementsTab.tsx) ; captures `apres/t5*.png` relues : accueil, OT, fiche PR-400, stock, unités, planning, santé)
Task 5: Ruling: fond gris clair posé sur le contenu (`main` en `bg-muted/60`) plutôt que sur `--background` (dialogues et menus restent blancs) ; barre latérale collante sous la barre du haut — coût si faux : une classe.
Task 5: Ruling: corrigé au passage : une liste large élargissait toute la page (barre de filtres coupée à droite, boutons « Exporter » et « Nouvel OT » hors champ) — `min-w-0` sur l'enveloppe de `DataTable`, le tableau défile dans son cadre ; vérifié sur capture (mise en page non testable en jsdom) — coût si faux : nul.
Task 5: Ruling: tuile « Sur le plan » : nom du plan (« Bâtiment A — Rez-de-chaussée ») plutôt que le seul niveau — coût si faux : nul.
Final review: self-review + conseiller (pas de relecteur indépendant).
Final: minor (deferred): la pastille santé de la fiche OT est couverte par un test mais n'a pas été vue dans l'application lancée.
