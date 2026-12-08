| N° | Lot d'origine | Défaut | Verdict | Note |
|---|---|---|---|---|
| 1 | 1-lot1-fondations | ?redirect=//externe sur /login → SecurityError de pushState (pas de redirection ouverte, mais connexion qui semble bloquée) | Corrigé (interface) |  |
| 2 | 1-lot1-fondations | accessible_sites — un non-superutilisateur sans organisation avec rôle « tous les sites » voit dans /me/ les sites de toutes les organisations (mauvaise configuration uniquement) | Corrigé (règles) |  |
| 3 | 1-lot1-fondations | deux onglets rechargés au même instant → la rotation du refresh peut déconnecter l'un des deux | Piste |  |
| 4 | 1-lot1-fondations | page Sites — recherche sans temporisation (une requête par frappe) ; suppression du dernier site de la dernière page → page invalide | Corrigé (interface) |  |
| 5 | 1-lot1-fondations | admin limité à un site — bouton « Nouveau site » affiché alors que l'API exige des droits sur toute l'organisation (message d'erreur clair) | Déjà corrigé | déjà corrigé (droit d'organisation) |
| 6 | 1-lot1-fondations | thème « système » ne suit pas les changements de l'OS en direct | Corrigé (interface) |  |
| 7 | 1-lot1-fondations | build Vite — avertissement bundle > 500 kB (pas encore de découpage) | Corrigé (performance) |  |
| 8 | 1-lot1-fondations | volume frontend_node_modules périmé quand package.json change (reconstruire ou docker compose down -v) | Accepté | outillage de développement |
| 9 | 1-lot1-fondations | npm audit — 15 alertes (13 modérées, 2 faibles), toutes dans l'outillage de dev (eslint, shadcn CLI, minimatch) | Accepté | outillage de développement (dev) |
| 10 | 1-lot2-1-administration-referentiels | un modèle de numérotation d'organisation peut contenir {SITE} ; un appel sans site lèvera `numbering_token_missing` (400) au lieu d'être refusé à la saisie. | Corrigé (règles) |  |
| 11 | 1-lot2-1-administration-referentiels | `Company.is_import` n'est pas recalculé si le pays de l'organisation change. | Accepté | pays d'une organisation quasi immuable |
| 12 | 1-lot2-1-administration-referentiels | un administrateur limité à un site lit la liste de tous les utilisateurs de l'organisation (choix de conception à confirmer). | À trancher |  |
| 13 | 1-lot2-1-administration-referentiels | les tests backend durent ~17 s (valeurs par défaut créées et journalisées pour chaque organisation de test). | Piste |  |
| 14 | 1-lot2-2-services-transverses | la taille des fichiers d'import n'est pas limitée (DOCUMENT_MAX_SIZE ne s'applique qu'aux documents). | Corrigé (règles) |  |
| 15 | 1-lot2-2-services-transverses | un super-administrateur sans organisation ne peut pas lancer d'import utile (organisation vide) ; refus explicite à ajouter. | Corrigé (règles) |  |
| 16 | 1-lot2-2-services-transverses | les vues enregistrées ne sont branchées que sur la liste des tiers. | Piste |  |
| 17 | 1-lot2-2-services-transverses | la recherche « sfx » remonte aussi « Hydraulique Sfax Services » (similarité) ; à régler si le bruit gêne. | Accepté | recherche par similarité voulue |
| 18 | 1-lot2-2-services-transverses | téléchargement par FileResponse ; X-Accel-Redirect (Nginx) au lot de déploiement (écart E25). | Accepté | déploiement (E25) |
| 19 | 1-lot3-1-emplacements-machines | l'API accepte encore la modification de l'onglet Général d'une machine réformée (seule l'interface la bloque). | Corrigé (règles) |  |
| 20 | 1-lot3-1-emplacements-machines | export des composants : une requête par ligne pour l'emplacement effectif et la machine racine (acceptable sous 10 000 lignes). | Piste |  |
| 21 | 1-lot3-1-emplacements-machines | l'arbre se parcourt avec Tab (boutons), sans navigation aux flèches. | Piste |  |
| 22 | 1-lot3-1-emplacements-machines | la sélection de la liste des machines persiste quand les filtres changent (des machines masquées restent sélectionnées pour les étiquettes). | Corrigé (interface) |  |
| 23 | 1-lot3-1-emplacements-machines | `/companies/{id}/machines/` type `status` et `node_type` en simples chaînes dans le schéma (core ne connaît pas les énumérations d'assets). | Accepté | cosmétique du schéma |
| 24 | 1-lot3-1-emplacements-machines | l'aperçu de criticité arrondit en JavaScript ; à 0,005 près il peut différer de l'arrondi du serveur (l'enregistrement fait foi). | Accepté | le serveur fait foi |
| 25 | 1-lot3-1-emplacements-machines | suite backend ~45 s (seed complet dans les tests de seed). | Piste |  |
| 26 | 1-lot3-2-modeles-imports | dans « Depuis un modèle », changer de modèle efface le site et le code déjà saisis (le formulaire est remonté pour reprendre les attributs du modèle). | Corrigé (interface) |  |
| 27 | 1-lot3-2-modeles-imports | un import ne rapporte que la première erreur d'une ligne. | Accepté | suffisant pour corriger un fichier |
| 28 | 1-lot3-2-modeles-imports | au premier `seed_demo`, le résumé des machines dit 39 (compté avant les modèles), le résumé des modèles donne le total (60). | Accepté | jeu de démonstration |
| 29 | 1-lot3-2-modeles-imports | la liste des modèles charge 200 versions au plus, sans pagination dans l'interface. | Piste |  |
| 30 | 1-lot3-2-modeles-imports | l'arbre d'un modèle se réordonne par boutons ; pas de glisser-déposer (choix E27). | Piste |  |
| 31 | 1-lot4-1-catalogue | l'import met aussi à jour un article existant avec le seul droit `inventory.add_item` (aucun rôle système n'a l'un sans l'autre). | Corrigé (règles) |  |
| 32 | 1-lot4-1-catalogue | pas de changement de sous-famille depuis la fiche (API seulement). | Piste |  |
| 33 | 1-lot4-1-catalogue | l'aide du code montre le préfixe, pas le numéro suivant. | Piste |  |
| 34 | 1-lot4-1-catalogue | `ItemPicker` se choisit à la souris ou par Tab + Entrée, sans flèches haut/bas. | Piste |  |
| 35 | 1-lot4-1-catalogue | FAG n'est pas un tiers de la démonstration (références OEM FAG sans tiers). | Accepté | jeu de démonstration |
| 36 | 1-lot4-1-catalogue | base de développement : tiers « Mécanique Gabès » laissé par un essai d'import antérieur (16 tiers au lieu de 15). | Accepté | base de développement |
| 37 | 1-lot4-2-nomenclatures | la lecture d'une seule ligne de nomenclature de modèle (`retrieve`) n'exige pas la lecture du catalogue (la liste, si). | Corrigé (règles) |  |
| 38 | 1-lot4-2-nomenclatures | l'import du constructeur met à jour les quantités de lignes existantes avec le seul droit `add_bomline` (le responsable et les méthodes ont les deux). | Corrigé (règles) |  |
| 39 | 1-lot4-2-nomenclatures | la date du motif de la règle 12 suit le fuseau du serveur (Africa/Tunis), pas celui saisi dans l'organisation. | Accepté | application mono-fuseau (Tunis) |
| 40 | 1-lot4-2-nomenclatures | pas d'export global des nomenclatures (export par machine, onglet « Pièces de rechange »). | Piste |  |
| 41 | 1-lot4-2-nomenclatures | données de démonstration des nomenclatures sans historique d'audit (écriture en masse). | Accepté | jeu de démonstration |
| 42 | 1-lot5-1-personnel | message d'import « Fonction inconnu(e) : INCONNUE. » (aide générique `_by_code`, accord approximatif). | Accepté | cosmétique |
| 43 | 1-lot5-1-personnel | imports (lot 2.2) — une exception inattendue dans le worker laisse le job « RUNNING » indéfiniment au lieu de « FAILED ». | Corrigé (règles) |  |
| 44 | 1-lot5-1-personnel | onglet Général — choisir « Celle de la fonction » sur une fiche existante ne remet pas la catégorie par défaut (champ omis du corps). | Corrigé (interface) |  |
| 45 | 1-lot5-1-personnel | « Lier un compte » ne propose que la première page de /users/?search (affiner la recherche au-delà). | Piste |  |
| 46 | 1-lot5-2-couts-donnees-sensibles | liste du personnel — `standard_cost` calculé ligne par ligne (une requête par fiche, 100 au plus par page). | Déjà corrigé | déjà constant : 28 requêtes pour 100 fiches |
| 47 | 1-lot5-2-couts-donnees-sensibles | `GET /employees/{id}/rates/{rate_id}/` journalise la consultation avant de chercher le taux (un identifiant inconnu peut laisser une ligne VIEW). | Corrigé (règles) |  |
| 48 | 1-lot5-2-couts-donnees-sensibles | supprimer une fiche (possible seulement sans historique, règle 17) supprime aussi son journal des accès (CASCADE) ; une consultation de données sensibles pourrait compter comme historique. | À trancher |  |
| 49 | 1-lot5-2-couts-donnees-sensibles | PATCH `/sensitive/` sans `relationship` vide le lien enregistré (le contact est remplacé en entier ; l'interface envoie toujours les trois champs). | Corrigé (règles) |  |
| 50 | 1-lot6-1-di-ot | un OT peut être créé sur une machine réformée (la DI le refuse, pas l'OT). | Corrigé (règles) |  |
| 51 | 1-lot6-1-di-ot | liste des OT — plusieurs requêtes par ligne (machine, DI d'origine, chemin d'emplacement, chronomètres, droits) ; acceptable à 25 lignes, à optimiser pour 100. | Corrigé (performance) |  |
| 52 | 1-lot6-1-di-ot | onglet Ressources — un technicien sans `core.view_company` ne voit aucun prestataire dans la sous-traitance. | Accepté | droit voulu |
| 53 | 1-lot6-1-di-ot | l'erreur « chronomètre déjà en cours » nomme l'OT sans lien direct (l'API ne renvoie pas son identifiant). | Accepté | mineur |
| 54 | 1-lot6-2-securite-cloture | « Vérifier » une étape LOTO reste possible sur un OT clôturé ou annulé (`verify_loto_step` sans `ensure_editable`). | Corrigé (règles) |  |
| 55 | 1-lot6-2-securite-cloture | une signature reste en place après une reprise (Terminé → En cours) si ni le rapport ni les codes ne changent ensuite ; changer le composant défaillant ne l'efface pas ; signer n'incrémente pas la version de l'OT. | Corrigé (règles) |  |
| 56 | 1-lot6-2-securite-cloture | le résumé de `seed_work` (« N demandes ») compte aussi les DI d'historique dès le deuxième lancement (62 au lieu de 12). | Accepté | jeu de démonstration |
| 57 | 1-lot6-2-securite-cloture | l'en-tête `X-Signature-Cleared` n'est pas exposé en CORS (sans effet tant que l'interface et l'API partagent l'origine, comme avec le proxy Vite et nginx). | Accepté | même origine (proxy) |
| 58 | 1-lot7-1-indicateurs | la carte « Perte de production » (arrêts commencés dans la période, OT non annulés) peut différer de la somme de la colonne du tableau mensuel (date de coût, OT annulés compris). | Accepté | définitions différentes, documentées |
| 59 | 1-lot7-1-indicateurs | le filtre par emplacement ne retient que les machines non supprimées, alors que le total du site et la répartition par ligne comptent aussi les OT d'une machine supprimée. | Accepté | cas marginal |
| 60 | 1-lot7-1-indicateurs | la limite de 36 mois compte l'écart entre mois : une période de 37 mois civils entiers passe. | Corrigé (règles) |  |
| 61 | 1-lot7-1-indicateurs | la fiche d'une machine réformée affiche des indicateurs vides (ses défaillances passées sont exclues par définition). | Accepté | par définition |
| 62 | 1-lot7-2-accueil-livraison | si `GET /dashboard/` échoue (réseau), l'accueil affiche « Aucun widget pour votre rôle » au lieu d'une erreur. | Corrigé (interface) |  |
| 63 | 1-lot7-2-accueil-livraison | un enregistrement de disposition refusé revient en arrière sans message. | Corrigé (interface) |  |
| 64 | 1-lot7-2-accueil-livraison | « Voir tout (N) » des widgets de chiffres (indicateurs, coûts du mois) affiche un nombre (défaillances, OT) qui n'est pas celui de la page ouverte. | Accepté | libellé |
| 65 | 11-10-accueil-filtres-vues | une machine cochée reste choisie (et dans « Choisi : … ») après avoir décoché son site, alors qu'elle n'est plus dans la liste ; le calcul est alors vide pour elle. | Corrigé (interface) |  |
| 66 | 11-10-accueil-filtres-vues | « Rétablir » dans la « Vue par défaut » avec des filtres non enregistrés garde l'ordre de l'état de travail jusqu'à « Annuler les changements ». | Accepté | cas marginal |
| 67 | 11-10-accueil-filtres-vues | confirmer un filtre identique au filtre enregistré marque quand même la vue « modifiée ». | Corrigé (interface) |  |
| 68 | 11-10-accueil-filtres-vues | titres et libellés calculés par le serveur restent en français pour l'interface anglaise (pas de catalogue de traduction du backend, comme les lots précédents). | Piste |  |
| 69 | 2a-lot10-1-suivi-receptions | une panne d'envoi d'e-mail pendant la tâche quotidienne arrête les relances des BC suivants ce jour-là (la relance du BC en échec reste notée sans être reçue). | Corrigé (règles) |  |
| 70 | 2a-lot10-1-suivi-receptions | la date d'une réception n'est pas contrôlée par rapport à la date d'envoi du BC (seule une date future est refusée). | Corrigé (règles) |  |
| 71 | 2a-lot10-1-suivi-receptions | une dérogation sur une quantité refusée d'une ligne destinée à un OT met la quantité à jour sans reporter le coût sur la pièce d'OT. | À trancher |  |
| 72 | 2a-lot10-1-suivi-receptions | le filtre fournisseur du suivi ne liste que les 25 premiers tiers. | Corrigé (interface) |  |
| 73 | 2a-lot10-1-suivi-receptions | paramètres de relance sans écran (API `Organisation.settings` seulement) et sans politique par fournisseur ; frais de port non répartis dans le CUMP. | Piste |  |
| 74 | 2a-lot10-2-qualite-classement | `/supplier-rankings/` recalcule chaque article (requêtes par article ; taux de change non mis en cache d'un article à l'autre) et le montant des commandes ouvertes lit les lignes BC par BC. | Corrigé (performance) |  |
| 75 | 2a-lot10-2-qualite-classement | le rang global affiché dans l'onglet « Évaluation » vaut pour toute l'organisation, alors que les tuiles sont limitées aux sites lisibles. | Accepté | classement global voulu |
| 76 | 2a-lot10-2-qualite-classement | « Nommer principal » puis retour laisse deux conditions au rang 2 (comportement du lot 9 : l'ancien principal passe au rang 2 sans décaler les autres). | Accepté | comportement du lot 9 |
| 77 | 2a-lot10-2-qualite-classement | pas de filtre par famille sur la page « Classement des fournisseurs » (l'API le permet). | Piste |  |
| 78 | 2a-lot10-2-qualite-classement | 45 articles du jeu ont un meilleur fournisseur différent du principal : le filtre « Principal ≠ meilleur » est très fourni. | Accepté | jeu de démonstration |
| 79 | 2a-lot11-1-classification-politiques | le résumé de seed_demo au premier passage compte le stock avant la consommation ajoutée par la classification (270 mouvements, puis 480 au second passage). | Accepté | jeu de démonstration |
| 80 | 2a-lot11-1-classification-politiques | la recherche de la page de classification interroge l'API à chaque frappe (pas de temporisation). | Corrigé (interface) |  |
| 81 | 2a-lot11-1-classification-politiques | la sélection de « Confirmer les propositions » survit au changement de page (cases cochées invisibles sur une autre page). | Corrigé (interface) |  |
| 82 | 2a-lot11-1-classification-politiques | « Recalculer » tourne dans la requête (quelques secondes pour 150 articles) ; à passer en tâche Celery si le catalogue grossit beaucoup. | Piste |  |
| 83 | 2a-lot11-2-inventaires | la valeur d'un écart affichée au comptage suit le CUMP de la ligne ; une ligne jamais entrée (CUMP 0) affiche 0 alors que l'ajustement positif prendra le coût de référence. | Accepté | cas rare |
| 84 | 2a-lot11-2-inventaires | un article passé « non stocké » ou supprimé entre la création et la validation bloque la validation (tout ou rien) ; il faut alors recompter à 0 ou annuler. | À trancher |  |
| 85 | 2a-lot11-2-inventaires | la saisie verrouille l'inventaire entier (sérialise plusieurs compteurs simultanés sur le même inventaire). | À trancher |  |
| 86 | 2a-lot11-3-approvisionnement | lire les propositions ou l'onglet peut créer une ligne de stock vide pour une pièce d'OT stockée sans ligne dans son magasin (comportement existant de `part_need`/`line_for`). | Accepté | sans effet fonctionnel |
| 87 | 2a-lot11-3-approvisionnement | la quantité commandée ignore le conditionnement et la conversion en unité d'achat (seul le minimum du fournisseur est respecté). | Piste |  |
| 88 | 2a-lot11-3-approvisionnement | les propositions sont calculées ligne par ligne en Python (quelques requêtes par ligne) : à optimiser pour un gros catalogue. | Piste |  |
| 89 | 2a-lot11-3-approvisionnement | le passage quotidien et le contrôle après mouvement n'ont pas d'écran de paramètres (taux de service, coûts, marge) : `Organisation.settings["replenishment"]` seulement. | Piste |  |
| 90 | 2a-lot8-stock-mouvements | un retour hors OT (`/stock-movements/return/` sans OT) accepte un coût unitaire saisi, qui entre dans le CUMP. | À trancher |  |
| 91 | 2a-lot8-stock-mouvements | annuler un OT dont des pièces sont sorties ne les retourne pas (elles restent consommées et coûtées sur l'OT annulé). | À trancher |  |
| 92 | 2a-lot8-stock-mouvements | la page Stock affiche les quantités sans « ,000 » seulement en français. | Accepté | format de la langue |
| 93 | 2a-lot8-stock-mouvements | le dialogue « Sortir » de l'OT ne propose ni lot ni centre de coût (lot automatique par péremption ; OT sans machine : sortie depuis la page Stock). | Piste |  |
| 94 | 2a-lot9-achats | pas d'écran pour les règles d'approbation (API `/approval-rules/` seulement). | Piste |  |
| 95 | 2a-lot9-achats | les frais de port d'un BC ne portent pas de TVA (total TVA = TVA des lignes). | À trancher |  |
| 96 | 2a-lot9-achats | un BC en TND accepte par l'API un taux de change différent de 1 (l'écran le grise ; sans effet sur les totaux). | Corrigé (règles) |  |
| 97 | 2a-lot9-achats | « Créer le BC » ne liste que les lignes des 100 DA approuvées les plus récentes. | Accepté | volume suffisant |
| 98 | 2a-lot9-achats | deux clics simultanés sur « Demander l'achat » pourraient créer deux DA (contrôle sans verrou ; le bouton est désactivé pendant l'appel). | À trancher |  |
| 99 | 2a-lot9-achats | énumération générique `StateEnum` (états des niveaux d'approbation) dans le schéma de l'API. | Accepté | cosmétique du schéma |
| 100 | 2a-lot9-achats | liste des BC : destinataires calculés ligne par ligne (requêtes en plus). | Déjà corrigé | déjà constant : 14 requêtes pour 50 BC |
| 101 | 2a-lot12-1-remplacement-composant | « Disponible : N » de la fenêtre porte sur le magasin principal ; choisir un autre magasin ne met pas ce chiffre à jour (le serveur contrôle quand même le stock réel). | Corrigé (interface) |  |
| 102 | 2a-lot12-1-remplacement-composant | l'action mounting-history hérite des paramètres de filtre de la liste des machines dans le schéma OpenAPI (criticité, nature…), sans effet. | Accepté | cosmétique du schéma |
| 103 | 2a-lot12-2-widgets-livraison | « DA à approuver » vérifie le droit d'approuver DA par DA (quelques requêtes par DA soumise) ; à regrouper si les DA soumises deviennent nombreuses. | Piste | 66 requêtes pour tout l'accueil : à regrouper si les DA soumises se multiplient |
| 104 | 2a-lot12-2-widgets-livraison | une ligne de « Stock sous les seuils » ouvre la fiche de la pièce sur son premier onglet, pas directement sur « Réapprovisionnement ». | Corrigé (interface) |  |
| 105 | 2a-lot12-2-widgets-livraison | « composants : 4 remplacements » sur la base de développement : les deux remplacements des essais de bout en bout du lot 12.1 s'ajoutent aux deux du jeu. | Accepté | base de développement |
| 106 | 2b-lot13-1-calendriers-absences | on_shift calcule les créneaux personne par personne (environ 6 requêtes par technicien du site) — à surveiller quand la règle 16 l'appellera à chaque DI urgente (lot 13.2). | Piste |  |
| 107 | 2b-lot13-1-calendriers-absences | l'effacement des marques « à réaffecter » interroge les absences ligne par ligne (une requête par affectation marquée de la personne). | Piste |  |
| 108 | 2b-lot13-1-calendriers-absences | l'écran n'affecte un calendrier qu'à une équipe, et ne déclare les absences que par journées entières (l'API accepte personnes et heures). | Piste |  |
| 109 | 2b-lot13-1-calendriers-absences | la suite frontend complète dépasse parfois le délai de 15 s avec maxWorkers 50 % sur cette machine (tests verts seuls et avec --maxWorkers=2). | Piste |  |
| 110 | 2b-lot13-1-calendriers-absences | les filtres from/to de /absences/ et /overtime/ ne sont pas encore utilisés par les écrans (le calendrier lit /employees/{id}/schedule/). | Piste |  |
| 111 | 2b-lot13-2-astreintes | la règle 16 calcule « qui est en poste » personne par personne (≈ 6 requêtes par technicien ou agent de maîtrise du site) à chaque DI urgente — rapide avec 25 personnes, à optimiser si un site en compte des centaines. | Piste |  |
| 112 | 2b-lot13-2-astreintes | le message de la règle 16 n'apparaît qu'en toast à l'envoi ; « Mes demandes » ne le rappelle pas (le champ on_call_notice est pourtant dans l'API). | Corrigé (interface) |  |
| 113 | 2b-lot13-2-astreintes | une DI passée en « Urgente » après sa création ne déclenche pas la règle 16 (décision 5 du plan). | À trancher |  |
| 114 | 2b-lot13-2-astreintes | le planning d'astreinte se génère seulement ; un tour se supprime mais ne se modifie pas depuis l'écran (l'API le permet). | Piste |  |
| 115 | 2b-lot14-1-competences | la matrice liste toutes les personnes actives visibles (responsable, méthodes, magasiniers compris), lignes vides pour ceux sans compétence ; un filtre « maintenance seulement » serait plus lisible. | Piste |  |
| 116 | 2b-lot14-1-competences | pas de bouton de suppression d'une compétence dans l'écran (l'API la refuse si elle est évaluée, l'accepte sinon). | Piste |  |
| 117 | 2b-lot14-1-competences | l'évaluation depuis l'écran date le niveau du jour (l'API accepte une date). | Piste |  |
| 118 | 2b-lot14-2-habilitations | « Habilitations à renouveler » sans export pour les RH (prévu par 04-ecrans). | Piste |  |
| 119 | 2b-lot14-2-habilitations | pas de badges d'habilitation dans la liste du personnel (04-ecrans). | Piste |  |
| 120 | 2b-lot14-2-habilitations | une habilitation expirée n'est notifiée qu'une fois, le jour de l'expiration ; pas de rappel ensuite (elle reste dans la liste et le widget). | Piste |  |
| 121 | 2b-lot14-2-habilitations | les affectations déjà enregistrées ne sont pas recontrôlées quand on ajoute une exigence à l'OT ou quand une habilitation expire (contrôle à l'enregistrement seulement). | Corrigé (règles) |  |
| 122 | 2b-lot14-2-habilitations | la fiche personnel montre l'onglet « Habilitations » à tous ceux qui lisent la fiche, aptitude médicale seulement pour responsable et RH. | Accepté |  |
| 123 | 2b-lot15-compteurs | la source « OT » d'un relevé existe mais aucun écran ne propose de relever les compteurs à la clôture d'un OT. | Piste |  |
| 124 | 2b-lot15-compteurs | l'historique des relevés montre les 200 derniers seulement. | Piste |  |
| 125 | 2b-lot15-compteurs | la durée de vie des composants n'apparaît que sur la fiche de la machine (pas sur celle du composant) et ignore les composants sans durée prévue. | Piste |  |
| 126 | 2b-lot15-compteurs | la moyenne par jour ne tient pas compte des arrêts (jours fériés, week-ends) : moyenne calendaire. | Accepté | choix documenté (moyenne calendaire) |
| 127 | 2b-lot16-1-gammes-plans | l'éditeur d'écran ne gère ni le kit ni les compétences de la gamme, ni plusieurs déclencheurs ou la modification d'un plan existant (l'API le permet). | Piste |  |
| 128 | 2b-lot16-1-gammes-plans | pas d'aperçu des 5 prochaines échéances ni de l'historique des OT d'un plan (04-ecrans), prévu avec le prévisionnel (16.2). | Déjà corrigé | échéancier d'un plan livré au lot 16.2 |
| 129 | 2b-lot16-1-gammes-plans | un workflow d'OT personnalisé qui ajoute des contrôles à l'approbation ne s'applique pas aux OT générés (statut écrit directement). | À trancher |  |
| 130 | 2b-lot16-1-gammes-plans | la génération quotidienne parcourt tous les plans actifs (environ trois requêtes par plan) — à surveiller au-delà de quelques milliers de plans. | Corrigé (performance) |  |
| 131 | 2b-lot16-2-previsionnel-routes | un plan calendaire à date fixe sans OT et dont la date de départ est passée projette toutes les échéances manquées en « en retard » (la génération n'en créera qu'une). | Corrigé (règles) |  |
| 132 | 2b-lot16-2-previsionnel-routes | le prévisionnel fait quelques requêtes par plan (environ 5) — à surveiller au-delà de quelques centaines de plans. | Corrigé (performance) |  |
| 133 | 2b-lot16-2-previsionnel-routes | les OT d'historique sont numérotés sur l'année en cours (OT-2026-…) même pour 2025, comme l'historique du lot 6.2. | Accepté | jeu de démonstration |
| 134 | 2b-lot16-2-previsionnel-routes | un paramètre « start » invalide est ignoré silencieusement (retour à la fenêtre par défaut). | Corrigé (règles) |  |
| 135 | 2b-lot16-2-previsionnel-routes | une route garde ses arrêts même si une machine est mise au rebut (la tâche est encore générée). | Corrigé (règles) |  |
| 136 | 2b-lot17-1-api-planning | les candidats recalculent postes et capacité personne par personne (environ 6 requêtes chacune) — à surveiller au-delà de quelques dizaines de personnes par site. | Piste |  |
| 137 | 2b-lot17-1-api-planning | la capacité est comptée sur le métier principal seulement ; une personne polyvalente n'apporte rien aux autres métiers. | À trancher |  |
| 138 | 2b-lot17-2-ecran-planning | le glisser-déposer lui-même (FullCalendar) n'est pas couvert par les tests d'écran (jsdom) ; il l'est par l'API et l'essai de bout en bout. | Accepté | couvert par l'API et l'essai de bout en bout |
| 139 | 2b-lot17-2-ecran-planning | déposer un OT dans les vues « Semaine » ou « Mois » (sans personnes) affiche seulement un message : il faut la vue Gantt. | Corrigé (interface) |  |
| 140 | 2b-lot17-2-ecran-planning | la page n'a pas de lien direct depuis la carte d'accueil « Backlog ». | Corrigé (interface) |  |
| 141 | 2b-lot17-2-ecran-planning | le paquet JavaScript principal grossit avec FullCalendar (pas de découpage de la page Planning). | Corrigé (performance) |  |
