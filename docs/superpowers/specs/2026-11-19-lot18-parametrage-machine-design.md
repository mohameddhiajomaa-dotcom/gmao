# Lot 18 « Paramétrage machine » — conception

Lancé le 2026-11-19 (« lancer le lot 18 »). Même règle de travail : tout développer, trancher, bilan à la fin.

## Source

SPEC § 2.3 (paramètres nominaux, recettes par produit, gestion des modifications, programmes automates, paramètres réels et alertes), règle 4 (modification d'un paramètre critique : motif, approbation, historique), § 2.2 (paramètres dans les modèles de machine). Conception v0.5 : `02-modele-de-donnees.md` § 7 et `03-api.md` § 9 (modèle et API repris tels quels, sauf écarts notés).

## Mes choix (à vérifier au retour)

1. **Qui fait quoi** :
   - créer, modifier la fiche ou supprimer un paramètre : responsable maintenance, méthodes, administrateur ;
   - **demander** une modification de valeur : les mêmes, plus chef d'équipe et technicien (réglage sur le terrain) ;
   - **approuver** une modification d'un paramètre critique : responsable maintenance, méthodes, administrateur (nouveau droit `assets.approve_parameterchange`), **jamais celui qui l'a demandée** ;
   - saisir un relevé réel : tous ceux qui peuvent demander une modification ;
   - programmes automates : responsable maintenance, méthodes, administrateur ; lecture et téléchargement pour qui voit la machine et peut lire les documents.
2. **Règle 4** : motif obligatoire pour toute modification ; non critique → appliquée aussitôt et historisée ; critique → demande « en attente », notification « Approbation requise » aux approbateurs du site, la valeur ne change qu'à l'approbation ; une seule demande en attente par paramètre, recette et champ ; un refus demande un commentaire.
3. **Recettes** : une recette = une machine × un produit, en révisions (brouillon → active → archivée). Les valeurs d'un brouillon se modifient librement ; **activer** une révision qui touche un paramètre critique demande le droit d'approbation et un motif ; chaque valeur changée est historisée. Une seule révision active par machine et produit ; « Nouvelle révision » copie l'active en brouillon.
4. **Relevés réels** : la référence est la recette active du produit choisi, sinon la valeur de base. Hors tolérance → notification « Alerte » au responsable maintenance du site et au chef de l'équipe de la machine ; si le paramètre est réglé sur « alerte et DI », une **DI** est créée (urgente si le paramètre est critique). Import CSV (`code paramètre ; valeur ; date ; produit`) par machine.
5. **Programmes automates** : type (automate, IHM, robot, CNC, variateur, firmware, autre), appareil, version, fichier de sauvegarde (document joint de type « Sauvegarde automate »), empreinte SHA-256 calculée, date, auteur, note, OT lié ; la dernière version d'un même appareil devient « en service ». Le téléchargement passe par la route des documents existante (droits vérifiés).
6. **Modèles de machine** : paramètres du modèle (`TemplateParameter`, nœud facultatif) copiés à la création d'une machine depuis le modèle.
7. **Écrans** : onglet **« Paramètres et recettes »** de la fiche machine (tableau des paramètres avec dernière valeur relevée et pastille d'écart, « Modifier la valeur », historique, « Saisir un relevé », import ; matrice produits × paramètres des recettes ; programmes) ; page **« Modifications à approuver »** (menu Machines) et widget d'accueil ; référentiel **Produits** (administration).
8. **Démonstration** : 3 produits, des paramètres sur les presses et les fours (dont critiques), deux recettes actives, une demande en attente, quelques relevés dont un hors tolérance, deux programmes automates.

## Découpage

- **18.1 « Paramètres, recettes et gestion des modifications »** (écart E70).
- **18.2 « Paramètres réels, alertes et programmes automates »** (écart E71).

## Non-objectifs

Pas de lecture automatique des automates (OPC UA, IoT : phase 4) ; pas de comparaison de versions de programme.
