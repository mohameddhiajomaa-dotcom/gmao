# Bloc 1 « Défaillances standardisées » — conception

Retours de l'utilisateur du 2026-11-17 (7 blocs ; celui-ci d'abord). Approche validée le 2026-11-17 (« Oui c'est ça (responsable maintenance + méthode), commencer le développement »).

## Pourquoi

Les mêmes pannes portent plusieurs noms (« fuite d'huile », « échappement d'huile », « dégagement d'huile ») et faussent les analyses. Le demandeur ne sait pas toujours coder une défaillance ; de nouveaux modes apparaissent avec le temps. L'utilisateur veut des analyses fiables sans rien perdre : ni se fier au texte libre, ni à un code saisi de travers.

## Principe (validé)

1. **Le demandeur décrit un symptôme** observable (liste courte, facultative, « je ne sais pas » possible) et son texte libre.
2. **Le technicien code la défaillance à la clôture** : le **mode** (niveau « Problème » des codes existants), puis cause et remède ; chaque mode porte des **synonymes** qui guident la recherche.
3. **Rien ne se perd** : si aucun mode ne convient, « Autre — à classer » avec le constat du technicien ; l'OT entre dans la file **« Défaillances à classer »**, tenue par le **responsable maintenance et les méthodes**, qui rattachent le texte à un mode (il devient synonyme) ou créent un nouveau mode. Les analyses ne lisent que des modes standard ; un **taux de défaillances classées** montre ce qui reste.

## Objectifs

- Symptôme sur la DI ; mode, cause, remède standardisés à la clôture ; synonymes ; file « à classer » ; taux de classement.
- Onglet **« Défaillances »** de la fiche machine : historique des pannes et défaillances (début et fin d'arrêt, durée, symptôme, mode, cause, remède, composant, OT, perte de production) et **Pareto par mode**.
- **Pareto par mode** sur la page Indicateurs.

## Hors périmètre

- Criticité des défaillances G × F × D et AMDEC (SPEC 12, phase 3) : le mode standard en est la base.
- Rapprochement automatique des textes (IA, similarité) : seule la recherche par synonymes aide le technicien.

## Choix de conception (les miens, à vérifier)

1. **Symptôme** = liste de valeurs `symptom` (paramétrable comme les autres listes) : Fuite, Bruit anormal, Vibration, Surchauffe, Ne démarre pas, S'arrête en marche, Fumée ou odeur, Défaut sur la pièce produite, Autre. `WorkRequest.symptom` (facultatif) ; repris sur l'OT issu de la DI (`WorkOrder.symptom`) et modifiable par le technicien.
2. **Mode** = `FailureCode` de niveau `PROBLEM` ; `FailureCode.synonyms` (liste de textes), modifiable dans Administration › Codes de défaillance ; recherche insensible aux accents et à la casse sur libellé, code et synonymes.
3. **« Autre — à classer »** : `WorkOrder.failure_to_classify` et `failure_observed` (constat du technicien) ; la classe reste obligatoire. Règle 1 : un correctif se clôture avec la chaîne complète **ou** classe + « à classer » + constat (écart E55 à la règle 1).
4. **Classer** (`work.change_failurecode` sur le site : responsable maintenance et méthodes) : choisir mode, cause, remède — au besoin créer un nouveau mode, ou une cause, un remède sous le mode ; case « ajouter le constat comme synonyme » (cochée si on rattache à un mode existant). Possible sur un OT clôturé (seuls les codes changent) ; historique « Défaillance classée par … ».
5. **Défaillance** (définition E34) = correctif clôturé **avec codes ou à classer** ; MTBF et MTTR inchangés pour les OT déjà codés ; le Pareto montre une barre « À classer ».
6. **Taux de défaillances classées** = codées ÷ défaillances, dans les indicateurs ; widget d'accueil « Défaillances à classer » (responsable, méthodes).
7. **Onglet « Défaillances »** : correctifs non annulés de la machine et de ses composants (ouverts compris, marqués « en cours »), période par défaut 12 mois ; Pareto par mode (nombre et heures d'arrêt).
8. **Jeu** : symptômes, synonymes des principaux modes, symptômes sur les DI, trois défaillances d'historique « à classer » (dont « dégagement d'huile au vérin »).

## Découpage

- **Plan 1.1** « Symptômes, synonymes, à classer » : modèles, règle 1, file et action « Classer », écrans DI, clôture, codes, file.
- **Plan 1.2** « Analyses » : définition des défaillances, taux, Pareto (API, Indicateurs), onglet « Défaillances » de la fiche machine, widget, jeu.
