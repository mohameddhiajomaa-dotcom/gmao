# Lot 21.2 « Écrans des demandes de prix » Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task (exécution native ; aucun commit).

**Goal:** Écrans de l'acheteur pour les demandes de prix du lot 21.1 : liste, création (depuis des DA ou des articles), fiche (lignes, fournisseurs, envoi, relances, offres), tableau comparatif avec « Retenir », et branchements (BC, DA, risques, accueil).

**Architecture:** `frontend/src/features/purchasing/rfqs/` : `api.ts` (hooks TanStack Query), `RfqsPage.tsx`, `NewRfqDialog.tsx`, `RfqPage.tsx`, `QuoteDialog.tsx`, `RfqComparison.tsx`, `SelectQuoteDialog.tsx`, `labels.tsx` ; routes `/purchasing/rfqs` et `/purchasing/rfqs/$rfqId` chargées à la demande ; types régénérés depuis le schéma.

**Tech Stack:** React + TypeScript, TanStack Query/Router, shadcn/ui, react-i18next, Vitest + MSW.

**Spec:** `docs/superpowers/specs/2026-11-21-lot21-demandes-de-prix-design.md` (choix 4 à 12) ; plan 21.1 (routes et formes des réponses) ; maquette `04-ecrans.md` § 3.10.

## Global Constraints

- Textes FR et EN dans `locales/{fr,en}` (clés `purchasing.rfqs.*`) ; montants avec `formatAmount` ; TND à 3 décimales.
- Les actions suivent les droits (`purchasing.add_rfq`, `purchasing.change_rfq`) ; l'API reste juge.
- Types depuis `src/lib/api/schema.ts` régénéré (copie temporaire du schéma dans `frontend/`).
- Aucun commit ; jamais Vitest et pytest en même temps.

## Review Focus

1. Comparatif : cellule « non coté », total « ≥ » d'une offre partielle, « taux manquant » sans TND, meilleur prix et meilleur total visibles.
2. « Retenir » ne propose que les lignes cotées non attribuées de ce fournisseur ; après le choix, lien vers le BC créé (ou mention « condition d'achat mise à jour » pour des lignes directes).
3. Une ligne de DA en consultation n'est plus cochable dans « Créer le BC » (mention « En demande de prix DP-… »).
4. Envoi refusé (fournisseur sans adresse ou bloqué) : le message de l'API est affiché tel quel.
5. Lecteur (responsable maintenance) : aucune action d'écriture visible.

---

### Task 1: Types, hooks, liste et navigation

**Files:** regénérer `src/lib/api/schema.ts` ; Create `features/purchasing/rfqs/api.ts`, `labels.tsx`, `RfqsPage.tsx` ; Modify `router.tsx`, menu Achats (fichier de navigation des achats), `locales/fr/translation.json`, `locales/en/translation.json`, `test/fixtures.ts` (droits `purchasing.*_rfq` de l'acheteur).

**Interfaces — Produces:** hooks `useRfqs(filters)`, `useRfq(id)`, `useRfqComparison(id)`, `useRfqSuggestions(id)`, `useCreateRfq()`, `useUpdateRfq(id)`, `useSendRfq(id)`, `useCloseRfq(id)`, `useCancelRfq(id)`, `useAddRfqLines(id)`, `useRemoveRfqLine(id)`, `useAddRfqSupplier(id)`, `useRemoveRfqSupplier(id)`, `useSendToSupplier(id)`, `useDeclineSupplier(id)`, `useRecordQuote(id)`, `useSelectQuote(rfqId)`, `downloadRfqPdf(rfqId, rowId)` ; `RfqStatusBadge`, `InvitationBadge`, `QuoteStatusBadge`.

- [ ] Liste : onglets « En cours » (brouillon + envoyée), « Brouillons », « Closes », « Toutes » ; colonnes code, site, lignes (première + n), fournisseurs, réponses n / N, échéance (« En retard » si dépassée), statut ; bouton « Nouvelle demande de prix » (droit `add_rfq`).
- [ ] Test `rfqs.test.tsx` : `liste les demandes en cours avec les réponses` → PASS.

### Task 2: Création

**Files:** Create `rfqs/NewRfqDialog.tsx` ; Modify `PurchaseOrdersPage.tsx` (« Demander des prix » à côté de « Créer le BC » ; lignes en consultation grisées avec « En demande de prix DP-… »), `SupplyRisksPage.tsx` (action « Demande de prix » → `/purchasing/rfqs?new=1&item=<id>`), `RfqsPage.tsx` (lit `new` et `item`).

- [ ] Dialogue : site ; lignes de DA approuvées libres (cases) ; articles directs (sélecteur d'article + quantité) ; fournisseurs (suggestions des conditions d'achat avec rang et badge « En évaluation », plus « Autre fournisseur ») ; date limite de réponse (J+7) ; notes ; création → fiche.
- [ ] Test : `crée une demande depuis une ligne de DA avec deux fournisseurs` (corps du POST vérifié) → PASS.

### Task 3: Fiche, envoi, fournisseurs, offres

**Files:** Create `rfqs/RfqPage.tsx`, `rfqs/QuoteDialog.tsx` ; Modify `router.tsx`.

- [ ] En-tête : code, statut, site, acheteur, échéance (modifiable), notes ; actions « Envoyer » (brouillon), « Clôturer » (envoyée), « Annuler » (motif). Onglets : **Lignes et fournisseurs** (lignes : article, quantité, date souhaitée, DA d'origine, attribuée à ; brouillon : ajouter / retirer ; fournisseurs : statut, contact, envoyé le, relances, offre reçue, actions PDF, Envoyer / Relancer, Saisir l'offre, Décliner, Retirer), **Comparaison** (Task 4), **Documents** (`DocumentsPanel` sur `purchasing.rfq:<id>`, commentaires).
- [ ] `QuoteDialog` : référence, reçue le, valable jusqu'au, devise, taux (proposé), incoterm, paiement, frais de port, délai ; une rangée par ligne : prix, quantité proposée, délai, équivalent (article), commentaire ; ligne sans prix = non cotée.
- [ ] Tests : `envoie la demande et affiche le refus de l'API` ; `saisit une offre avec une ligne non cotée` (corps du POST sans la ligne vide) → PASS.

### Task 4: Comparatif et « Retenir »

**Files:** Create `rfqs/RfqComparison.tsx`, `rfqs/SelectQuoteDialog.tsx`.

- [ ] Tableau lignes × fournisseurs (maquette 04) : prix en devise et en TND, délai, quantité proposée, équivalent, meilleur prix en évidence, « — non coté — », écart à l'estimation ; pieds : frais de port, total TND (« ≥ » si partielle, « taux manquant »), paiement / incoterm, validité (« Expirée »), note et rang (ou « Sans historique »), badge « En évaluation », meilleur total ; bouton « Retenir » par fournisseur (droit `change_rfq`, offre reçue, demande envoyée).
- [ ] `SelectQuoteDialog` : lignes cotées non attribuées, cochées ; POST `select` ; succès : lien « Ouvrir le BC BC-… » ou « Conditions d'achat mises à jour ».
- [ ] Test : `compare les offres et retient la moins chère` (cellule non cotée, « ≥ », POST `select` avec les lignes, lien vers le BC) → PASS.

### Task 5: Branchements et accueil

**Files:** Modify `PurchaseOrderPage.tsx` (« Issue de DP-… »), `PurchaseRequestPage.tsx` (ligne « En demande de prix DP-… »), `features/home/WidgetCard.tsx` (type `rfq` → fiche, « Voir tout » → `/purchasing/rfqs`).

- [ ] Tests existants des achats et de l'accueil mis à jour si besoin → PASS.

### Task 6: Vérification et livraison du lot

- [ ] `tsc`, `eslint`, `prettier --check`, `build`, Vitest complet (seul) ; base attendue : 3 échecs de téléversement sous Node 24 (environnement, hors lot) ; tout autre échec est à corriger.
- [ ] README (section Phase 3 : lot 21, parcours de l'acheteur), `CLAUDE.md` (état), `00-synthese.md` § 5.5 (lot 21 livré), E76 complété.
