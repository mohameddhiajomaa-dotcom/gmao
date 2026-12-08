# Bloc 4 « Accueil et indicateurs » — conception

Lancé le 2026-11-19 (« développer la prochaine partie », après le bloc 5). Même règle : tout développer, trancher les points ouverts (« mes choix »), bilan à la fin.

## Intention (demande d'origine du 2026-11-17)

« Pour l'accueil : améliore la présentation des widgets + ajouter des filtres + donner à l'utilisateur de créer son propre widget + supprimer la vue par défaut + enregistrer sous (personnaliser et suffisante + supprimer, rétablir). Pour les indicateurs : améliore le filtre + améliore l'affichage des courbes + ajouter la possibilité d'ajouter son propre indicateur + améliore l'affichage des tableaux. »

## Ce qui existe

- Accueil (E35, E43) : cartes par rôle, masquables et réordonnables, filtre par carte (site, famille, machine, période), vues nommées (« Enregistrer », « Enregistrer sous », renommer, supprimer) ; la « Vue par défaut » (modèle des rôles) ne se supprime pas.
- Indicateurs (E34) : site, période, ligne, machine en listes déroulantes ; cartes MTBF / MTTR / disponibilité ; Pareto des défaillances ; coûts par mois ; top machines et répartition en tableaux simples.
- Moteur de filtres sur mesure (E62, E64) : schémas `work_orders`, `work_requests`, `assets`, `items`, `employees`, `stock`, `pm_plans`, constructeur ET / OU.

## Approche retenue

Un **widget sur mesure** = une source (une des listes ci-dessus) + un filtre sur mesure (le même constructeur que les listes) + un affichage. Le même objet sert de **widget d'accueil** et d'**indicateur** sur la page Indicateurs : pas deux moteurs. Alternative écartée : un éditeur de formules libre (trop ouvert, résultats invérifiables).

## Mes choix (à vérifier au retour)

1. **Affichages** : Nombre (avec la mesure choisie), Répartition (barres par valeur d'un champ, 8 premières), Évolution (courbe par mois sur 6, 12 ou 24 mois d'un champ date), Liste (5 premières lignes, liens).
2. **Mesure** : nombre de lignes, ou somme / moyenne d'un champ numérique de la source (heures estimées, coût de référence, quantité en stock…).
3. **Droits** : chacun voit les données de ses propres droits (le widget applique le périmètre de l'utilisateur qui le regarde). Un widget est personnel ; « Partager avec l'organisation » le rend visible à tous, qui le voient avec leurs propres droits. Seul l'auteur le modifie ou le supprime.
4. **Où il apparaît** : « Afficher sur l'accueil » et « Afficher dans les indicateurs » (cases), les deux par défaut. Sur l'accueil, il entre dans l'ordre et les vues comme une carte du catalogue (code `custom:<id>`).
5. **Vue par défaut** : renommée « Vue de mon rôle ». Elle peut être **masquée** de la liste des vues dès qu'on a une vue nommée (« Supprimer la vue de mon rôle ») et **rétablie** depuis le menu des vues. Une vue supprimée peut être **rétablie** pendant 10 secondes (« Annuler » dans le message) ; « Rétablir le modèle du rôle » remet les cartes de la vue de mon rôle comme au départ.
6. **Vue d'arrivée** : une vue nommée peut être marquée « Ouvrir à l'arrivée » (étoile) ; sans étoile, la dernière vue choisie reste ouverte (comportement actuel).
7. **Présentation des cartes** : grille 1 / 2 / 3 colonnes selon la largeur, chiffre principal en grand sur chaque carte qui en a un, pastilles de couleur pour les valeurs d'alerte, bouton « ⋯ » de la carte (filtre, voir tout, modifier pour un widget sur mesure).
8. **Indicateurs — filtre** : une barre unique en pastilles (site, période en boutons « 30 j · 90 j · 12 mois · Année · Personnalisée », ligne, machine), le filtre courant lisible en une phrase, « Effacer ».
9. **Indicateurs — courbes et tableaux** : coûts par mois en aires empilées avec infobulle détaillée et total ; Pareto avec ligne cumulée en % ; tableaux triables (clic sur l'en-tête), barre de proportion dans la cellule de coût, total en pied ; section « Mes indicateurs » (widgets sur mesure cochés « indicateurs ») avec « + Nouvel indicateur ».

## Découpage

- **Plan 4.1 « Widgets et indicateurs sur mesure »** (écart E67) : modèle `CustomWidget` (migration analytics 0003), calcul par source (périmètre de l'utilisateur, filtre `where`, mesure, regroupement), API (liste, création, modification, suppression, aperçu, données), intégration à l'accueil (`custom:<id>`) et à la page Indicateurs, éditeur avec aperçu en direct.
- **Plan 4.2 « Vues, cartes et indicateurs mieux présentés »** (écart E68) : vue de mon rôle masquable et rétablissable, vue d'arrivée, annulation de suppression, grille et présentation des cartes, barre de filtre des indicateurs, courbes et tableaux triables.

## Non-objectifs

Pas de tableau de bord partagé par site ou par rôle édité par l'administrateur ; pas d'export des widgets ; pas d'alertes par seuil sur un widget.
