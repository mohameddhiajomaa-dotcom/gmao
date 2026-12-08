# SDD ledger — plan: docs/superpowers/plans/2026-11-21-phase3-lot21-2-ecrans-demandes-de-prix.md
Spec: docs/superpowers/specs/2026-11-21-lot21-demandes-de-prix-design.md
Execution: native (pas de dépôt Git : pas de commit)
Baseline front : vitest 554 passed, 4 failed (3 téléversements sous Node 24.22.3 ; planning sous charge).
Pre-flight: T1 produit les hooks et types consommés par T2–T5 ; T4 consomme `RfqPage` (onglet) de T3. Un seul exécutant.
Task 1: Ruling: écrans dans `features/purchasing/rfqs/` (api, labels, RfqsPage chargée à la demande, RfqPage, RfqSuppliersSection, QuoteDialog, RfqComparison, ReasonDialog séparé pour éviter un import circulaire) ; entrée de menu « Demandes de prix » (icône Scale) après « Bons de commande » ; historique de la demande (`HISTORY.rfqs`) — coût : nul.
Task 2: Ruling: la boîte « Nouvelle demande de prix » ne choisit pas les fournisseurs : ils se consultent sur la fiche, où les suggestions (conditions d'achat, rang) sont calculées par le serveur pour les articles de la demande — coût : un écran de plus avant l'envoi.
Task 2: Ruling: « Demander des prix » est un bouton de la boîte « Créer le BC » (lignes cochées → `/purchasing/rfqs?new=1&lines=…`) ; page Risques : action « Demande de prix » du menu de ligne (`?new=1&item=…`) — coût : nul.
Task 3: Ruling: échec d'une action confirmée (envoi, clôture) : message de l'API en toast et boîte refermée (le `ConfirmDialog` commun ne garde pas la boîte ouverte sans rejet non géré) — coût : rouvrir la boîte après correction.
Task 1-5: Ruling: tests d'écran écrits après les écrans (RED non observé) — coût : moindre preuve sur l'interface.
Task 1-5: complete (tests: vitest src/features/purchasing/rfqs → 5 passed ; tsc, eslint, prettier OK)
Final verification (front statique, 2026-11-21) : tsc OK, eslint 0 erreur (1 avertissement ancien, MovementsTab), prettier OK, build OK (page « Demandes de prix » chargée à la demande : 8,6 Ko).
Final review: self-review (pas de sous-agent : l'utilisateur n'en a pas demandé).
Final: fixed comparatif : la boîte « Retenir » retrouvait la colonne du fournisseur par référence d'objet (vide après un rafraîchissement des données) → recherche par `rfq_supplier` (sans test dédié : comportement de rafraîchissement non simulé).
Final: minor (deferred): annuler un BC issu d'une offre (ou retirer sa ligne) ne remet pas la ligne en jeu dans la demande de prix encore ouverte : la ligne reste « retenue » ; clôturer la demande libère la ligne de DA.
Final: minor (deferred): la devise d'une offre est saisie en texte libre (3 lettres), sans liste des devises connues.
Final: minor (deferred): pas de relance automatique des fournisseurs qui n'ont pas répondu (relance à la main, non-objectif de la conception).
Final verification (front, 2026-11-21, seul, après la suite backend) : vitest 120 fichiers → 560 passed, 3 failed = les 3 téléversements connus (Node 24.22.3, environnement, hors lot) ; planning vert.
Task 6: complete (README section lot 21 et parcours, CLAUDE.md, 00-synthese § 5.5 et E76 ; vérifications ci-dessus)
Final: essai à blanc sur la base de développement (transaction annulée) : DP-2026-00004 s'envoie (Siemens, Fanuc Europe ont une adresse) ; DP-2026-00001 : « Retenir » Électro-Maintenance (3 lignes) puis Schneider (1 ligne) → 2 BC brouillons, demande close. Parcours du README confirmés.
Final: doc corrigée : 04 § 3.10 et choix 12 de la conception (les fournisseurs s'ajoutent sur la fiche, pas dans la boîte de création).
Final: minor (deferred): le widget « DA à traiter » liste encore une DA approuvée dont les lignes sont en demande de prix ; dans « Créer le BC », ces lignes sont grisées.
Final: minor (deferred): la liste des demandes de prix calcule les destinataires de chaque fournisseur (`recipients`) sans précharger ses contacts : environ deux requêtes par fournisseur sur une page.
