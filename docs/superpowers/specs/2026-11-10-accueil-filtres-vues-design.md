# Accueil : filtre de chaque indicateur et vues enregistrées — conception

> Demande de l'utilisateur du 2026-11-10, maquettes validées (« oui c'est ça, le faire dans mon GMAO »). Évolution de l'accueil livré au lot 7.2 (E35), faite avant le lot 11.2. Écart proposé : **E43**.

## Intention

Aujourd'hui, chaque carte de l'accueil calcule sur un périmètre fixe : tous les sites que l'utilisateur peut lire, et une période figée (mois en cours, mois précédent ou 12 derniers mois selon la carte). L'utilisateur veut **cibler** : voir un indicateur sur la partie qui l'intéresse (un site, une famille de machines, quelques machines, une période), **comme on filtre une colonne dans Excel**, que le **titre et le nom des valeurs suivent ce choix**, et **enregistrer la vue entière** de l'accueil (les filtres de toutes les cartes), pas un indicateur isolé.

## Objectifs

- Un bouton **« ▼ Filtre »** à côté de « Voir tout » sur chaque carte d'indicateur.
- Un clic ouvre une **petite fenêtre carrée** sous le bouton (maquette « filtre-fenetre », validée) :
  - en haut, un **onglet par champ** (ex. Site · Famille · Machine · Période) ;
  - au milieu, la **liste des valeurs possibles à cocher** du champ choisi, avec une recherche et « (Tout sélectionner) » ;
  - en bas, un résumé **« Choisi : Sfax · Presses · 3 derniers mois »** (tous onglets confondus), puis **« Effacer »** et **« Confirmer »** ;
  - **rien n'est recalculé avant « Confirmer »** ; « Effacer » revient au périmètre par défaut de la carte.
- Après « Confirmer », la carte affiche le **nouvel indicateur** ; le bouton montre le nombre de champs filtrés (« ▼ Filtre (3) »).
- **Le titre suit le filtre** : « Indicateurs — Sfax · Presses · 3 derniers mois » ; **le nom de chaque valeur suit la période** : « MTBF (3 mois) » au lieu de « MTBF du mois ».
- **Chaque carte a son propre filtre** (une carte sur Sfax et 3 mois, une autre sur Sousse et le mois précédent).
- **« Enregistrer la vue »** garde toute la page : les filtres de toutes les cartes, avec l'ordre et les cartes masquées (déjà enregistrés aujourd'hui par la disposition du lot 7.2).

## Non-objectifs

- Filtrer les cartes personnelles (« Mes OT », « Mon temps », « OT de mon équipe », « Mes demandes ») : elles portent déjà sur la personne.
- Ajouter de nouvelles cartes ou de nouveaux indicateurs.
- Construire des tableaux croisés ou des graphiques libres (c'est la page « Indicateurs » et la phase 3).

## Anti-objectifs (échec même si « ça marche »)

- Un filtre qui **élargit** les droits : on ne voit jamais un site que l'on ne peut pas lire, même en trafiquant l'adresse.
- Un titre ou des libellés qui **ne correspondent pas** au calcul affiché (le titre dit « 3 mois », le chiffre est celui du mois).
- Une fenêtre qui recalcule à chaque case cochée (lent et déroutant) : on confirme d'abord.
- Perdre la disposition actuelle d'un utilisateur (ordre, cartes masquées) au passage à cette version.

## Contraintes

- Architecture existante : registre `apps/analytics/widgets.py` (`Widget`, `ROLE_DEFAULTS`), `DashboardLayout` par utilisateur (`widgets: [{code, visible}]`), API `/dashboard/`, `/dashboard/layout/`, `/dashboard/widgets/{code}/` ; périmètre des calculs `apps/analytics/services/scope.py` (`Scope` : sites, période, une machine ou un emplacement — à étendre à plusieurs machines et familles).
- Droits : les valeurs proposées et acceptées sont limitées aux sites lisibles (`READ_WO`) ; toute valeur hors périmètre est refusée (400) ou ignorée — jamais servie.
- Conventions du projet : services seuls à écrire, i18n FR/EN, tests backend (pytest) et frontend (Vitest + MSW), schéma OpenAPI sans avertissement, `docker compose restart backend worker beat`, aucun commit.

## Ce qui est décidé

### Cartes et champs

Toutes les cartes partagées ont le filtre, chiffres et listes (réponse de l'utilisateur) ; les champs de chaque carte sont un choix de Claude.

| Carte | Site | Famille de machines | Machine | Période |
|---|---|---|---|---|
| Indicateurs du site (disponibilité, MTBF, MTTR, perte de production) | ✓ | ✓ | ✓ | ✓ (défaut : mois en cours + 12 mois, comme aujourd'hui) |
| Coûts du mois | ✓ | ✓ | ✓ | ✓ (défaut : mois en cours, comparé au mois précédent) |
| Machines les plus en panne | ✓ | ✓ | — | ✓ (défaut : 12 mois) |
| OT ouverts par statut | ✓ | ✓ | ✓ | — (état présent) |
| Backlog | ✓ | ✓ | ✓ | — |
| OT en retard · OT sans intervenant · Approbations en attente | ✓ | ✓ | ✓ | — |
| DI à trier · Machines arrêtées | ✓ | ✓ | ✓ | — |
| Pièces à préparer | ✓ | — | ✓ | — |

- **Site, Famille, Machine** : cases à cocher, plusieurs valeurs ; la liste des machines ne montre que celles des sites et familles cochés.
- **Période** : un seul choix — mois en cours, mois précédent, 3 derniers mois, 12 derniers mois, année en cours, dates choisies (du … au …).
- Quand une période est choisie, les cartes qui comparaient deux périodes (« du mois » et « sur 12 mois », « du mois » et « du mois précédent ») affichent la **période choisie et la période précédente de même durée** (ex. 3 derniers mois et les 3 mois d'avant). *(Choix de Claude.)*

### Titre et libellés

- Titre = nom court de la carte + « — » + valeurs choisies, séparées par « · », dans l'ordre Site, Famille, Machine, Période. Plus de deux valeurs cochées dans un champ : « 3 familles », « 5 machines ». Rien de choisi : le titre d'aujourd'hui.
- Libellés des valeurs : la période remplace « du mois » / « sur 12 mois » (« MTBF (3 mois) », « Total (année en cours) », « Total (période précédente) »).
- Titre et libellés sont **calculés par le serveur** avec la valeur, pour qu'ils ne puissent pas diverger du calcul.

### Enregistrement

- Les filtres confirmés s'appliquent tout de suite ; tant qu'ils ne sont pas enregistrés, un repère **« Vue modifiée — non enregistrée »** s'affiche en haut de l'accueil avec **« Enregistrer la vue »** et « Annuler les changements ». Recharger la page sans enregistrer revient à la vue enregistrée. *(Choix de Claude.)*
- **Plusieurs vues nommées** (réponse de l'utilisateur) : en haut de l'accueil, une liste **« Vue : … »** pour basculer, **« Enregistrer la vue »** (écrase la vue choisie), **« Enregistrer sous… »** (nouveau nom), renommer et supprimer une vue. Une vue garde l'ordre des cartes, les cartes masquées et les filtres de chaque carte.
- La **« Vue par défaut »** (celle du rôle, lot 7.2) reste toujours disponible et ne se supprime pas ; la dernière vue choisie est rouverte à la connexion suivante. *(Choix de Claude.)*
- Les vues ne sont pas partagées entre utilisateurs (non demandé).
- Les vues sont **propres à chaque utilisateur**, comme la disposition actuelle. *(Choix de Claude.)*

### « Voir tout »

- Garde son lien actuel ; quand la page cible sait filtrer (liste des OT, page Indicateurs), le lien porte le même site, la même machine et la même période. *(Choix de Claude ; au constructeur de recenser les pages qui le permettent.)*

## Laissé au constructeur

- Forme exacte du stockage des filtres (dans `DashboardLayout.widgets[]` et, s'il y a des vues nommées, un modèle de vue par utilisateur), migration qui conserve les dispositions existantes.
- Forme de l'API (paramètres de `/dashboard/widgets/{code}/`, point d'accès des valeurs possibles d'un champ), extension de `Scope` (plusieurs machines, familles), noms des composants React.
- Accessibilité de la fenêtre (focus, Échap, clavier) selon les composants Radix déjà utilisés.
