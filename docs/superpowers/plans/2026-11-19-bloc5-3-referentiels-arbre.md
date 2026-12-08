# Bloc 5.3 « Référentiels en arbre » Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Familles d'articles et codes de défaillance présentés en arbre repliable avec recherche, compteurs et fiches en onglets.

**Architecture:** un composant d'arbre de recherche partagé (`frontend/src/components/tree/SearchTree.tsx`) ; le compteur d'articles par famille vient du backend.

**Tech Stack:** Django 5 + DRF, React + TypeScript, shadcn Tabs, Vitest, pytest.

**Spec:** `docs/superpowers/specs/2026-11-19-bloc5-ecrans-encombres-design.md` (choix 10, 11).

## Global Constraints

- i18n FR/EN ; aucun commit ; commandes backend dans Docker.

## Review Focus

1. Une recherche qui ne trouve rien : « Aucun résultat », l'arbre ne disparaît pas sans message.
2. Une recherche qui trouve un synonyme d'un mode : le mode est visible avec son chemin déplié et le synonyme cité.
3. Un code inactif : masqué par défaut, visible avec « Afficher les inactifs ».
4. Une sous-famille sélectionnée puis supprimée : la fiche se ferme sans erreur.

---

### Task 1: Arbre de recherche partagé

**Files:** `frontend/src/components/tree/SearchTree.tsx`, test `frontend/src/components/tree/SearchTree.test.tsx`

**Interfaces:**
- Produces: `SearchTree<T>({ nodes: { id; parent: string | null; label: ReactNode; text: string; badge?: ReactNode; count?: number; muted?: boolean; data: T }[], selectedId?, onSelect?, renderActions?: (node) => ReactNode, search: string, label })` — repli par nœud (bouton « Replier / Déplier <libellé> »), « Tout déplier / Tout replier », recherche : garde les nœuds dont `text` contient la chaîne (sans accents, sans casse) et leurs ancêtres, dépliés.

- [ ] Tests : repli d'un nœud masque ses enfants ; recherche garde les ancêtres ; « Aucun résultat ». Échec, implémentation, succès.

### Task 2: Familles d'articles

**Files:**
- Backend : `backend/apps/inventory/api/categories.py` (`items_count` : articles de la famille et de ses sous-familles), test `backend/apps/inventory/tests/test_categories_count.py`
- Front : `frontend/src/features/item-categories/ItemCategoriesPage.tsx` (en-tête, arbre `SearchTree` avec compteurs, fiche en onglets Général / Attributs / Articles / Historique ; Articles : 20 premiers et lien `/items?f=` filtré sur la famille), test `item-categories.test.tsx`

- [ ] Tests : compteur backend (famille = elle + sous-familles) ; front : recherche, onglets, lien vers la liste filtrée. Échec, implémentation, succès.

### Task 3: Codes de défaillance

**Files:** `frontend/src/features/failure-codes/FailureCodesPage.tsx`, test `failure-codes.test.tsx`

En-tête + recherche (code, libellé, synonymes) ; pastilles de niveau colorées (Classe, Problème, Cause, Remède) ; nombre d'enfants ; inactifs masqués sauf « Afficher les inactifs » ; actions dans « ⋯ » (Ajouter dessous, Modifier, Désactiver / Réactiver) ; synonymes affichés en petit sous un mode.

- [ ] Tests : recherche par synonyme montre le mode et sa classe ; inactifs masqués par défaut ; « ⋯ » › « Modifier » ouvre la fiche. Échec, implémentation, succès.

### Task 4: Vérification, écart, README

- [ ] vitest complet, eslint, tsc, prettier ; pytest inventory ; écart **E66** ; README (parcours de test du bloc 5) ; CLAUDE.md (état).
