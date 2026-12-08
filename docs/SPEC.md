# RÔLE
Tu es un architecte logiciel senior et un développeur full-stack. Tu es expert en GMAO/EAM (Enterprise Asset Management) et en maintenance industrielle (NF EN 13306, NF EN 15341, ISO 55000, ISO 14224). Tu vas m'aider à concevoir et développer, étape par étape, une application web de GMAO complète. Elle s'inspire des fonctions d'IBM Maximo (Manage + Monitor/Health/Predict), avec une interface plus moderne et plus simple.

# CONTEXTE
- Nom de l'application : [NOM]. N'utilise jamais le nom, le logo ou la charte graphique d'IBM ou de Maximo.
- Cadre du projet : [projet personnel / PFE / produit commercial]. Le niveau attendu est professionnel : architecture propre, code maintenable, testé et documenté.
- Cibles : PME et ETI industrielles, multi-sites.
- Interface en français, avec i18n FR/EN prévue. Devise par défaut : TND (configurable). Fuseau horaire : Africa/Tunis.

# OBJECTIF
Gérer tout le cycle de vie des actifs et de la maintenance :
emplacements et machines → composants et paramétrage → personnel → demandes d'intervention → ordres de travail → maintenance préventive et prédictive → pièces de rechange, fournisseurs et achats → fiabilité et KPI.

Modules prioritaires : machines et composants, pièces de rechange, fournisseurs, localisation des machines, personnel.

# STACK TECHNIQUE (à respecter, sauf meilleure option justifiée)
- Backend :
  - Python 3.12+, Django 5 + Django REST Framework, PostgreSQL 16.
  - Celery + Redis pour les tâches planifiées (génération des OT préventifs, alertes, relances).
  - Authentification JWT (SimpleJWT) et documentation OpenAPI (drf-spectacular).
- Frontend :
  - React + TypeScript + Vite, Tailwind CSS + shadcn/ui.
  - TanStack Query + TanStack Table, React Hook Form + Zod.
  - Recharts pour les graphiques, FullCalendar et une librairie Gantt pour le planning.
  - react-leaflet + OpenStreetMap pour la carte, CRS.Simple pour les plans d'usine, Leaflet-Geoman pour le dessin.
- Mobile technicien : PWA installable, fonctionnant hors-ligne (IndexedDB + synchronisation).
- Prédictif : pandas + scikit-learn.
- Infrastructure : Docker Compose (db, redis, backend, worker, beat, frontend), fichier .env et script de seed.
- Qualité :
  - Tests : pytest + factory_boy, Vitest + Testing Library.
  - Lint : ruff, eslint, prettier.

# MODULES FONCTIONNELS

## 1. Organisation et administration
- Multi-organisations et multi-sites : chaque donnée est rattachée à un site.
- Rôles et permissions (RBAC), vérifiés côté API :
  - Administrateur
  - Responsable maintenance
  - Méthodes / Planificateur
  - Chef d'équipe
  - Technicien
  - Magasinier
  - Acheteur
  - RH (accès limité aux données du personnel)
  - Demandeur (tout employé)
  - Direction (lecture seule)
- Listes de valeurs paramétrables : types d'OT, priorités, métiers, codes de défaillance, unités, familles.
- Numérotation automatique paramétrable (ex. OT-2026-00001, DI-…, DA-…, BC-…).
- Journal d'audit sur les objets principaux : qui, quand, ancienne et nouvelle valeur.
- Notifications in-app et par e-mail : OT affecté, approbation requise, stock bas, PM en retard, habilitation expirée, commande en retard.
- Import et export Excel/CSV : machines, composants, articles, nomenclatures, fournisseurs, personnel, historique.

## 2. Machines et paramétrage

### 2.1 Fiche machine
- Identification :
  - code, désignation, famille (presse, convoyeur, compresseur, four, robot, CNC, etc.) ;
  - constructeur, modèle, année, n° de série, intégrateur ;
  - photo de la plaque signalétique, QR code imprimable.
- Caractéristiques :
  - alimentation (tension, puissance installée, air comprimé, eau) ;
  - dimensions et poids ;
  - capacité nominale (cadence en pièces/h) ;
  - régime d'exploitation (postes/jour, heures/an).
- Données de gestion :
  - statut : En service, En panne, En maintenance, À l'arrêt, Réformé ;
  - criticité A/B/C, calculée par une grille pondérée (sécurité, production, qualité, environnement, coût) ;
  - coût horaire d'arrêt, pour valoriser les pannes en perte de production ;
  - date d'achat, date de mise en service, coût d'acquisition, valeur de remplacement, fin de garantie.
- Documentation : notice, schémas électriques, pneumatiques et hydrauliques, plans, certificat CE, analyse des risques.
- Constructeur, SAV et prestataires : lien avec le module Fournisseurs (section 11).
- Attributs techniques dynamiques, définis par l'administrateur pour chaque famille de machine.
- Emplacement actuel (section 4). Une machine est un actif physique : elle peut être déplacée, et chaque mouvement est historisé.
- Onglets de la fiche : Général | Paramètres & recettes | Composants | Pièces de rechange | Compteurs & mesures | Plans préventifs | Historique OT | Coûts | AMDEC | Fournisseurs & SAV | Localisation | Documents.

### 2.2 Modèles de machine (templates)
- Un modèle regroupe : l'arborescence des sous-ensembles et composants, la nomenclature de pièces, les gammes préventives, les points de mesure et les paramètres.
- Créer une machine à partir d'un modèle copie toute cette structure automatiquement.

### 2.3 Paramétrage (réglages machine)
- Paramètres nominaux :
  - nom, catégorie (mécanique, électrique, process, sécurité) ;
  - valeur nominale, unité, tolérances min/max ;
  - indicateur « paramètre critique ».
- Recettes par produit ou référence fabriquée : un même paramètre peut avoir une valeur différente selon le produit (ex. température 140 °C ± 5 pour le produit X).
- Gestion des modifications (MOC) :
  - chaque modification est historisée (qui, quand, ancienne et nouvelle valeur, motif, OT lié) ;
  - un paramètre critique ne peut être modifié qu'après approbation.
- Programmes automates et logiciels : versions du programme PLC et du firmware, fichiers de sauvegarde joints et datés.
- Paramètres réels : relevés comparés aux valeurs nominales. Un écart hors tolérance déclenche une alerte, avec création d'une DI en option.

### 2.4 Compteurs
- Compteurs par machine ou composant : heures de marche, cycles, km, etc.
- Relevés datés, saisis manuellement ou importés.
- Ils alimentent les plans préventifs (section 7) et la durée de vie des composants (section 3).

## 3. Composants

### 3.1 Arborescence
- Machine → sous-ensembles (groupe moteur, hydraulique, armoire électrique, etc.) → composants (moteur, réducteur, roulement, vérin, capteur, variateur, etc.).
- Affichage sous forme d'arbre navigable, avec le statut de chaque élément.

### 3.2 Fiche composant
- Code, désignation, type, fabricant et sa référence, caractéristiques techniques.
- Criticité, statut, date de montage.
- Durée de vie prévue (en heures ou en cycles) et usage cumulé.
- Lien vers l'article de stock correspondant (la pièce de rechange qui le remplace).
- Modes de défaillance (lien avec l'AMDEC).

### 3.3 Composants sérialisés réparables (rotables)
- Ils ont leur propre n° de série et leur propre historique, indépendant de la machine.
- Cycle de vie : monté → déposé → en réparation (interne ou externe) → en stock réparé → remonté, éventuellement sur une autre machine.
- Historique de montage : machine, date de pose, date de dépose, motif, heures cumulées.

### 3.4 Remplacement et suivi
- Remplacer un composant via un OT met à jour, dans une même transaction :
  - la dépose de l'ancien composant (avec motif) ;
  - la pose du nouveau, sorti du stock ;
  - l'arborescence de la machine et le stock.
- Une alerte se déclenche quand l'usage cumulé atteint 90 % de la durée de vie prévue (seuil paramétrable).
- Le MTBF est aussi calculé par type de composant, toutes machines confondues.

## 4. Emplacements et localisation des machines

### 4.1 Hiérarchie des emplacements
- Site → bâtiment → niveau/étage → zone/atelier → ligne → poste.
- Deux notions distinctes :
  - l'emplacement est une position fonctionnelle fixe ;
  - la machine est un actif physique installé dans un emplacement, qui peut être déplacé.

### 4.2 Carte géographique
- Sites positionnés par GPS sur une carte OpenStreetMap.
- Au clic sur un site : résumé (machines en panne, OT ouverts, disponibilité).

### 4.3 Plan d'usine interactif
- Import du plan de chaque bâtiment ou niveau : PNG/JPG, PDF converti en image ou SVG. Calibrage de l'échelle en mètres.
- Mode édition :
  - placement des machines par glisser-déposer (coordonnées x/y, rotation, emprise au sol en option) ;
  - dessin de zones (polygones) : ateliers, lignes, zones dangereuses ou ATEX.
- Mode consultation :
  - zoom et déplacement sur le plan ;
  - icônes de machines colorées selon le statut en temps réel : vert en service, rouge en panne, orange en maintenance, gris à l'arrêt ;
  - badge indiquant le nombre d'OT ouverts ;
  - au clic sur une machine : fiche résumée (statut, OT en cours, prochaine PM, score de santé) et lien vers la fiche complète.
- Calques et filtres :
  - par famille, criticité, statut, OT en retard ;
  - carte de chaleur des pannes et des coûts par zone.
- Recherche « Où est la machine X ? » : le plan se centre sur la machine et la met en surbrillance.
- Autres éléments localisés sur le plan : magasins de pièces, points de consignation (sectionneurs, vannes, pour le LOTO), armoires électriques, équipements de sécurité.
- Sur mobile : depuis un OT, le technicien voit l'emplacement de la machine sur le plan.
- Le déplacement d'une machine sur le plan est historisé.

## 5. Demandes d'intervention (DI)
- Création rapide par n'importe quel utilisateur, sur le web ou sur mobile (scan du QR code de la machine).
- Contenu : machine, description, photo, urgence, arrêt de production (oui/non).
- Le responsable trie chaque DI : rejet motivé, fusion d'un doublon, ou conversion en OT pré-rempli.
- Le demandeur suit le statut de sa DI.

## 6. Ordres de travail (OT) — cœur du système
- Types d'OT : correctif, préventif systématique, préventif conditionnel, prédictif, amélioratif, réglementaire, sécurité.
- Workflow de statuts configurable. Par défaut :
  Brouillon → En attente d'approbation → Approuvé → Planifié → En attente de pièces → En cours → Terminé → Clôturé (+ Annulé).
  Chaque changement est historisé : date, utilisateur, commentaire.
- Contenu de l'OT :
  - Cible et priorité : machine, composant ou emplacement, priorité de 1 à 5, description, gamme associée.
  - Checklist de tâches, avec un résultat OK, NOK ou une valeur mesurée.
  - Ressources prévues et réelles : main d'œuvre (métier, intervenant, heures), pièces, outillage, sous-traitance.
  - Dates prévues et réelles, et temps d'arrêt machine (début/fin).
  - Sous-OT, pièces jointes, commentaires.
- Sécurité : permis de travail et checklist de consignation/déconsignation (LOTO). Si l'OT l'exige, cette checklist est obligatoire avant le passage « En cours ». Indiquer les EPI requis.
- Clôture d'un correctif :
  - codes de défaillance obligatoires selon la hiérarchie Classe → Problème → Cause → Remède (inspirée de l'ISO 14224) ;
  - rapport d'intervention et signature.
- Coût de l'OT calculé automatiquement : heures × coût horaire + pièces au CUMP + sous-traitance. Le coût d'arrêt (durée × coût horaire d'arrêt) est affiché à part.
- Export PDF du bon de travail.

## 7. Maintenance préventive
- Gammes opératoires réutilisables : tâches ordonnées, durée, métier, nombre d'intervenants, pièces, outils, consignes de sécurité, habilitations requises.
- Kits de pièces par gamme, réservés automatiquement à la génération de l'OT.
- Plans de maintenance (PM) liés à une machine, à un composant, à un emplacement ou à une route d'inspection (liste de machines).
- Déclencheurs possibles :
  - calendaire (date fixe ou glissante depuis la dernière réalisation) ;
  - compteur (toutes les N heures ou N cycles) ;
  - conditionnel (seuil sur une mesure) ;
  - combiné (le premier atteint).
- Génération automatique des OT par une tâche Celery quotidienne :
  - avec un délai d'anticipation (lead time) ;
  - sans doublon si l'OT précédent n'est pas clôturé (option).
- Prévisionnel des PM sur 12 mois en vue calendrier, avec le taux de réalisation.

## 8. Planification et ordonnancement
- Backlog des OT approuvés, filtrable.
- Vues calendrier et Gantt par technicien et par équipe, avec glisser-déposer pour affecter et planifier.
- Comparaison charge / capacité par métier et par semaine, calculée à partir des calendriers du personnel (section 9).
- Affectation intelligente des intervenants : voir section 9.9.

## 9. Personnel

### 9.1 Fiche personnel
- Identité professionnelle :
  - matricule, nom, prénom, photo ;
  - fonction / poste, service, site de rattachement, responsable hiérarchique ;
  - date d'embauche ;
  - type de contrat : CDI, CDD, intérim, stagiaire, sous-traitant ;
  - statut : actif, absent, inactif.
- Coordonnées professionnelles : téléphone, e-mail.
- Un contact d'urgence, visible uniquement par le responsable et les RH.
- Lien optionnel avec un compte utilisateur : un membre du personnel peut exister sans compte.
- Coût horaire :
  - par défaut, coût standard par métier et par catégorie, utilisé pour valoriser les OT ;
  - un taux individuel est possible, visible uniquement par l'administrateur.

### 9.2 Organisation du service
- Organigramme visuel du service maintenance : responsable, méthodes, chefs d'équipe, techniciens, magasiniers.
- Équipes par spécialité : mécanique, électrique, automatisme, utilités, etc.
- Régimes de travail : journée, 2×8, 3×8, avec rotation des équipes.
- Astreintes :
  - planning tournant, avec le contact de la personne d'astreinte ;
  - une DI urgente hors heures ouvrées notifie automatiquement la personne d'astreinte.

### 9.3 Calendrier et disponibilité
- Calendrier de travail individuel : horaires, jours fériés (paramétrables par pays et par site).
- Absences et congés : type générique (congé, formation, absence), sans aucun détail médical.
- Heures supplémentaires.
- La capacité de chaque équipe est recalculée automatiquement à partir de ces données et alimente le planning.

### 9.4 Compétences (matrice de polyvalence)
- Référentiel de compétences par métier (hydraulique, soudure, pneumatique, automatisme, variateurs, etc.).
- Niveau par personne et par compétence :
  - 1 = notions ;
  - 2 = autonome avec aide ;
  - 3 = autonome ;
  - 4 = expert / formateur.
- Compétences par machine : qui est formé et autorisé sur quelle machine.
- Affichage en matrice de polyvalence (personnes × compétences), avec un code couleur.
- Comparaison avec un niveau cible par poste : les écarts deviennent des besoins de formation.
- Alerte sur les compétences critiques détenues par une seule personne (risque de perte de savoir-faire).

### 9.5 Habilitations et aptitudes
- Types paramétrables :
  - habilitations électriques (ex. selon NF C 18-510 : B0, B1V, B2V, BR, BC, H0…) ;
  - conduite d'engins ;
  - travail en hauteur ;
  - ATEX ;
  - secourisme ;
  - permis de feu.
- Pour chaque habilitation : date d'obtention, date d'expiration, organisme, justificatif scanné.
- Aptitude médicale : uniquement le statut et sa date de validité, sans aucune donnée médicale.
- Alertes 60 et 30 jours avant expiration, envoyées à la personne et à son responsable.

### 9.6 Formations
- Plan de formation annuel, alimenté par les écarts de la matrice de compétences.
- Historique des formations : intitulé, date, durée, organisme, coût, évaluation.
- Une formation validée met à jour le niveau de compétence ou l'habilitation correspondante.

### 9.7 EPI et sécurité
- Dotation en EPI par personne : type, taille, date de remise, date de renouvellement prévue, avec alerte.
- Accueil sécurité : date et validité.
- Lien avec les incidents et presque-accidents déclarés lors des interventions.

### 9.8 Intervenants externes
- Personnel des prestataires, rattaché à la fiche fournisseur (section 11).
- Données suivies : habilitations, accueil sécurité, plan de prévention, période d'intervention, badge d'accès.

### 9.9 Affectation intelligente
- Lors de la planification d'un OT, le système propose les intervenants qui remplissent toutes les conditions :
  - disponibles sur le créneau ;
  - niveau de compétence suffisant ;
  - habilitation valide ;
  - formés sur la machine concernée.
- Les propositions sont triées par charge de travail.
- Le planificateur garde la décision finale. Tout forçage est justifié et historisé.

### 9.10 Temps et activité
- Pointage des heures par OT : chronomètre sur mobile, ou saisie manuelle.
- Feuille de temps hebdomadaire, validée par le chef d'équipe.
- Indicateurs par équipe : taux d'occupation, part préventif / correctif, temps réel par rapport au temps prévu.
- Indicateurs individuels :
  - visibles uniquement par le responsable ;
  - destinés à l'organisation et à la formation, pas à la surveillance.

### 9.11 Espace personnel (self-service)
- Chaque membre du personnel retrouve dans son espace :
  - ses OT ;
  - son planning et ses astreintes ;
  - ses heures ;
  - ses compétences, habilitations, formations et EPI.

### 9.12 Protection des données personnelles
- Conformité avec la loi tunisienne sur la protection des données personnelles (loi organique n° 2004-63), et avec le RGPD si l'application est utilisée dans l'UE.
- Collecte limitée au strict nécessaire.
- Accès aux données personnelles restreint par rôle (responsable maintenance, RH, administrateur) et journalisé.
- Export et suppression des données d'une personne sur demande, sauf l'historique technique des OT, qui est anonymisable.

## 10. Pièces de rechange et stock (module central)

### 10.1 Fiche article
- Codification structurée (famille-sous-famille-n°).
- Désignation normalisée : nom + caractéristiques clés (ex. « Roulement à billes 6205-2RS 25x52x15 »).
- Familles : mécanique, électrique, électronique, pneumatique, hydraulique, consommable, outillage.
- Unités : unité d'achat et unité de sortie, avec conversion (ex. achat par boîte de 10, sortie à l'unité).
- Références :
  - référence interne ;
  - référence du fabricant d'origine (OEM) ;
  - référence du constructeur de la machine ;
  - références équivalentes ou de substitution (interchangeabilité totale ou partielle, dans un sens ou dans les deux).
  Objectif : identifier qu'une pièce vendue cher par le constructeur est une pièce standard disponible moins chère ailleurs.
- Caractéristiques techniques par famille, photo, plan, fiche technique.
- Classification :
  - criticité : vitale / importante / standard ;
  - type : stratégique (stock de sécurité obligatoire même à faible rotation), consommable ou réparable ;
  - mode de gestion : stockée ou non stockée (achat à la demande).
- Traçabilité : par lot ou par n° de série, date de péremption (graisses, colles, joints), conditions de stockage.

### 10.2 Nomenclature « Où utilisé / Utilisé sur »
- Correspondance entre pièces et machines/composants, avec la quantité installée sur chaque machine.
- Depuis une machine : sa liste de pièces de rechange, avec le stock disponible de chacune.
- Depuis une pièce : toutes les machines qui l'utilisent.
- Import de la liste de pièces du constructeur depuis Excel.

### 10.3 Stock
- Magasins multiples, avec emplacements de rangement codifiés (allée-étagère-niveau-case).
- Quantités suivies : physique, réservée, disponible (= physique − réservée), en commande, en réparation.
- Réservation automatique des pièces prévues sur les OT approuvés.
- Étiquettes code-barres ou QR pour les articles et les emplacements. Sorties et inventaires par scan sur mobile.

### 10.4 Réapprovisionnement
- Paramètres par article et par magasin : stock min, stock max, stock de sécurité, point de commande.
- Calcul assisté des paramètres :
  - point de commande = consommation moyenne × délai fournisseur + stock de sécurité ;
  - stock de sécurité SS = z × σ × √L (z selon le taux de service visé selon la criticité, σ l'écart-type de la consommation, L le délai) ;
  - pour les pièces à faible rotation, approche basée sur la loi de Poisson ;
  - quantité économique de Wilson en option : Q* = √(2DS/H).
- Méthodes au choix : point de commande ou recomplètement périodique.

### 10.5 Mouvements
- Types : réception, sortie, retour, transfert inter-magasins, ajustement, mise au rebut (avec motif), envoi en réparation, retour de réparation.
- Toute sortie est imputée obligatoirement à un OT et à une machine, ou, pour les consommables, à un centre de coût.

### 10.6 Inventaire et valorisation
- Inventaire tournant, à une fréquence qui dépend de la classe ABC, et inventaire annuel.
- Validation des écarts par le responsable.
- Valorisation au CUMP. Valeur du stock par famille, par magasin et par machine.

### 10.7 Analyses
- Classes ABC (valeur consommée), croisées avec la criticité.
- Taux de rotation, stock dormant (aucun mouvement depuis X mois).
- Taux de service : sorties servies immédiatement / sorties demandées. Historique des ruptures.
- Pièces obsolètes : quand une machine est réformée, les pièces utilisées uniquement sur elle sont signalées.

## 11. Fournisseurs et achats

### 11.1 Fiche fournisseur
- Types : constructeur de machine (OEM), fabricant de composants, distributeur, réparateur, prestataire de maintenance.
- Coordonnées : raison sociale, identifiant fiscal, adresse, pays (local ou import).
- Contacts multiples avec leur rôle : commercial, technique, SAV.
- Conditions commerciales : conditions de paiement, devise, incoterm, minimum de commande, frais de port.
- Délai total d'approvisionnement : fabrication + transport + dédouanement pour l'import.
- Statut : agréé / en évaluation / bloqué. Documents : catalogues, contrats, certificats.

### 11.2 Conditions d'achat par article
- Un article peut avoir plusieurs fournisseurs. Pour chacun :
  - référence fournisseur, prix, devise, conditionnement, quantité minimale ;
  - délai et date de validité du prix ;
  - rang de préférence (fournisseur principal, secondaire).
- Historique des prix, avec un graphique de leur évolution.

### 11.3 Lien machine–fournisseurs et contrats
- Pour chaque machine : le constructeur, le SAV et les prestataires habilités à intervenir.
- Contrats de maintenance, de sous-traitance et garanties, avec dates d'échéance et alertes.

### 11.4 Demandes d'achat (DA)
- Une DA peut être créée de trois façons :
  - manuellement ;
  - automatiquement quand le stock passe sous le point de commande ;
  - depuis un OT, pour une pièce non stockée.
- Workflow d'approbation selon des seuils de montant.

### 11.5 Demandes de prix
- Une demande de prix (RFQ) part vers plusieurs fournisseurs.
- Les offres sont comparées dans un tableau (prix, délai, conditions), puis l'offre retenue devient un bon de commande.

### 11.6 Commandes et réceptions
- Bon de commande (BC) fournisseur.
- Suivi : date promise et relances automatiques. Les retards de livraison sont visibles directement sur les OT en attente de pièces.
- Réception totale ou partielle, qui met à jour le stock et le CUMP.
- Contrôle de conformité à la réception. Une non-conformité génère une réclamation et un retour fournisseur.

### 11.7 Évaluation automatique des fournisseurs
- Indicateurs :
  - taux de livraison à temps ;
  - taux de conformité des réceptions ;
  - écart entre délai réel et délai annoncé ;
  - respect des prix.
- Note globale pondérée et classement des fournisseurs.

### 11.8 Risque d'approvisionnement
- Une pièce vitale qui n'a qu'un seul fournisseur est signalée « source unique ».
- Un tableau de bord dédié regroupe les risques d'approvisionnement.

## 12. Fiabilité et AMDEC
- AMDEC par machine et par composant :
  - fonction, mode de défaillance, effet, cause, moyen de détection ;
  - criticité C = G × F × D, avec des grilles paramétrables ;
  - actions préconisées et criticité après actions.
- Une action AMDEC peut être convertie en plan préventif en un clic.
- Analyses automatiques à partir de l'historique :
  - Pareto des pannes (par machine, par mode de défaillance, par coût) ;
  - MTBF, MTTR, disponibilité ;
  - top 10 des machines critiques.
- Phase avancée : ajustement d'une loi de Weibull (β, η) sur les temps entre défaillances, et recommandation d'un intervalle préventif.

## 13. Surveillance d'état et prédictif (équivalent Monitor / Health / Predict)
- Points de mesure par machine (température, vibration, pression, courant…), avec unités, seuils d'alerte et seuils d'alarme.
- Sources des relevés : saisie manuelle, import CSV, ou API REST pour les capteurs IoT (MQTT en option).
- Un dépassement de seuil déclenche une alerte et crée automatiquement une DI ou un OT conditionnel.
- Score de santé de la machine (0–100) :
  - il combine l'âge rapporté à la durée de vie, l'état des mesures, les pannes récentes et le backlog ouvert ;
  - il s'affiche dans une matrice Santé × Criticité pour prioriser les actions et les investissements.
- Machine learning, en deux temps :
  - détection d'anomalies sur les séries de mesures (Isolation Forest) ;
  - puis estimation de la durée de vie résiduelle (RUL).
  Les résultats s'affichent sur la fiche machine.

## 14. Tableaux de bord et KPI (inspirés de NF EN 15341)
- Écran d'accueil personnalisé par rôle, avec des widgets : mes OT, OT en retard, approbations en attente, stock bas, PM de la semaine, habilitations à renouveler, commandes en retard.
- KPI filtrables par site, période et machine :
  - MTBF = temps de fonctionnement / nombre de défaillances ;
  - MTTR = temps total de réparation / nombre de réparations ;
  - Disponibilité = MTBF / (MTBF + MTTR) ;
  - part du préventif par rapport au correctif ;
  - taux de réalisation des PM ;
  - backlog en semaines de charge ;
  - coûts par machine et par mois, coût des arrêts, ratio coût / valeur de remplacement ;
  - délai moyen de prise en charge des DI ;
  - valeur du stock, rotation, taux de service magasin ;
  - taux de livraison à temps des fournisseurs.
- Export des rapports en PDF et Excel.

## 15. Application mobile technicien (PWA)
- Liste « Mes OT du jour » et scan de QR code (fiche et historique de la machine).
- Pendant l'intervention : chronomètre, checklist, photos avant/après, pièces consommées, codes de défaillance, signature.
- Localisation de la machine sur le plan d'usine.
- Sorties de magasin et inventaires par scan.
- Création de DI depuis le terrain.
- Accès à l'espace personnel.
- Mode hors-ligne complet, avec synchronisation et gestion des conflits au retour du réseau.

## 16. Assistant IA (phase finale, optionnel)
- Recherche en langage naturel dans l'historique (ex. « pannes du compresseur C-12 en 2026 »).
- Lors de la création d'un OT correctif : suggestion des causes probables et des remèdes, à partir des OT similaires passés.

# MODÈLE DE DONNÉES (entités minimales)
- Socle : Organisation, Site, Utilisateur, Rôle, ListeValeurs, Document, Notification, JournalAudit.
- Localisation : Emplacement (arbre : bâtiment, niveau, zone, ligne, poste), PlanUsine (fichier, échelle), PositionMachine (x, y, rotation, date), ZonePlan (polygone, type), PointSécurité.
- Machines et composants :
  - FamilleMachine, AttributFamille, ModèleMachine (template) ;
  - Actif (machine / sous-ensemble / composant, en arbre), MouvementActif ;
  - HistoriqueMontage, RéparationComposant ;
  - ParamètreMachine, Recette, ValeurParamètre, HistoriqueParamètre, ProgrammeAutomate ;
  - Compteur, RelevéCompteur, PointDeMesure, Mesure.
- Interventions : DemandeIntervention, OrdreTravail, HistoriqueStatutOT, TâcheOT, MainOeuvreOT, PièceOT, CodeDéfaillance, PermisTravail.
- Préventif : Gamme, TâcheGamme, KitPièces, PlanPréventif.
- Personnel :
  - Personnel, Service, Fonction, Équipe, RotationPoste, Astreinte ;
  - CalendrierTravail, JourFérié, Absence ;
  - Compétence, NiveauCompétence (personne × compétence), NiveauCible (poste × compétence), CompétenceMachine ;
  - TypeHabilitation, Habilitation, Formation, ParticipationFormation ;
  - DotationEPI, AccueilSécurité, Pointage, FeuilleTemps, IntervenantExterne.
- Pièces et stock : Article, ArticleÉquivalence, Nomenclature (machine/composant ↔ article, quantité installée), Magasin, EmplacementStock, StockArticle, Lot, NuméroSérie, ParamètreRéappro, MouvementStock, Réservation, Inventaire.
- Fournisseurs et achats : Fournisseur, ContactFournisseur, ArticleFournisseur, HistoriquePrix, MachineFournisseur (avec un rôle), Contrat, DemandePrix, Offre, DemandeAchat + Ligne, BonCommande + Ligne, Réception, NonConformitéRéception, ÉvaluationFournisseur.
- Fiabilité : AMDEC, LigneAMDEC.

Utilise des clés étrangères cohérentes et des index sur les champs filtrés. Applique une suppression logique (soft delete) à tout ce qui sert d'historique.

# RÈGLES MÉTIER CLÉS

## Interventions
1. Un OT correctif ne peut être clôturé que si les codes de défaillance, les heures réelles et le temps d'arrêt sont renseignés.
2. Une DI urgente avec arrêt de production passe la machine au statut « En panne ». La clôture de l'OT la remet « En service » et alimente les calculs MTBF, MTTR et disponibilité.
3. Les coûts remontent dans la hiérarchie : composant → machine → ligne → site.

## Machines et composants
4. Toute modification d'un paramètre critique exige un motif et une approbation. Elle est historisée.
5. La pose ou la dépose d'un composant sérialisé met à jour l'arborescence, l'historique de montage et le stock dans une seule transaction.
6. Le déplacement d'une machine (emplacement ou position sur le plan) est historisé.

## Pièces de rechange et fournisseurs
7. Aucune sortie de pièce sans OT ou centre de coût.
8. Toute pièce consommée sur un OT :
   - crée un mouvement de stock et décrémente le stock ;
   - impute son coût au CUMP à l'OT et à la machine.
9. Quand le stock disponible passe sous le point de commande, une DA est générée automatiquement, sauf si une DA est déjà ouverte.
10. Si le stock disponible d'une pièce vitale passe sous son stock de sécurité :
    - une alerte de haute priorité est émise ;
    - une DA urgente est créée vers le fournisseur principal.
11. Une pièce vitale à source unique apparaît dans le tableau de bord des risques d'approvisionnement.
12. La réforme d'une machine marque comme « à revoir » les pièces utilisées uniquement par cette machine.

## Personnel
13. Une habilitation absente ou expirée retire automatiquement la personne de la liste des intervenants possibles pour les OT qui l'exigent. Le contrôle est paramétrable (blocage ou avertissement) ; tout forçage est justifié et historisé.
14. Un intervenant externe sans accueil sécurité valide ne peut pas être affecté à un OT.
15. Une absence déclarée recalcule la capacité et signale les OT déjà planifiés sur la période, à réaffecter.
16. Une DI urgente hors heures ouvrées notifie automatiquement la personne d'astreinte.
17. On ne supprime jamais une personne qui a un historique : on la désactive.

## Sécurité des accès
18. Les permissions sont contrôlées dans l'API, pas seulement dans l'interface. Un utilisateur ne voit que les données de ses sites. L'accès aux données personnelles est restreint par rôle et journalisé.

# UX / UI
- Interface moderne, épurée et professionnelle, plus simple que Maximo :
  - barre latérale par module et recherche globale (Ctrl+K) ;
  - listes avec filtres avancés sauvegardables, colonnes configurables, actions groupées et export ;
  - fiches détaillées organisées en onglets ;
  - arborescences navigables pour les emplacements et les machines.
- Codes couleur cohérents pour les statuts, priorités et criticités. Mode sombre, design responsive.
- Formulaires validés, avec des messages d'erreur clairs en français.

# EXIGENCES NON FONCTIONNELLES
- Architecture modulaire, avec une app Django par domaine : core, locations, assets (machines et composants), people (personnel), work, preventive, inventory, purchasing, reliability, monitoring, analytics.
- API REST documentée, paginée, filtrable, avec une validation stricte.
- Sécurité :
  - mots de passe hachés, JWT avec refresh ;
  - CORS configuré, limitation de débit sur la connexion ;
  - aucun secret dans le code.
- Tests unitaires sur toute la logique métier : règles ci-dessus, calculs KPI, génération des PM, stock et réapprovisionnement, affectation intelligente. Tests d'API sur les endpoints principaux.
- Seed réaliste d'une usine du secteur [agroalimentaire / embouteillage / automobile…], pour que les tableaux de bord soient parlants dès le premier lancement :
  - 2 sites, 3 bâtiments, avec un plan d'usine d'exemple ;
  - ~60 machines hiérarchisées avec leurs composants et paramètres ;
  - 25 personnes (techniciens, chefs d'équipe, magasiniers) avec compétences et habilitations ;
  - 150 articles avec nomenclatures, 15 fournisseurs avec conditions d'achat ;
  - 20 gammes et ~300 OT répartis sur 18 mois.
- README complet : lancement en une commande avec Docker, comptes de démo pour chaque rôle, description de l'architecture.

# MÉTHODE DE TRAVAIL (très important)
1. Ne génère PAS tout le code d'un coup.
2. Commence par me proposer, puis attends ma validation :
   - l'architecture et l'arborescence du projet ;
   - le schéma de base de données (diagramme ER en Mermaid) ;
   - la liste des endpoints de l'API ;
   - une description textuelle des écrans principaux.
3. Développe ensuite phase par phase :
   - Phase 1 (MVP) :
     - socle : authentification, rôles, sites ;
     - hiérarchie des emplacements ;
     - fiche machine, modèles de machine, arborescence des composants ;
     - catalogue de pièces et nomenclature ;
     - fiche fournisseur de base ;
     - fiche personnel, services, équipes, métiers, coûts horaires ;
     - DI, OT correctif complet, tableau de bord de base.
   - Phase 2 :
     - gammes et plans préventifs avec génération automatique ;
     - planning calendrier/Gantt ;
     - stock complet, réapprovisionnement, DA, BC et réceptions ;
     - conditions d'achat par fournisseur ;
     - paramétrage machine et recettes ;
     - plan d'usine interactif ;
     - calendriers, absences, astreintes, matrice de compétences, habilitations avec alertes, affectation intelligente.
   - Phase 3 :
     - composants rotables ;
     - demandes de prix et évaluation des fournisseurs ;
     - analyses de stock, KPI avancés et rapports ;
     - AMDEC et fiabilité ;
     - carte géographique multi-sites et cartes de chaleur ;
     - formations, EPI, intervenants externes, feuilles de temps, espace personnel ;
     - PWA mobile hors-ligne.
   - Phase 4 :
     - compteurs, mesures et IoT ;
     - score de santé, ML prédictif, Weibull ;
     - assistant IA.
4. À la fin de chaque phase, fournis :
   - le code fonctionnel, les migrations et les tests ;
   - le seed mis à jour ;
   - les instructions pour lancer et tester ;
   - la liste de ce qui reste à faire.
5. Si une exigence est ambiguë, pose-moi la question au lieu de supposer. Justifie tout écart par rapport à cette spécification.

Commence maintenant par l'étape 2.
