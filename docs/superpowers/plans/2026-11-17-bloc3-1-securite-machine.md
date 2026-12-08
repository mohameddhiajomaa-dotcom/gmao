# Bloc 3.1 « Sécurité (HSE) de la machine » — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (exécution native, choix de l'utilisateur). Pas de commit (le dossier n'est pas un dépôt Git).

**Goal:** la fiche machine porte sa sécurité (risques, EPI, points de consignation, habilitations, permis, analyse des risques) ; chaque nouvel OT de la machine ou de ses composants la reprend automatiquement.

**Architecture:** modèles dans l'app `work`, qui possède déjà EPI, LOTO, permis et habilitations des OT (`assets` n'importe pas `work`) : `MachineSafetyProfile` (un par machine) et `MachineIsolationPoint` ; service `work.services.machine_safety` ; recopie dans `orders.create_work_order` ; API `GET/PUT /assets/{id}/safety/` ; rôle système « Responsable HSE ».

**Tech Stack:** Django 5/DRF, React/TS, MSW/Vitest.

**Spec:** `docs/superpowers/specs/2026-11-17-bloc3-fiche-machine-design.md` (« Validé » 1 ; validé le 2026-11-17 : « Passer au fiche machine »).

## Global Constraints

- Code en anglais, interface en français (i18n FR/EN) ; aucun commit ; écart E57 ; vitest `--maxWorkers=2`.
- La copie dans l'OT est une **copie** : modifier la fiche ensuite ne change pas les OT existants.
- Un OT sur un composant reprend la sécurité de **sa machine** (racine de l'arbre) ; un OT sur un emplacement ne reprend rien.

## Review Focus

1. Machine sans profil : OT créé exactement comme aujourd'hui (aucune étape, aucun EPI ajouté).
2. Points de consignation : étapes « Consignation » dans l'ordre, « Déconsignation » dans l'ordre inverse ; `requires_loto` vrai.
3. EPI ou habilitation d'une autre organisation, ou d'un autre domaine : refusés (400).
4. Technicien : lit la sécurité, ne la modifie pas (403) ; HSE, responsable et méthodes la modifient.
5. OT créé par la conversion d'une DI ou par le préventif : sécurité reprise aussi (tous passent par `create_work_order`).

---

### Task 1: Modèle, recopie et API

**Files:** `core/lookup_domains.py` (domaine `hazard` « Risques » : Écrasement, Coupure, Électrique, Chute, Brûlure, Bruit, Chimique, Projection, Happement) ; `work/models/machine_safety.py` : `MachineSafetyProfile(asset OneToOne assets.Asset related_name="safety_profile", hazards M2M LookupValue(domain hazard), hazard_notes text, ppe M2M LookupValue(domain ppe), required_certifications M2M people.CertificationType, requires_permit bool, permit_type (PermitType, vide), updated_by)`, `MachineIsolationPoint(profile FK related_name="isolation_points", sequence, energy_type EnergyType, isolation_point, instruction)` ; migration work ; permission du modèle `work.change_machinesafetyprofile` ; `work/services/machine_safety.py` : `save_profile(asset, *, user, hazards, hazard_notes, ppe, certifications, requires_permit, permit_type, points: list[dict]) -> MachineSafetyProfile` (machine seulement : un composant ou une réforme → 400 ; valeurs de l'organisation et du bon domaine), `profile_for(asset) -> MachineSafetyProfile | None` (racine de l'arbre), `apply_to(work_order)` (EPI, habilitations ajoutés ; `requires_permit` ; `requires_loto` et étapes LOCK dans l'ordre puis UNLOCK dans l'ordre inverse si des points existent ; champ `safety_from_machine` mis à vrai) ; appel de `apply_to` dans `orders.create_work_order` ; `WorkOrder.safety_from_machine` (bool) ; API `work/api/machine_safety.py` : `GET /assets/{id}/safety/` (droit `assets.view_asset` sur le site ; réponse vide sans profil), `PUT` (droit `work.change_machinesafetyprofile`) ; `core/system_roles.py` : rôle `hse` « Responsable HSE » (lecture sites, références, emplacements, machines, OT, habilitations, documents des machines ; `work.change_machinesafetyprofile`), responsable maintenance et méthodes ont aussi le droit ; compte de démonstration `hse@demo.gmao` (Salma Mejri, tous les sites) ; tests `work/tests/test_machine_safety.py`.

**Interfaces — Produces:** `GET/PUT /assets/{id}/safety/` → `{hazards: [{id,label}], hazard_notes, ppe: [{id,label}], required_certifications: [{id,name}], requires_permit, permit_type, isolation_points: [{sequence, energy_type, isolation_point, instruction}], can_edit, updated_at, updated_by_name}` (PUT : `hazard_ids`, `ppe_ids`, `certification_ids`, …) ; `WorkOrder.safety_from_machine`.

- [ ] Tests : PUT par HSE → profil ; GET par technicien → 200, PUT → 403 ; composant → 400 ; EPI d'un autre domaine → 400 ; OT créé sur la machine : 2 EPI, 1 habilitation, permis exigé, 3 points → 3 LOCK (1, 2, 3) + 3 UNLOCK (3, 2, 1), `requires_loto`, `safety_from_machine` ; OT sur un composant → reprend la machine ; OT d'une DI convertie → reprend ; machine sans profil → OT inchangé ; profil modifié ensuite → OT existant inchangé.
- [ ] Échouer, implémenter, passer ; schéma, `npm run api:types`.

### Task 2: Onglet « Sécurité » de la fiche machine, jeu, documentation

**Files:** `features/assets/SafetyTab.tsx` (lecture : risques en puces avec commentaire, EPI, points de consignation numérotés avec l'énergie, habilitations, permis, documents « Analyse des risques » et « Certificat CE » de la machine avec lien ; « Modifier » pour qui a le droit : cases des listes, points ajoutables, réordonnables par boutons ▲ ▼, supprimables) ; `AssetPage.tsx` (onglet « Sécurité » pour une machine, après « Général ») ; bandeau de l'onglet Sécurité de l'OT : « Repris de la fiche machine » si `safety_from_machine` ; i18n ; `work/seed_machine_safety.py` (profils de PR-400, PR-630, PR-250, RS-03, CU-01, FO-02 : risques, EPI, 2 à 4 points, habilitations, permis pour les fours), inscrit après les compteurs, sans toucher aux OT existants ; README (parcours HSE), E57 dans `00-synthese.md`, matrice des rôles dans `01-architecture.md` ; tests `features/assets/safety.test.tsx`, `work/tests/test_seed_machine_safety.py`.

- [ ] Tests : onglet en lecture (risques, points dans l'ordre, document d'analyse des risques) ; édition : ajout d'un point, ▲ ▼, enregistrement (corps du PUT) ; pas de « Modifier » pour le technicien ; bandeau « Repris de la fiche machine » sur l'OT ; jeu idempotent (6 profils).
- [ ] Échouer, implémenter, passer ; vérifications complètes, seed ×2, redémarrage, e2e (HSE modifie PR-400, responsable crée un OT sur PR-400 : consignation et EPI repris).
