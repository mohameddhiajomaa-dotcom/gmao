# Bloc 2 « Coûts du personnel » — conception

Retours de l'utilisateur du 2026-11-17 (7 blocs ; bloc 2 dans l'ordre proposé, confirmé le 2026-11-17 : « continuer le travail commencer par le bloc 1 avec votre ordre »). Choix de l'utilisateur du 2026-11-17 : **« Réel, montants réservés »**.

## Pourquoi

« L'approche du coût standard n'est pas correcte : chaque personne a son propre salaire. » Aujourd'hui (D25, E31) les heures d'OT sont valorisées au coût standard du métier et de la catégorie, pour qu'un OT lisible par beaucoup ne révèle pas un salaire ; les taux individuels existent mais ne servent à rien. L'utilisateur veut des coûts d'OT, de machine et d'indicateurs justes.

Deuxième demande : « les informations d'organisation du personnel ne sont pas incluses dans le profil ». La fiche ne montre qu'une ligne de faits en tête (service, responsable, équipe, site) ; pas de chef d'équipe, pas de collaborateurs, pas de poste du jour, et l'utilisateur connecté n'a pas d'accès direct à sa propre fiche.

## Principe (validé)

1. **Valorisation au salaire réel** : chaque pointage est valorisé au **taux individuel** de la personne à la date du pointage ; à défaut, au coût standard de son métier (**signalé**) ; à défaut, sans coût (« incomplet », comme aujourd'hui).
2. **Montants réservés** : les montants de main-d'œuvre — et tout total qui les contient — ne sont visibles que du **responsable maintenance, de la Direction et de l'administrateur**. Les autres rôles voient les **heures**, les pièces, la sous-traitance et la perte de production, pas les dinars de main-d'œuvre.

## Choix de conception (les miens, à vérifier)

1. **Taux appliqué** (`people.services.rates.applicable_rate(employee, on) -> (rate, basis)`) : taux individuel couvrant la date, sinon `standard_cost` ; `basis` ∈ `INDIVIDUAL`, `STANDARD`, `NONE`. `TimeEntry.rate_basis` enregistré à chaque valorisation. Coût prévu d'une affectation nominative : même taux à la date du créneau ; affectation au métier seul : coût standard du métier en catégorie Technicien (inchangé).
2. **Permission** `work.view_labor_cost` (« Voir les coûts de main-d'œuvre », permission de `WorkOrder`), par site : responsable maintenance, administrateur (tout), Direction (par `VIEW_ALL`, la permission n'est pas sensible). Le taux individuel lui-même reste réservé à l'administrateur (E31) : le responsable voit des coûts d'OT, pas la fiche de paie.
3. **Masquage côté serveur** (jamais seulement dans l'interface), sans la permission sur le site de l'OT : `null` pour `labor_cost`, `estimated_cost`, `total_cost` de l'OT ; `planned.labor`, `planned.total`, `actual.labor`, `actual.total` du coût de l'OT ; `planned_cost` d'une affectation ; `hourly_rate` et `cost` d'un pointage ; colonne « Coût total » de l'export des OT vide ; indicateurs de coûts : main-d'œuvre et totaux à `null` (résumé, par mois, répartition) — pièces, sous-traitance et perte de production restent. Un champ `labor_cost_visible` (booléen) indique à l'interface pourquoi un montant manque.
4. **Changement de taux** : ajouter, modifier ou supprimer un taux individuel **revalorise** les pointages de la personne sur la période touchée, puis recalcule les coûts des OT concernés (clôturés compris : le coût d'un OT passé devient juste). Même chose pour un coût standard : revalorisation des pointages valorisés au standard de ce métier et de cette catégorie sur la période. Un import de taux revalorise une fois à la fin.
5. **Reprise de l'historique** : commande `revalue_labor_costs` (tous les pointages de l'organisation, avec un résumé : nombre de pointages, écart total) ; la migration n'appelle pas les services ; le jeu de démonstration l'exécute.
6. **Écran Coûts de l'OT** (lecteur autorisé) : main-d'œuvre détaillée par personne (heures, montant), marque « coût standard » sur une ligne sans taux individuel, « sans taux » sinon ; lecteur non autorisé : heures seules, « — » pour les montants, total « hors main-d'œuvre » libellé comme tel. Les cartes de coûts de la page Indicateurs et de la fiche machine suivent la même règle.
7. **Organisation dans le profil** : onglet **« Organisation »** de la fiche du personnel : site, service (et son responsable), équipe (chef d'équipe, membres), responsable direct (N+1) et collaborateurs directs, poste occupé, métiers (principal et secondaires) et catégorie, calendrier et poste du jour, lien vers l'organigramme centré sur la personne. Lecture selon les droits actuels de la fiche (le technicien lit la sienne).
8. **« Mon profil »** dans le menu de l'utilisateur : ouvre sa propre fiche du personnel (masqué si aucun lien entre le compte et une fiche).
9. **Jeu** : taux individuels pour les 23 internes (aujourd'hui 3), de 92 % à 112 % du standard de leur métier, source « Contrat de travail », puis revalorisation de l'historique.

## Hors périmètre

- Charges patronales, primes, heures supplémentaires majorées : le taux horaire saisi est un coût chargé (comme le coût standard aujourd'hui).
- Coût réel des intervenants externes autre que leur taux individuel (facturation de la sous-traitance inchangée).

## Écart

**E56** : SPEC 9.1 et D25 (« OT valorisés au coût standard ») et E31 (5) (« le taux individuel ne valorise pas les OT ») sont remplacés par la valorisation au taux individuel avec montants réservés. Justification : demande explicite de l'utilisateur, la confidentialité visée par D25 est tenue par la permission `work.view_labor_cost`.

## Découpage

- **Plan 2.1** « Coût réel et confidentialité » : taux applicable, permission, masquage, revalorisation, commande, écrans des coûts, jeu.
- **Plan 2.2** « Organisation dans le profil » : API d'organisation d'une personne, onglet « Organisation », « Mon profil ».
