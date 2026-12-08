# Lot 26 « PWA hors-ligne et livraison 3 » — conception

> Lancé le 2026-11-22 (« Continuer »). Référence : SPEC 15 (application mobile technicien : mes OT du jour, scan, chronomètre, checklist, photos avant/après, pièces, codes, signature, DI, mode hors-ligne complet avec synchronisation et conflits) ; conception `00` D7 (UUID créés côté client), D10 (file d'opérations, clé d'idempotence, verrou optimiste), `01` § 6 (PWA hors-ligne), `03` § 20 (`/mobile/bootstrap/`, `/mobile/sync/`), `04` § 4 (application mobile technicien) et § 3.1 (widgets par rôle). Écart **E81**. Dernier lot de la phase 3 : il se termine par la livraison 3 (jeu, README) et la validation de la phase par l'utilisateur.

## Découpage

Quatre plans, dans cet ordre (chaque plan s'appuie sur le précédent) :

1. **26.1 « API mobile : instantané, synchronisation, photos »** (backend).
2. **26.2 « Coquille PWA, base locale et moteur de synchronisation »** (front, sans écran métier).
3. **26.3 « Écrans terrain »** (`/terrain` : Mes OT, fiche OT terrain, Scanner, Nouvelle DI, Synchro).
4. **26.4 « Widgets de la phase 3 et livraison 3 »**.

## Mes choix (à vérifier)

1. **Placement** : les modèles, services et vues de la synchro vont dans l'app `work` (`/mobile/bootstrap/`, `/mobile/sync/`, `/mobile/photos/`), pas dans `core` comme l'écrit `03` § 20 : les opérations sont celles des OT et des DI, et `core` ne dépend pas de `work`.
2. **Idempotence** : chaque opération porte une clé (UUID créé sur le téléphone). Le serveur garde **chaque résultat** (appliqué, conflit, refusé) dans `SyncOperation`, unique par (utilisateur, clé) : renvoyer la même clé rend le même résultat, sans second effet ; la clé d'un autre utilisateur ne donne accès à rien. Chaque opération s'exécute dans son propre point de sauvegarde : un refus n'annule pas les autres. Les opérations gardées sont effacées après 30 jours (tâche de nuit).
3. **Heure de saisie** : chaque opération porte l'heure du téléphone (`at`). Le serveur l'utilise là où il mettait l'heure de réception : début et fin du chronomètre (donc les heures pointées), réalisation d'une tâche, étape de consignation, début et fin réels de l'OT, signature, date de la DI. Une heure dans le futur est ramenée à l'heure du serveur ; une saisie de plus de 7 jours est refusée (« à ressaisir au bureau ») ; une semaine dont la feuille de temps est soumise ou validée refuse ses pointages, comme à l'écran.
4. **Opérations hors-ligne** :
    - démarrer l'OT, le terminer ;
    - chronomètre : démarrer, arrêter ;
    - étape de consignation faite (la vérification par une seconde personne reste en ligne) ;
    - résultat d'une tâche (OK, NOK, sans objet, mesure, observation) ;
    - sortie d'une pièce prévue, ou d'une pièce ajoutée sur place (article du stock du site) ;
    - clôture (codes de défaillance, défaillance constatée, rapport) ;
    - signature ;
    - nouvelle DI ;
    - photos avant et après de l'OT, photos de la DI (envoyées après les opérations).
5. **Démarrer et Terminer** : le serveur choisit la transition du workflow qui mène de l'état actuel à un statut « En cours » (ou « Terminé ») permise à l'utilisateur ; l'OT déjà dans cet état → appliqué sans effet. Les conditions (consignation, permis, chronomètre arrêté) sont vérifiées **à la synchro**. L'instantané dit, pour chaque OT, si Démarrer et Terminer sont permis à l'utilisateur.
6. **Résultats** : `APPLIED` (y compris « déjà fait »), `CONFLICT`, `REJECTED` (règle métier, droit, saisie invalide : message et erreurs), `HELD` (pas traitée : une opération précédente du même OT ou de la même DI n'est pas passée ; elle reste dans la file, le serveur ne la garde pas). L'ordre des saisies d'un même OT est ainsi toujours respecté.
7. **Conflits** :
    - **Champs** (résultat de tâche, clôture) : l'opération envoie la valeur connue au dernier passage et la nouvelle ; conflit seulement si la valeur du serveur a changé entre-temps **et** diffère de la nouvelle. Le détail par champ (« Votre saisie » / « Sur le serveur ») s'affiche à l'écran Synchro : « Garder ma saisie » (renvoi forcé) ou « Garder celle du serveur » (abandon). Le numéro de version n'est pas comparé : les changements faits par le téléphone lui-même (démarrage, pointage) ne créent pas de faux conflit.
    - **Stock insuffisant** à la synchro : conflit avec la quantité disponible ; « Sortir le disponible » (la rupture est enregistrée comme à l'écran), « Modifier la quantité » ou « Abandonner ».
    - **Refus** : « Réessayer » (après avoir levé la cause, par exemple la consignation saisie au bureau) ou « Abandonner ».
8. **Droits** : chaque opération passe exactement les contrôles de l'écran correspondant (exécuter l'OT, sortie de stock, permission de la transition, création de DI sur le site) ; un OT invisible pour l'utilisateur → refus « OT inconnu ».
9. **Instantané** (`GET /mobile/bootstrap/`), **complet à chaque fois** (pas de changements depuis un curseur : un technicien a peu d'OT ; taille mesurée sur le jeu) :
    - profil (utilisateur, salarié, sites) ;
    - mes OT : chef d'intervention, affecté ou chronomètre en cours ; états approuvé à terminé ; prévus jusqu'à J+7, sans date, ou en cours ; avec tâches, étapes de consignation, permis valide ou non, pièces prévues et disponible au magasin, champs de clôture, signature, « Démarrer »/« Terminer » permis, mon chronomètre en cours ;
    - machines de mes sites (code, nom, emplacement, QR) pour le scan et la DI ;
    - articles stockés de mes sites avec le disponible par magasin ;
    - codes de défaillance et symptômes.
    **Aucun montant** n'y figure (règle E56 respectée par construction).
10. **PWA** : vite-plugin-pwa (Workbox) : manifeste « GMAO Project » installable (`start_url` `/terrain`, plein écran, icônes 192, 512 et masquable) ; l'application est mise en cache, les pages renvoient vers `index.html` sauf `/api`, `/admin`, `/static`, `/media` ; **aucune réponse d'API dans le cache du service worker** (les données vivent dans IndexedDB). Nouvelle version : message « Nouvelle version disponible » avec « Recharger » (pas de rechargement automatique au milieu d'une signature). Le service worker n'existe que dans l'application construite (Nginx), pas avec le serveur de développement ; en production il faut **HTTPS** (ou `localhost`).
11. **Base locale** (Dexie) : une base par utilisateur (`gmao-terrain-<id>`) : instantané, file d'opérations, photos (en `ArrayBuffer` avec leur type), état de synchro. Stockage persistant demandé au navigateur. **Déconnexion** : avertissement s'il reste des saisies non envoyées (« elles seront perdues »), puis la base est effacée. Un autre utilisateur qui se connecte sur le même téléphone ne voit rien du précédent ; la base du précédent n'est effacée que si elle n'a plus rien à envoyer.
12. **Session hors-ligne** : `/terrain` s'ouvre sans réseau avec le dernier utilisateur connecté sur ce téléphone (identifiant et nom gardés dans `localStorage`) et ses données locales ; bandeau « Hors-ligne : vos saisies seront envoyées au retour du réseau ». Une panne réseau ne déconnecte pas ; seul un refus du serveur (session expirée) demande de se reconnecter, et la synchro attend : après reconnexion du **même** utilisateur, la file part ; un autre utilisateur ne l'envoie jamais.
13. **Synchronisation** : à l'ouverture, au retour du réseau (`online`), toutes les 60 s en ligne, 2 s après chaque saisie, et par « Synchroniser maintenant ». Lots de 50 opérations au plus, dans l'ordre de saisie ; puis les photos une à une ; puis l'instantané. Pas de Background Sync (absent d'iOS). L'écran se met à jour tout de suite : l'instantané est relu avec les opérations en attente par-dessus (chronomètre, résultats, sorties, statut).
14. **Écrans** (`/terrain`, sans le menu latéral, barre du bas « Mes OT · Scanner · + DI · Synchro (n) », lien « Version bureau ») :
    - **Mes OT** : en cours, du jour et en retard, puis « À venir (7 jours) » ; cartes avec priorité, code, machine, emplacement, créneau, statut, chronomètre.
    - **Fiche OT terrain** : grand chronomètre, Démarrer et Terminer, puis Sécurité (consignation, permis) → Tâches → Pièces → Photos avant/après → Clôture (codes, rapport, signature après « Terminer »). Remplacement de composant, retour de pièce et pièces sérialisées : en ligne, par la fiche OT du bureau.
    - **Scanner** : QR d'une machine → fiche allégée de l'instantané (code, nom, emplacement, mes OT dessus) avec « Nouvelle DI » et, en ligne, « Fiche complète ».
    - **Nouvelle DI** : machine (scan ou recherche dans les machines gardées), titre, description, urgence, production arrêtée, photos ; la DI apparaît « en attente » jusqu'à la synchro.
    - **Synchro** : dernière synchro, saisies en attente, conflits et refus avec leurs choix.
15. **Photos** : deux nouveaux types de document « Photo avant » et « Photo après » (visibles dans les pièces jointes de l'OT au bureau) ; la DI garde « Photo ». Taille : la limite actuelle des documents.
16. **Widgets de la phase 3** (comparaison du tableau `04` § 3.1 avec ce qui existe) : « Incidents à traiter » (incidents et presque-accidents ouverts ou en cours, les plus graves d'abord ; HSE, Responsable maintenance, Direction) et « Actions AMDEC » (actions préconisées non faites, en retard d'abord ; Responsable maintenance, Méthodes). Les autres widgets de la phase 3 existent déjà (rotables, demandes de prix, formations, feuilles de temps, EPI, accueils sécurité dans « Habilitations à renouveler » : vérifié au plan 26.4).
17. **Jeu de démonstration** : le technicien de démonstration a des OT du jour et de la semaine (tâches, pièces, une consignation) pour essayer l'application terrain ; aucune opération de synchro n'est préparée d'avance.

## Hors lot (consigné dans E81)

- Sorties et comptages d'inventaire par scan hors-ligne, scan d'article ou d'emplacement (`01` § 6) : en ligne.
- Plan du bâtiment hors-ligne (bouton « Plan » de `04` § 4) : en ligne.
- Espace personnel hors-ligne : en ligne.
- Instantané par changements depuis un curseur (`03` § 20) : instantané complet.
- Remplacement de composant, retours de pièces, pièces sérialisées : en ligne.
