# 04 — Écrans principaux

> Proposition v0.5, à valider. Spécification de référence : [SPEC.md](../SPEC.md). Les maquettes ASCII montrent la disposition, pas le style final. Phases : 1, 2 (livraisons 2A et 2B), 3, 4.

## 1. Principes

- **Moins de clics que les GMAO classiques** : une DI tient en 3 champs ; une machine se crée depuis un modèle en un formulaire ; une DI se convertit en OT pré-rempli ; chaque action possible s'affiche dans l'en-tête de la fiche.
- **Une même grammaire partout** : chaque module a une *liste* et une *fiche à onglets* construites sur les mêmes composants.
- **Afficher ce qui bloque** : un bouton désactivé explique pourquoi (« Clôture impossible : cause de défaillance manquante », « K. Mansour : habilitation BR expirée le 02/11 »).
- **Partir de la machine** : depuis une machine, on atteint en un clic ses pièces et leur stock, ses fournisseurs et son SAV, ses paramètres, sa position sur le plan, son historique.
- **Couleur jamais seule** : chaque statut, priorité ou criticité a un libellé et une icône en plus de sa couleur (contraste WCAG AA, clair et sombre).
- **Responsive** : en dessous de 768 px, les tableaux deviennent des cartes et la barre latérale un menu.

## 2. Structure commune

### 2.1 Coquille

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│ ▣ GMAO Project  Site : [Tous les sites ▾]  [ Rechercher…       Ctrl+K ]  🔔3 ⚠2 ◐ MB▾│
├─────────────────────┬────────────────────────────────────────────────────────┤
│ ⌂ Accueil           │ Machines › Presse PR-400 › Composants                  │
│ ⌖ Plans et carte    │                                                        │
│ ⚙ Machines          │                                                        │
│ ✉ Demandes          │                 (contenu de la page)                   │
│ ⚒ Ordres de travail │                                                        │
│ ↻ Préventif         │                                                        │
│ ▦ Planning          │                                                        │
│ ☺ Personnel         │                                                        │
│ ▣ Pièces et stock   │                                                        │
│ ⛁ Achats et fourn.  │                                                        │
│ ⚑ Fiabilité         │                                                        │
│ ∿ Surveillance      │                                                        │
│ ▥ Rapports          │                                                        │
│ ─────────────────── │                                                        │
│ ⚙ Administration    │                                                        │
└─────────────────────┴────────────────────────────────────────────────────────┘
```

- **Barre du haut** : sélecteur de site (filtre global), recherche Ctrl+K, notifications (🔔), alertes ouvertes (⚠), thème clair/sombre, menu utilisateur (profil, mon espace, langue, déconnexion).
- **Barre latérale** : repliable, n'affiche que les modules autorisés.
- **Livré par la refonte du design (2026-11-23, E84)** : barre latérale sombre en **12 modules repliables** (Accueil, Mon espace, Interventions, Préventif, Machines, Sites et emplacements, Fiabilité et sécurité, Stock et pièces, Achats, Personnel, Pilotage, Administration en quatre groupes) ; le module de la page ouverte est déplié, un module à une seule page visible est un lien direct, la pastille « à trier » passe sur l'en-tête d'Interventions replié ; **barre de module** posée au-dessus de chaque page : fil d'Ariane « Module › Page » (Administration : « Administration › Groupe › Page ») et onglets des pages sœurs (Machines ↔ Santé ↔ Surveillance ↔ Modèles ; Emplacements ↔ Plan d'usine ↔ Carte des sites ; Stock : pièces, lignes, mouvements, analyses, réceptions, inventaires, propositions, rotables, classification, magasins ; Personnel : personnel, organigramme, équipes, régimes, astreintes, compétences, habilitations, formations, feuilles de temps), fiches comprises (onglet de leur liste actif) ; les sous-menus des écrans du stock, du préventif et du personnel sont retirés ; marque cliquable vers l'accueil ; thème bleu acier, fond gris clair, en-têtes de tableaux en petites capitales. Liens entre modules : bandeau « En un coup d'œil » de la fiche machine (santé, OT ouverts, alertes de mesure, prochain préventif, position sur le plan), santé de la machine sur la fiche OT, « Voir sur le plan d'usine » d'un bâtiment ou d'un niveau. Gantt du Planning : cartes à liseré de priorité, jauges de charge par équipe, initiales, légende, week-ends et jour courant marqués. Feuilles de temps : navigation de semaine, quatre tuiles, barres par jour face au poste, « À valider » en cartes.
- **Palette Ctrl+K** : recherche dans tous les objets (code, nom, n° de série, **toute référence d'article** : interne, OEM, constructeur, fournisseur) ; actions rapides (« Nouvelle DI », « Scanner », « Où est la machine… ») ; navigation.
- **Arborescences** navigables pour les emplacements et les machines (SPEC, UX/UI).

### 2.2 Modèle de liste

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│ Ordres de travail                                      [+ Nouvel OT]  [⤓ Export]│
│ Vue : [OT ouverts de mon équipe ▾]  [☆ Enregistrer la vue]                     │
│ [🔍 Rechercher]  Statut : En cours ×  Priorité ≤ 2 ×  [+ Filtre]  [Colonnes ⚙] │
├──┬──────────────┬────────────────────────┬─────────┬────┬──────────┬──────────┤
│☐ │ Code         │ Titre                  │ Statut  │ P. │ Machine  │ Prévu le │
│☐ │ OT-2026-0142 │ Fuite vérin coussin    │ ● En c. │ P2 │ PR-400   │ 07/11    │
│☐ │ OT-2026-0139 │ Contrôle courroies     │ ● Plan. │ P3 │ CNV-12   │ 08/11    │
├──┴──────────────┴────────────────────────┴─────────┴────┴──────────┴──────────┤
│ 2 sélectionnés : [Affecter…] [Changer la priorité…] [Transition…]   1–25 / 312 ‹ › │
└──────────────────────────────────────────────────────────────────────────────┘
```

Filtres combinables, conservés dans l'URL et enregistrables en vue personnelle ou partagée ; colonnes configurables ; actions groupées ; export Excel/CSV.

### 2.3 Modèle de fiche

En-tête (code, titre, badges, informations clés, actions principales) → onglets → contenu, avec à droite le fil d'activité (historique, commentaires, pièces jointes récentes). Sur mobile, le fil d'activité devient un onglet.

### 2.4 Formulaires

- Validation à la sortie du champ et à l'envoi ; message en français sous le champ.
- Erreur de l'API sur le champ concerné ; règle métier non respectée en bandeau, avec la liste de ce qui manque.
- Champs en cascade (Classe → Problème → Cause → Remède ; Site → Bâtiment → … → Machine ; Famille → Sous-famille d'article).
- Brouillon conservé localement si l'onglet se ferme par erreur.

### 2.5 Codes couleur

| Élément | Valeurs |
|---|---|
| États d'OT | Brouillon : gris · En attente d'approbation : ambre · Approuvé : bleu · Planifié : indigo · En attente de pièces : orange · En cours : cyan · Terminé : vert · Clôturé : vert foncé · Annulé : gris barré |
| Priorités | P1 rouge · P2 orange · P3 ambre · P4 bleu · P5 gris |
| Criticité machine | A rouge · B ambre · C vert |
| Statut machine (aussi sur le plan) | En service : vert · En panne : rouge · En maintenance : orange · À l'arrêt : gris · Réformé : gris foncé barré |
| Criticité article | Vitale rouge · Importante orange · Standard gris |
| Stock | Sous le point de commande : orange · Sous le stock de sécurité : rouge · Rupture : rouge plein |
| Fin de vie composant | < 75 % vert · 75–90 % ambre · ≥ 90 % rouge |
| Niveau de compétence | 1 très clair → 4 foncé (même teinte) ; écart au niveau cible marqué d'un contour |
| Habilitation | Valide : vert · Expire sous 60 j : ambre · Expirée : rouge |
| Statut fournisseur | Agréé : vert · En évaluation : ambre · Bloqué : rouge |
| Suivi de commande | Confirmée : bleu · Expédiée : indigo · En douane : violet · À risque : ambre · En retard : rouge |
| Alertes | Info bleu · Avertissement ambre · Haute orange · Critique rouge |
| Santé (phase 4) | 0–39 rouge · 40–69 ambre · 70–100 vert |

## 3. Écrans par module

### 3.1 Connexion et accueil — phase 1

- **Connexion** : e-mail, mot de passe, « mot de passe oublié », langue.
- **Accueil** : widgets selon le rôle, déplaçables et masquables.

| Rôle | Widgets par défaut |
|---|---|
| Technicien | Mes OT du jour, mon chronomètre, mes heures de la semaine, mes habilitations qui expirent, mon astreinte |
| Chef d'équipe | OT de mon équipe (du jour, en retard, sans intervenant), planning de l'équipe, feuilles de temps à valider, habilitations de l'équipe qui expirent |
| Responsable maintenance | DI à trier, approbations en attente (OT, DA, paramètres critiques), OT en retard, alertes ouvertes, disponibilité et coût des arrêts du site, PM de la semaine |
| Méthodes / Planificateur | Backlog en heures, OT sans intervenant, affectations à réaffecter, charge/capacité de la semaine |
| Magasinier | Stock sous le point de commande et sous le stock de sécurité, réservations à préparer, arrivées attendues, inventaires à faire |
| Acheteur | DA à traiter, commandes en retard ou à risque, demandes de prix en cours, sources uniques |
| RH | Habilitations, aptitudes et accueils sécurité qui expirent, EPI à renouveler, besoins de formation |
| Demandeur | Mes demandes et leur statut, bouton « Nouvelle demande » |
| Direction | KPI clés, coûts et coût des arrêts du mois, disponibilité, top 10 des machines critiques, livraisons fournisseurs à temps, risques d'approvisionnement |

**Livré en phase 1 (lot 7.2, E35)** — Administrateur : OT par statut, DI à trier, OT en retard, machines en panne, indicateurs du site ; Responsable maintenance : DI à trier, approbations, OT en retard, machines en panne, indicateurs du site, coûts du mois ; Méthodes : backlog (heures), OT sans intervenant, OT en retard, OT par statut ; Chef d'équipe : OT de mon équipe, mes OT, mon temps, OT en retard ; Technicien : mes OT, mon temps ; Magasinier : pièces à préparer ; Demandeur : mes demandes et « Nouvelle demande » ; Direction : indicateurs du site, coûts du mois, machines les plus en panne, machines en panne ; Acheteur et RH : message en attendant leurs widgets (2A, 2B). « Personnaliser » : monter, descendre, masquer, afficher, rétablir ; « Voir tout » mène à la liste filtrée.

**Livré en phase 2B (lot 19.2, E73)** — Responsable : modifications de paramètres à approuver, paramètres hors tolérance, besoins de formation (en plus de l'astreinte, des habilitations, des composants en fin de vie et des PM de la semaine) ; Méthodes : charge de la semaine, affectations à réaffecter ; Chef d'équipe : affectations à réaffecter ; RH : habilitations à renouveler, besoins de formation.

**Livré en phase 2A (lot 12.2, E45)** — Magasinier : stock sous les seuils, pièces à préparer, arrivées attendues, inventaires à faire ; Acheteur : DA à traiter, commandes en retard ou à risque, risques d'approvisionnement ; Responsable maintenance : + DA à approuver ; Direction : + livraisons fournisseurs à temps, risques d'approvisionnement. Les lignes mènent à la fiche de la pièce, à la DA, au BC ou à l'inventaire ; « Voir tout » à la liste correspondante (Stock filtré sur les seuils, Réceptions, Inventaires, Demandes d'achat, Suivi des commandes, Risques, Classement des fournisseurs). Demandes de prix (3), habilitations et PM de la semaine (2B) restent à venir.

**Livré en phase 3 (lots 20 à 26)** — Magasinier : réparations de rotables (20.2) ; Acheteur : demandes de prix en cours (21.1) ; RH et HSE : EPI à renouveler, accueils sécurité dans « Habilitations à renouveler » (23.1) ; RH : formations à venir (24.1) ; Chef d'équipe : feuilles de temps à valider (24.2) ; HSE, Responsable maintenance, Direction : incidents à traiter (26.4) ; Responsable maintenance, Méthodes : actions AMDEC (26.4). Alertes ouvertes (IoT) : phase 4.

**Livré avec E43** — Chaque carte partagée : bouton « ▼ Filtre » (« Filtre (n) » quand des champs sont filtrés) à côté de « Voir tout » ; petite fenêtre : onglets Site · Famille · Machine · Période selon la carte, cases à cocher avec « Rechercher » et « (Tout sélectionner) », machines limitées aux sites et familles cochés, période en choix unique avec « Du » / « Au » pour les dates choisies, « Choisi : … », « Effacer », « Confirmer » ; le titre de la carte et le nom des valeurs suivent le filtre. En haut de l'accueil : « Vue : » (« Vue par défaut » puis les vues par nom), « Enregistrer la vue », « Enregistrer sous… », « Renommer la vue », « Supprimer la vue », bandeau « Vue modifiée — non enregistrée » avec « Annuler les changements » ; changer de vue avec des changements demande confirmation.

### 3.2 Plans d'usine et carte — phase 2B (carte en phase 3)

**Livré au lot 19.1 (E72)** — `/floor-plans` : site et plan (bâtiment ou niveau), « Où est la machine ? », calques, filtres (statut, famille, criticité, OT en retard), légende ; fiche résumée à droite (sous le plan sur téléphone) ; « Modifier » : panneau Plan (nom, « Calibrer », « Nouvelle version », « Supprimer le plan »), machine choisie (x, y, rotation, largeur, profondeur, motif, « Retirer du plan »), « Machines non placées » (« Placer » puis clic), Zones (« Dessiner une zone », « Terminer la zone », « Annuler le dernier point »), Points de sécurité, Magasins ; « Nouveau plan ». Pas de carte de chaleur (phase 3). Les machines consignées par un point se relient depuis l'onglet Sécurité de la machine.

```text
┌ Bâtiment B · Niveau 0 ▾ ─────────────────────────────────── [Consulter | Éditer] ┐
│ Calques : ☑ Machines ☑ Zones ☑ Sécurité ☑ Magasins ☐ Chaleur (pannes ▾)          │
│ Filtres : Famille [Toutes ▾]  Criticité [A B C]  Statut [Tous ▾]  ☐ OT en retard  │
│ [🔍 Où est la machine… ]                                                         │
├────────────────────────────────────────────────────────────┬─────────────────────┤
│   ┌──── Atelier emboutissage ─────────┐   ▨ Zone ATEX 2    │ PR-400 Presse 400 t │
│   │  ● PR-400 ②   ● PR-250     ● PR-160│                   │ ● En panne          │
│   │      ⚡Q12                          │   ▣ Magasin MAG-B │ OT en cours :       │
│   └───────────────────────────────────┘                   │  OT-2026-0142 (P2)  │
│   ┌──── Ligne soudure L3 ─────────────┐                    │ Prochaine PM : 12/11│
│   │  ● ROB-31   ● ROB-32   ● CNV-12   │   ✚ Secours        │ Santé : 39 À traiter│
│   └───────────────────────────────────┘                    │ [Ouvrir la fiche]   │
└────────────────────────────────────────────────────────────┴─────────────────────┘
  ● couleur = statut   ② = OT ouverts   ⚡ = point de consignation
```

- **Consultation** : zoom et déplacement ; icônes colorées selon le statut, rafraîchies toutes les 30 s ; badge du nombre d'OT ouverts ; clic → fiche résumée à droite ; recherche « Où est la machine X ? » qui centre et met en surbrillance.
- **Calques et filtres** : machines, zones, points de sécurité (sectionneurs, vannes, armoires, extincteurs, douches), magasins ; filtres par famille, criticité, statut, OT en retard ; carte de chaleur des pannes ou des coûts par zone (phase 3).
- **Édition** (méthodes, responsable) : import du plan (PNG, JPG, SVG, PDF converti) ; **calibrage** (cliquer deux points, saisir la distance réelle) ; glisser les machines non placées depuis une liste latérale ; rotation et emprise au sol ; dessin des zones (ateliers, lignes, zones dangereuses, ATEX) ; placement des points de sécurité et des magasins. Chaque déplacement d'une machine est historisé (règle 6).
- **Carte multi-sites** (phase 3) : sites positionnés par GPS ; clic → résumé (machines en panne, OT ouverts, disponibilité) et accès au plan du site.

### 3.3 Machines, composants, modèles — phase 1 (paramétrage et compteurs en 2B)

- **Explorateur** : arbre à gauche (site → bâtiment → niveau → zone/atelier → ligne → poste → machine → sous-ensembles → composants), avec statut et criticité de chaque nœud ; fiche de l'élément sélectionné à droite.
- **Liste des machines** : filtres par emplacement, famille, constructeur, statut, criticité, garantie, modèle d'origine.
- **Nouvelle machine** : vierge ou **depuis un modèle**. Le formulaire demande site, emplacement, code, n° de série, puis affiche ce qui sera copié (nombre de composants, de lignes de nomenclature, de paramètres, de plans PM).

**Fiche machine** — les 12 onglets de SPEC 2.1, dans cet ordre :

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│ [photo] PR-400 · Presse hydraulique 400 t        ● En service   Criticité A  │
│ Bâtiment B › Niv. 0 › Emboutissage › Ligne E1   Constructeur : Schuler (2018) │
│ Modèle d'origine : PRESSE-H400 v2               Arrêt : 850 TND/h             │
│      [Nouvelle DI] [Nouvel OT] [Voir sur le plan] [QR] [⋯]                    │
├──────────────────────────────────────────────────────────────────────────────┤
│ Général │ Paramètres & recettes │ Composants │ Pièces de rechange │            │
│ Compteurs & mesures │ Plans préventifs │ Historique OT │ Coûts │ AMDEC │       │
│ Fournisseurs & SAV │ Localisation │ Documents                                 │
└──────────────────────────────────────────────────────────────────────────────┘
```

| Onglet | Contenu | Phase |
|---|---|---|
| Général | Identification (famille, constructeur, modèle, année, n° de série, intégrateur), photo de la plaque signalétique, QR code ; caractéristiques (alimentation : tension, puissance, air comprimé, eau ; dimensions et poids ; cadence nominale ; régime d'exploitation : postes/jour, heures/an) ; données de gestion (statut, criticité, coût horaire d'arrêt, dates d'achat et de mise en service, coût d'acquisition, valeur de remplacement, fin de garantie) ; attributs de la famille | 1 |
| Paramètres & recettes | Paramètres nominaux (catégorie, valeur, tolérances, badge « critique ») ; matrice des recettes (produits × paramètres) ; relevés réels et écarts ; bouton « Demander une modification » ; programmes automates, HMI, robots, firmwares (version, date de sauvegarde, auteur, OT lié, téléchargement) | 2B |
| Composants | Arbre des sous-ensembles et composants avec statut ; pour chaque composant : type, référence fabricant, date de montage, jauge de fin de vie (2B), unité sérialisée montée (3) | 1 |
| Poses et déposes | Frise des poses et déposes du composant (sur une machine : de tous ses composants), motif, remarque, OT de pose et de dépose, durée de montage | 2A (lot 12.1) |
| Pièces de rechange | Nomenclature : article, quantité installée, stock disponible par magasin (2A), criticité, alerte source unique ; bouton « Importer la liste du constructeur » | 1 |
| Compteurs & mesures | Compteurs et relevés (2B, **livré au lot 15** : onglet « Compteurs » avec saisie, historique et durée de vie des composants) ; points de mesure et courbes (4) | 2B / 4 |
| Plans préventifs | Plans PM de la machine et de ses composants, prochaines échéances | 2B |
| Historique OT | Indicateurs sur 12 mois (MTBF, MTTR, disponibilité, défaillances, perte de production, coût) ; OT de l'actif et de ses composants, filtre ouverts / fermés / tous (lot 7.1) | 1 |
| Coûts | Barres empilées MO, pièces, sous-traitance par mois ; coût des arrêts affiché à part ; option « inclure les composants » ; ratio coût / valeur de remplacement | 1 |
| AMDEC | AMDEC de la machine et de ses composants | 3 |
| Fournisseurs & SAV | Constructeur, SAV (contacts directs), prestataires habilités ; contrats de maintenance et garanties (2A) | 1 |
| Localisation | Emplacement et historique des mouvements (1) ; mini-plan centré sur la machine et historique des positions (2B) | 1 / 2B |
| Documents | Notice, schémas électriques, pneumatiques et hydrauliques, plans, certificat CE, analyse des risques ; filtrés par type, aperçu en ligne | 1 |

- **Fiche composant** : en-tête (code, type, fabricant et référence, statut, criticité) ; onglets Général · Vie (jauge usage / durée de vie, date estimée d'atteinte du seuil, phase 2B) · Historique de montage (unités posées, dates, motifs, heures cumulées) · Pièce de remplacement (article lié, stock, fournisseurs) · Modes de défaillance (lignes d'AMDEC, phase 3) · Historique OT.
- **Modèles de machine** : liste ; éditeur avec les onglets Arbre (glisser-déposer des nœuds), Nomenclature, Paramètres (2B), Plans PM (2B), Points de mesure (4) ; versions ; bouton « Créer une machine depuis ce modèle ».
- **Demandes de modification de paramètres** (2B) : boîte d'approbation (paramètre, ancienne → nouvelle valeur, motif, OT lié, demandeur) avec Approuver / Rejeter ; historique complet par paramètre (règle 4).

### 3.4 Demandes d'intervention — phase 1

- **Nouvelle demande** (fenêtre sur ordinateur, plein écran sur mobile) : machine (recherche ou scan), description, photo, urgence (Basse, Normale, Urgente), arrêt de production. Si une DI est déjà ouverte sur la machine, un bandeau la signale. Une DI urgente hors heures ouvrées affiche « La personne d'astreinte (S. Gharbi, 98 xxx xxx) a été prévenue » (phase 2B, règle 16).
- **Mes demandes** : cartes avec frise de statut ; notification à chaque étape.
- **Boîte de tri** : classée par urgence puis ancienneté ; panneau de droite avec la DI, ses photos, les DI similaires, l'historique récent de la machine. Actions : Rejeter (motif), Fusionner, Convertir en OT (pré-rempli).

### 3.5 Ordres de travail — phase 1

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│ OT-2026-00142 · Fuite d'huile vérin coussin              [Correctif] [P2]    │
│ Presse PR-400 · Emboutissage › Ligne E1 · Arrêt de production ⚠ · 850 TND/h  │
│ ○ Brouillon ── ● Approuvé ── ● Planifié ── ◉ En cours ── ○ Terminé ── ○ Clôturé│
│                  [En attente de pièces] [Remplacer un composant] [Terminer ▸] [⋯]│
├──────────────────────────────────────────────────────────────────────────────┤
│ Général │ Tâches 3/5 │ Ressources │ Sécurité ✓ │ Temps & arrêt │ Clôture │     │
│ Coûts │ Pièces jointes (4) │ Historique                                       │
├───────────────────────────────────────────────────┬──────────────────────────┤
│               (contenu de l'onglet)               │ Activité                 │
│                                                   │ 08:12 Créé par S. Ayari  │
│                                                   │ 08:40 Approuvé par N. Ben│
│                                                   │ 09:05 « Joint commandé » │
└───────────────────────────────────────────────────┴──────────────────────────┘
```

- **Général** : cible (machine, composant ou emplacement), type, priorité, description, gamme, dates, équipe, DI d'origine, sous-OT, composant défaillant.
- **Tâches** : checklist ; résultat OK / NOK / valeur (hors tolérance = NOK automatique).
- **Ressources** : main d'œuvre, pièces, outillage, sous-traitance, en *prévu* et *réel*. Pour les pièces : disponible en magasin, et, pour un OT en attente de pièces, date promise, arrivée prévue et retard de la ligne de BC (2A). Ajouter un intervenant ouvre le panneau des candidats (2B, § 3.7). Section « Composants remplacés » et « Remplacer un composant » sur un OT en cours (règle 5, lot 12.1, E44).
- **Sécurité** : EPI requis, permis de travail, checklist LOTO avec les points de consignation **montrés sur le plan** (2B) ; « Démarrer » bloqué tant que la consignation n'est pas faite.
- **Temps & arrêt** : chronomètre, saisies manuelles, début et fin d'arrêt, coût des arrêts affiché à part.
- **Clôture** : « Conditions de clôture » (règle 1) ; codes de défaillance en cascade ; composant défaillant ; rapport ; signature ; déclaration d'un incident ou presque-accident (3).
- **Remplacer un composant** (2A) : assistant en 4 étapes — composant à déposer (choisi dans l'arbre) → motif de dépose et destination de l'ancienne unité (rebut, à réparer, retour en stock) → nouvelle pièce (article et magasin, ou unité sérialisée précise par scan, phase 3) → récapitulatif et confirmation. Tout est enregistré en une seule transaction (règle 5).
- **PDF du bon de travail** : en-tête, tâches, consignes de sécurité, points de consignation, ressources, zones de signature.

### 3.6 Préventif — phase 2B

**Livré au lot 16.1** : menu « Préventif » › « Plans préventifs » (cible, gamme, déclencheurs, prochaine échéance, dernière réalisation ; « Générer maintenant », « Suspendre », « Reprendre », « Nouveau plan ») et « Gammes » (durée, plans, statut ; « Nouvelle gamme » avec ses tâches, « Activer », « Rendre obsolète ») ; l'OT généré affiche « Préventif · plan ». **Livré au lot 16.2** : « Prévisionnel » (taux de réalisation, réalisées, en retard, sautées ; onglets « Tableau », un plan par ligne et une pastille par échéance, et « Calendrier », grille du mois), « Routes d'inspection » (zone, arrêts ordonnés avec consigne, « Monter », « Descendre »), échéancier d'un plan (clic sur son code : 5 prochaines échéances, derniers OT), cible « Route » dans « Nouveau plan », onglet « Préventif » d'un modèle de machine.

- **Gammes** : éditeur avec tâches réordonnables (durée, métier, intervenants, type de résultat), **kit de pièces**, outils, consignes de sécurité, compétences et habilitations requises ; révisions.
- **Plans PM** : cible (machine, composant, emplacement ou route), gamme, un ou plusieurs déclencheurs ; aperçu des **5 prochaines échéances** ; historique des OT générés.
- **Routes d'inspection** : liste ordonnée de machines, avec instructions par arrêt.
- **Prévisionnel 12 mois** : vue calendrier et vue tableau (un plan par ligne, 12 colonnes colorées : réalisé, en retard, à venir) ; taux de réalisation.

### 3.7 Planning et affectation — phase 2B

```text
┌ Backlog (23) ──────────┐┌ Semaine 46 · 9–15 nov. 2026   [Jour|Semaine|Mois]  [Calendrier|Gantt] ┐
│ [Filtres ▾] [Métier ▾] ││                Lun 9      Mar 10     Mer 11     Jeu 12     Ven 13     │
│ ▮ OT-142 P2 Méca 3 h   ││ Équipe A (2×8, poste matin)                                          │
│ ▮ OT-150 P3 Élec 2 h   ││  K. Mansour   [OT-142 ███]  [OT-155 ████]                            │
│ ▮ OT-151 P1 Hydr. 6 h  ││  S. Gharbi    ☎ astreinte    [OT-150 ██]                             │
│ ⚠ 2 à réaffecter       ││  H. Jlassi    ░ congé ░░░░░░░░░░░░░                                 │
└────────────────────────┘└──────────────────────────────────────────────────────────────────────┘
┌ Charge / capacité par métier ── barres empilées (charge) et ligne (capacité), par semaine ───────┐
```

- Vue Gantt par technicien et par équipe : vue chronologique par ressource de FullCalendar Premium (usage non commercial).
- Glisser un OT sur une personne et un créneau l'affecte ; les contrôles s'exécutent avant l'enregistrement. Le chef d'équipe ne voit et ne modifie que le planning de son équipe.
- **Panneau des candidats** (affectation intelligente, SPEC 9.9) pour un OT et un créneau :

```text
┌ Candidats pour OT-2026-00151 · mar. 10/11 08:00–14:00 ───────────────────────┐
│ Requis : Hydraulique ≥ 3 · Habilitation B1V · Formé sur PR-400               │
│ ✔ A. Trabelsi   Hydr. 4 · B1V jusqu'au 03/2027 · formé  · charge 18 h/40   [Affecter]│
│ ✔ M. Khelifi    Hydr. 3 · B1V jusqu'au 11/2026 · formé  · charge 31 h/40   [Affecter]│
│ ─ Ne remplissent pas toutes les conditions ─                                  │
│ ✖ S. Gharbi     B1V expirée le 02/11                       (forçage impossible)│
│ ! H. Jlassi     non formé sur PR-400        [Forcer avec justification…]      │
└──────────────────────────────────────────────────────────────────────────────┘
```

- **Livré au lot 17 (E53)** : menu « Planning » ; Gantt jour/semaine et vues semaine/mois de FullCalendar 6.1.22 ; panneau des candidats ouvert depuis un OT du backlog ou une affectation à réaffecter (jour, début, durée) ; un manque d'exigence se force par un planificateur avec un motif ; graphique et tableau charge / capacité sur 4 semaines.
- Congés, jours fériés et astreintes visibles ; dépassement de capacité en rouge ; la liste « à réaffecter » regroupe les affectations touchées par une absence (règle 15).

### 3.8 Personnel — phase 1 (2B et 3 selon les onglets)

- **Liste du personnel** : photo, matricule, fonction, équipe, contrat, statut (actif, absent, inactif), badges d'habilitation ; filtre internes / externes.
- **Fiche personnel** : en-tête (photo, nom, matricule, fonction, service, responsable, équipe, contrat, statut) ; onglets :

| Onglet | Contenu | Phase |
|---|---|---|
| Général | Identité professionnelle, coordonnées professionnelles, compte utilisateur lié, métiers, coût standard applicable | 1 |
| Données sensibles | Contact d'urgence, aptitude médicale (statut et validité), taux individuels datés avec leur source : saisie, contrat ou ERP (administrateur seulement). Section repliée, avec la mention « Consultation journalisée » | 1 / 2B |
| Calendrier | Calendrier de travail et rotation, absences, heures supplémentaires, astreintes | 2B |
| Compétences | Niveaux par compétence comparés au niveau cible de la fonction ; machines sur lesquelles la personne est formée ou autorisée | 2B |
| Habilitations | Type, n°, organisme, obtention, expiration, justificatif ; badge d'état | 2B |
| Formations | Historique (intitulé, date, durée, organisme, coût, évaluation), formations prévues | 3 |
| EPI et sécurité | Dotations (type, taille, remise, renouvellement), accueils sécurité, incidents déclarés | 3 |
| Externe | Société, plan de prévention, période d'intervention, badge d'accès | 3 |
| Activité | OT, heures, feuilles de temps ; indicateurs individuels (responsable seulement) | 1 / 3 |

- **Organigramme** (1) : service maintenance en arbre (responsable, méthodes, chefs d'équipe, techniciens, magasiniers), cliquable, filtrable par site.
- **Équipes et régimes** (2B) : équipes par spécialité ; calendrier de rotation (journée, 2×8, 3×8) en vue mensuelle, avec le poste de chaque équipe chaque jour. **Livré au lot 13.1** : onglet « Équipes et régimes » du Personnel (`/teams/schedules`) : postes du site, calendriers (motif du cycle saisi jour par jour), « Affecter » à une équipe avec le jour 1 du cycle, vue du mois par calendrier ; onglet « Calendrier » de la fiche (postes, fériés, absences, heures sup. du mois, « Déclarer une absence », « Saisir des heures supplémentaires », « Approuver » / « Refuser », encart des OT à réaffecter) ; Administration › « Jours fériés » (année, ajout, « Pré-remplir les fêtes fixes ») ; statut « Absent » calculé ; badge « À réaffecter » sur la main d'œuvre de l'OT.
- **Astreintes** (2B) : planning tournant (génération à partir d'une liste ordonnée), contact de la personne d'astreinte en cours, mis en avant sur l'accueil. **Livré au lot 13.2** : onglet « Astreintes » du Personnel (`/on-call`) : encart « D'astreinte maintenant » par site (nom, téléphone en lien d'appel, fin du tour), planning du mois, « Générer un planning » (personnes cochées dans l'ordre des tours, premier jour, durée d'un tour, nombre de tours), suppression d'un tour ; astreinte dans le calendrier de la fiche ; widget d'accueil « Astreinte » ; message de la DI urgente (« La personne d'astreinte (…) a été prévenue », « L'équipe en poste a été prévenue », « Aucune astreinte n'est prévue : les responsables du site ont été prévenus »).
- **Matrice de polyvalence** (2B) — **livrée au lot 14.1** : onglet « Compétences » du Personnel (`/skills`), filtres équipe et métier, cellules colorées par niveau avec la cible « /3 », écart souligné, encart « Compétences critiques à risque », évaluation d'un clic ; fiche personnel › Compétences ; Paramètres du personnel › Compétences ; fiche machine › Intervenants formés :

```text
┌ Matrice de polyvalence · Équipe maintenance mécanique ─────────── [Cible : fonction ▾] ┐
│                 Hydraulique  Pneumatique  Soudure  Roulements  Variateurs*            │
│ A. Trabelsi        ████ 4       ███ 3      ██ 2     ████ 4      █ 1  ◻3               │
│ M. Khelifi         ███ 3        ██ 2 ◻3    ████ 4   ███ 3       — ◻2                  │
│ K. Mansour         ██ 2 ◻3      ███ 3      █ 1      ███ 3       — ◻2                  │
│ Couverture ≥ 3     2 / 3        2 / 3      1 / 3 ⚠  3 / 3       0 / 3 ⚠               │
└────────────────────────────────────────────────────────────────────────────────────────┘
  ◻n = niveau cible non atteint · * compétence critique · ⚠ une seule personne ou aucune
```

- **Habilitations à renouveler** (2B) : liste triée par expiration (habilitations, aptitudes, accueils sécurité), export pour les RH. **Livré au lot 14.2** : onglet « Habilitations » du Personnel (`/certifications`, sans export ni accueils sécurité : phase 3), onglet « Habilitations » de la fiche (liste, ajout, justificatifs, aptitude médicale à afficher), Paramètres du personnel › Habilitations (types, mode de contrôle), OT › Ressources › « Exigences de l'intervention » et fenêtre « Forcer l'affectation », widget « Habilitations à renouveler ».
**Livré au lot 24 (E79)** : Personnel › « Formations » (onglets « Plan {année} » : budget, engagé, reste, besoins couverts ou à planifier ; « Formations » : fiche avec inscription, « Déclarer réalisée », validation et effet de la règle 20) ; fiche › Compétences › « Formations suivies » ; menu « Feuilles de temps » (« Ma semaine » : pointages par jour, temps hors OT, poste, dépassement, soumission ; « À valider » : décision dans une fenêtre) ; Indicateurs › « Indicateurs d'équipe » ; fiche › Activité › « Indicateurs individuels » (responsable) ; menu « Mon espace » ; fiche › Données sensibles › « Données personnelles » (export, anonymisation) ; Administration › « Clés d'API » ; widgets « Formations à venir », « Feuilles de temps à valider ».
- **Plan de formation** (3) : besoins issus des écarts, formations planifiées, budget de l'année, suivi des participations ; une formation validée met à jour la compétence ou l'habilitation (règle 20).
- **Feuilles de temps** (3) : saisie hebdomadaire pré-remplie par les pointages ; validation par le chef d'équipe ; heures supplémentaires mises en évidence.
- **Indicateurs d'équipe** (3) : taux d'occupation, part préventif/correctif, temps réel par rapport au prévu.
**Livré au lot 23 (E78)** : fiche personnel › « EPI et sécurité » (dotations avec « Renouveler » et « Rendre », accueils sécurité, incidents où la personne est concernée) et « Externe » (sous-traitants : plan de prévention, période, badge, rappel de la règle 14) ; fiche tiers › « Intervenants » ; « Habilitations à renouveler » avec les accueils et « Exporter (Excel) » ; OT › Sécurité › « Incidents et presque-accidents » (déclarer, sans donnée médicale) ; menu « Incidents » (ouverts, analysés, clos ; analyse et clôture) ; accueil RH et HSE : « Habilitations à renouveler » (accueils compris), « EPI à renouveler ».
- **Mon espace** (3) : mes OT, mon planning et mes astreintes, mes heures, mes compétences, habilitations, formations et EPI.

### 3.9 Pièces et stock — phase 1 (catalogue) ; 2A (stock) ; 3 (analyses)

**Livré au lot 11.1 (E40).** Menu principal : **Classification des articles** (`/stock/classification` : matrice importance × régularité avec le nombre d'articles et la valeur consommée, un clic filtre la liste ; répartition par fréquence de mouvement ; liste : code, désignation, criticité, note /100, segment, politique proposée et choisie, fréquence de comptage, raison ; filtres classe, régularité, fréquence, « Politique à confirmer », recherche ; cases à cocher et « Confirmer les propositions » ; « Recalculer » ; lien « Pondération des critères » vers `/stock/classification/weights`, 15 comparaisons par paires avec les poids et la cohérence en direct). Fiche article, onglet Stock : section **Classification et politique** (segment, note, notes des six critères en barres, raison ; politique et fréquence de comptage choisies, « Enregistrer la politique » pour le magasinier).

**Livré au lot 11.3 (E42).** Fiche article : onglet **« Réapprovisionnement »** (par magasin : politique de l'article — renvoi vers l'onglet Stock, section « Classification et politique », pour la changer —, tableau des seuils appliqués et proposés : stock de sécurité, point de commande, niveau de recomplètement, stock max, Wilson ; modèle normal ou Poisson ; explication en clair ; date du calcul ; « Recalculer », « Appliquer », « Forcer mes valeurs » (formulaire contrôlé : point de commande ≥ stock de sécurité, max ≥ point de commande ; quantité commandée Wilson, fixe ou jusqu'au max ; période de revue) ; badge « Valeurs forcées » ; en juste-à-temps et à la demande, tableau des prochains besoins des OT : OT, besoin le, à acheter, à commander le, DA). Menu principal : **Propositions de réappro.** (`/stock/proposals` : groupes « Pièces vitales sous leur stock de sécurité » (urgent), « Point de commande », « Méthode calendaire », « Juste-à-temps », « À la demande » ; article, magasin, disponible, en commande, seuil, quantité proposée, date souhaitée, fournisseur principal, DA ouverte en lien ; cases et « Créer les DA » pour les lignes sans DA ouverte). Menu « Achats » : **Risques d'approvisionnement** (`/purchasing/supply-risks` : pièces vitales à source unique, pièces vitales sans fournisseur agréé, délais de plus de 60 jours ; lien vers la fiche article). Page Stock : colonne « Politique », badges « Sous le point de commande » et « Sous le stock de sécurité », filtres Politique et Seuils, lien vers les propositions.

**Retours du 2026-11-16.** Onglet « Réapprovisionnement » : bloc « Conditionnement » (fournisseur principal, conditionnement et minimum en unités d'achat et de sortie, quantité qu'une DA commanderait maintenant) et lien vers **Paramètres du réapprovisionnement** (`/stock/replenishment/settings`). Page **Classification des pièces de rechange** : tuiles de synthèse (pièces classées, classes A, B, C, à confirmer, politiques en vigueur ; un clic filtre la liste) puis onglets « Vue d'ensemble » (matrice, fréquences) et « Liste des pièces ». Fiche article › Fournisseurs et prix, classement et historique des commandes : le nom du fournisseur ouvre sa fiche. Tous les onglets **Historique** : frise par jour (pastille par action, heure et auteur, tableau Champ / Avant / Après avec des valeurs lisibles, filtre par action). Menu : une entrée **Personnel** ; Personnel, Organigramme et Équipes sont des onglets en tête de ces pages.

**Livré au lot 8 (E36)** : pages Stock (soldes, lots qui périment sous 30 jours, actions Entrée, Sortie, Transfert, Ajustement, Rebut avec un champ « Code scanné »), Mouvements (journal), Administration › Magasins (emplacements générés en grille, étiquettes) ; onglet « Stock » de la fiche article ; dans l'OT, « Sortir » et « Retour » des pièces stockées (Ressources).

- **Catalogue** : liste (code, désignation normalisée, famille, criticité, type, disponible total, alerte source unique) ; filtres par famille et attributs techniques.
- **Recherche par référence** : un champ unique accepte n'importe quelle référence (interne, OEM, constructeur, fournisseur) ; le résultat montre l'article, ses équivalents et les prix connus côte à côte :

```text
┌ Référence : « 6205-2RS » ───────────────────────────────────────────────────────┐
│ MEC-ROU-00042  Roulement à billes 6205-2RS 25x52x15         Dispo : 14 pce      │
│   Réf. constructeur Schuler 0815-4471     prix Schuler       186,000 TND        │
│   Réf. OEM SKF 6205-2RSH                  prix Distrib. A     21,500 TND  ★ -88 %│
│ Équivalent total : MEC-ROU-00057  FAG 6205-2RSR             prix Distrib. B 19,800│
└──────────────────────────────────────────────────────────────────────────────────┘
```

- **Fiche article** : onglets Général (codification, désignation normalisée et gabarit, unités d'achat et de sortie, classification, traçabilité, conditions de stockage) · Caractéristiques · Références et équivalences · Stock (physique, réservé, disponible, en commande, en réparation, par magasin et emplacement) · Réapprovisionnement · Fournisseurs et prix (conditions par fournisseur, courbe des prix) · Où utilisé · Mouvements · Lots et numéros de série · Documents (photo, plan, fiche technique).
- **Onglet Réapprovisionnement** : méthode (point de commande ou recomplètement périodique), valeurs actuelles et **valeurs proposées** avec le détail du calcul en clair (« consommation 0,8/j, σ = 0,6/j, délai 21 j, taux de service 99 % → z = 2,33 → SS = 2,33 × 0,6 × √21 ≈ 6,4 → 7 ; point de commande = 0,8 × 21 + 6,4 ≈ 24 »), modèle utilisé (normal ou Poisson), quantité de Wilson ; boutons « Appliquer » ou « Forcer mes valeurs ».
- **Magasins** : emplacements codifiés, impression des étiquettes d'emplacements et d'articles.
- **Mouvements** : formulaires de sortie (OT et machine, ou centre de coût, obligatoires — règle 7), retour, transfert, ajustement, rebut (motif) ; saisie par scan ; lot proposé par date de péremption.
- **Propositions de réapprovisionnement** : articles sous le point de commande ou le stock de sécurité, quantité proposée, fournisseur principal → « Créer les DA » (2A, règles 9 et 10).
- **Inventaires** (`/stock/counts`, lot 11.2) : lignes à compter par magasin et par classe d'importance ; liste (code, magasin, mode, statut, prévu le, lignes comptées / total, écart en valeur pour qui peut valider) ; « Lancer un inventaire » : magasin, date prévue, mode tournant (articles dus d'après leur fréquence), annuel (tout le magasin) ou à la demande (articles, famille, emplacement, classe, segments, FSN), aperçu du nombre de lignes avant la création. **Feuille de comptage** (`/stock/counts/{id}`, utilisable sur téléphone) : champ de scan (article, emplacement ou lot → la ligne remonte en tête et reçoit le focus), champ « Compté » enregistré à la sortie, « N / M comptées », « Terminer le comptage » ; pour le responsable : attendu, écart, valeur en TND, total, « Recompter », « Valider les écarts » (confirmation avec le total), « Annuler ». Onglet Stock de l'article : dernier et prochain comptage par magasin.
- **Rotables** (3) : liste des unités sérialisées par état (en stock, monté, déposé, en réparation, rebut) ; fiche d'unité avec frise de cycle de vie, historique de montage, réparations, heures cumulées. **Lot 20.1 (E74)** : fiche d'unité (`/stock/serial-units/{id}` : où elle est, usage cumulé et depuis réparation, garantie, journal, poses), onglet « Numéros de série » de l'article (unités, étiquettes, « Passer au suivi par n° de série »), saisie des n° dans les mouvements, la réception, l'inventaire et l'assistant de remplacement (unité posée, n° et destination de la pièce déposée), « Déclarer l'unité montée » dans « Poses et déposes » ; **Lot 20.2 (E75)** : page « Rotables » (`/stock/rotables`, menu Stock) : tuiles par état, liste des unités avec « Envoyer en réparation » ; onglet « Réparations » (en cours, en retard, closes ; « Retour », « Annuler ») ; section « Réparations » de la fiche d'unité ; colonne « En réparation » du stock de l'article ; widget « Réparations de rotables ».
- **Analyses** (3) : matrice ABC × criticité, rotation, stock dormant, taux de service et historique des ruptures, pièces obsolètes à revoir (règle 12), valeur du stock par famille, magasin et machine.

### 3.10 Achats et fournisseurs — phase 1 (fiche) ; 2A (achats) ; 3 (demandes de prix, évaluation)

**Livré au lot 9 (E37).** Menu « Achats » : **Demandes d'achat** (liste filtrable, « À approuver par moi », « Nouvelle demande » : lignes article ou désignation libre, quantité, prix estimé, magasin ; fiche : lignes, frise des niveaux avec la décision, qui, quand et le commentaire, boutons selon l'état et les droits : Modifier, Soumettre, Approuver, Rejeter avec motif, Repasser en brouillon, Annuler ; lien vers l'OT d'origine ; pièces jointes, historique) ; **Bons de commande** (liste ; « Créer le BC » depuis les lignes approuvées cochées, fournisseur principal proposé ; fiche : en-tête modifiable en brouillon dont le taux de change, lignes modifiables, totaux HT / TVA / TTC, « Envoyer au fournisseur » qui affiche les destinataires, « Bon de commande (PDF) », « Annuler » avec motif, « Clôturer ») ; **Contrats** (liste filtrable, badge « Échéance proche », fiche en dialogue avec machines couvertes et pièces jointes). Fiche article : onglet « Fournisseurs et prix » (principal en tête, courbe des prix et le même historique en tableau). Fiche tiers : onglets « Articles et prix » et « Contrats ». OT, onglet Ressources : « Demander l'achat » (pièce non stockée ou en rupture), puis le code et le statut de la DA liée. Le reste de cette section (suivi des commandes, réception, non-conformités, demandes de prix, classement) : lot 10 et phase 3.

**Livré au lot 10.1 (E38).** Fiche BC envoyée : bandeau d'accusé de réception (« Accusé de réception », « Relancer maintenant »), tableau « Suivi des lignes » (date promise et première promesse, arrivée prévue, statut, « En retard de N j », « À risque », prochaine relance, « Reporter » avec motif), « Expéditions » (annoncer, mettre à jour, annuler, lien de suivi), « Réceptions » (« Réceptionner » : reçu, accepté, refusé avec type et description, lot et péremption, prix du BC et coût en TND, total en TND ; détail d'une réception, « Déclarer une non-conformité »), « Journal de suivi » (« Noter un échange »), coûts et totaux en TND pour un BC en devise. Menu Achats : « Suivi des commandes » (tous fournisseurs, filtres, à risque et en retard d'abord) et « Non-conformités » (fiche : réclamation, retour, clôture avec résolution, photos, historique). Menu principal : « Réceptions » (espace du magasinier : « À réceptionner », « Réceptions faites » avec leur valeur en TND). Fiche tiers : onglet « Suivi des commandes ». OT : colonne « Approvisionnement » des pièces et bandeau « Pièces attendues » sur un OT en attente de pièces. Qualité et classement des fournisseurs : lot 10.2.

**Livré au lot 10.2 (E39).** Fiche BC : carte « Qualité de la commande ». Fiche tiers : onglet « Évaluation » (période, tuiles, évolution mensuelle en courbe et en tableau, rang global). Fiche article : onglet « Historique des commandes » (synthèse par fournisseur, lignes avec prix en devise et coût en TND, à temps ou en retard) et section « Classement des fournisseurs » en tête de « Fournisseurs et prix » (note /100, badges « Principal », « Sans historique », « Estimé », « Nommer principal »). Menu Achats : « Classement des fournisseurs » (par article avec le filtre « Principal ≠ meilleur », global) ; page « Pondération des critères » (comparaisons par paires, poids et cohérence en direct).

**Livré au lot 21 (E76).** Menu Achats : **« Demandes de prix »** (liste : en cours, brouillons, closes ; « Nouvelle demande de prix » : site, lignes de DA approuvées libres ou articles du catalogue, date limite de réponse, notes) ; fiche : lignes, fournisseurs consultés (ajoutés sur la fiche depuis les suggestions — conditions d'achat des articles et rang du classement — ou n'importe quel tiers non bloqué ; *en évaluation* acceptés avec un badge ; PDF, envoyer ou relancer, saisir l'offre, décliner), onglet **Comparaison** (maquette ci-dessous : prix en devise et en TND, délai, meilleur prix, « non coté », total « ≥ » d'une offre partielle, « taux manquant », validité, note et rang, « Retenir » par fournisseur sur les lignes cotées non attribuées), documents et commentaires. « Demander des prix » à côté de « Créer le BC » ; fiche BC : « Issue de DP-… » ; ligne de DA : « En demande de prix DP-… » ; page Risques : « Demande de prix » sur une pièce à source unique ; accueil de l'acheteur : « Demandes de prix en cours ».

- **Fiche fournisseur** : en-tête (raison sociale, types, pays, local/import, statut) ; onglets Général (coordonnées, identifiant fiscal, conditions commerciales, délais fabrication + transport + dédouanement) · Contacts (rôle : commercial, technique, SAV) · Articles et prix (2A) · Machines (constructeur, SAV, prestataire) · **Suivi des commandes** (2A, détaillé ci-dessous) · Contrats (2A) · Évaluation (3 : indicateurs, note, rang, évolution) · Intervenants (3 : personnel externe rattaché) · Documents (catalogues, contrats, certificats).
- **DA** (2A) : liste et fiche avec frise d'approbation ; origine visible (manuelle, réappro, stock de sécurité, OT) ; DA urgente mise en avant.
- **Demande de prix** (3) : sélection des articles (depuis des DA ou directement) et des fournisseurs consultés (agréés seulement), envoi ; saisie des offres reçues ; **tableau comparatif** :

```text
┌ DP-2026-00018 · Comparaison des offres ──────────────────────────────────────────┐
│                           Distrib. A        Distrib. B        Schuler (OEM)       │
│ Roulement 6205-2RS ×20    21,500 / 5 j      19,800 / 12 j     186,000 / 30 j      │
│ Joint vérin Ø80 ×4        64,000 / 5 j      — non coté —      92,000 / 30 j       │
│ Frais de port             15,000            gratuit > 500     120,000             │
│ Total converti TND        701,000           ≥ 396,000 (part.) 4 208,000           │
│ Paiement / incoterm       60 j / DAP        30 j / EXW        90 j / CIP          │
│ Note fournisseur          82 · rang 2       74 · rang 4       91 · rang 1         │
│                           [Retenir]         [Retenir]         [Retenir]           │
└──────────────────────────────────────────────────────────────────────────────────┘
```

- **Onglet « Suivi des commandes » de la fiche fournisseur** (2A) :

```text
┌ Distrib. A · Suivi des commandes ─────────────────────────── 12 derniers mois ┐
│ Ouvertes : 6 BC · 18 420 TND   En retard : 3 lignes   À risque : 2 lignes     │
│ À l'heure : 81 %   Retard moyen : 4,2 j   Confirmation < 2 j : 92 %   Reports : 0,4/ligne│
├───────────────────────────────────────────────────────────────────────────────┤
│ [Toutes ▾] [En retard] [À risque] [Attente confirmation] [En transit]  🔍     │
│ BC / ligne       Article                  Qté   Promis   Prévu   Suivi      Retard│
│ BC-0311 / 1      Joint vérin Ø80          4     04/11    —       ● Confirmée  +3 j │
│                  ↳ OT-2026-00142 en attente de pièces (P2, PR-400)              │
│ BC-0311 / 2      Roulement 6205-2RS       20    12/11    10/11   ● Expédiée   —   │
│ BC-0318 / 1      Vérin ISO 15552 Ø63      2     —        —       ○ Attente AR —   │
│ BC-0322 / 1      Variateur 7,5 kW         1     20/11    26/11   ● En douane  ⚠ risque│
├───────────────────────────────────────────────────────────────────────────────┤
│ Journal (BC-0311)  05/11 Relance auto e-mail (M. Ben Ali) · 04/11 Report 01/11 → 04/11 │
│                    « rupture usine » · 28/10 Accusé de réception AR-55821      │
│ [Enregistrer l'AR] [Reporter une date] [Ajouter une expédition] [Relancer] [Noter un appel]│
└───────────────────────────────────────────────────────────────────────────────┘
```

  - **Indicateurs** en tête : commandes ouvertes (nombre et montant), lignes en retard et à risque, taux de livraison à l'heure, retard moyen, taux de confirmation, reports par ligne.
  - **Lignes ouvertes**, triées par urgence (en retard, puis à risque, puis par date prévue) : date promise, arrivée prévue, statut de suivi, retard ; sous chaque ligne, les OT qui attendent la pièce.
  - **Journal de suivi** de la commande sélectionnée : envoi, accusé de réception, relances (automatiques ou manuelles), reports avec leur motif, expéditions, douane, réceptions.
  - **Actions** : enregistrer l'accusé de réception et les dates promises, reporter une date (motif obligatoire), ajouter une expédition (transporteur, n° et lien de suivi, transitaire, douane, arrivée prévue), relancer maintenant, noter un appel, ouvrir la réception.
  - **Historique** : commandes clôturées et leur ponctualité, pour voir l'évolution du fournisseur.
- **Suivi des commandes, tous fournisseurs** (2A) : la même vue dans le module Achats, filtrable par fournisseur, acheteur, statut de suivi, retard et risque. C'est l'écran de travail quotidien de l'acheteur ; le magasinier y voit les arrivées attendues.
- **Fiche BC** (2A) : lignes, dates promises, frise de suivi par ligne, progression des réceptions, PDF.
- **Réception** (2A) : quantités reçues par ligne, acceptées et refusées, lots, numéros de série, emplacement ; une non-conformité ouvre la réclamation.
- **Non-conformités** (2A) : type, quantité, photos, réclamation, retour fournisseur, résolution.
- **Classement des fournisseurs** (3) : tableau des indicateurs et note pondérée, évolution mensuelle.
- **Risques d'approvisionnement** (3) : pièces vitales à source unique (règle 11), fournisseurs bloqués ou en évaluation sur des pièces vitales, délais d'import longs ; actions proposées (lancer une demande de prix, valider un équivalent).
- **Contrats et garanties** (2A) : frise des échéances, machines couvertes, alerte de préavis.

### 3.11 Fiabilité — phase 3 (Weibull en phase 4)

- **AMDEC** : éditeur en grille (fonction, mode, effet, cause, détection, G, F, D, C coloré, action, responsable, échéance, G'/F'/D'/C') ; AMDEC de machine, de composant ou générique d'un type ; « Créer un plan préventif » sur une ligne.
- **Analyses** : Pareto (machine, mode de défaillance, coût) ; MTBF, MTTR, disponibilité avec tendance ; **MTBF par type de composant** toutes machines confondues ; top 10 des machines critiques.
- **Weibull** (4) : graphique de probabilité, β et η, interprétation en clair, intervalle recommandé.

**Livré au lot 22 (E77).** Menu **« Fiabilité (AMDEC) »** : liste (en cours, brouillons, validées, archivées, génériques ; « avec des actions en retard ») et fiche (éditeur en grille, C coloré selon les seuils, suivi des actions, « Créer un plan préventif », « Valider », « Nouvelle révision », « Exporter (Excel) », documents, commentaires, historique) ; Administration › **« Grille AMDEC »** ; onglet **AMDEC** des fiches machine (AMDEC de la machine et de ses composants) et composant (avec « Modes de défaillance ») ; page **Indicateurs** : Pareto au choix (mode, machine, coût), MTBF par type de composant, top 10 triable (pannes, arrêt, coût) avec criticité et C max AMDEC.

**Livré au lot 29.2 (E85)** : module « Fiabilité et sécurité », page **« Loi de Weibull »** (`/reliability/weibull`, `?asset=` ou `?assetClass=`) : une machine ou un type de machine (et son site), période (5 ans par défaut), méthode, fiabilité cible, « Calculer » (droit de calcul) ; résultat : β, η, R², nombres de temps et de suspensions, « peu de données » sous 10, interprétation en clair (jeunesse, aléatoire, usure), intervalle recommandé en heures de fonctionnement et en jours (usure seulement), MTBF de la loi et observé, **papier de Weibull** (points et droite, axe logarithmique) et **courbe R(t)** (cible et intervalle) ; analyses précédentes (clic → affichage ; venue d'une fiche, celle de la machine d'abord) ; onglet Santé de la fiche machine : carte **« Fiabilité (Weibull) »** (dernière analyse de la machine, sinon de son type ; « Analyser »), masquée sans le droit (HSE).

### 3.12 Surveillance et santé — phase 4

Points de mesure, saisie des relevés (grille de tournée, CSV), courbes avec bandes d'alerte et d'alarme, alertes, matrice Santé × Criticité, onglet santé de la fiche machine (score, composantes, anomalies, RUL).

**Livré au lot 27 (E82)** : fiche machine, onglet **« Surveillance »** (points avec dernière valeur et état coloré, courbe 7, 30, 90 ou 365 jours avec moyenne, minimum, maximum et lignes de seuils, « Saisir un relevé », « Nouveau point » / « Modifier ») ; menu **« Surveillance »** : onglets **Alertes** (ouvertes — alarmes d'abord —, acquittées, closes ; « Acquitter », « Clore » avec ce qui a été fait ; DI liée), **Tournée** (site, une valeur par point, « Enregistrer la tournée »), **Import CSV** (rapport par ligne) ; modèle de machine, onglet **« Points de mesure »** ; plan préventif : déclencheur **« Condition (alerte de mesure) »** (point, niveau) ; Administration › Clés d'API : portée « Relevés des capteurs » ; accueil : **« Alertes ouvertes »** (responsable maintenance, méthodes, chef d'équipe). Prédictif (anomalies, RUL) : lot 29.

**Livré au lot 28 (E83)** : fiche machine, onglet **« Santé »** (machine, avec la lecture des points de mesure : score dans un disque coloré — 0–39 rouge « À traiter », 40–69 ambre « À surveiller », 70–100 vert « Bon état » —, plafond expliqué, « Poids recalculés » si une composante manque, quatre cartes Mesures, Pannes, Backlog, Usure avec note, poids et explication, tendance sur 6 mois avec les bandes et le score d'il y a 30 jours) ; l'onglet « Surveillance » devient un onglet à part entière (il était imbriqué dans « Paramètres et recettes ») ; menu **« Santé des machines »** (`/health`, site de la barre du haut) : matrice 3 × 3 criticité × bande avec les nombres, cases prioritaires encadrées, clic sur une case → machines triées par score (code menant à l'onglet Santé, site, score d'il y a 30 jours → score) ; plan d'usine : **« Santé : 39 · À traiter »** coloré dans la fiche résumée, lien vers l'onglet ; accueil : **« Santé des machines »** (machines A et B à traiter ou à surveiller ; ligne → onglet Santé, « Voir tout » → matrice).

**Livré au lot 29.1 (E85)** : onglet « Santé », section **« Prédictif »** sous la tendance : résumé (« 1 point en anomalie · seuil d'alarme dans ≈ 27 j (TEMP-1) »), calculé le …, « Recalculer » (responsable maintenance, méthodes) ; tableau des points (code, composant le cas échéant ; anomalie « depuis le … » avec les jours anormaux sur 7, normal, données insuffisantes, pas encore calculé ; durée de vie résiduelle « ≈ 27 j (19 – 43 j) », « au-delà d'un an », « Seuil d'alarme atteint », stable, pas de seuil) ; graphique du point choisi sur 60 jours (moyenne du jour, jours anormaux en violet, tendance prolongée en tirets jusqu'au seuil d'alarme, axe du temps réel) ; le score ne change pas ; accueil : widget **« Prédictif »** (machines en anomalie ou à moins de 30 jours du seuil ; ligne → onglet Santé).

### 3.13 KPI et rapports — phase 3 (base en phase 1)

- **Phase 1 (lot 7.1, E34)** : page « Indicateurs » : filtres site, période (préréglages ou dates libres), ligne ou machine, gardés dans l'adresse ; cartes MTBF, MTTR, disponibilité, défaillances, perte de production, coût total, délai de prise en charge des DI ; coûts par mois (histogramme et tableau) ; machines les plus en panne ; coûts par ligne, puis par machine d'une ligne (règle 3).

- **Tableau KPI** : filtres site, période, emplacement, machine ; cartes et graphiques pour chaque indicateur de [02 § 18](02-modele-de-donnees.md#18-définitions-des-kpi), dont coût des arrêts, taux de service du magasin, livraisons fournisseurs à temps et indicateurs d'équipe.
- **Rapports** : catalogue → paramètres → export PDF ou Excel en tâche de fond, avec notification.

**Livré au lot 25 (E80)** : menu **« Rapports »** (cartes du catalogue avec paramètres et format, « Mes rapports » avec état et « Télécharger ») ; page Indicateurs : bloc « Préventif, backlog, stock et fournisseurs » ; Stock › **« Analyses »** ; menu **« Carte des sites »** ; plan d'usine : sélecteur **« Carte de chaleur »** (pannes ou coûts).

### 3.14 Administration — phase 1

Sites (avec coordonnées GPS) · Utilisateurs et rôles par site · Rôles (matrice de permissions) · Listes de valeurs · Unités · Centres de coût · Numérotation (dont la codification des articles par sous-famille) · Workflow OT · Familles de machines et types de composants (attributs) · Familles d'articles (attributs, gabarits de désignation) · Grilles (criticité ; AMDEC en 3) · Seuils d'approbation (2A) · Paramètres de l'organisation (devise, fuseau, contrôle des habilitations, seuil de fin de vie, taux de service par criticité, poids de l'évaluation fournisseurs, relances) · Coûts horaires standard par métier et catégorie (saisie par le responsable maintenance, historique, source) · Imports (machines, composants, emplacements, articles, nomenclatures, fournisseurs, personnel, coûts horaires issus des contrats ou de l'ERP) · Clés d'API des intégrations (ERP en phase 3, capteurs en phase 4) · Journal d'audit · Journal des accès aux données personnelles.

## 4. Application mobile technicien

Le même code React, avec un ensemble de routes `/terrain` optimisé pour le tactile. Écrans responsives en phase 1 ; installable et hors-ligne en phase 3.

```text
┌──────────────────────────┐
│ Mes OT · jeu. 7 nov.  ⟳2 │   ⟳2 = 2 opérations en attente de synchro
├──────────────────────────┤
│ ● P1  OT-2026-00151      │
│ Presse PR-400            │
│ Bât. B · Emboutissage    │
│ 08:00–10:00   [⌖ Plan]   │
├──────────────────────────┤
│ ● P2  OT-2026-00142      │
│ Convoyeur CNV-12         │
│ ◉ En cours · 01:12:40    │
├──────────────────────────┤
├────────┬────────┬────────┬────────┤
│ Mes OT │ Scanner│ + DI   │ Synchro│
└────────┴────────┴────────┴────────┘
```

- **Mes OT du jour** : cartes triées par créneau et priorité ; bouton « Plan » qui montre la machine sur le plan du bâtiment (disponible hors-ligne).
- **Fiche OT terrain** : grand bouton chronomètre, puis les sections dans l'ordre de l'intervention : Sécurité (LOTO d'abord, points de consignation sur le plan) → Tâches → Pièces (scan de l'article ou de l'emplacement, sortie imputée à l'OT) → Remplacement de composant → Photos avant/après → Clôture (codes, rapport, signature).
- **Scanner** : QR d'une machine → fiche allégée (infos, OT ouverts, historique, pièces de rechange et stock) avec « Nouvelle DI » et « Démarrer un OT » ; code d'un article ou d'un emplacement → stock et sortie ; inventaire par scan.
- **Nouvelle DI** : les 3 champs, avec l'appareil photo.
- **Espace personnel** : planning, astreintes, heures, compétences, habilitations, formations, EPI (SPEC 15).
- **Synchro** : opérations en attente, dernière synchro, conflits à résoudre avec le détail des champs.
- Bandeau permanent « Hors-ligne : vos saisies seront envoyées au retour du réseau ».

**Livré au lot 26 (E81)** — `/terrain` (menu « Application terrain ») : barre du bas Mes OT · Scanner · + DI · Synchro (nombre en attente) ; Mes OT (en cours, du jour et en retard, à venir 7 jours, terminés ; DI en attente d'envoi) ; fiche OT terrain (chronomètre, « Démarrer l'intervention » bloqué tant que la consignation n'est pas faite, Sécurité, Tâches, Pièces avec « Ajouter une pièce » du stock du site, Photos avant/après, Clôture avec codes, « Terminer l'intervention », signature) ; Scanner (fiche allégée, « Nouvelle DI ») ; Nouvelle DI avec photos ; Synchro (dernière synchro, « Synchroniser maintenant », conflits avec « Votre saisie » / « Sur le serveur », stock insuffisant, refus). Remplacement de composant, retours et pièces sérialisées : lien vers la fiche complète (en ligne). Bouton « Plan » et espace personnel : en ligne.
