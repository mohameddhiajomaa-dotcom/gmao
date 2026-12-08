# Refonte du design : modules, liens, Planning, feuilles de temps — conception

> Demandée le 2026-11-23 : « le menu est très encombré, regrouper certains dans un seul module (exemple emplacement + plan d'usine + carte des sites) et les relier ensemble (machine + santé machine) ; améliorer la liaison entre les modules ; Planning : améliorer le design du Gantt ; aussi les feuilles de temps ; améliorer le design des pages ». Découpage et ordre proposés, acceptés (« oui ») avec la règle « développer tout puis revenir » : les points ouverts sont tranchés ici (**mes choix 1 à 24, à vérifier**). Écart **E84**.

## Intention

Le menu compte environ 65 entrées, dont 35 à plat en haut : on ne s'y retrouve plus, et des écrans qui vont ensemble (la machine et sa santé, l'emplacement et son plan) sont éloignés. Le Gantt montre surtout de grandes barres vertes « 0 h / 48 h » ; la feuille de temps est un tableau nu ; toutes les pages ont le même noir et blanc sans hiérarchie. But : **retrouver vite un écran, passer d'un écran lié à l'autre en un clic, lire le planning et sa semaine d'un coup d'œil**, avec une identité visuelle propre à l'application.

La conception des écrans (04 § 2.1) prévoyait déjà une barre latérale **par modules, repliable**, et un fil d'Ariane « Machines › Presse PR-400 › Composants » : la refonte remet l'application en ligne avec elle.

## Objectifs, non-objectifs, anti-objectifs

- **Objectifs** : menu en une douzaine de modules ; barre du module en tête de chaque page (onglets des pages sœurs + fil d'Ariane) ; liens directs entre écrans liés ; thème de couleurs et gabarit communs ; Gantt lisible ; feuille de temps visuelle.
- **Non-objectifs** : mode sombre ; refonte de l'application terrain (`/terrain`, coquille à part) ; réécriture page par page des 80 écrans (le thème, la coquille et la barre de module portent l'essentiel) ; nouvelle dépendance.
- **Anti-objectifs** (échec même si « ça marche ») : un écran qui n'est plus atteignable depuis le menu ; une entrée visible sans le droit, ou cachée avec ; une adresse (URL) qui change (favoris, notifications, liens des e-mails et des PDF) ; le glisser-déposer du Gantt cassé ; une feuille de temps plus lente à remplir.

## Contraintes

- Stack existante seulement : React, Tailwind 4 + jetons shadcn (`index.css`), lucide-react, FullCalendar 6.1.22 (licence GPL déjà en place), TanStack Router.
- Droits inchangés : chaque page garde sa permission (`permission` / `anyPermission`), le module n'apparaît que s'il a au moins une page visible.
- Adresses inchangées. i18n FR/EN de tous les libellés nouveaux. Tests d'écran écrits et vus rouges avant le code.

## Approches considérées

1. **Groupes repliables dans la barre latérale seulement** : simple, mais ne « relie » pas les pages d'un module une fois dedans (il faut rouvrir le menu).
2. **Une entrée par module, et chaque module devient une page à onglets** (une route parente par module) : relie bien, mais oblige à déplacer ~60 routes sous des routes parentes et à toucher toutes les pages — risque fort sur les adresses et les tests.
3. **Hybride (retenu)** : barre latérale en modules repliables **et** une **barre de module** posée par la coquille au-dessus de chaque page du module (fil d'Ariane + onglets des pages sœurs). Les routes ne bougent pas ; une seule configuration des modules alimente le menu, la barre de module et le fil d'Ariane. Machines et Santé, Emplacements, Plan d'usine et Carte des sites deviennent des onglets voisins.

## Chantier 1 — Menu en modules et liens entre modules

1. **Configuration unique** `components/layout/modules.ts` : modules `{ id, labelKey, icon, pages: NavItem[] }` (page : adresse, libellé, icône, droit, préfixes d'adresses rattachées). Elle remplace la liste plate `navItems` de `Sidebar.tsx`.
2. **Modules** (ordre du menu) :
   - **Accueil** (`/`) et **Mon espace** (`/me`) : entrées simples.
   - **Interventions** : Demandes, Tri des demandes (pastille du nombre à trier), Ordres de travail, Planning, Application terrain.
   - **Préventif** : Plans préventifs, Prévisionnel, Routes d'inspection, Gammes.
   - **Machines** : Machines, Santé des machines, Surveillance, Modèles de machine, Paramètres à approuver.
   - **Sites et emplacements** : Emplacements, Plan d'usine, Carte des sites.
   - **Fiabilité et sécurité** : Défaillances à classer, Fiabilité (AMDEC), Incidents.
   - **Stock** : Pièces, Stock, Mouvements, Analyses, Réceptions, Inventaires, Propositions de réappro., Rotables, Classification des pièces, Magasins (avec la lecture des magasins, comme l'ancien sous-menu du stock).
   - **Achats** : Demandes d'achat, Bons de commande, Demandes de prix, Suivi des commandes, Non-conformités, Classement des fournisseurs (et sa pondération `/purchasing/scoring`), Risques d'approvisionnement, Contrats, Fournisseurs et tiers.
   - **Personnel** : Personnel, Organigramme, Équipes, Plannings d'équipe, Astreintes, Compétences, Habilitations, Formations, Feuilles de temps.
   - **Pilotage** : Indicateurs, Rapports.
   - **Administration** : ses autres pages, en quatre groupes titrés dans le menu et dans la barre de module : *Organisation et accès* (Organisation, Sites, Utilisateurs, Rôles, Journal d'audit, Clés d'API), *Référentiels* (Listes de valeurs, Unités, Centres de coût, Numérotation, Jours fériés, Imports), *Machines et pièces* (Familles et types, Produits, Grille de criticité, Familles d'articles), *Travaux et personnel* (Workflow des OT, Codes de défaillance, Grille AMDEC, Organisation du personnel, Coûts horaires).
   - Les **sous-menus actuels dans les pages** (`StockNav`, `PreventiveNav`, `PeopleTabs`, une vingtaine d'écrans) sont **retirés** : la barre de module les remplace (sinon deux rangées d'onglets). Les écrans hors menu jusqu'ici (Mouvements, Analyses, Rotables, Organigramme, Équipes, Astreintes…) deviennent des pages de leur module.
   - Rattachement des sous-pages par préfixe d'adresse, le plus long l'emportant : `/stock/movements` → Mouvements, `/stock` → Stock, `/stock/classification/weights` → Classification, `/stock/replenishment/settings` → Propositions, `/items/by-reference` → Pièces, fiches (`/assets/$id`, `/work-orders/$id`, `/companies/$id`…) → leur liste.
3. **Barre latérale** : un en-tête par module (icône, libellé, chevron) ; le module de la page courante est ouvert, les autres fermés ; un clic ouvre ou ferme (plusieurs peuvent être ouverts ; l'état est retenu dans le navigateur) ; un module à une seule page visible est un lien direct ; module fermé contenant « Tri des demandes » : la pastille s'affiche sur l'en-tête. Pas de mode « icônes seules » dans ce lot.
4. **Barre de module** (`ModuleNav`, posée par `AppShell` au-dessus de la page) : fil d'Ariane « Module › Page » et onglets des pages visibles du module (l'onglet actif suit l'adresse, y compris les fiches : `/assets/…` → « Machines », `/purchasing/orders/…` → « Bons de commande ») ; masquée pour Accueil, Mon espace et un module à une seule page visible ; défile horizontalement si elle déborde. En Administration, les onglets sont ceux du groupe de la page courante.
5. **Liens entre modules** (ciblés, sans nouvelle API) :
   - **Fiche machine** : bandeau « En un coup d'œil » sous l'en-tête, en tuiles cliquables : **Santé** (score coloré → onglet Santé ; avec le droit de surveillance), **OT ouverts** (nombre → onglet Historique OT), **Alertes de mesure** ouvertes (→ onglet Surveillance), **Prochain préventif** (date → onglet Gamme de maintenance), **Sur le plan** (→ plan d'usine centré sur la machine, si elle est placée). Données : `/assets/{id}/health/`, `/assets/{id}/plan-summary/`, `/measurement-alerts/?asset=&open=true` ; chaque tuile n'apparaît qu'avec son droit.
   - **Fiche OT** : à côté de la machine, sa santé (pastille colorée → onglet Santé), avec le droit de surveillance.
   - **Emplacements** : sur un bâtiment ou un niveau qui a un plan, « Voir sur le plan d'usine ».
   (Le reste des liens existe déjà : santé → fiche, plan → fiche et santé, accueil → fiches.)

## Chantier 2 — Thème et gabarit

6. **Couleur principale** : bleu acier (`--primary` ≈ `oklch(0.47 0.13 250)`, texte blanc), anneau de focus assorti ; couleurs des graphiques (`--chart-1..5`) en bleus, sarcelle, ambre, violet, gris.
7. **Barre latérale sombre** (ardoise foncée `oklch(0.24 0.03 255)`, texte clair, module actif surligné en bleu) : sépare nettement le menu du contenu. **Fond des pages gris très clair** (`oklch(0.985 0.002 250)`) pour que les cartes blanches ressortent.
8. **Barre du haut** : pictogramme de l'application (carré bleu, icône clé) + « GMAO Project », sélecteur de site, recherche, notifications, utilisateur ; fond blanc, ombre légère.
9. **En-tête de page** (`PageHeader`) : titre 2xl, aide en gris, actions à droite — inchangé ; le fil d'Ariane vient de la barre de module. Les pages sans `PageHeader` gardent leur titre : le thème suffit.
10. **Tableaux** : style de base pour les tableaux bruts du contenu (`:where()` pour ne pas l'emporter sur les classes des écrans) : en-têtes en petites capitales grises sur fond gris clair, lignes séparées, survol léger. Le composant `Table` de shadcn suit le même style.
11. **Cartes** : bord fin, coins arrondis, ombre très légère (déjà le style des widgets de l'accueil), utilisées par les nouveaux écrans.

## Chantier 3 — Gantt du Planning

12. **Affectations** : rendu propre (`eventContent`) : code de l'OT en petit, titre, machine ; fond clair et **liseré gauche coloré par priorité** (P1 rouge, P2 orange, P3 ambre, P4 bleu, P5 gris — 04 § 2.5) au lieu d'un aplat ; marque « hors semaine d'échéance » conservée ; pointeur sur l'OT.
13. **Lignes d'équipe** : la grande barre « 0 h / 48 h » devient une **jauge de charge** par jour : « 12 h / 48 h » et une fine barre remplie à la proportion, couleur selon les seuils du bloc 6 (≤ 60 % vert, ≤ 75 % orange, au-delà rouge), sur fond neutre.
14. **Fonds** : postes en vert très pâle, absences grisées hachurées, astreintes bleu pâle, fermetures ambre pâle, surcharge rouge pâle ; **week-ends ombrés** ; **colonne du jour** surlignée ; une **légende** sous la barre d'outils.
15. **Barre d'outils et grille** : boutons de FullCalendar aux couleurs du thème (contour, actif en bleu) ; lignes de personnes plus hautes (lisibilité) ; en-têtes d'heures plus discrets ; nom de la personne avec ses initiales en pastille.
16. **Backlog** : cartes compactes (liseré de priorité, code, P, titre, machine, échéance), « Candidats » en petit bouton.

## Chantier 4 — Feuilles de temps

17. **Ma semaine** : en-tête en carte (personne, semaine « ‹ 23 – 29 nov. › », statut, « Soumettre ») ; **quatre tuiles** : Sur OT, Hors OT, Poste, Au-delà du poste (en orange s'il y en a).
18. **Semaine en barres** : sept colonnes, une barre par jour empilant OT (bleu) et hors OT (violet) face au poste (trait), avec les heures ; un jour sans poste est grisé.
19. **Détail par jour** : une ligne par jour (jour, OT, hors OT, total, poste, au-delà), les pointages d'OT (lien vers l'OT) et les lignes hors OT affichés dans la ligne (une semaine en compte peu : pas de repli) ; « 0 h » discret au lieu de « — ».
20. **Temps hors OT** : formulaire en carte, inchangé dans ses champs.
21. **À valider** : une carte par feuille (personne — qui ouvre la décision —, équipe, semaine, statut, total, heures au-delà du poste en orange ; la liste ne connaît pas le poste, donc pas de barre).
22. Indicateurs d'équipe : tableau au nouveau style (rien d'autre).

## Vérification

23. Tests Vitest : chaque page du menu appartient à un seul module et toute route de l'application est atteignable depuis un module (sauf fiches et routes techniques listées) ; droits respectés ; barre de module (onglets, actif, fil d'Ariane) ; menu (module ouvert, repli, pastille) ; bandeau de la fiche machine ; santé sur l'OT ; jauge et liseré du Gantt (fonctions pures du modèle) ; tuiles et barres de la feuille de temps. Tests existants qui cliquent dans le menu adaptés (module ouvert par l'adresse).
24. Captures avant et après (accueil, une liste, fiche machine, Planning, feuilles de temps) sur l'application lancée, relues avant le bilan.

## Laissé au constructeur

Teintes exactes dans la plage décrite ; icônes des modules ; texte d'aide des nouveaux écrans ; découpage interne des composants.
