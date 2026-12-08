# Bloc 6 (suite) « Planning en 3 onglets, déplacements contrôlés, filtres sur mesure » — conception

Demandé le 2026-11-18 après le plan 6.1. La page Planning est encombrée et peu belle. Les boutons « Tout replier / Tout déplier » et les filtres ne servent pas. Les courbes de charge ne permettent pas de faire une synthèse rapide. On peut déplacer un OT préventif hors de sa semaine d'échéance, ou d'une équipe à une autre, sans aucune confirmation : « avec ce diagramme tout va être faux et la méthode sera incorrecte ». L'onglet « Gamme de maintenance » de la machine doit montrer, colonne par colonne : échéancier, gamme, actions, pièces de rechange, métiers, outillage et marge avant échéance. Cette marge sert à la maintenance opportuniste : la machine est déjà en panne, on fait le préventif avec le correctif.

Maquettes vues dans le navigateur : `.superpowers/brainstorm/57900-1795028636/content/planning-layout.html`, `planning-filters.html` et `planning-filters-v2.html`.

## Choix de l'utilisateur (2026-11-18)

1. **Pas de marge après échéance** (« supprimer la partie après »). La marge avant échéance reste la fenêtre opportuniste du bloc 3.2.
2. **Préventif hors de sa semaine d'échéance (option A)** : le déplacement reste libre dans la semaine de l'échéance (lundi → dimanche). En dehors, une fiche de confirmation s'ouvre avec un motif obligatoire. L'ancrage ne bouge pas, et le déplacement est tracé dans l'historique de l'OT.
3. **Changement d'équipe** : une fiche de confirmation s'ouvre (motif facultatif). Si les deux cas se cumulent, une seule fiche les montre tous les deux. Le contenu de la fiche a été validé (« ok »).
4. **Page Planning en 3 onglets** : Gantt · Charge et capacité · Backlog (maquette B).
5. **Filtres** : « plus de flexibilité ; la capacité de filtrer selon mes besoins ». Il faut des filtres rapides, des pastilles par champ, une recherche intelligente et un **filtre personnalisé** (champ, condition, valeur ; ET / OU ; groupes ; aperçu ; enregistré, épinglé, partagé, par défaut). Validé (« oui »).
6. **Le filtre s'applique partout**, et tout est développé d'un bloc, sans validation intermédiaire (« développe tout puis reviens après tout le développement »).

## Mes choix (à vérifier au retour)

1. Seuls le **planificateur et le responsable maintenance** (droit de planifier ou de modifier les OT du site) confirment un préventif hors de sa semaine. Le chef d'équipe reçoit un refus : « à faire confirmer par le planificateur ».
2. La règle s'applique aussi au **premier dépôt depuis le backlog**, puisque déposer hors de la semaine fausse la méthode tout autant.
3. La semaine d'échéance est la **semaine ISO** (lundi → dimanche) de `pm_due_date`, dans le fuseau du site.
4. **Changement d'équipe** : on compare l'équipe de la personne d'avant (ou, au premier dépôt, l'équipe de l'OT) à celle de la nouvelle personne. Après confirmation, l'équipe de l'OT devient la nouvelle si tous ses créneaux planifiés sont tenus par des membres de cette équipe. Sinon, elle ne change pas.
5. « Partout » couvre les **listes** : OT, DI (tri), machines, articles, personnel, ainsi que le **Planning**. Les cartes de l'accueil gardent leur filtre site / famille / machine / période, déjà validé (E43), car un arbre de conditions n'a pas de sens sur un indicateur agrégé.
6. Listes : le filtre est appliqué **par le serveur** (paramètre `where`), pour couvrir toutes les pages de résultats. Planning : il est appliqué **dans le navigateur**, sur les données déjà chargées pour la période, avec le même format d'arbre, car les champs de charge (heures libres, surcharge) y sont calculés.
7. Les filtres existants des listes restent en place et se combinent par ET avec le filtre personnalisé.
8. Le filtre courant est inscrit dans l'adresse de la page (`?f=…`), ce qui donne un lien partageable.

## A. Déplacements contrôlés (plan 6.2, écart E61)

**Service** `planning.schedule(..., confirm=None)` :
- `move_checks(work_order, employee, start, assignment)` renvoie :
  - `out_of_week` : seulement si l'OT a `pm_plan` et `pm_due_date`, et si le jour local de `start` est hors de [lundi, dimanche] de la semaine de `pm_due_date`. Contenu : `{due_date, week_start, week_end, week_number, placed_on, gap_days}`.
  - `team_change` : seulement si l'équipe d'avant existe et diffère de `employee.team`. Contenu : `{from_team, from_team_name, to_team, to_team_name, from_employee_name, to_employee_name}`.
  - `load` : charge et capacité de la nouvelle personne ce jour-là, avant et après (`{day, before, after, capacity}`).
- Si `out_of_week` ou `team_change` sont présents et que `confirm` est absent, l'API répond **409** `{detail, confirmation: {out_of_week, team_change, load, reason_required}}`.
- Avec `confirm = {reason}` : hors semaine, le motif est obligatoire (400 sinon) et il faut le droit du planificateur (403 sinon). Un changement d'équipe seul accepte un motif vide.
- À l'enregistrement, chaque déplacement confirmé crée une ligne `WorkOrderScheduleChange` : OT, affectation, personnes d'avant et d'après, équipes, créneaux d'avant et d'après, `out_of_week`, `team_changed`, échéance, motif, auteur et date. La ligne est immuable.
- L'équipe de l'OT est mise à jour selon le choix 4.
- La règle 13 (forçage motivé) est inchangée. Elle s'enchaîne après la confirmation, qui est renvoyée avec le forçage.

**API** :
- `POST /planning/schedule/` et `PATCH /planning/schedule/{id}/` acceptent `confirm_reason` (chaîne, `null` = non confirmé) et `confirmed` (booléen).
- `GET /work-orders/{id}/schedule-changes/` renvoie la liste des déplacements de l'OT.

**Écran** :
- Fiche « Confirmer le déplacement » conforme à la maquette validée. Annuler remet l'OT en place, Confirmer enregistre.
- Le dépôt depuis le backlog et le choix d'un candidat passent par la même fiche.
- Onglet « Historique » de l'OT : nouvelle section « Déplacements dans le planning ».

## B. Onglet « Gamme de maintenance » (plan 6.2)

- `machine_maintenance` renvoie aussi les **pièces de la gamme** : `parts: [{item_code, item_name, quantity, unit}]`.
- Il n'y a plus de lignes à déplier. L'écran devient **un tableau, une ligne par plan**, avec ces colonnes :
  1. **Échéancier** : prochaine échéance en gras (en rouge si dépassée), dernière réalisation, périodicité.
  2. **Gamme** : code et nom, cible.
  3. **Actions** : liste numérotée avec la durée.
  4. **Pièces de rechange** : code, désignation, quantité et unité.
  5. **Métiers** : chaque métier une fois, avec l'effectif maximal et le total d'heures.
  6. **Outillage** : chaque outil une fois.
  7. **Marge avant échéance** : saisie en ligne inchangée, avec l'aide « maintenance opportuniste : préventif fait pendant une panne ».
- Défilement horizontal sur petit écran.

## C. Filtres sur mesure (plan 6.3, écart E62)

### Format commun

Un filtre est un arbre : `{"op": "and"|"or", "rules": [règle | groupe]}`, et une règle s'écrit `{"field", "operator", "value"}`. La profondeur est limitée à 3 et le nombre de règles à 40.

Opérateurs par type de champ :

| Type | Opérateurs |
| --- | --- |
| `ref` (identifiants) et `choice` (liste fixe) | `in`, `not_in`, `empty`, `not_empty` |
| `tree` (machine ou emplacement et descendants) | `in_tree`, `not_in_tree` |
| `text` | `contains`, `not_contains`, `eq`, `starts`, `empty`, `not_empty` |
| `number` | `eq`, `ne`, `lt`, `lte`, `gt`, `gte`, `between`, `empty`, `not_empty` |
| `date` / `datetime` | `on`, `before`, `after`, `between`, `past` (dépassée), `next_days` N, `last_days` N, `empty`, `not_empty` |
| `bool` | `is_true`, `is_false` |

### Serveur (`apps/common/conditions.py`)

- `Field(key, label, group, type, lookup | q, choices | options)` et `Schema(resource, fields, options_queryset)`, avec un registre par ressource.
- `build_q(schema, tree, *, user, now)` valide l'arbre (400 `{where: [...]}`) et produit un objet `Q`. Un `distinct()` est ajouté dès qu'un chemin passe par une relation multiple.
- `ConditionFilterBackend` lit `where` (JSON) sur les vues qui déclarent `condition_schema`. L'export suit le même filtre.
- `GET /filters/{resource}/schema/` renvoie les champs : clé, libellé, groupe, type, opérateurs, choix.
- `GET /filters/{resource}/options/{field}/?search=&site=` renvoie au plus 50 options `{id, label}`, limitées à l'organisation (et au site).
- `GET /filters/{resource}/suggest/?q=&site=` alimente la recherche intelligente : au plus 8 suggestions `{field, field_label, value, label}` prises dans les champs marqués `suggest`.
- Ressources :
  - `work_orders` : type, catégorie de type, statut, état système, priorité, équipe, responsable, intervenant, métier prévu, machine (arbre), emplacement (arbre), criticité de la machine, classe de la machine, centre de coût, plan préventif, échéance, échéance préventive, début prévu, création, heures estimées, arrêt de production, en retard.
  - `work_requests` : statut, urgence, source, machine, emplacement, symptôme, arrêt de production, date de la demande.
  - `assets` : nature, classe, emplacement, criticité, statut, fabricant, année, mise en service, fin de garantie, centre de coût.
  - `items` : catégorie, criticité, stratégique, consommable, réparable, politique de stock, politique d'approvisionnement, suivi, coût de référence, statut de revue.
  - `employees` : équipe, métier, fonction, service, catégorie, statut, type de contrat, date d'embauche.
  - Les champs exacts sont vérifiés sur les modèles au moment du plan.
- `SavedView` : nouveau champ `is_pinned` (« épingler dans Mes filtres ») ; nouvelles ressources `work_requests` et `planning`.

### Interface (`features/filters/`)

- **`FilterBar`** :
  - filtres rapides (fournis par la page) ;
  - « ★ Mes filtres » : les vues épinglées, en un clic ;
  - recherche intelligente : suggestions au fil de la frappe, et chaque choix devient une étiquette ; touche « / » pour y aller ;
  - pastilles par champ (petite fenêtre : recherche, cases à cocher, nombre de résultats quand la page le fournit, « Choisi : … », Effacer / Confirmer) ;
  - « + Filtre personnalisé » ;
  - résumé des règles actives, chacune supprimable ;
  - nombre de résultats, « Tout effacer » ;
  - menu des vues : enregistrer (nom, épingler, partager, par défaut), choisir, supprimer.
- **`ConditionBuilder`** : fenêtre conforme à la maquette v2. Chaque ligne « Où / ET / OU » propose un champ (liste groupée avec recherche), une condition adaptée au type et une valeur (multi-choix avec recherche, texte, nombre, intervalle, date, N jours). On ajoute des conditions et des groupes, et l'aperçu des résultats est en direct (fonction fournie par la page).
- **Listes branchées** : OT, DI (tri), machines, articles, personnel. Le `where` est envoyé à l'API et enregistré dans les vues (`filters.where`).

## D. Planning en 3 onglets (plan 6.4, écart E63)

### Données

`planning.events` et `planning.backlog` sont enrichis :
- **Affectation et backlog** : `wo_category`, `wo_type_label`, `team` et `team_name` de l'OT, `pm_due_date`, `due_week_start` / `due_week_end`, `out_of_week`, `overdue`, `asset_code`, `asset_criticality`, `asset_class`, `location_ids` (chaîne des ancêtres).
- **Personnes** : `trades` (identifiants et codes), `primary_trade`.
- **Nouveau `locations`** : `{id: nom}` des emplacements cités.

### Filtre du Planning

- Il est évalué dans le navigateur avec le catalogue `planningFields` :
  - OT : catégorie, type, priorité, état, échéance, échéance préventive, hors semaine d'échéance, en retard, machine, criticité, zone, métier, équipe de l'OT ;
  - Personne : équipe, personne, métier, poste de la période, d'astreinte, absente ;
  - Charge : pic de charge en %, heures libres, surchargée.
- Une règle sur l'OT filtre les barres et le backlog. Une règle sur la personne ou la charge filtre les lignes. Une personne reste visible si elle satisfait les règles de personne et, quand l'arbre contient des règles d'OT, si au moins un de ses OT de la période les satisfait. Pour le backlog, les règles de personne et de charge sont neutres.
- Filtres rapides : Mon équipe, Préventifs de la période, Hors semaine d'échéance, Surchargés, Urgences P1, Personnes libres (pic ≤ 60 %).
- Les OT hors filtre sont, au choix, **masqués ou grisés**.
- Pastilles avec compteurs : Équipe, Personne, Métier, Poste, Machine / zone, Type, Priorité, État.
- Vues enregistrées sous la ressource `planning`.

### Onglet Gantt

- Volet du backlog à gauche, repliable (on peut y glisser des OT).
- Sélecteur **Détail : Équipes | Personnes**. En mode Équipes, les lignes d'équipe portent la charge du jour et un clic sur une équipe la déplie. En mode Personnes, tout est déplié. Les boutons « Tout replier / Tout déplier » disparaissent.
- Pendant qu'on glisse un préventif (depuis le Gantt ou le backlog), **sa semaine d'échéance est hachurée**.
- Un préventif placé hors de sa semaine porte une marque ⚠ et un contour rouge.
- Les vues Gantt jour / semaine et Semaine / Mois sont conservées.

### Onglet « Charge et capacité »

- **Chiffres clés** : charge de la période (h / h, %), métier le plus tendu, jour le plus libre (heures libres), backlog non planifié, personnes surchargées, préventifs hors semaine.
- **Phrases de synthèse** calculées :
  - les jours ou équipes au-delà de 75 %, avec le métier en cause ;
  - le jour le plus libre ;
  - le backlog comparé aux heures libres (« 63 h à planifier, 118 h libres : tout peut être placé » ou le manque).
- **Courbe par jour** : surface de charge, ligne de capacité, dépassement en rouge.
- **Barres par métier** en %, avec les couleurs des seuils.
- **Synthèse par équipe** : tableau équipe × jour en couleurs. Un clic ouvre le Gantt filtré sur cette équipe et ce jour.
- **Charge par personne** : l'ancien tableau, regroupé par équipe et repliable.
- **Tendance sur 4 semaines par métier** : petits graphiques charge / capacité, qui remplacent l'histogramme « semaine × métier ».

### Onglet Backlog

- Tableau pleine largeur, filtré : code, titre, type, priorité, machine, échéance ou semaine d'échéance, heures, métiers, équipe.
- Bouton « Proposer des intervenants ».
- Section « À réaffecter ».

### Design

Cartes homogènes, en-tête compact, couleurs des seuils partagées (≤ 60 % vert, ≤ 75 % orange, au-delà rouge), thème clair et sombre.

## Hors périmètre

Ordonnancement automatique ; filtre à arbre sur les cartes de l'accueil (choix 5) ; marge après échéance (choix 1 de l'utilisateur).

## Découpage

- **6.2** « Déplacements contrôlés et onglet Gamme » (E61).
- **6.3** « Moteur de filtres et filtre personnalisé » (E62).
- **6.4** « Planning en 3 onglets » (E63).

Ils sont exécutés d'affilée, puis suivis d'une relecture globale.
