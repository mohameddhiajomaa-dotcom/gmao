# Lot 14 — Compétences et habilitations (phase 2B) : conception

Date : 2026-11-17. Statut : lancé par l'utilisateur (« lancer lot 14 ») ; conception écrite à partir de SPEC 9.4, 9.5, règle 13 et de la conception (02 § 11, 03, 04 § 3.8), choix techniques à vérifier dans le compte rendu.

## Intention

Savoir qui sait faire quoi (matrice de polyvalence, formation sur les machines) et qui a le droit de faire quoi (habilitations, aptitude médicale), pour que l'affectation d'un OT respecte les habilitations exigées (règle 13) et que le lot 17 (affectation intelligente) puisse filtrer les candidats.

## Périmètre

- **SPEC 9.4** : référentiel de compétences par métier ; niveau 1 à 4 par personne ; compétences par machine (formé, autorisé) ; matrice personnes × compétences colorée ; niveau cible par fonction, écarts = besoins de formation ; alerte sur les compétences critiques détenues par une seule personne.
- **SPEC 9.5** : types d'habilitation paramétrables (électriques NF C 18-510, conduite d'engins, hauteur, ATEX, secourisme, permis de feu) ; habilitation : obtention, expiration, organisme, justificatif scanné ; aptitude médicale : statut et validité seulement ; alertes 60 et 30 jours avant expiration à la personne et à son responsable.
- **Règle 13** : une habilitation absente ou expirée retire la personne des intervenants possibles des OT qui l'exigent ; contrôle paramétrable (blocage ou avertissement) ; tout forçage est justifié et historisé.
- Hors périmètre : plan de formation et formations (phase 3, règle 20), intervenants externes et accueil sécurité (phase 3, règle 14), affectation intelligente (lot 17).

## Décisions (mes choix, l'utilisateur ayant lancé le lot sans trancher)

1. **Deux plans** : 14.1 « Compétences et formation machine » ; 14.2 « Habilitations, aptitude et règle 13 ».
2. Compétences : référentiel de l'organisation (`Skill` : code, nom, métier facultatif, critique) ; niveaux saisis par le responsable maintenance (site de la personne) ou le chef d'équipe pour son équipe ; chaque niveau garde sa date et son évaluateur ; « critique détenue par une seule personne » = au plus une personne active au niveau 3 ou plus.
3. Niveau cible par fonction (`TargetSkillLevel`), écart = cible − niveau (> 0) ; la matrice affiche la cible de la fonction de chaque personne.
4. Formation machine (`MachineQualification`) sur une machine (racine), niveau « Formé » ou « Autorisé », date, autorisé par, validité facultative.
5. Habilitations : types paramétrables (jeu de base NF C 18-510, CACES, travail en hauteur, ATEX, SST, permis de feu), validité par défaut en mois, jours d'alerte (60 et 30) ; justificatif = document joint à l'habilitation ; aptitude médicale dans « Données sensibles » (accès journalisé, comme le contact d'urgence).
6. Alertes : tâche quotidienne (7 h 15) qui notifie la personne et son responsable hiérarchique quand une habilitation ou l'aptitude atteint 60 puis 30 jours avant expiration (une seule fois par seuil) et le jour de l'expiration.
7. Règle 13 : un OT porte des habilitations requises (types), des compétences requises (niveau minimum) et « formation machine requise » ; à l'affectation d'un intervenant, le contrôle vérifie les habilitations valides à la date du créneau (sinon aujourd'hui), les compétences et la formation sur la machine de l'OT. Mode de l'organisation `Organisation.settings["certification_control"]` = `BLOCK` (défaut, conception) ou `WARN` ; en `BLOCK`, l'affectation est refusée sauf forçage par qui a le droit de planifier, avec motif obligatoire, historisé sur l'affectation (`check_result`, `override_reason`, `overridden_by`) ; en `WARN`, elle est acceptée avec avertissements (forçage enregistré de la même façon si l'utilisateur confirme).
8. Widgets : « Mes habilitations qui expirent » (technicien), « Habilitations de l'équipe qui expirent » (chef d'équipe), « Habilitations à renouveler » (responsable, RH) ; page « Habilitations à renouveler » avec export.
9. Jeu : ~20 compétences sur les cinq métiers, niveaux des 20 techniciens et chefs, cibles des fonctions, deux compétences critiques à détenteur unique, formations machine sur les machines critiques ; habilitations électriques et CACES de l'équipe, dont quelques-unes qui expirent sous 60 et 30 jours et une expirée ; exigences sur quelques OT ouverts.
