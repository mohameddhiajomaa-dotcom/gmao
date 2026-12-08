# Complément du cahier des charges

> **⚠ ARCHIVE — remplacé par [SPEC.md](SPEC.md) le 2026-11-07.** SPEC.md fusionne ce complément et le cahier des charges initial, résout leurs chevauchements et corrige les phases. C'est lui qui fait foi. Ce fichier est conservé pour l'historique et n'est plus mis à jour.

> Texte fourni le 2026-11-07, conservé tel quel. À l'époque, il primait sur le cahier des charges initial : les sections A à H remplaçaient les sections 2, 8 et 9 en cas de chevauchement ; la section I remplaçait la section 7.

---

# COMPLÉMENT DE SPÉCIFICATION (PRIORITAIRE)
## Machines, composants, pièces de rechange, fournisseurs, localisation
Ces modules sont prioritaires. Ils détaillent et remplacent les sections 2, 8 et 9 en cas de chevauchement.

## A. Machines et paramétrage

### A1. Fiche machine
- Identification :
  - code, désignation, famille (presse, convoyeur, compresseur, four, robot, CNC, etc.) ;
  - constructeur, modèle, année, n° de série, intégrateur ;
  - photo de la plaque signalétique.
- Caractéristiques :
  - alimentation (tension, puissance installée, air comprimé, eau) ;
  - dimensions et poids ;
  - capacité nominale (cadence en pièces/h) ;
  - régime d'exploitation (postes/jour, heures/an).
- Données de gestion :
  - criticité et statut ;
  - coût horaire d'arrêt, pour valoriser les pannes en perte de production ;
  - date de mise en service, garantie, valeur de remplacement.
- Documentation : notice, schémas électriques, pneumatiques et hydrauliques, plans, certificat CE, analyse des risques.
- Contacts SAV du constructeur.
- Attributs techniques dynamiques, définis par l'administrateur pour chaque famille de machine.

### A2. Modèles de machine (templates)
- Un modèle regroupe : l'arborescence des sous-ensembles et composants, la nomenclature de pièces, les gammes préventives, les points de mesure et les paramètres.
- Créer une machine à partir d'un modèle copie toute cette structure automatiquement.

### A3. Paramétrage (réglages machine)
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

## B. Composants

### B1. Arborescence
- Machine → sous-ensembles (groupe moteur, hydraulique, armoire électrique, etc.) → composants (moteur, réducteur, roulement, vérin, capteur, variateur, etc.).
- Affichage sous forme d'arbre navigable, avec le statut de chaque élément.

### B2. Fiche composant
- Code, désignation, type, fabricant et sa référence, caractéristiques techniques.
- Criticité, statut, date de montage.
- Durée de vie prévue (en heures ou en cycles) et usage cumulé.
- Lien vers l'article de stock correspondant (la pièce de rechange qui le remplace).
- Modes de défaillance (lien avec l'AMDEC).

### B3. Composants sérialisés réparables (rotables)
- Ils ont leur propre n° de série et leur propre historique, indépendant de la machine.
- Cycle de vie : monté → déposé → en réparation (interne ou externe) → en stock réparé → remonté, éventuellement sur une autre machine.
- Historique de montage : machine, date de pose, date de dépose, motif, heures cumulées.

### B4. Remplacement et suivi
- Remplacer un composant via un OT met à jour, dans une même transaction :
  - la dépose de l'ancien composant (avec motif) ;
  - la pose du nouveau, sorti du stock ;
  - l'arborescence de la machine et le stock.
- Une alerte se déclenche quand l'usage cumulé atteint 90 % de la durée de vie prévue (seuil paramétrable).
- Le MTBF est aussi calculé par type de composant, toutes machines confondues.

## C. Pièces de rechange (module central)

### C1. Fiche article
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

### C2. Nomenclature « Où utilisé / Utilisé sur »
- Correspondance entre pièces et machines/composants, avec la quantité installée sur chaque machine.
- Depuis une machine : sa liste de pièces de rechange, avec le stock disponible de chacune.
- Depuis une pièce : toutes les machines qui l'utilisent.
- Import de la liste de pièces du constructeur depuis Excel.

### C3. Stock
- Magasins multiples, avec emplacements de rangement codifiés (allée-étagère-niveau-case).
- Quantités suivies : physique, réservée, disponible, en commande, en réparation.
- Étiquettes code-barres ou QR pour les articles et les emplacements. Sorties et inventaires par scan sur mobile.
- Kits de pièces pour les gammes préventives, réservés automatiquement à la génération de l'OT.

### C4. Réapprovisionnement
- Paramètres par article et par magasin : stock min, stock max, stock de sécurité, point de commande.
- Calcul assisté des paramètres :
  - point de commande = consommation moyenne × délai fournisseur + stock de sécurité ;
  - stock de sécurité SS = z × σ × √L (z selon le taux de service visé selon la criticité, σ l'écart-type de la consommation, L le délai) ;
  - pour les pièces à faible rotation, approche basée sur la loi de Poisson ;
  - quantité économique de Wilson en option : Q* = √(2DS/H).
- Méthodes au choix : point de commande ou recomplètement périodique.

### C5. Mouvements
- Types : réception, sortie, retour, transfert inter-magasins, ajustement, mise au rebut (avec motif), envoi en réparation, retour de réparation.
- Toute sortie est imputée obligatoirement à un OT et à un équipement, ou, pour les consommables, à un centre de coût.

### C6. Inventaire et valorisation
- Inventaire tournant, à une fréquence qui dépend de la classe ABC, et inventaire annuel.
- Validation des écarts par le responsable.
- Valorisation au CUMP. Valeur du stock par famille, par magasin et par machine.

### C7. Analyses
- Classes ABC (valeur consommée), croisées avec la criticité.
- Taux de rotation, stock dormant (aucun mouvement depuis X mois).
- Taux de service : sorties servies immédiatement / sorties demandées. Historique des ruptures.
- Pièces obsolètes : quand une machine est réformée, les pièces utilisées uniquement sur elle sont signalées.

## D. Fournisseurs de pièces de rechange

### D1. Fiche fournisseur
- Types : constructeur de machine (OEM), fabricant de composants, distributeur, réparateur, prestataire de maintenance.
- Coordonnées : raison sociale, identifiant fiscal, adresse, pays (local ou import).
- Contacts multiples avec leur rôle : commercial, technique, SAV.
- Conditions commerciales : conditions de paiement, devise, incoterm, minimum de commande, frais de port.
- Délai total d'approvisionnement : fabrication + transport + dédouanement pour l'import.
- Statut : agréé / en évaluation / bloqué. Documents : catalogues, contrats, certificats.

### D2. Conditions d'achat par article
- Un article peut avoir plusieurs fournisseurs. Pour chacun :
  - référence fournisseur, prix, devise, conditionnement, quantité minimale ;
  - délai et date de validité du prix ;
  - rang de préférence (fournisseur principal, secondaire).
- Historique des prix, avec un graphique de leur évolution.

### D3. Lien machine–fournisseurs
- Pour chaque machine : le constructeur, le SAV, les contrats de maintenance et les prestataires habilités à intervenir.

### D4. Demandes de prix
- Une demande de prix (RFQ) part vers plusieurs fournisseurs.
- Les offres sont comparées dans un tableau (prix, délai, conditions), puis l'offre retenue devient un bon de commande.

### D5. Suivi des commandes
- Date promise et relances automatiques.
- Les retards de livraison sont visibles directement sur les OT en attente de pièces.
- À la réception : contrôle de conformité. Une non-conformité génère une réclamation et un retour fournisseur.

### D6. Évaluation automatique des fournisseurs
- Indicateurs :
  - taux de livraison à temps ;
  - taux de conformité des réceptions ;
  - écart entre délai réel et délai annoncé ;
  - respect des prix.
- Note globale pondérée et classement des fournisseurs.

### D7. Risque d'approvisionnement
- Une pièce vitale qui n'a qu'un seul fournisseur est signalée « source unique ».

## E. Emplacements et localisation des machines

### E1. Hiérarchie
- Site → bâtiment → niveau/étage → zone/atelier → ligne → poste.

### E2. Carte géographique
- Technologie : react-leaflet + OpenStreetMap.
- Sites positionnés par GPS.
- Au clic sur un site : résumé (machines en panne, OT ouverts, disponibilité).

### E3. Plan d'usine interactif
- Technologie : react-leaflet avec CRS.Simple pour afficher un plan image, Leaflet-Geoman pour le dessin.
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

## F. Entités de données à ajouter
- Machines et paramétrage : FamilleMachine, ModèleMachine (template), ParamètreMachine, Recette, ValeurParamètre, HistoriqueParamètre, ProgrammeAutomate.
- Composants : Composant (actif enfant), HistoriqueMontage, RéparationComposant.
- Pièces de rechange : Article, ArticleÉquivalence, Nomenclature (machine/composant ↔ article, quantité installée), EmplacementStock, Lot, NuméroSérie, ParamètreRéappro.
- Fournisseurs : Fournisseur, ContactFournisseur, ArticleFournisseur, HistoriquePrix, DemandePrix, Offre, ÉvaluationFournisseur, NonConformitéRéception, MachineFournisseur (avec un rôle).
- Localisation : Bâtiment, Niveau, PlanUsine (fichier, échelle), PositionMachine (x, y, rotation, date), ZonePlan (polygone, type), PointSécurité.

## G. Règles métier supplémentaires
1. Aucune sortie de pièce sans OT ou centre de coût.
2. Si le stock disponible d'une pièce vitale passe sous son stock de sécurité :
   - une alerte de haute priorité est émise ;
   - une DA urgente est créée vers le fournisseur principal.
3. Toute modification d'un paramètre critique exige un motif et une approbation. Elle est historisée.
4. La pose ou la dépose d'un composant sérialisé met à jour l'arborescence, l'historique de montage et le stock dans une seule transaction.
5. La réforme d'une machine marque comme « à revoir » les pièces utilisées uniquement par cette machine.
6. Une pièce vitale à source unique apparaît dans un tableau de bord dédié aux risques d'approvisionnement.

## H. Répartition dans les phases
- Phase 1 :
  - fiche machine et modèles de machine ;
  - arborescence des composants ;
  - hiérarchie des emplacements ;
  - catalogue de pièces et nomenclature ;
  - fiche fournisseur de base.
- Phase 2 :
  - stock complet et réapprovisionnement ;
  - paramétrage machine et recettes ;
  - conditions d'achat par fournisseur ;
  - plan d'usine interactif.
- Phase 3 :
  - composants rotables ;
  - demandes de prix et évaluation des fournisseurs ;
  - analyses de stock ;
  - carte géographique multi-sites et cartes de chaleur.

---

## I. Personnel (remplace la section 7 « Main d'œuvre »)

### I1. Fiche personnel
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
- On ne supprime jamais une personne qui a un historique : on la désactive.

### I2. Organisation du service
- Organigramme visuel du service maintenance : responsable, méthodes, chefs d'équipe, techniciens, magasiniers.
- Équipes par spécialité : mécanique, électrique, automatisme, utilités, etc.
- Régimes de travail : journée, 2×8, 3×8, avec rotation des équipes.
- Astreintes :
  - planning tournant, avec le contact de la personne d'astreinte ;
  - une DI urgente hors heures ouvrées notifie automatiquement la personne d'astreinte.

### I3. Calendrier et disponibilité
- Calendrier de travail individuel : horaires, jours fériés (paramétrables par pays et par site).
- Absences et congés : type générique (congé, formation, absence), sans aucun détail médical.
- Heures supplémentaires.
- La capacité de chaque équipe est recalculée automatiquement à partir de ces données et alimente le planning (charge / capacité).
- Une absence déclarée signale les OT déjà planifiés sur la période, à réaffecter.

### I4. Compétences (matrice de polyvalence)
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

### I5. Habilitations et aptitudes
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
- Une habilitation expirée retire automatiquement la personne de la liste des intervenants possibles pour les OT qui l'exigent.

### I6. Formations
- Plan de formation annuel, alimenté par les écarts de la matrice de compétences.
- Historique des formations : intitulé, date, durée, organisme, coût, évaluation.
- Une formation validée met à jour le niveau de compétence ou l'habilitation correspondante.

### I7. EPI et sécurité
- Dotation en EPI par personne : type, taille, date de remise, date de renouvellement prévue, avec alerte.
- Accueil sécurité : date et validité.
- Lien avec les incidents et presque-accidents déclarés lors des interventions.

### I8. Intervenants externes
- Personnel des prestataires, rattaché à la fiche fournisseur (section D).
- Données suivies : habilitations, accueil sécurité, plan de prévention, période d'intervention, badge d'accès.
- Un intervenant externe sans accueil sécurité valide ne peut pas être affecté à un OT.

### I9. Affectation intelligente
- Lors de la planification d'un OT, le système propose les techniciens qui remplissent toutes les conditions :
  - disponibles sur le créneau ;
  - niveau de compétence suffisant ;
  - habilitation valide ;
  - formés sur la machine concernée.
- Les propositions sont triées par charge de travail.
- Le planificateur garde la décision finale. Tout forçage est justifié et historisé.

### I10. Temps et activité
- Pointage des heures par OT : chronomètre sur mobile, ou saisie manuelle.
- Feuille de temps hebdomadaire, validée par le chef d'équipe.
- Indicateurs par équipe : taux d'occupation, part préventif / correctif, temps réel par rapport au temps prévu.
- Indicateurs individuels :
  - visibles uniquement par le responsable ;
  - destinés à l'organisation et à la formation, pas à la surveillance.

### I11. Espace personnel (self-service)
- Chaque membre du personnel retrouve dans son espace :
  - ses OT ;
  - son planning et ses astreintes ;
  - ses heures ;
  - ses compétences, habilitations, formations et EPI.

### I12. Protection des données personnelles
- Conformité avec la loi tunisienne sur la protection des données personnelles (loi organique n° 2004-63), et avec le RGPD si l'application est utilisée dans l'UE.
- Collecte limitée au strict nécessaire.
- Accès aux données personnelles restreint par rôle (responsable maintenance, RH, administrateur) et journalisé.
- Export et suppression des données d'une personne sur demande, sauf l'historique technique des OT, qui est anonymisable.

### I13. Entités de données à ajouter
- Organisation : Personnel, Service, Fonction, Équipe, RotationPoste, Astreinte.
- Disponibilité : CalendrierTravail, JourFérié, Absence.
- Compétences : Compétence, NiveauCompétence (personne × compétence), NiveauCible (poste × compétence), CompétenceMachine.
- Habilitations et formations : TypeHabilitation, Habilitation, Formation, ParticipationFormation.
- Sécurité : DotationEPI, AccueilSécurité.
- Temps : Pointage, FeuilleTemps.
- Externes : IntervenantExterne.

### I14. Répartition dans les phases
- Phase 1 : fiche personnel, services, équipes, métiers, lien avec les comptes utilisateurs, coûts horaires.
- Phase 2 : calendriers, absences, astreintes, matrice de compétences, habilitations avec alertes, affectation intelligente.
- Phase 3 : formations, EPI, intervenants externes, feuilles de temps, indicateurs, espace personnel.
