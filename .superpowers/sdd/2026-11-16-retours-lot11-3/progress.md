# SDD ledger — corrections : retours de l'utilisateur du 2026-11-16 sur le lot 11.3 et sur des écrans

Réponses de l'utilisateur aux décisions du lot 11.3 :
1 (DA automatiques en brouillon) : « l'approche la plus utile » → gardé : toutes en brouillon.
2 oui. 3 : délai inconnu remplacé selon la criticité (valeurs à choisir). 4 : « le plus pratique ». 5 oui.
6 : « le plus pratique, champ d'application le plus pertinent ». 7 oui. 8 : ajouter le conditionnement.
9 : demandeur = responsable du magasin (il vérifie et soumet), sinon un administrateur (réponse à la question : « Demandeur »).
10 oui. 11 oui. 12 : proposer aussi les lignes couvertes par une commande en route. 13 : démonstration à la livraison finale ; corriger les défauts laissés de côté.
Nouvelles demandes : historiques en frise par jour (choix « Frise par jour ») ; classification : tuiles + onglets (choix « Synthèse + onglets »), « article » → « pièce de rechange » dans cette section ; fiche article › Fournisseurs et prix : clic sur le fournisseur → fiche du fournisseur ; Personnel, Organigramme et Équipes fusionnés en une entrée de menu avec des onglets.
Aucun commit.

Fait :
- Point 3 : délais par défaut VITAL 30 / IMPORTANT 21 / STANDARD 14 (paramétrables). Ruling : plus long pour une pièce vitale (plus prudent) — si faux : valeurs à changer dans l'écran des paramètres.
- Point 4 : une ligne jamais réglée (ni appliquée ni forcée) reçoit sa première proposition comme valeurs appliquées, au recalcul (mensuel, « Recalculer ») ou au premier contrôle après un mouvement ; le jeu garde son propre budget (`apply_first=False`). Ruling : « le plus pratique » = les règles 9 et 10 marchent sans action du magasinier — coût si faux : des DA brouillon plus tôt que voulu.
- Point 6 : badge et filtre « sous le point de commande » = disponible + en commande (comme la règle 9) ; « sous le stock de sécurité » reste sur le disponible (risque physique). Info-bulle sur le badge.
- Point 8 : conditionnement et minimum du fournisseur principal (unités d'achat → unités de sortie par le facteur de l'article, sauf fournisseur vendant à l'unité de sortie), quantité arrondie aux conditionnements entiers ; bloc « Conditionnement » dans l'onglet, « par N » dans les propositions.
- Point 9 : demandeur = responsable du magasin, sinon un administrateur ; le responsable du magasin reçoit aussi l'alerte de la règle 10.
- Point 12 : les lignes couvertes en partie par une commande en route restent proposées (en-commande affiché et déduit).
- Défauts corrigés : écran des paramètres (`/replenishment/settings/`, page `/stock/replenishment/settings`) ; propositions en lots (test : nombre de requêtes constant) ; lecture sans création de ligne de stock.
- Historique : valeurs lisibles côté serveur (`kind`, `old_display`, `new_display`) ; frise par jour, tableau Champ / Avant / Après, filtre par action (sur la page affichée). Ruling : filtre côté écran sur la page chargée — si faux : filtrer côté serveur.
- Classification : tuiles + onglets, « pièce de rechange » dans la section (titre, menu « Classification des pièces », pondération). Ruling : les tuiles de politique ne filtrent pas (pas de filtre politique dans l'API de la liste).
- Fournisseur cliquable : conditions, classement, synthèse de l'historique des commandes.
- Personnel : une entrée de menu « Personnel » (surbrillance sur les trois pages), onglets Personnel / Organigramme / Équipes selon les droits.
- Écart de méthode : tests de l'historique et de la matrice écrits avec ou juste après le code (pas vus échouer seuls) ; les autres vus en rouge d'abord.
Vérifications : backend 1201 passed, ruff, format, makemigrations --check, schéma identique ; frontend 348 passed, lint, typecheck, format:check, build ; essai API sur la base de développement 6/6 ; restart backend worker beat.
Aucune migration nouvelle (paramètres dans `Organisation.settings`).
