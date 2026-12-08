# Lot 25 « Analyses, KPI, rapports et cartes » — conception

> Lancé le 2026-11-22 (« Continuer »). Référence : SPEC 4.2 (carte géographique), 4.3 (carte de chaleur par zone), 10.6-10.7 (valorisation, analyses de stock), 14 (KPI, export PDF et Excel) ; conception `02` § 18 (définitions des KPI — **formules reprises telles quelles**), `03` (`/sites/map/`, `/floor-plans/{id}/heatmap/`, `/reports/`), `04` § 3.13 (KPI et rapports). Écart **E80**. Mode de travail : je tranche, je consigne, je développe tout, bilan à la fin.

## Découpage

Trois plans, dans cet ordre (les rapports appellent les calculs de 25.1, ils ne les refont pas) :

1. **25.1 « Analyses de stock et KPI avancés »**.
2. **25.2 « Rapports PDF et Excel »** (en tâche de fond, avec notification).
3. **25.3 « Carte des sites et cartes de chaleur »**.

## Mes choix (à vérifier)

1. **Part du préventif** (02 § 18) : heures préventives ÷ (heures préventives + correctives), heures pointées. Préventif = systématique, conditionnel, prédictif, réglementaire ; correctif = correctif ; les autres types (amélioratif, sécurité, réparation) ne comptent ni au numérateur ni au dénominateur. **Une seule fonction**, utilisée aussi par les indicateurs d'équipe du lot 24 (qui divisaient par toutes les heures d'OT : corrigé).
2. **Taux de réalisation des PM** : OT préventifs (issus d'un plan) dont l'échéance tombe dans la période et est passée, hors annulés ; réalisé si la fin réelle tombe au plus tard à l'échéance + 10 % de la périodicité calendaire du plan, et au moins jusqu'au dimanche de la semaine d'échéance (règle du bloc 6.2 : préventif libre dans sa semaine) ; plan seulement à compteur : jusqu'au dimanche de la semaine d'échéance. Tolérance fixe (10 %), non paramétrable dans ce lot.
3. **Backlog en semaines** : heures restantes des OT approuvés non terminés du site (temps estimé moins heures déjà pointées, au moins 0) ÷ capacité hebdomadaire moyenne des quatre prochaines semaines, **prise du planning du lot 17** (`load_capacity`).
4. **Valeur du stock** : service de valorisation existant (CUMP, par famille, magasin, machine).
5. **Rotation** (12 mois) : valeur des sorties nettes (sorties − retours) ÷ valeur moyenne du stock, moyenne des 13 fins de mois reconstituées par le dernier mouvement de chaque ligne de stock (quantité après × CUMP après).
6. **Taux de service** (02 § 18, en lignes) : demandées = sorties pour OT de la période + ruptures de la période ; servies immédiatement = sorties pour OT **sans rupture antérieure** sur le même article, magasin et OT (une sortie qui résout une rupture ne compte pas). Par criticité d'article, à côté de l'objectif de taux de service par criticité déjà paramétré (lot 11).
7. **ABC × criticité** : la classe d'importance A/B/C **déjà calculée** par la classification multicritère du lot 11.1 (pas de seconde ABC), croisée avec la criticité de l'article : nombre d'articles et valeur en stock par case.
8. **Stock dormant** : articles en stock sans **aucune sortie** depuis 6, 12 (par défaut) ou 24 mois (choix à l'écran), avec leur valeur ; une entrée récente ne « réveille » pas un article.
9. **Pièces obsolètes** : articles « à revoir » (règle 12, lot 4.2) avec leur valeur en stock et le motif.
10. **Ponctualité des fournisseurs** : agrégat de la mesure du lot 10.2 (quantités reçues à temps ÷ reçues, par rapport à la première date promise), 12 mois glissants.
11. **Placement** : Stock › onglet « Analyses » (valeur, rotation, taux de service, ruptures, ABC × criticité, dormant, obsolètes) ; page Indicateurs : un groupe de cartes « Préventif, backlog, stock, fournisseurs » seulement.
12. **Rapports** (`ReportExport`, app `core`) : demandés à l'écran « Rapports » (menu), produits par une tâche Celery **avec les droits du demandeur** (sites, masquage des coûts de main-d'œuvre comme la page Indicateurs, E56), notification « Rapport prêt », fichier téléchargeable **par son demandeur seulement**, effacé après 7 jours (tâche quotidienne). Catalogue :
    - « Rapport mensuel de maintenance » (KPI, coûts par mois, machines les plus en panne, préventif) — PDF, Excel ;
    - « Historique d'une machine » (OT, pannes, coûts) — PDF, Excel ;
    - « Analyse du stock » — PDF, Excel ;
    - « Performance des fournisseurs » — PDF, Excel ;
    - « Coûts par machine » (12 mois) — Excel, PDF.
    Chaque rapport exige le droit de lecture de son domaine (OT, stock, achats). PDF par WeasyPrint (tableaux, barres simples, aucun JavaScript) ; Excel à plusieurs feuilles (openpyxl).
13. **Carte des sites** (`GET /sites/map/`, menu « Carte des sites ») : sites géolocalisés de l'utilisateur sur OpenStreetMap (attribution affichée, adresse des tuiles dans `VITE_TILE_URL`) ; au clic : machines en panne (statut de la machine), OT ouverts, disponibilité des **30 derniers jours** (même calcul que les KPI) ; les sites sans coordonnées sont listés à côté.
14. **Carte de chaleur** (`GET /floor-plans/{id}/heatmap/?metric=failures|costs&from=&to=`) : une machine appartient à une zone si sa **position actuelle** sur le plan tombe dans le polygone (positions d'aujourd'hui, pas celles du jour de chaque panne) ; pannes = définition des KPI ; coûts = coûts des OT des machines de la zone, **sans la main-d'œuvre** pour qui ne la voit pas (E56) ; calque « Carte de chaleur » du plan d'usine (pannes ou coûts, période).
15. **Jeu** : rien à ajouter (18 mois de stock, d'OT et de réceptions, sites géolocalisés) ; aucun rapport n'est préparé d'avance.

## Hors lot

Paramétrage des définitions de KPI (tolérance PM, seuils) ; rapports planifiés ou envoyés par e-mail ; graphiques dans les PDF au-delà de barres simples ; carte de chaleur par emplacement (rattachement par la hiérarchie).
