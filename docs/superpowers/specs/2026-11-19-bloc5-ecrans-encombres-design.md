# Bloc 5 « Écrans encombrés » — conception

Lancé le 2026-11-19 (« lancer le bloc 5 »). Règle de travail en vigueur depuis le 2026-11-18 : tout développer d'un bloc, trancher les points ouverts (« mes choix »), revenir avec le bilan à la fin.

## Intention

Demande d'origine (retours du 2026-11-17) : « améliore l'affichage et le design des onglets (accueil, planning, pièces, stock, propositions de réappro, plans préventifs — je le trouve très encombré —, risques d'appro, codes de défaillance) » ; « Ordre de travail : améliore le design du filtre et ajoute dans le tableau des OT la machine, pour identifier la machine cible » ; « pièces de rechange : améliore la recherche et le filtre en termes de design ; ajoute une partie mouvements de stock où je vois les mouvements de cette pièce » ; « nouvelle demande d'achat : supprimer la partie prix estimé » ; « améliore le design des familles d'articles » ; « pour les magasins, quand je clique sur un emplacement, je connais les articles stockés à cet emplacement ».

L'accueil et les indicateurs sont le bloc 4 ; le Planning a été refait aux blocs 6.1 à 6.4. Le moteur de filtres (bloc 6.3, E62) existe déjà sur les listes des OT, des DI, des machines, des articles et du personnel.

**Ce qui rend un écran encombré aujourd'hui** (constaté dans le code) :
- les listes empilent l'ancienne rangée de listes déroulantes, le menu « Vue » et la nouvelle barre de filtres (articles, stock) ;
- les boutons d'action sont répétés sur chaque ligne (plans préventifs : « Générer », « Suspendre ») ou alignés en haut (stock : 5 boutons de mouvement) ;
- aucune synthèse en tête : il faut lire tout le tableau pour savoir ce qui est en retard ou urgent ;
- les liens vers les écrans voisins sont des lignes de texte sous le titre (stock : Mouvements, Propositions, Inventaires) ;
- les arbres (familles, codes de défaillance) sont des listes plates, sans recherche ni repli.

## Principes communs (un même gabarit pour tous les écrans du bloc)

1. **En-tête** : titre, une phrase d'aide courte, à droite une action principale et un menu « Actions ▾ » pour les autres.
2. **Sous-navigation** en onglets pour les écrans d'une même famille : Stock · Mouvements · Propositions · Inventaires · Réceptions ; Préventif : Plans · Prévisionnel · Routes · Gammes.
3. **Tuiles de synthèse** cliquables (3 à 5) : chaque tuile applique le filtre correspondant.
4. **Une seule barre de filtres** (celle du bloc 6.3) : les anciennes listes déroulantes disparaissent, leurs critères deviennent des filtres rapides ou des pastilles. Le menu « Vue » séparé disparaît aussi : la barre a déjà « ★ Mes filtres » et l'enregistrement.
5. **Actions de ligne dans un menu « ⋯ »** ; la ligne garde au plus un bouton, le plus utile.
6. **Arbres** avec recherche, repli et compteurs.

## Mes choix (à vérifier au retour)

1. **Anciens filtres retirés** des listes des articles et du stock (et pas seulement complétés, contrairement au choix 7 du bloc 6.3) : chaque critère retiré existe en filtre rapide ou en pastille. Les vues enregistrées qui citaient un ancien critère (`category`, `criticality`…) sont relues : le critère est converti en règle de l'arbre au chargement.
2. **Plans préventifs** : tuiles « En retard », « Cette semaine », « Sous 30 jours », « Suspendus » ; colonne « Prochaine échéance » avec une pastille colorée (rouge en retard, orange sous 7 jours) ; tri par échéance ; « Générer maintenant » reste le bouton de la ligne, « Suspendre / Reprendre » et « Échéancier » passent dans « ⋯ ». Filtre sur mesure côté serveur (nouveau schéma `pm_plans`).
3. **Liste des OT** : la colonne « Cible » devient « Machine » : code en gras et nom dessous ; pour un composant, la machine racine (champ `machine` déjà servi) suivie du composant ; sans machine, l'emplacement.
4. **Pièce : onglet « Mouvements »** séparé de l'onglet Stock : courbe du solde dans le temps (solde après chaque mouvement, par magasin), totaux entrées / sorties / ajustements de la période, journal paginé filtrable par type, magasin et période, lien vers l'OT. L'onglet Stock garde les soldes et la politique, sans les 10 derniers mouvements.
5. **Stock** : tuiles « Valeur du stock », « Sous le stock de sécurité », « Sous le point de commande », « Lots qui périment » ; les 5 boutons de mouvement deviennent « Sortie » (principal) et « Autre mouvement ▾ » (réception, transfert, ajustement, rebut). Filtre sur mesure côté serveur (nouveau schéma `stock`).
6. **Propositions de réappro** : une tuile par motif (stock de sécurité, point de commande, besoins d'OT, calendaire…) avec le nombre de lignes et le montant estimé ; un tableau unique filtrable (motif, magasin, fournisseur, recherche) au lieu d'un tableau par motif ; barre de sélection collée en bas : « N lignes · montant · Créer les DA ».
7. **Risques d'approvisionnement** : trois tuiles (source unique, sans fournisseur agréé, délai long) qui filtrent un tableau unique ; colonne « Risques » (une pastille par risque, une pièce peut en cumuler) ; recherche et filtre de criticité ; action « Fournisseurs » qui ouvre la fiche article sur « Fournisseurs et prix ».
8. **Magasins** : un clic sur un emplacement ouvre son contenu : articles dont c'est l'emplacement par défaut, quantité, lots ; chaque emplacement affiche le nombre d'articles rangés ; recherche d'emplacement. Le magasinier y accède depuis la sous-navigation du stock (lecture) ; la création et la génération restent réservées à `change_warehouse`.
9. **Nouvelle DA sans prix estimé** : le champ est retiré du formulaire. Le prix d'une ligne d'article reste calculé par le serveur (condition principale, sinon coût de référence, E37). Une ligne en texte libre sans prix est marquée « à chiffrer » et **la DA passe alors par tous les niveaux d'approbation** (au lieu de bloquer la soumission) : c'est le choix prudent, puisque son montant réel est inconnu. L'acheteur chiffre au moment du BC.
10. **Familles d'articles** : arbre repliable avec recherche et nombre d'articles par famille ; fiche en onglets « Général » (code, nom, famille technique, gabarit et aperçu), « Attributs », « Articles » (les 20 premiers, lien vers la liste filtrée), « Historique ».
11. **Codes de défaillance** : arbre repliable à 4 niveaux (classe › problème › cause › remède) avec pastilles de niveau colorées, recherche qui couvre les synonymes et déplie le chemin trouvé, nombre d'enfants, « Tout replier / Tout déplier » par classe, actions dans « ⋯ » ; filtre « afficher les inactifs ».
12. Point non traité, à te reposer : « les ordres de travail (pourquoi je suis limité qu'à ceux outillage) » — je n'ai pas su relier cette phrase à un écran précis.

## Découpage

- **Plan 5.1 « Gabarit commun, listes et préventif »** (écart E64) : composants `PageHeader`, `SectionNav`, `StatTiles`, `RowActions` ; liste des articles et du stock (barre unique, tuiles, sous-navigation, menu de mouvements) ; schéma `stock` ; colonne « Machine » de la liste des OT ; plans préventifs (tuiles, pastilles, ⋯, schéma `pm_plans`, sous-navigation Préventif). Ressources de vues `stock` et `pm_plans` (migration core 0027).
- **Plan 5.2 « Stock et achats »** (écart E65) : onglet « Mouvements » de la pièce ; propositions ; risques ; magasins et contenu d'un emplacement ; DA sans prix estimé (service de soumission et niveaux d'approbation).
- **Plan 5.3 « Référentiels en arbre »** (écart E66) : familles d'articles et codes de défaillance (composant d'arbre partagé avec recherche, repli, compteurs).

## Non-objectifs

- L'accueil, les widgets et les indicateurs (bloc 4).
- Aucun changement de modèle métier hors la règle de soumission d'une DA non chiffrée.
- Pas de nouveau thème graphique : on reste sur Tailwind et shadcn, en soignant l'espacement, la hiérarchie et les couleurs d'état déjà employées.

## Laissé au constructeur

Les libellés exacts, l'ordre des colonnes secondaires, les couleurs des pastilles de niveau (en restant lisibles en mode sombre).
