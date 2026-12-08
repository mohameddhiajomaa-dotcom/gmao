# Correction des défauts reportés et audit — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (exécution native). Pas de commit (le dossier n'est pas un dépôt Git).

**Goal:** trier les 141 défauts reportés des lots 1 à 17 (lignes « minor (deferred) » des registres), corriger les 50 qui gênent un utilisateur, faussent une donnée ou coûtent cher en requêtes, et livrer un audit qualité, architecture et performance avec des pistes d'amélioration.

**Demande :** « Corrige les écarts et audite le projet, ajoute des pistes d'amélioration » (2026-11-17) ; choix de l'utilisateur : tous les défauts reportés ; audit qualité et architecture + performance ; livrable dans `docs/audit/`.

**Tri :** `.superpowers/sdd/2026-11-17-audit-defauts/triage.tsv` (numéro, verdict, lot d'origine, défaut). Verdicts : **A** règles et intégrité (22), **B** interface (19), **C** performance (9), **PISTE** fonction absente (40, reprises dans l'audit), **DECISION** choix métier à trancher par l'utilisateur (12, non touchés), **ACCEPTE** justifié (38, motif dans l'audit), **FAIT** déjà corrigé (1).

## Global Constraints

- Aucun commit ; commandes backend dans Docker ; vitest `--maxWorkers=2`.
- Un test qui échoue d'abord pour chaque correction de comportement ; pour la performance, un test qui borne le nombre de requêtes.
- Les défauts « DECISION » ne sont pas modifiés : ils sont listés dans l'audit avec une recommandation.

## Review Focus

1. Une correction de droits qui retire un accès légitime (vérifier les rôles système).
2. Une optimisation de requêtes qui change le contenu d'une réponse (comparer avant / après).
3. Le découpage du paquet JavaScript : pages chargées à la demande sans écran blanc.
4. Machine réformée : refus cohérents (OT, fiche, route) sans bloquer la consultation.
5. Prévisionnel : un plan sans OT dont la date de départ est passée.

---

### Task 1: Règles et intégrité (A)

| N° | Correction | Test |
|---|---|---|
| 43 | Une exception inattendue pendant un import met le job en « Échec » (message générique), plus jamais bloqué « En cours ». | import qui lève → `FAILED` |
| 14 | Taille des fichiers d'import limitée (`IMPORT_MAX_SIZE`, 10 Mo). | fichier trop gros → 400 |
| 15 | Import refusé clairement à un utilisateur sans organisation. | 400 explicite |
| 31, 38 | Un import qui met à jour une ligne existante exige le droit de modification (articles, nomenclatures). | ligne existante sans `change_*` → erreur de ligne |
| 37 | La lecture d'une ligne de nomenclature de modèle exige la lecture du catalogue, comme la liste. | `retrieve` sans `view_item` → 403 |
| 19 | L'API refuse de modifier l'onglet Général d'une machine réformée. | PATCH → 400 |
| 50 | Un OT ne se crée pas sur une machine réformée. | création → 400 |
| 135 | Une route n'accepte pas de machine réformée ; la génération saute les arrêts réformés. | refus, tâches sans l'arrêt |
| 54 | « Vérifier » une étape LOTO est refusé sur un OT clôturé ou annulé. | `BusinessRuleError` |
| 55 | Une reprise (Terminé → En cours) efface la signature. | signature vide après reprise |
| 121 | Changer les exigences d'un OT recontrôle ses affectations (manques notés, avertissement). | affectation passée en `WARNING` |
| 131 | Prévisionnel : sans OT, les échéances passées d'un plan à date fixe se résument à une seule « en retard ». | une seule `LATE` |
| 134 | Prévisionnel : `start` invalide → 400. | 400 |
| 60 | Limite des indicateurs : 36 mois civils au plus, la 37e est refusée. | 37 mois → 400 |
| 70 | Une réception ne peut pas être datée avant l'envoi du BC. | 400 |
| 96 | Un BC en dinars a un taux de change de 1. | taux ≠ 1 → 400 |
| 47 | Consultation d'un taux individuel : le journal des accès n'est écrit que si le taux existe. | id inconnu → 404 sans ligne |
| 49 | `PATCH /sensitive/` partiel garde les champs absents du corps. | lien conservé |
| 10 | Un modèle de numérotation d'organisation refuse `{SITE}` à la saisie. | 400 |
| 69 | Un échec d'envoi d'e-mail n'arrête pas les relances des BC suivants. | relance suivante envoyée |
| 2 | `/me/` d'un utilisateur sans organisation ne liste aucun site d'autres organisations. | liste vide |

### Task 2: Interface (B)

| N° | Correction |
|---|---|
| 1 | `?redirect=` externe ou mal formé ignoré à la connexion (retour à l'accueil). |
| 4, 80 | Recherche temporisée (300 ms) sur Sites et Classification ; page ramenée à la dernière page valide après suppression. |
| 5 | « Nouveau site » seulement avec le droit sur toute l'organisation. |
| 22, 81 | Sélection vidée quand les filtres (machines) ou la page (propositions) changent. |
| 26 | « Depuis un modèle » garde le site et le code saisis quand on change de modèle. |
| 44 | « Celle de la fonction » renvoie la catégorie par défaut (champ envoyé à `null`). |
| 62, 63 | Accueil : erreur affichée si le tableau de bord ne charge pas ; refus d'enregistrement de disposition signalé. |
| 65, 67 | Filtre d'accueil : décocher un site retire ses machines choisies ; confirmer un filtre identique ne marque pas la vue modifiée. |
| 101 | « Disponible : N » suit le magasin choisi. |
| 104 | « Stock sous les seuils » ouvre la fiche sur « Réapprovisionnement ». |
| 112 | « Mes demandes » rappelle qui a été prévenu (règle 16). |
| 139 | Déposer un OT dans les vues Semaine ou Mois ouvre les candidats sur ce créneau. |
| 140 | La carte « Backlog » mène au Planning pour qui planifie. |
| 6 | Le thème « système » suit l'OS en direct. |
| 72 | Le filtre fournisseur du suivi cherche parmi tous les tiers. |

### Task 3: Performance (C)

| N° | Correction | Mesure (avant) |
|---|---|---|
| 51 | Liste des OT : chargements groupés (machine, DI, emplacement, chronomètres, droits). | 205 requêtes / 25 lignes, 783 / 100 |
| 46 | Personnel : coût standard groupé. | 28 / 100 |
| 100 | BC : destinataires groupés. | 14 / 50 |
| 103 | DA à approuver : droits groupés. | — |
| 74 | Classement des fournisseurs : taux de change et lignes ouvertes en cache par requête. | 536 |
| 130, 132 | Préventif : plans, prévisionnel et génération avec OT et déclencheurs préchargés. | 82 / 100 plans ; 283 |
| 7, 141 | Paquet JavaScript : pages chargées à la demande (TanStack Router `lazyRouteComponent`). | 2,7 Mo en un fichier |

- [ ] Pour chaque ligne : test qui borne les requêtes (ou mesure du paquet), échouer, optimiser, passer ; réponses identiques avant / après.

### Task 4: Audit et pistes

**Files:** `docs/audit/2026-11-17-audit.md` : synthèse, qualité et architecture, performance (mesures avant / après), tests (durée de la suite, pistes), tri complet des 141 défauts, décisions à prendre, pistes d'amélioration priorisées ; README, CLAUDE.md, synthèse (E54).

- [ ] Vérifications complètes (pytest, ruff, schéma, frontend), seed, redémarrage.
