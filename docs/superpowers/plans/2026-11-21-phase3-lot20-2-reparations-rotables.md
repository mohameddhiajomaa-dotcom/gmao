# Lot 20.2 « Réparations et écran Rotables » Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task (exécution native ; aucun commit).

**Goal:** Cycle *déposée → en réparation (interne par OT, externe par BC au réparateur) → en stock réparée → remontée* : réparations, retour, branchement de la réception d'un BC de réparation, quantités en réparation, page « Rotables », widget, jeu.

**Architecture:** modèle `ComponentRepair` dans `apps/work/models/repairs.py` ; services `apps/work/services/repairs.py` (seuls à envoyer et à recevoir une unité en réparation) ; BC de réparation par `apps/purchasing/services/repair_orders.py` ; `inventory.services.stock` gagne `send_to_repair` et `return_from_repair` ; API `apps/work/api/repairs.py` ; front `features/serials/` (page « Rotables », dialogues).

**Tech Stack:** Django 5 + DRF, PostgreSQL 16 ; React + TypeScript, TanStack Query, shadcn/ui, Vitest.

**Spec:** `docs/superpowers/specs/2026-11-21-lot20-rotables-reparations-design.md` (choix 8 à 13) ; conception `02-modele-de-donnees.md` § 8 (`ComponentRepair`), § 13 (Q14, `qty_in_repair`), § 15 (ligne de BC de réparation).

## Global Constraints

- Une unité en réparation n'est dans aucun magasin ; `ItemStock.qty_in_repair` = unités `IN_REPAIR` dont la réparation ouverte revient dans ce magasin.
- Retour « réparée » : mouvement `RETURN_FROM_REPAIR` **au CUMP** du magasin (Q14) ; le coût de la réparation reste sur la réparation (jamais dans le CUMP).
- Une ligne de BC de réparation ne compte pas dans « en commande » ; sa réception n'appelle jamais `stock.receive`.
- i18n FR/EN ; aucun commit ; commandes backend dans Docker.

## Review Focus

1. Réception d'un BC de réparation : pas d'entrée au prix de la ligne dans le CUMP, unité « réparée » en stock, réparation close avec le coût en TND ; un refus ouvre une non-conformité et l'unité reste en réparation.
2. Réparation interne : retour refusé tant que l'OT n'est pas terminé ou clôturé ; coût = coût réel de l'OT.
3. Une unité en stock envoyée en réparation : `SENT_TO_REPAIR` au CUMP, jamais plus que le disponible ; invariant du lot 20.1 tenu.
4. Annulation : seulement avant le démarrage de l'OT ou tant que le BC est en brouillon ; l'unité retrouve son état d'origine (déposée, ou en stock par un retour au CUMP).
5. Règle 9 : une unité en réparation compte dans la position (pas de DA en double) ; règle 10 inchangée.

---

### Task 1: Modèles, droits, référentiels, migrations

`ComponentRepair` (`code` `REP-{YYYY}-{SEQ:5}` par `ObjectType.REPAIR`, `organisation`, `site`, `serial_unit`, `removal` (pose déposée, null), `repair_type` INTERNAL/EXTERNAL, `status` IN_REPAIR/CLOSED/CANCELLED, `origin_state` (REMOVED ou IN_STOCK), `repairer` (tiers, null), `work_order` (OneToOne null), `purchase_order_line` (OneToOne null, `related_name="component_repair"`), `warehouse` (retour), `sent_at`, `expected_return_on`, `returned_at`, `cost`, `result` REPAIRED/UNREPAIRED/SCRAPPED, `failure_description`, `diagnosis`) ; contrainte : une réparation ouverte par unité. `MovementType` + `SENT_TO_REPAIR`, `RETURN_FROM_REPAIR` ; `ItemStock.qty_in_repair`. Type d'OT `REPA` « Réparation de pièce » (catégorie `REPAIR`) ; numérotation `REPAIR`. Droits : `work.view/add/change_componentrepair` (lecture : lecteurs du stock et des OT ; écriture : magasinier, responsable maintenance, méthodes, administrateur). Tests `test_repair_models.py`.

### Task 2: Services (envoi, retour, annulation, quantités, règle 9, réception)

- `stock.send_to_repair(item, warehouse, *, unit, user, performed_at=None) -> StockMovement` et `stock.return_from_repair(item, warehouse, *, unit, user, condition, performed_at=None) -> StockMovement` (au CUMP ; seuls autorisés à passer une unité vers ou depuis `IN_REPAIR`).
- `repairs.send(unit, *, user, repair_type, warehouse, repairer=None, expected_return_on=None, failure_description="", unit_price=None) -> ComponentRepair` : unité déposée ou en stock ; interne → OT « Réparation de pièce » (machine = composant d'où l'unité a été déposée, sinon emplacement… voir Ruling) ; externe → BC brouillon au réparateur (`repair_orders.create_for(repair, unit_price, user)`).
- `repairs.close(repair, *, user, result, cost=None, warehouse=None, diagnosis="") -> ComponentRepair` ; externe « réparée » : passe par la réception de la ligne de BC si le BC est envoyé.
- `repairs.receive_external(line, *, user, at, cost) -> StockMovement` appelé par `receipts.receive` et la dérogation.
- `repairs.cancel(repair, *, user)`.
- `refresh_in_repair(item, warehouse)` ; `on_order` exclut les lignes de réparation ; position des règles 9 et calendaire + `qty_in_repair`.
- Tests `test_repairs.py` (dont les 5 points de Review Focus).

### Task 3: API

`/component-repairs/` (liste filtrée `status`, `repair_type`, `item`, `site`, `serial_unit`, `overdue` ; détail ; POST = envoi ; PATCH `expected_return_on`, `diagnosis`) ; `POST /component-repairs/{id}/return/` `{result, cost?, warehouse?, diagnosis?}` ; `POST /component-repairs/{id}/cancel/` ; `/stock/` donne `qty_in_repair`. Tests `test_repairs_api.py`.

### Task 4: Écrans

Page **« Rotables »** (`/stock/rotables`, menu Stock) : onglets « Unités » (compteurs par état, filtres état, site, article, recherche ; lien vers la fiche) et « Réparations » (en cours, en retard, closes ; « Retour ») ; dialogues « Envoyer en réparation » (fiche d'unité déposée ou en stock, liste des unités) et « Retour de réparation » ; section « Réparations » de la fiche d'unité ; colonne « En réparation » dans le stock de l'article ; widget « Réparations de rotables en retard » (magasinier, responsable). Tests `rotables.test.tsx`.

### Task 5: Jeu, vérification, documentation (E75), livraison du lot 20

Jeu : deux réparations closes (une interne, une externe), deux en cours (l'unité déposée par le remplacement du jeu 20.1 chez un réparateur, en retard ; une interne), une unité mise au rebut après diagnostic. Vérification complète ; E75 ; conception 02, 03, 04 ; README (lot 20) ; CLAUDE.md.
