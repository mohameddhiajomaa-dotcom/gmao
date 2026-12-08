# SDD ledger — plan: docs/superpowers/plans/2026-11-18-bloc3-3-cout-localisation-documents.md

Lancé le 2026-11-18 (« Lancer »). Spec : docs/superpowers/specs/2026-11-17-bloc3-fiche-machine-design.md.
Pre-flight: tâche 2 consomme les champs API de la tâche 1 (cost_center, cost_center_code) ; tâches 3-4 indépendantes.
Task 1: Ruling: imputation par défaut faite dans `parts_stock.issue_part` (cost_center or work_order.cost_center) ; aucun changement de `inventory/api/stock.py` : la sortie API avec OT passe déjà par issue_part — coût si faux : une sortie directe hors pièce d OT resterait sans centre.
Task 1: Ruling: copie du centre lue en base (values_list) à la création de l OT, pas sur l instance passée — une instance périmée ne doit pas perdre le centre — coût : une requête par création d OT.
Task 1: Ruling: jeu en `work/seed_cost_centers.py` (il met à jour les OT, donc côté work) ; seuls les compresseurs (famille CMP) vont en Utilités, les fours restent en Production (traitement thermique = production) — coût : réaffectation à la main.
Task 1: Ruling: centre de coût de l OT en lecture seule dans l API (copie à la création) — coût si faux : pas de correction d un centre sur un OT existant.
Task 1: complete (tests: test_machine_cost_center 5 passed, test_seed_cost_centers 1 passed, ruff, makemigrations --check, spectacular OK)
Task 2: Ruling: test existant asset-sheet.test.tsx mis à jour (chemin en noms au lieu des codes, demande de la spec « chemin lisible ») — coût : aucun.
Task 2: complete (tests: asset-sheet-3-3 3 passed, asset-sheet 7 passed, work-order-sheet 7 passed ; tsc OK)
Task 3: Ruling: frise des déplacements en noms d emplacement (« Ligne E1 → Ligne E2 ») au lieu des codes ; test asset-tabs mis à jour — coût : aucun.
Task 3: Ruling: voisines = machines du même emplacement exact (GET /assets/tree/?location=), pas des sous-emplacements — coût : sur une zone, les machines des lignes enfants n apparaissent pas.
Task 3: complete (tests: location-tab 3 passed, asset-tabs passed ; tsc OK)
Task 4: Ruling: groupes appliqués à toute la fiche (machine et composants) ; ajout par fenêtre seulement en mode groupé, les autres panneaux gardent le formulaire en bas — coût : aucun.
Task 4: Ruling: bouton « + » par groupe (aria-label « Ajouter un document — <groupe> ») qui préremplit le type ; un groupe vide n est pas affiché, donc on ne peut pas viser « Automate » sans document existant autrement que par le bouton général et le choix du type — coût : un clic de plus.
Task 4: complete (tests: documents-groups 2 passed ; attachments + assets 59 passed ; tsc OK)
Task 5: complete (suite backend complète → 1552 passed en 4 h 07 ; front : eslint 0, prettier OK, tsc OK, vitest 97 fichiers / 449 tests ; ruff, format, makemigrations --check, spectacular OK ; base de dev migrée (assets 0011, work 0020), seed_demo ×2 identique « centres de coût : 60 machines, 288 OT » ; e2e API dans une transaction annulée : PATCH PR-400 → CC-UTIL, POST OT → CC-UTIL, sortie de pièce imputée OT + PR-400 + CC-UTIL ; base vérifiée intacte)
Final review: self-review (no subagent tool)
Final: minor (deferred): le centre de coût d'un OT n'est pas modifiable (copie figée à la création, lecture seule dans l'API)
Final: minor (deferred): les machines voisines ne couvrent que l'emplacement exact (pas les sous-emplacements)
Final: minor (deferred): sur la fiche machine, un groupe de documents vide n'a pas de bouton « + » ; on passe par « Ajouter un document » et on change le type
Final: minor (deferred): les OT créés sur un emplacement seul (sans machine) n'ont pas de centre de coût
