# Lot 28 « Score de santé et matrice Santé × Criticité » — conception

> Lancé le 2026-11-22 (« Continuer »). Référence : SPEC 13 (score de santé 0–100 : âge rapporté à la durée de vie, état des mesures, pannes récentes, backlog ouvert ; matrice Santé × Criticité pour prioriser actions et investissements) ; conception `02` § 16 (`AssetHealthSnapshot`), `03` § 21 (`/assets/{id}/health/`, `/health/matrix/`), `04` § 1 (couleurs 0–39 rouge, 40–69 ambre, 70–100 vert), § 3.2 (« Santé » dans la fiche résumée du plan d'usine), § 3.12. Écart **E83**.

## Découpage

1. **28.1 « Calcul du score, historique et API »** : service, instantanés quotidiens, API, widget, jeu.
2. **28.2 « Écrans de la santé »** : onglet « Santé » de la fiche machine, page « Santé des machines » (matrice), santé dans la fiche résumée du plan d'usine.

## Mes choix (à vérifier)

1. **Score par machine** (racine de l'arbre ; les OT et les points des composants comptent pour leur machine), entier de 0 à 100, moyenne pondérée de quatre composantes notées de 0 à 100 :
    - **Mesures** (30 %) : le point le plus mauvais décide (normal 100, alerte 50, alarme 0) ; un point sans relevé depuis **30 jours** est « non relevé » et ne compte pas ; sans point relevé, la composante est absente et les poids des autres sont recalculés (l'écran le dit).
    - **Pannes** (30 %) : défaillances des 12 derniers mois **au sens des indicateurs** (correctifs clôturés avec codes, datés par le début de l'arrêt), 100 − 15 par panne, au moins 0 — les mêmes que la page Indicateurs et la fiabilité.
    - **Backlog** (20 %) : OT ouverts (hors brouillons) : 100 − 20 par correctif ouvert − 10 par autre OT en retard, au moins 0. Une panne en cours compte ici seulement (pas de double compte).
    - **Usure** (20 %) : moitié **âge de la machine** sur une durée de vie de conception de **20 ans** (depuis la mise en service, à défaut l'année de fabrication), moitié **usure moyenne des composants** suivis (usage depuis le montage ÷ durée de vie prévue, lot 15), chacune plafonnée à 100 % ; sans composant suivi, l'âge seul.
2. **Bandes** : 0–39 rouge « À traiter », 40–69 ambre « À surveiller », 70–100 vert « Bon état ».
3. **Matrice** : criticité A, B, C × bande ; priorité aux cases A-rouge, A-ambre, B-rouge (mises en avant).
4. **Calcul** : à la demande (onglet, matrice, widget, plan d'usine), par lot de machines avec des requêtes groupées par machine ; **instantané quotidien** (`AssetHealthSnapshot`, unique par machine et jour, jour du fuseau de l'organisation) écrit chaque nuit à 4 h 10, pour la tendance.
5. **Historique du jeu** : un instantané par semaine sur 26 semaines, **reconstitué** avec les données datées (relevés, pannes, OT ouverts à la date) ; l'usure des composants est leur usage d'aujourd'hui (non daté) : approximation consignée.
6. **Droits** : santé et matrice visibles avec la lecture des points de mesure (`monitoring.view_measurementpoint`) sur le site : terrain, responsable, méthodes, HSE, Direction ; pas le demandeur.
7. **Écrans** : fiche machine, onglet **« Santé »** (score coloré, quatre composantes avec leur explication, tendance 6 mois) ; menu **« Santé des machines »** (site, matrice 3 × 3 avec nombres, liste des machines de la case choisie triée par score, lien vers l'onglet Santé) ; plan d'usine : « Santé : 42 » dans la fiche résumée de la machine ; accueil : widget **« Santé des machines »** (machines A et B en rouge ou ambre, les plus mauvaises d'abord ; responsable maintenance, méthodes, Direction).
8. **Méthode versionnée** (`method_version = "1"`), poids fixes dans ce lot (pas d'écran de réglage).

## Hors lot

Réglage des poids et de la durée de vie de conception ; anomalies et durée de vie résiduelle sur l'onglet Santé (lot 29).
