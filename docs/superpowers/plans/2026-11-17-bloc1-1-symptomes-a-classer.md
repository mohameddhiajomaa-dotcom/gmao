# Bloc 1.1 « Symptômes, synonymes, à classer » — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (exécution native, choix de l'utilisateur). Pas de commit (le dossier n'est pas un dépôt Git).

**Goal:** le demandeur signale un symptôme ; le technicien code un mode standard (avec synonymes) ou « Autre — à classer » ; le responsable et les méthodes classent la file.

**Architecture:** liste de valeurs `symptom` (registre `core.lookup_domains`) ; champs sur `WorkRequest`, `WorkOrder`, `FailureCode` (app `work`) ; service `work.services.failure_triage` (file et classement) ; règle 1 élargie dans `work.services.closure`.

**Tech Stack:** Django 5/DRF, React/TS, MSW/Vitest.

**Spec:** `docs/superpowers/specs/2026-11-17-bloc1-defaillances-design.md`.

## Global Constraints

- Code en anglais, interface en français (i18n FR/EN) ; aucun commit ; écart E55 ; vitest `--maxWorkers=2`.

## Review Focus

1. Clôture d'un correctif « à classer » sans constat : refusée.
2. Classement d'un OT clôturé : seuls les codes changent (version, statut, coûts intacts).
3. Synonyme en double ou vide : ignoré.
4. Technicien sans `change_failurecode` : pas de file, pas de « Classer » (403).
5. Recherche « dégagement » trouve le mode « Fuite (graisse, huile) » par son synonyme, sans accent requis.

---

### Task 1: Modèle et règle 1

**Files:** `core/lookup_domains.py` (domaine `symptom`), `work/models/requests.py` (`symptom` FK `core.LookupValue`, null), `work/models/orders.py` (`symptom`, `failure_to_classify` bool, `failure_observed` text), `work/models/failures.py` (`synonyms` JSON liste), migration work ; `work/services/requests.py` (`create_request(..., symptom=None)`, copie vers l'OT à la conversion), `work/services/closure.py` (`save_closure` accepte `failure_to_classify`, `failure_observed`, `symptom` ; `closure_check` « codes » OK si chaîne complète **ou** classe + à classer + constat), `work/services/failures.py` (`save_failure_code(..., synonyms=None)` nettoie : texte réduit, sans doublon ni vide, insensible à la casse) ; tests `work/tests/test_failure_triage.py`.

- [ ] Tests : DI avec symptôme → OT converti porte le symptôme ; règle 1 : classe + à classer + constat → clôture possible ; à classer sans constat → manque « codes » ; synonymes nettoyés (`[" Dégagement d'huile ", "dégagement d'huile", ""]` → `["Dégagement d'huile"]`) ; symptôme d'un autre domaine refusé.
- [ ] Échouer, implémenter, passer.

### Task 2: File « à classer » et classement

**Interfaces — Produces:** `work.services.failure_triage.to_classify(user) -> QuerySet[WorkOrder]` ; `classify(work_order, *, user, problem, cause, remedy, add_synonym: bool) -> WorkOrder` ; API `GET /failures/to-classify/` (paginé), `POST /work-orders/{id}/classify-failure/` `{failure_problem, failure_cause, failure_remedy, add_synonym}` ; droit `work.change_failurecode` sur le site de l'OT.

- [ ] Tests : file = correctifs non annulés `failure_to_classify` des sites où l'on a le droit ; classer un OT clôturé : codes posés, `failure_to_classify` faux, constat gardé, version et statut inchangés, historique « Défaillance classée » ; `add_synonym` ajoute le constat aux synonymes du mode ; chaîne incohérente refusée (400) ; technicien → 403.
- [ ] Échouer, implémenter, passer ; schéma.

### Task 3: Écrans

**Files:** `features/work-requests/NewRequestDialog.tsx` (Symptôme, boutons radio, « Je ne sais pas » = aucun), `features/work-orders/ClosureTab.tsx` (recherche du mode sur libellé, code et synonymes, sans accents ; « Autre — à classer » + Constat ; symptôme signalé affiché), `features/failure-codes/*` (synonymes d'un mode), nouvelle page `features/failures/ToClassifyPage.tsx` (`/failures/to-classify`, menu « Défaillances à classer », droit `work.change_failurecode`, fenêtre « Classer »), locales, fixtures ; tests `failures.test.tsx` et ajouts aux tests existants.

- [ ] Tests : DI envoie `symptom` ; clôture : « dégagement » propose « Fuite (graisse, huile) » ; « Autre — à classer » envoie `failure_to_classify` et le constat ; page « à classer » liste et classe (corps envoyé) ; synonymes enregistrés dans l'écran des codes.
- [ ] Échouer, implémenter, passer ; lint, types, format, build.
