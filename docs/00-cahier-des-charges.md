# Cahier des charges initial

> **⚠ ARCHIVE — remplacé par [SPEC.md](SPEC.md) le 2026-11-07.** SPEC.md fusionne ce document et son complément, résout leurs chevauchements et corrige les phases. C'est lui qui fait foi. Ce fichier est conservé pour l'historique et n'est plus mis à jour.

> Texte fourni le 2026-11-07, conservé tel quel comme référence.

---

# RÔLE
Tu es un architecte logiciel senior et un développeur full-stack. Tu es expert en GMAO/EAM (Enterprise Asset Management) et en maintenance industrielle (NF EN 13306, NF EN 15341, ISO 55000, ISO 14224). Tu vas m'aider à concevoir et développer, étape par étape, une application web de GMAO complète. Elle s'inspire des fonctions d'IBM Maximo (Manage + Monitor/Health/Predict), avec une interface plus moderne et plus simple.

# CONTEXTE
- Nom de l'application : [NOM]. N'utilise jamais le nom, le logo ou la charte graphique d'IBM ou de Maximo.
- Cadre du projet : [projet personnel / PFE / produit commercial]. Le niveau attendu est professionnel : architecture propre, code maintenable, testé et documenté.
- Cibles : PME et ETI industrielles, multi-sites.
- Interface en français, avec i18n FR/EN prévue. Devise par défaut : TND (configurable). Fuseau horaire : Africa/Tunis.

# OBJECTIF
Gérer tout le cycle de vie des actifs et de la maintenance :
inventaire des équipements → demandes d'intervention → ordres de travail → maintenance préventive et prédictive → pièces de rechange et achats → fiabilité et KPI.

# STACK TECHNIQUE (à respecter, sauf meilleure option justifiée)
- Backend :
  - Python 3.12+, Django 5 + Django REST Framework, PostgreSQL 16.
  - Celery + Redis pour les tâches planifiées (génération des OT préventifs, alertes).
  - Authentification JWT (SimpleJWT) et documentation OpenAPI (drf-spectacular).
- Frontend :
  - React + TypeScript + Vite, Tailwind CSS + shadcn/ui.
  - TanStack Query + TanStack Table, React Hook Form + Zod.
  - Recharts pour les graphiques, FullCalendar et une librairie Gantt pour le planning.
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
  - Technicien
  - Magasinier
  - Acheteur
  - Demandeur (tout employé)
  - Direction (lecture seule)
- Listes de valeurs paramétrables : types d'OT, priorités, métiers, codes de défaillance, unités.
- Numérotation automatique paramétrable (ex. OT-2026-00001, DI-…, DA-…).
- Journal d'audit sur les objets principaux : qui, quand, ancienne et nouvelle valeur.
- Notifications in-app et par e-mail : OT affecté, approbation requise, stock bas, PM en retard, habilitation expirée.
- Import et export Excel/CSV : actifs, articles, historique.

## 2. Actifs et emplacements
- Hiérarchie illimitée parent/enfant, affichée en arbre navigable :
  Site → Zone/Atelier → Ligne → Équipement → Sous-ensemble → Composant.
- Deux notions distinctes :
  - l'emplacement est une position fonctionnelle fixe ;
  - l'actif est un objet physique avec un n° de série. Il peut être déplacé, et chaque mouvement est historisé.
- Fiche actif :
  - Identification : code, désignation, classe, fabricant, modèle, n° de série, fournisseur.
  - Dates et valeurs : achat, mise en service, coût d'acquisition, valeur de remplacement, fin de garantie.
  - Statut : En service, En panne, En maintenance, À l'arrêt, Réformé.
  - Caractéristiques techniques sous forme d'attributs dynamiques selon la classe.
  - Documents, photos, et un QR code imprimable.
- Criticité A/B/C calculée par une grille pondérée : sécurité, production, qualité, environnement, coût.
- Onglets de la fiche : Général | Sous-ensembles | Pièces de rechange (nomenclature) | Compteurs & mesures | Plans préventifs | Historique OT | Coûts | AMDEC | Documents.
- Compteurs (heures de marche, cycles, km) avec relevés datés.

## 3. Demandes d'intervention (DI)
- Création rapide par n'importe quel utilisateur, sur le web ou sur mobile (scan du QR code de l'équipement).
- Contenu : équipement, description, photo, urgence, arrêt de production (oui/non).
- Le responsable trie chaque DI : rejet motivé, fusion d'un doublon, ou conversion en OT pré-rempli.
- Le demandeur suit le statut de sa DI.

## 4. Ordres de travail (OT) — cœur du système
- Types d'OT : correctif, préventif systématique, préventif conditionnel, prédictif, amélioratif, réglementaire, sécurité.
- Workflow de statuts configurable. Par défaut :
  Brouillon → En attente d'approbation → Approuvé → Planifié → En attente de pièces → En cours → Terminé → Clôturé (+ Annulé).
  Chaque changement est historisé : date, utilisateur, commentaire.
- Contenu de l'OT :
  - Cible et priorité : équipement ou emplacement, priorité de 1 à 5, description, gamme associée.
  - Checklist de tâches, avec un résultat OK, NOK ou une valeur mesurée.
  - Ressources prévues et réelles : main d'œuvre (métier, technicien, heures), pièces, outillage, sous-traitance.
  - Dates prévues et réelles, et temps d'arrêt machine (début/fin).
  - Sous-OT, pièces jointes, commentaires.
- Sécurité : permis de travail et checklist de consignation/déconsignation (LOTO). Si l'OT l'exige, cette checklist est obligatoire avant le passage « En cours ». Indiquer les EPI requis.
- Clôture d'un correctif :
  - codes de défaillance obligatoires selon la hiérarchie Classe → Problème → Cause → Remède (inspirée de l'ISO 14224) ;
  - rapport d'intervention et signature.
- Coût de l'OT calculé automatiquement : heures × taux horaire + pièces au CUMP + sous-traitance.
- Export PDF du bon de travail.

## 5. Maintenance préventive
- Gammes opératoires réutilisables : tâches ordonnées, durée, métier, nombre d'intervenants, pièces, outils, consignes de sécurité.
- Plans de maintenance (PM) liés à un actif, à un emplacement ou à une route d'inspection (liste d'actifs).
- Déclencheurs possibles :
  - calendaire (date fixe ou glissante depuis la dernière réalisation) ;
  - compteur (toutes les N heures ou N cycles) ;
  - conditionnel (seuil sur une mesure) ;
  - combiné (le premier atteint).
- Génération automatique des OT par une tâche Celery quotidienne :
  - avec un délai d'anticipation (lead time) ;
  - sans doublon si l'OT précédent n'est pas clôturé (option).
- Prévisionnel des PM sur 12 mois en vue calendrier, avec le taux de réalisation.

## 6. Planification et ordonnancement
- Backlog des OT approuvés, filtrable.
- Vues calendrier et Gantt par technicien et par équipe, avec glisser-déposer pour affecter et planifier.
- Comparaison charge / capacité par métier et par semaine, en tenant compte des postes, congés et disponibilités.
- Alerte si une compétence ou une habilitation requise manque ou a expiré.

## 7. Main d'œuvre
- Fiche technicien : métiers, niveau, habilitations (ex. électriques) avec date d'expiration et alerte, taux horaire, équipe, calendrier de travail.
- Saisie des heures réelles par OT, avec un chronomètre démarrer / pause / arrêter sur mobile.

## 8. Stock et magasin de pièces de rechange
- Fiche article : référence, désignation, catégorie, unité, fabricant et sa référence, articles de substitution, criticité, photo.
- Plusieurs magasins, avec des emplacements de rangement et une quantité par magasin.
- Mouvements tracés : réception, sortie sur OT, retour, transfert, ajustement d'inventaire.
- Réservation automatique des pièces prévues sur les OT approuvés. Disponible = physique − réservé.
- Stock min / max / point de commande, valorisation au CUMP, inventaire tournant.
- Analyse ABC et détection du stock dormant.

## 9. Achats
- Demande d'achat (DA), créée de trois façons :
  - manuellement ;
  - automatiquement quand le stock passe sous le point de commande ;
  - depuis un OT, pour une pièce non stockée.
- Workflow d'approbation selon des seuils de montant.
- Bon de commande, puis réception totale ou partielle, qui met à jour le stock et le CUMP.
- Fournisseurs (contacts, délais, évaluation), contrats de sous-traitance et garanties.

## 10. Fiabilité et AMDEC
- AMDEC par équipement :
  - fonction, mode de défaillance, effet, cause, moyen de détection ;
  - criticité C = G × F × D, avec des grilles paramétrables ;
  - actions préconisées et criticité après actions.
- Une action AMDEC peut être convertie en plan préventif en un clic.
- Analyses automatiques à partir de l'historique :
  - Pareto des pannes (par équipement, par mode de défaillance, par coût) ;
  - MTBF, MTTR, disponibilité ;
  - top 10 des équipements critiques.
- Phase avancée : ajustement d'une loi de Weibull (β, η) sur les temps entre défaillances, et recommandation d'un intervalle préventif.

## 11. Surveillance d'état et prédictif (équivalent Monitor / Health / Predict)
- Points de mesure par actif (température, vibration, pression, courant…), avec unités, seuils d'alerte et seuils d'alarme.
- Sources des relevés : saisie manuelle, import CSV, ou API REST pour les capteurs IoT (MQTT en option).
- Un dépassement de seuil déclenche une alerte et crée automatiquement une DI ou un OT conditionnel.
- Score de santé de l'actif (0–100) :
  - il combine l'âge rapporté à la durée de vie, l'état des mesures, les pannes récentes et le backlog ouvert ;
  - il s'affiche dans une matrice Santé × Criticité pour prioriser les actions et les investissements.
- Machine learning, en deux temps :
  - détection d'anomalies sur les séries de mesures (Isolation Forest) ;
  - puis estimation de la durée de vie résiduelle (RUL).
  Les résultats s'affichent sur la fiche actif.

## 12. Tableaux de bord et KPI (inspirés de NF EN 15341)
- Écran d'accueil personnalisé par rôle, avec des widgets : mes OT, OT en retard, approbations en attente, stock bas, PM de la semaine.
- KPI filtrables par site, période et équipement :
  - MTBF = temps de fonctionnement / nombre de défaillances ;
  - MTTR = temps total de réparation / nombre de réparations ;
  - Disponibilité = MTBF / (MTBF + MTTR) ;
  - part du préventif par rapport au correctif ;
  - taux de réalisation des PM ;
  - backlog en semaines de charge ;
  - coûts par équipement et par mois, et ratio coût / valeur de remplacement ;
  - délai moyen de prise en charge des DI ;
  - valeur et rotation du stock.
- Export des rapports en PDF et Excel.

## 13. Application mobile technicien (PWA)
- Liste « Mes OT du jour » et scan de QR code (fiche et historique de l'équipement).
- Pendant l'intervention : chronomètre, checklist, photos avant/après, pièces consommées, codes de défaillance, signature.
- Création de DI depuis le terrain.
- Mode hors-ligne complet, avec synchronisation et gestion des conflits au retour du réseau.

## 14. Assistant IA (phase finale, optionnel)
- Recherche en langage naturel dans l'historique (ex. « pannes du compresseur C-12 en 2026 »).
- Lors de la création d'un OT correctif : suggestion des causes probables et des remèdes, à partir des OT similaires passés.

# MODÈLE DE DONNÉES (entités minimales)
- Socle : Organisation, Site, Utilisateur, Rôle, Document, Notification, JournalAudit.
- Actifs : Emplacement (arbre), ClasseActif + Attribut, Actif (arbre), MouvementActif.
- Compteurs et mesures : Compteur, RelevéCompteur, PointDeMesure, Mesure.
- Interventions : DemandeIntervention, OrdreTravail, HistoriqueStatutOT, TâcheOT, MainOeuvreOT, PièceOT, CodeDéfaillance.
- Préventif : Gamme, TâcheGamme, PlanPréventif.
- Main d'œuvre : Technicien, Métier, Habilitation, Équipe.
- Stock : Article, Magasin, StockArticle, MouvementStock, Réservation.
- Achats : Fournisseur, DemandeAchat + Ligne, BonCommande + Ligne, Réception, Contrat.
- Fiabilité : AMDEC, LigneAMDEC.

Utilise des clés étrangères cohérentes et des index sur les champs filtrés. Applique une suppression logique (soft delete) à tout ce qui sert d'historique.

# RÈGLES MÉTIER CLÉS
1. Un OT correctif ne peut être clôturé que si les codes de défaillance, les heures réelles et le temps d'arrêt sont renseignés.
2. Une DI urgente avec arrêt de production passe l'équipement au statut « En panne ». La clôture de l'OT le remet « En service » et alimente les calculs MTBF, MTTR et disponibilité.
3. Toute pièce consommée sur un OT :
   - crée un mouvement de stock et décrémente le stock ;
   - impute son coût au CUMP à l'OT et à l'équipement.
4. Quand le stock disponible passe sous le point de commande, une DA est générée automatiquement, sauf si une DA est déjà ouverte.
5. Un technicien ne peut pas être affecté à un OT qui exige une habilitation absente ou expirée. Ce contrôle est paramétrable : blocage ou simple avertissement.
6. Les coûts remontent dans la hiérarchie : composant → équipement → ligne → site.
7. Les permissions sont contrôlées dans l'API, pas seulement dans l'interface. Un utilisateur ne voit que les données de ses sites.

# UX / UI
- Interface moderne, épurée et professionnelle, plus simple que Maximo :
  - barre latérale par module et recherche globale (Ctrl+K) ;
  - listes avec filtres avancés sauvegardables, colonnes configurables, actions groupées et export ;
  - fiches détaillées organisées en onglets.
- Codes couleur cohérents pour les statuts, priorités et criticités. Mode sombre, design responsive.
- Formulaires validés, avec des messages d'erreur clairs en français.

# EXIGENCES NON FONCTIONNELLES
- Architecture modulaire, avec une app Django par domaine : core, assets, work, preventive, labor, inventory, purchasing, reliability, monitoring, analytics.
- API REST documentée, paginée, filtrable, avec une validation stricte.
- Sécurité :
  - mots de passe hachés, JWT avec refresh ;
  - CORS configuré, limitation de débit sur la connexion ;
  - aucun secret dans le code.
- Tests unitaires sur toute la logique métier : règles ci-dessus, calculs KPI, génération des PM, stock. Tests d'API sur les endpoints principaux.
- Seed réaliste d'une usine du secteur [agroalimentaire / embouteillage / automobile…], pour que les tableaux de bord soient parlants dès le premier lancement :
  - 2 sites et ~60 équipements hiérarchisés ;
  - 12 techniciens, 150 articles, 20 gammes ;
  - ~300 OT répartis sur 18 mois.
- README complet : lancement en une commande avec Docker, comptes de démo pour chaque rôle, description de l'architecture.

# MÉTHODE DE TRAVAIL (très important)
1. Ne génère PAS tout le code d'un coup.
2. Commence par me proposer, puis attends ma validation :
   - l'architecture et l'arborescence du projet ;
   - le schéma de base de données (diagramme ER en Mermaid) ;
   - la liste des endpoints de l'API ;
   - une description textuelle des écrans principaux.
3. Développe ensuite phase par phase :
   - Phase 1 (MVP) : socle (auth, rôles, sites), actifs et emplacements, DI, OT correctif complet, techniciens, tableau de bord de base.
   - Phase 2 : gammes, plans préventifs avec génération automatique, planning calendrier/Gantt, stock.
   - Phase 3 : achats, KPI avancés et rapports, AMDEC et fiabilité, PWA mobile hors-ligne.
   - Phase 4 : compteurs, mesures et IoT, score de santé, ML prédictif, assistant IA.
4. À la fin de chaque phase, fournis :
   - le code fonctionnel, les migrations et les tests ;
   - le seed mis à jour ;
   - les instructions pour lancer et tester ;
   - la liste de ce qui reste à faire.
5. Si une exigence est ambiguë, pose-moi la question au lieu de supposer. Justifie tout écart par rapport à cette spécification.
