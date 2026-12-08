# Bloc 5.2 « Stock et achats » Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Onglet « Mouvements » de la pièce, propositions et risques d'approvisionnement en tableau unique avec tuiles, contenu d'un emplacement de magasin, nouvelle DA sans prix estimé.

**Architecture:** réutilise le gabarit du plan 5.1 (`PageHeader`, `StatTiles`, `RowActions`, `StockNav`). Backend : agrégats de mouvements par article, contenu d'un emplacement, règle de soumission d'une DA non chiffrée.

**Tech Stack:** Django 5 + DRF, React + TypeScript, Recharts, TanStack Query, Vitest, pytest.

**Spec:** `docs/superpowers/specs/2026-11-19-bloc5-ecrans-encombres-design.md` (choix 4, 6, 7, 8, 9).

## Global Constraints

- i18n FR/EN ; aucun commit ; commandes backend dans Docker.
- Montants en TND avec 3 décimales (`formatAmount`).

## Review Focus

1. Une pièce sans aucun mouvement : onglet lisible (« Aucun mouvement »), pas de courbe vide cassée.
2. Une pièce stockée dans deux magasins : la courbe montre une série par magasin.
3. Une DA mêlant une ligne d'article chiffrée et une ligne libre non chiffrée : soumission acceptée, tous les niveaux requis, ligne marquée « à chiffrer ».
4. Un emplacement vide : « Aucun article rangé ici ».
5. Les propositions déjà couvertes par une DA ouverte ne sont pas sélectionnables (inchangé).

---

### Task 1: Onglet « Mouvements » de la pièce

**Files:**
- Backend : `backend/apps/inventory/api/stock.py` — action `GET /stock-movements/item-summary/?item=&from=&to=` → `{ totals: { in, out, adjust }, series: [{ warehouse, warehouse_code, points: [{ at, qty_after }] }] }` (même périmètre de site que la liste) ; filtre `MovementFilter` : `performed_after`, `performed_before` s'ils manquent.
- Front : `frontend/src/features/items/MovementsTab.tsx`, `frontend/src/features/stock/api.ts` (`useItemMovementSummary`), `ItemPage.tsx` (onglet `movements` après Stock), `StockTab.tsx` (retrait des 10 derniers mouvements).
- Test : `backend/apps/inventory/tests/test_item_movements.py`, `frontend/src/features/items/item-movements.test.tsx`

Contenu : période (30 j, 90 j, 12 mois, tout), tuiles Entrées / Sorties / Ajustements, courbe en escalier du solde par magasin (Recharts `LineChart type="stepAfter"`), journal paginé (date, type en pastille, magasin, quantité signée, solde après, OT lié, auteur) filtrable par type et magasin.

- [ ] Tests backend (totaux et séries) puis front (tuiles, journal, filtre type). Échec, implémentation, succès.

### Task 2: Propositions de réappro

**Files:** `frontend/src/features/stock/ProposalsPage.tsx`, test `frontend/src/features/stock/replenishment.test.tsx`

`PageHeader` + `StockNav` ; une tuile par motif présent (nombre, montant estimé = quantité × prix estimé servi s'il existe, sinon nombre seul) cliquable ; tableau unique (colonne Motif en pastille, « Urgent » pour le stock de sécurité) ; filtres : recherche texte, magasin, fournisseur (listes construites depuis les lignes) ; barre collée en bas quand une sélection existe : « N lignes · Créer les DA » ; « Tout sélectionner » sur les lignes visibles sélectionnables.

- [ ] Tests : tuile « Stock de sécurité » filtre le tableau ; « Tout sélectionner » ignore les lignes avec DA ouverte ; « Créer les DA » envoie les clés. Échec, implémentation, succès.

### Task 3: Risques d'approvisionnement

**Files:** `frontend/src/features/purchasing/SupplyRisksPage.tsx`, test `frontend/src/features/purchasing/purchasing-ranking.test.tsx` (ou nouveau `supply-risks.test.tsx`)

Trois tuiles (une par risque, rouge si > 0) qui filtrent ; tableau unique fusionnant les trois listes par article (colonne « Risques » : une pastille par risque, délai en jours si délai long, nombre de fournisseurs si aucun agréé) ; recherche et filtre de criticité ; « ⋯ » › « Fournisseurs et prix » (lien `/items/$itemId?tab=purchasing`).

- [ ] Tests : un article présent dans deux listes = une ligne et deux pastilles ; tuile « Source unique » filtre. Échec, implémentation, succès.

### Task 4: Magasins : contenu d'un emplacement

**Files:**
- Backend : `backend/apps/inventory/api/warehouses.py` — `BinSerializer` + `items_count` (annotation : lignes de stock dont c'est l'emplacement par défaut et `qty_on_hand > 0`) ; action `GET /warehouses/{w}/bins/{id}/contents/` → `[{ item, item_code, item_name, qty_on_hand, stock_unit, lots: [{ lot_number, qty, expiry_date }] }]`.
- Front : `frontend/src/features/stock/WarehousesPage.tsx` (recherche d'emplacement, compteur par emplacement, clic → panneau « Contenu de A-01-2 » ; case à cocher gardée pour les étiquettes), `frontend/src/features/stock/api.ts` (`useBinContents`) ; lien « Magasins » dans `StockNav` pour qui a `view_warehouse`.
- Test : `backend/apps/inventory/tests/test_bin_contents.py`, `frontend/src/features/stock/stock.test.tsx`

- [ ] Tests : contenu d'un emplacement (articles, quantité) ; emplacement vide ; clic front affiche le contenu. Échec, implémentation, succès.

### Task 5: Nouvelle DA sans prix estimé

**Files:**
- Backend : `backend/apps/purchasing/services/requests.py` (soumission : plus de refus pour prix manquant), `backend/apps/purchasing/services/approvals.py` (`required_levels` : tous les niveaux si une ligne n'a pas de prix), `backend/apps/purchasing/api/requests.py` (`unpriced_lines` en lecture sur la DA).
- Front : `frontend/src/features/purchasing/PurchaseRequestsPage.tsx` (champ retiré du formulaire), `PurchaseRequestPage.tsx` (« à chiffrer » sur la ligne et note sur la DA).
- Test : `backend/apps/purchasing/tests/test_requests_unpriced.py`, `frontend/src/features/purchasing/purchasing-flow.test.tsx` (le test existant du formulaire perd le prix).

- [ ] Tests backend : une DA à ligne libre non chiffrée se soumet et demande tous les niveaux ; une DA entièrement chiffrée garde ses niveaux. Front : plus de champ « Prix estimé ». Échec, implémentation, succès.

### Task 6: Vérification et écart

- [ ] `pytest apps/inventory apps/purchasing -q` ; vitest stock, items, purchasing ; eslint, tsc, prettier ; `spectacular --validate` ; `api:types` ; écart **E65**.
