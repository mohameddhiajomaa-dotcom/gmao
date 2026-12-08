# 03 — API REST

> Proposition v0.5, à valider. Spécification de référence : [SPEC.md](../SPEC.md). La documentation de référence sera générée par drf-spectacular ; ce document fixe les conventions et le périmètre. Phases : 1, 2 (livraisons 2A et 2B), 3, 4.

## 1. Conventions

| Sujet | Règle |
|---|---|
| Base | `/api/v1/` · JSON · champs en `snake_case` · dates ISO 8601 avec fuseau. |
| Documentation | `/api/schema/` (OpenAPI 3.1), `/api/docs/` (Swagger UI), `/api/redoc/`. |
| Authentification | `Authorization: Bearer <jeton d'accès>` ; refresh par cookie `httpOnly` sur `/auth/refresh/` uniquement. IoT : en-tête `X-Api-Key`. |
| Pagination | `?page=&page_size=` (25 par défaut, 200 au maximum) → `{count, next, previous, results}`. |
| Filtres | django-filter : `?status=APPROVED&priority__lte=2&site=<id>` ; opérateurs `__in`, `__gte`, `__lte`, `__isnull`. Recherche texte `?search=` ; tri `?ordering=-planned_start`. Sans `site`, la liste couvre tous les sites autorisés. |
| Notation « CRUD » | `GET /x/` (liste), `POST /x/`, `GET /x/{id}/`, `PATCH /x/{id}/`, `DELETE /x/{id}/` (suppression logique ; désactivation pour le personnel). |
| Actions métier | `POST /x/{id}/<verbe>/`. Un statut ne se change jamais par `PATCH`, toujours par une action qui applique les règles. |
| Concurrence | Le `PATCH` d'un objet versionné envoie `version` ; si elle est périmée → 409 avec la version actuelle. |
| Idempotence | En-tête `Idempotency-Key` accepté sur les `POST` sensibles (mouvements de stock, chronomètre, remplacement de composant, synchro mobile). |
| Actions groupées | `POST /x/bulk/` `{ids, action, params}` → résultat par identifiant. |
| Export | `GET /x/export/?file_format=xlsx\|csv` avec les mêmes filtres que la liste (`format` est réservé par DRF, E25). |
| Historique | `GET /x/{id}/history/` → journal d'audit de l'objet. |
| Objets liés génériques | Documents et commentaires : `?target=<type>:<id>`. |
| Données sensibles | Jamais dans les réponses standard ; uniquement via `…/sensitive/`, avec journalisation de chaque accès. |

**Format d'erreur unique**

```json
{
  "type": "business_rule",
  "code": "wo_close_requirements",
  "detail": "L'OT ne peut pas être clôturé.",
  "errors": {
    "failure_cause": ["La cause de défaillance est obligatoire."],
    "time_entries": ["Aucune heure réelle n'a été saisie."]
  }
}
```

Codes HTTP : 400 (validation ou règle métier), 401, 403, 404 (aussi pour un objet d'un site non autorisé), 409 (conflit de version), 429 (limite de débit).

## 2. Authentification et profil (`core`) — phase 1

| Méthode | Chemin | Description |
|---|---|---|
| POST | `/auth/login/` | E-mail + mot de passe → jeton d'accès, plus refresh en cookie. Limité à 5/min. |
| POST | `/auth/refresh/` | Nouveau jeton d'accès (rotation du refresh). |
| POST | `/auth/logout/` | Met le refresh en liste noire et efface le cookie. |
| POST | `/auth/password/change/` | |
| POST | `/auth/password/reset/` · `/auth/password/reset/confirm/` | Réinitialisation par lien e-mail. |
| GET · PATCH | `/me/` | Profil, langue, site par défaut ; rôles et permissions par site ; fiche personnel liée. |
| GET · PUT | `/me/notification-preferences/` | |
| GET | `/me/work-orders/?date=today` | « Mes OT du jour ». |
| GET | `/me/space/` | Espace personnel : OT, planning, astreintes, heures, compétences, habilitations, formations, EPI (phase 3). |

## 3. Administration (`core`) — phase 1

Écrire dans un référentiel commun à l'organisation (utilisateurs, rôles, listes de valeurs, unités, numérotation, tiers) exige un rôle valable sur tous les sites ; la lecture suffit d'un rôle sur un site (E24).

| Méthode | Chemin | Description |
|---|---|---|
| GET · PATCH | `/organisation/` | Devise, fuseau, paramètres (contrôle des habilitations, seuil de fin de vie, poids d'évaluation…). |
| CRUD | `/sites/` | Avec coordonnées GPS. |
| CRUD | `/users/` | |
| POST | `/users/{id}/deactivate/` · `/users/{id}/send-password-reset/` | |
| CRUD | `/roles/` | |
| POST | `/roles/{id}/duplicate/` | |
| GET | `/permissions/` | Catalogue, groupé par module. |
| CRUD | `/site-memberships/` | |
| CRUD | `/lookups/?domain=` | |
| GET | `/lookups/domains/` | |
| CRUD | `/units/` · `/cost-centers/` | |
| GET · PATCH | `/numbering-sequences/` | |
| — | (champ `preview` de chaque séquence) | Aperçu du prochain code, sans le consommer (E24). |
| CRUD | `/work-order-statuses/` · `/work-order-transitions/` | Configuration du workflow OT. |
| CRUD | `/integration-clients/` | Clés d'API pour l'ERP (phase 3) et les capteurs (phase 4) ; une clé n'est affichée qu'une fois. |
| GET | `/audit-log/?target=&actor=&action=&date_from=&date_to=` | `target` = `app.modèle:id` ; aussi `GET /<ressource>/{id}/history/` (E24). |

## 4. Tiers et fournisseurs : fiche de base (`core`) — phase 1

| Méthode | Chemin | Description |
|---|---|---|
| CRUD | `/companies/` | Filtres : `types`, `status`, `country`, `is_import`. |
| CRUD | `/companies/{id}/contacts/` | Contacts avec leur rôle ; mêmes droits que le tiers (E24). |
| POST | `/companies/{id}/approve/` · `block/` · `start-evaluation/` | Changement de statut, motif obligatoire pour un blocage. |
| GET | `/companies/{id}/machines/` | Machines liées (constructeur, SAV, prestataire). |

## 5. Services transverses (`core`)

| Méthode | Chemin | Description | Phase |
|---|---|---|---|
| GET | `/search/?q=&types=` | Recherche globale (machines, composants, emplacements, OT, DI, articles et toutes leurs références, personnel, fournisseurs), tolérante aux fautes et aux accents. | 1 |
| GET | `/scan/?code=` | Résout un code scanné : étiquette `BIN:magasin:emplacement` ou `ITEM:code`, adresse de la fiche d'une machine (QR), code de machine, code ou référence d'article, numéro de lot ; unités sérialisées en phase 3. | 2A (lot 8, E36) |
| GET | `/notifications/?unread=true` · `/notifications/unread-count/` | Compteur interrogé toutes les 30 s. | 1 |
| POST | `/notifications/{id}/read/` · `/notifications/read-all/` | | 1 |
| GET · POST | `/documents/?target=` | Envoi en multipart, avec `kind` (notice, schéma, certificat CE…). | 1 |
| GET | `/documents/{id}/download/` | Contrôle des droits (ceux de l'objet), puis envoi du fichier (Nginx au lot de déploiement, E25). | 1 |
| DELETE | `/documents/{id}/` | | 1 |
| GET · POST | `/comments/?target=` | | 1 |
| CRUD | `/saved-views/?resource=` | | 1 |
| POST | `/imports/` | `{resource, file}` → tâche asynchrone ; ressources : `assets` (machines), `components`, `locations` (lot 3.2), `suppliers` (lot 2.2), `items` (lot 4.1), `bom` (lot 4.2), puis `employees`, `labor_rates`, `employee_rates`. | 1 |
| GET | `/imports/{id}/` · `/imports/resources/` · `/imports/templates/{resource}/` | Rapport d'erreurs ; ressources permises et leurs colonnes ; modèle Excel. | 1 |
| GET | `/alerts/?status=&type=&severity=&asset=` | Boîte des alertes. | 2A |
| POST | `/alerts/{id}/acknowledge/` · `close/` | | 2A |
| GET | `/health/` | Santé (base, Redis) pour Docker. | 1 |

## 6. Emplacements et plans d'usine (`locations` ; positions des machines dans `assets`)

| Méthode | Chemin | Description | Phase |
|---|---|---|---|
| CRUD | `/locations/` | Types : bâtiment, niveau, zone ou atelier, ligne, poste, autre ; ordre imposé (un niveau peut être sauté) ; `floor_number` pour les niveaux ; filtres `site`, `parent` (`null` = racines), `location_type`, `search` ; `/history/`, `/export/`. | 1 (lot 3.1) |
| GET | `/locations/tree/?site=&parent=` | Enfants directs (triés par n° d'étage puis code), avec `has_children` ; chargement au fur et à mesure. | 1 (lot 3.1) |
| POST | `/locations/{id}/move/` | `{parent}` : même site, ordre vérifié pour tout le sous-arbre, pas de boucle. | 1 (lot 3.1) |
| CRUD | `/floor-plans/` | Envoi d'une image ou d'un PDF (converti en tâche de fond). | 2B |
| POST | `/floor-plans/{id}/calibrate/` | `{p1, p2, distance_m}` → échelle en mètres par pixel. | 2B |
| POST | `/floor-plans/{id}/new-version/` | Nouvelle image, positions conservées après calibrage. | 2B |
| GET | `/floor-plans/{id}/layers/` | Positions des machines, zones, points de sécurité, magasins, en une seule réponse. | 2B |
| GET | `/floor-plans/{id}/live/?family=&criticality=&status=&overdue=` | Statut, nombre d'OT ouverts, OT en retard, par machine ; interrogé toutes les 30 s. | 2B |
| PUT | `/assets/{id}/position/` | `{floor_plan, x_m, y_m, rotation_deg, footprint}` → nouvelle position historisée. | 2B |
| GET | `/assets/{id}/positions/` | Historique des positions. | 2B |
| GET | `/assets/{id}/locate/` | « Où est la machine X ? » : plan, coordonnées, emplacement. | 2B |
| CRUD | `/floor-plans/{id}/zones/` · `/floor-plans/{id}/safety-points/` | Polygones (ateliers, lignes, zones dangereuses, ATEX) ; sectionneurs, vannes, armoires, équipements de sécurité. | 2B |
| GET | `/floor-plans/{id}/heatmap/?metric=failures\|costs&from=&to=` | Carte de chaleur par zone. | 3 |
| GET | `/sites/map/` | Sites géolocalisés avec résumé : machines en panne, OT ouverts, disponibilité. | 3 |

## 7. Machines et composants (`assets`)

| Méthode | Chemin | Description | Phase |
|---|---|---|---|
| CRUD | `/asset-classes/?kind=` · `/asset-classes/{id}/attributes/` | Familles de machines et types de composants, avec leurs attributs (hérités des familles parentes) ; écriture avec un rôle valable sur tous les sites. | 1 (lot 3.1) |
| CRUD | `/assets/` | Filtres : site, emplacement (descendants inclus), `node_type`, famille (sous-familles incluses), statut (plusieurs), criticité, constructeur, sous garantie, `code` (exact), `template` (lot 3.2) ; modification avec `version` (409 `stale_version`). | 1 (lot 3.1) |
| GET | `/assets/tree/?location=&parent=` | Arbre machines → sous-ensembles → composants, avec statuts. | 1 |
| GET | ~~`/assets/lookup/?code=`~~ | Remplacé par le filtre `?code=` de `/assets/` (E26). | — |
| POST | `/assets/{id}/move/` · GET `/assets/{id}/movements/` | | 1 |
| POST | `/assets/{id}/change-status/` | `{status, reason}` ; réforme définitive, motivée, appliquée aux descendants (lot 3.1) ; règle 12 au lot 4. | 1 |
| GET · POST | `/assets/{id}/criticality-assessments/` · GET · PUT `/criticality-grid/` | `{scores}` (5 critères notés de 1 à 4) → note pondérée et classe ; grille : poids 0 à 10, seuils A et B. | 1 (lot 3.1) |
| CRUD | `/assets/{id}/suppliers/` | SAV, contrat de maintenance, prestataires habilités (constructeur et intégrateur sont des champs de la machine) ; et GET `/companies/{id}/machines/` (rôles du tiers). | 1 (lot 3.1) |
| CRUD | `/assets/{id}/bom/` | Nomenclature propre au nœud (lecture : la machine et le catalogue ; écriture : `assets.*_bomline` sur son site ; figée si réformé). | 1 (lot 4.2) |
| GET | `/assets/{id}/spare-parts/` · `/spare-parts/export/` | Pièces de tout l'arbre : lignes puis pièces de remplacement des composants ; stock disponible en phase 2A. | 1 (lot 4.2) |
| POST | `/assets/{id}/bom/import/preview/` · `/import/confirm/` | Liste du constructeur (Excel/CSV) → aperçu (trouvé, à choisir, inconnu, erreur ; rien n'est écrit) → validation des lignes résolues (article existant ou à créer, tout ou rien ; créer un article exige `inventory.add_item` sur tous les sites). | 1 (lot 4.2) |
| GET | ~~`/assets/{id}/work-orders/` · `/assets/{id}/costs/?rollup=true` · `/assets/{id}/kpis/`~~ | Remplacés par `/work-orders/?asset=` et `/kpis/…?asset=` (E34). | — |
| GET | `/assets/{id}/qr-code/` · POST `/assets/labels/` | QR (SVG, adresse de la fiche) ; planche PDF A4 de 24 étiquettes, 100 au plus. | 1 (lot 3.1) |
| GET | `/assets/export/` | | 1 |
| GET | `/assets/{id}/life/` | Composant : durée de vie, usage, pourcentage, date estimée d'atteinte du seuil. | 2B |
| GET | `/assets/{id}/mounting-history/` | Poses et déposes sur ce nœud ; sur une machine ou un sous-ensemble, celles de tout son arbre ; paginé ; `assets.view_asset`. | 2A (lot 12.1, E44) |
| CRUD | `/meters/` · GET · POST `/meters/{id}/readings/` · POST `/meter-readings/import/` | Compteurs avancés en phase 2 (E4). **Livré au lot 15** : `/meters/?asset=`, `GET/POST /meters/{id}/readings/` (200 derniers relevés), `GET /assets/{id}/component-life/` ; l'import passe par Administration › Imports (« Relevés de compteurs »). | 2B |

## 8. Modèles de machine (`assets`)

| Méthode | Chemin | Description | Phase |
|---|---|---|---|
| CRUD | `/machine-templates/` | `?status=&asset_class=&code=&search=` ; modification et suppression en brouillon seulement ; compteurs sous-ensembles, composants, machines créées ; `/history/`. | 1 (lot 3.2) |
| CRUD | `/machine-templates/{id}/nodes/` · `/bom/` | Arbre (liste à plat dans l'ordre de l'arbre ; `parent`, `sequence`, `spare_item` modifiables en brouillon) ; nomenclature (niveau machine ou nœud, brouillon seulement), copiée à la création d'une machine, par « Nouvelle version » et « Enregistrer comme modèle ». | 1 (lot 3.2 ; bom : lot 4.2) |
| CRUD | `/machine-templates/{id}/parameters/` | | 2B |
| CRUD | `/machine-templates/{id}/pm-plans/` | **Livré au lot 16.2** (brouillon seulement ; droits du modèle). | 2B |
| CRUD | `/machine-templates/{id}/measurement-points/` | | 4 |
| POST | `/machine-templates/{id}/new-version/` · `/activate/` · GET `/versions/` | Nouveau brouillon (version suivante) ; activation (l'ancienne version active devient obsolète) ; toutes les versions du code. | 1 (lot 3.2) |
| POST | `/machine-templates/{id}/instantiate/` | `{site, location, code, name, serial_number, manufacture_year, commissioning_date, attributes}` → machine complète, en une transaction ; modèle actif ; codes pris → 400 sur `code` ; droit de créer une machine sur le site. | 1 (lot 3.2) |
| POST | `/assets/{id}/save-as-template/` | `{code, name}` → modèle brouillon (rôle valable sur tous les sites). | 1 (lot 3.2) |

## 9. Paramétrage machine (`assets`) — phase 2, livraison 2B

| Méthode | Chemin | Description |
|---|---|---|
| CRUD | `/assets/{id}/parameters/` | La création est libre ; la modification d'une valeur passe par une demande (ligne suivante). |
| POST | `/parameters/{id}/change-requests/` | `{field, new_value, reason, recipe?, work_order?}` → appliquée tout de suite si non critique, sinon en attente. |
| GET | `/parameter-changes/?status=PENDING_APPROVAL` | Demandes à approuver. |
| POST | `/parameter-changes/{id}/approve/` · `reject/` | |
| GET | `/parameters/{id}/history/` | Historique des modifications (MOC). |
| CRUD | `/products/` | Références fabriquées. |
| CRUD | `/assets/{id}/recipes/` · `/recipes/{id}/values/` | Matrice produits × paramètres. |
| POST | `/recipes/{id}/activate/` · `new-revision/` | |
| GET · POST | `/parameters/{id}/readings/` · POST `/parameter-readings/import/` | Relevés réels ; un écart crée une alerte et, en option, une DI. |
| CRUD | `/assets/{id}/programs/` | Programmes automates, HMI, robots, firmwares : version, sauvegarde datée, empreinte. |
| GET | `/programs/{id}/download/` | Fichier de sauvegarde (droits vérifiés, accès journalisé). |

## 10. Demandes d'intervention (`work`) — phase 1

| Méthode | Chemin | Description |
|---|---|---|
| CRUD | `/work-requests/` | Le demandeur ne voit que les siennes (`view_own_workrequest`) ; filtres `site`, `status`, `urgency`, `asset` (machine et composants), `mine`, `open` ; tri par défaut urgence puis ancienneté ; pas de `DELETE` (on annule) ; `work_order_state` pour le suivi du demandeur (E32). |
| POST | `/work-requests/{id}/reject/` | `{reason}` obligatoire. |
| POST | `/work-requests/{id}/merge/` | `{into}` |
| POST | `/work-requests/{id}/convert/` | `{overrides}` → OT pré-rempli. |
| POST | `/work-requests/{id}/cancel/` | |
| GET | `/work-requests/{id}/similar/` | DI ouvertes sur la même machine (ou ses composants), liste non paginée. |

## 11. Ordres de travail (`work`)

| Méthode | Chemin | Description | Phase |
|---|---|---|---|
| CRUD | `/work-orders/` | PATCH avec `version` (409 `stale_version`) ; filtres `site`, `base_state`, `status`, `wo_type`, `wo_type_category`, `priority`, `asset`, `location`, `team`, `lead_employee`, `employee`, `mine`, `open`, `overdue`, `parent` ; suppression du brouillon seulement (E32). | 1 |
| GET | `/work-orders/{id}/transitions/` | Transitions possibles et conditions manquantes. | 1 |
| POST | `/work-orders/{id}/transition/` | `{to_status, comment}` ; gardes (LOTO, règle 1…). | 1 |
| GET | `/work-orders/{id}/status-history/` | | 1 |
| CRUD | `/work-orders/{id}/tasks/` | Le `PATCH` saisit le résultat. | 1 |
| CRUD | `/work-orders/{id}/assignments/` | MO prévue ; contrôles d'habilitation, de compétence et de formation machine à partir de la phase 2B. | 1 |
| POST | `/work-orders/{id}/assignments/{aid}/override/` | Forçage justifié (règle 21). | 2B |
| GET · PATCH | `/work-orders/{id}/requirements/` | Habilitations, compétences (niveau minimum) et formation machine exigées ; PATCH remplace tout (lot 14.2, au lieu de `/required-skills/` et `/required-certifications/`). Une affectation refusée par la règle 13 se renvoie avec `override_reason`. | 2B |
| CRUD | `/work-orders/{id}/time-entries/` | | 1 |
| POST | `/work-orders/{id}/timer/start/` · `stop/` | « Pause » = `stop`, « Reprendre » = `start` (E32) ; un seul chronomètre actif par personne. | 1 |
| PATCH | `/work-orders/{id}/downtime/` | Arrêt de production saisi par l'exécutant. | 1 |
| CRUD | `/work-order-statuses/` · `/work-order-transitions/` | Workflow configurable (D4). | 1 |
| CRUD | `/work-orders/{id}/parts/` | Pièces prévues ; retard de livraison des lignes de BC liées (phase 3). | 1 |
| POST | `/work-orders/{id}/parts/{pid}/issue/` · `return/` | Sortie `{quantity, warehouse?, lot?, cost_center?}` → `{part, served, shortfall}` (réservation consommée d'abord, rupture pour le reste) ; retour au coût des sorties ; magasinier ou qui exécute l'OT (lot 8, E36). | 2A |
| POST | `/work-orders/{id}/replace-component/` | `{component, removal_reason, removal_comment?, item?, warehouse?, quantity?}` → transaction de la règle 5, `201` avec la nouvelle pose ; OT en cours ; droits de la sortie d'une pièce d'OT (`inventory.issue_stock` ou exécuter l'OT). `serial_unit` et `removed_unit_destination` : phase 3. | 2A (lot 12.1, E44) |
| GET | `/work-orders/{id}/replacements/` · `/work-orders/{id}/replaceable-components/` | Poses faites par l'OT (avec la dépose remplacée) ; composants de l'arbre de l'OT avec leur pièce de remplacement et son disponible au magasin principal. | 2A (lot 12.1, E44) |
| CRUD | `/work-orders/{id}/tools/` · `/services/` · `/permits/` · `/loto-steps/` | Permis : `POST …/permits/{pid}/issue/` (`issue_workpermit`) · `close/` ; étapes LOTO : `complete/` (refaire = remplacer), `verify/` (autre personne) ; point de sécurité du plan en 2B (E33). | 1 |
| POST | `/work-orders/{id}/loto-steps/{sid}/complete/` | | 1 |
| PATCH | `/work-orders/{id}/closure/` | Codes, composant défaillant, rapport, avec la version ; en-tête `X-Signature-Cleared` (E33). | 1 |
| GET | `/work-orders/{id}/closure-check/` | Conditions de la règle 1 (lisible par tout lecteur). | 1 |
| POST | `/work-orders/{id}/sign/` | `{name, image}` (PNG en data URL, ≤ 200 Ko), OT « Terminé ». | 1 |
| GET | `/work-orders/{id}/costs/` · `/work-orders/{id}/pdf/` | Coûts prévu et réel, pertes de production ; bon de travail. | 1 |
| POST | `/work-orders/bulk/` · GET `/work-orders/export/` | | 1 |
| CRUD | `/failure-codes/` · GET `/failure-codes/tree/?asset=` | Arbre des codes actifs applicables à la famille de la machine ; bibliothèque par défaut (E33). | 1 |
| CRUD | `/safety-incidents/` | Incidents et presque-accidents. | 3 |
| GET · POST · PATCH | `/component-repairs/` | Réparations de rotables (lot 20.2, E75) : filtres `status` (plusieurs), `repair_type`, `serial_unit`, `item`, `site`, `result`, `overdue` ; POST `{serial_unit, repair_type, warehouse?, repairer?, expected_return_on?, failure_description?, unit_price?}` = envoi (OT de réparation ou BC brouillon au réparateur) ; PATCH `expected_return_on`, `diagnosis`. | 3 (lot 20.2) |
| POST | `/component-repairs/{id}/return/` · `cancel/` | Retour `{result, cost?, warehouse?, diagnosis?}` (réparée : au CUMP ; externe : réception de la ligne du BC) ; annulation `{comment?}`. | 3 (lot 20.2) |

## 12. Planning et affectation (`work`) — phase 2B

| Méthode | Chemin | Description |
|---|---|---|
| GET | `/planning/backlog/` | OT approuvés non planifiés, filtrables. |
| GET | `/planning/events/?from=&to=&employee=&team=` | Événements calendrier et Gantt, absences, astreintes. |
| PATCH | `/planning/assignments/{id}/` | Glisser-déposer : `{employee, scheduled_start, scheduled_end}`. |
| GET | `/planning/candidates/?work_order=&start=&end=` | Affectation intelligente : candidats qui remplissent toutes les conditions, triés par charge ; pour les autres, la condition manquante. |
| GET | `/planning/load-capacity/?from=&to=&trade=&team=&site=` | Charge et capacité par métier ou équipe et par semaine. |
| GET | `/planning/to-reassign/` | Affectations touchées par une absence. |
| POST | `/planning/assignments/` | **Livré au lot 17** : dépôt d'un OT du backlog `{work_order, employee, start, end, override_reason?}` ; le PATCH prend `start`/`end` (et non `scheduled_start`/`scheduled_end`) ; `site` obligatoire sur les lectures ; charge et capacité : `from`, `weeks` (≤ 8) au lieu de `to`, pas de filtre `trade` (E53). |

## 13. Personnel (`people`)

| Méthode | Chemin | Description | Phase |
|---|---|---|---|
| CRUD | `/departments/` · `/job-titles/` · `/teams/` · `/trades/` | | 1 |
| CRUD | `/labor-rates/?trade=&category=&on=&current=true` | Coûts standard par métier et catégorie, datés et sourcés (`MANUAL`, `CONTRACT`, `ERP`), saisis par le responsable maintenance ; un nouveau taux ferme la période ouverte la veille de sa date d'effet, tout autre chevauchement est refusé (`valid_from`) ; les dates ne se modifient pas ; export. Import Excel/CSV (contrats de travail, export ERP) via `/imports/` (`labor_rates`, `employee_rates`) (E31). | 1 |
| PUT | `/integrations/erp/labor-rates/` | L'ERP envoie les coûts standard et les taux individuels, par clé d'API ; les personnes sont retrouvées par leur matricule (`external_ref`). | 3 |
| CRUD | `/employees/` | Fiche professionnelle ; filtres `site`, `team`, `department`, `job_title`, `trade`, `contract_type`, `category`, `status`, `external`, `manager` ; export ; le matricule ne change plus après la création ; écriture des métiers par `trade_ids` et `primary_trade` ; `DELETE` refusé si historique (règle 17, code `has_history`). Lecture : toutes les fiches du site (`view_employee`), celles de son équipe (`view_team_employee`) ou la sienne (`view_own_employee`) (E30). | 1 |
| POST | `/employees/{id}/deactivate/` · `reactivate/` · `link-user/` | `link-user` : `{user}` (ou `null` pour délier), exige aussi `core.view_user`. | 1 |
| GET | `/employees/me/` | Fiche liée à l'utilisateur connecté (404 sans fiche) : « Ma fiche » (E30). | 1 |
| GET | `/employees/{id}/history/` | Historique de la fiche (journal d'audit). | 1 |
| GET · PATCH | `/employees/{id}/sensitive/` | `{emergency_contact: {full_name, relationship, phone} \| null}` ; lecture `view_emergencycontact` (responsable, RH, admin), écriture `change_emergencycontact` (RH, admin) ; trois champs vides = suppression ; chaque lecture et chaque modification écrivent une ligne du journal des accès (champs, sans les valeurs) ; aptitude en 2B (E31). | 1 |
| GET · POST · PATCH · DELETE | `/employees/{id}/rates/` · `/employees/{id}/rates/{rate_id}/` | Taux individuels datés, avec leur source (administrateur seulement) ; mêmes règles de période que les coûts standard ; accès journalisé (`hourly_rate`) ; ne valorisent pas les OT (E31). | 1 |
| GET | `/employees/{id}/access-log/` | Qui a consulté ou modifié ses données sensibles (RH, admin) : utilisateur, action, champs, adresse IP, date ; paginé, du plus récent. | 1 |
| GET | `/org-chart/?site=&department=&include_inactive=` | Organigramme : arbre par responsable hiérarchique, limité aux fiches visibles ; actifs seulement par défaut. | 1 |
| GET | `/employees/{id}/work-orders/` · `/time-entries/` | | 1 |
| CRUD | `/shift-types/` · `/work-calendars/` · `/calendar-assignments/` · `/holidays/` | Régimes journée, 2×8, 3×8 et rotations ; jours fériés par pays et site. `GET /work-calendars/{id}/preview/?from&to` : poste de chaque équipe ou personne affectée, jour par jour (`OFF`, `HOLIDAY`) ; `POST /holidays/fixed/` `{country, year}` : fêtes fixes (lot 13.1). | 2B |
| CRUD | `/absences/` · `/overtime/` | La création d'une absence renvoie les affectations à réaffecter (`to_reassign`) ; `POST /overtime/{id}/approve/` · `reject/`. Lecture selon les droits de la fiche (lot 13.1). | 2B |
| GET | `/employees/{id}/schedule/?from=&to=` · `/teams/{id}/capacity/?from=&to=` | Créneaux, capacité par jour, absences, heures sup., fériés ; capacité d'une équipe et de ses membres ; 62 jours au plus, mois en cours par défaut (lot 13.1, remplace `/availability/`). | 2B |
| CRUD | `/on-call-shifts/` | Filtres `site`, `employee`, `from`, `to` ; `phone` = téléphone d'astreinte ou professionnel (lot 13.2). | 2B |
| POST | `/on-call-shifts/generate/` | Planning tournant à partir d'une liste ordonnée de personnes. | 2B |
| GET | `/on-call-shifts/current/?site=` | Personne d'astreinte et son contact : une ligne par site accessible (`shift` ou `null`). La création d'une DI renvoie `on_call_notice` (`mode`, `name`, `phone`) : règle 16 (lot 13.2). | 2B |
| CRUD | `/skills/` · `/employee-skills/` · `/target-skill-levels/` · `/machine-qualifications/` | `PUT /employee-skills/set/` `{employee, skill, level|null}` évalue ou efface ; `GET /assets/{id}/qualifications/` : intervenants formés ou autorisés (lot 14.1). | 2B |
| GET | `/skills/matrix/?team=&site=&trade=` | Matrice de polyvalence avec niveaux cibles. | 2B |
| GET | `/skills/gaps/` · `/skills/single-holder/` | Écarts au niveau cible ; compétences critiques détenues par une seule personne. | 2B |
| CRUD | `/certification-types/` · `/certifications/` | `?expiring_within=60`, `?expired=` ; `POST /certification-types/defaults/` ; `GET/PUT /certification-types/control/` (`BLOCK` ou `WARN`) ; `GET /certifications/renewals/?within=60` (habilitations et aptitudes à renouveler, lot 14.2). | 2B |
| GET · PUT | `/employees/{id}/medical-fitness/` | Statut et validité seulement ; accès journalisé. | 2B |
| CRUD | `/trainings/` · `/trainings/{id}/participants/` | | 3 |
| POST | `/trainings/{id}/participants/{pid}/validate/` | Met à jour compétence ou habilitation (règle 20). | 3 |
| GET | `/training-plan/?year=` | Besoins issus des écarts, formations planifiées, budget. | 3 |
| CRUD | `/ppe-issues/` · `/safety-inductions/` | | 3 |
| CRUD | `/employees/{id}/external-profile/` | Plan de prévention, période, badge. | 3 |

**Livré au lot 23 (E78)** : `/ppe-issues/` (filtres `employee`, `open`, `due_within`) + `POST /ppe-issues/{id}/renew/`, `/return/` ; `/safety-inductions/` (filtres `employee`, `site`, `expiring_within`) ; `GET/PUT /employees/{id}/external-profile/` ; `GET /external-workers/?company=` (état de l'accueil, du plan et de la période) ; `GET /certifications/renewals/` gagne les accueils (`kind = INDUCTION`) et l'export `?export=xlsx|csv` ; `/safety-incidents/` (filtres `status`, `work_order`, `employee`, `incident_type`, `severity`, `site`) + `POST /safety-incidents/{id}/analyse/`, `/close/`, `/reopen/`. Règle 14 dans `POST /work-orders/{id}/assignments/` et le planning (manque `INDUCTION`, jamais forçable).
| CRUD | `/timesheets/` | | 3 |
| POST | `/timesheets/{id}/submit/` · `validate/` · `reject/` | Validation par le chef d'équipe. | 3 |
| GET | `/people/indicators/?team=&from=&to=` | Taux d'occupation, part préventif/correctif, réel/prévu par équipe (chef d'équipe : son équipe). | 3 |
| GET | `/people/indicators/individual/?employee=` | Responsable seulement ; accès journalisé. | 3 |
| GET | `/employees/{id}/export/` | Export des données de la personne (JSON + PDF). | 3 |
| POST | `/employees/{id}/anonymize/` | Anonymisation, confirmation forte, irréversible. | 3 |

**Livré au lot 24 (E79)** : `/trainings/` (filtres `site`, `year`, `status`, `skill`, `employee`) + `complete/`, `cancel/`, `GET|POST /trainings/{id}/participants/`, `DELETE …/participants/{pid}/`, `POST …/participants/{pid}/validate/` (règle 20) ; `/training-participations/?employee=` ; `/training-budgets/` ; `GET /training-plan/?year=&site=` ; `/timesheets/` (`?to_validate=true`) + `GET /timesheets/week/?employee=&week=` (semaine calculée, droits), `POST /timesheets/open/`, `POST|DELETE /timesheets/{id}/lines/`, `submit/`, `validate/`, `reject/`, `reopen/` ; `GET /team-indicators/?site=&from=&to=` ; `GET /employees/{id}/indicators/` ; `GET /me/space/` ; `GET /employees/{id}/export/` (JSON seulement) ; `POST /employees/{id}/anonymize/` (`confirmation` = matricule) ; `/integration-clients/` (+ `revoke/`, clé renvoyée une fois) ; `PUT /integrations/erp/labor-rates/` (`Authorization: Api-Key …`, tout ou rien, `{created, updated, unchanged}`).

## 14. Préventif (`preventive`) — phase 2B

| Méthode | Chemin | Description |
|---|---|---|
| CRUD | `/job-plans/` · `/job-plans/{id}/tasks/` · `/parts/` (kit) · `/tools/` · `/required-skills/` | |
| POST | `/job-plans/{id}/new-revision/` · `/duplicate/` | |
| CRUD | `/routes/` · `/routes/{id}/stops/` | |
| CRUD | `/pm-plans/` · `/pm-plans/{id}/triggers/` | **Livré au lot 16.1** : déclencheurs imbriqués dans le plan (pas de sous-route) ; gammes avec tâches, kit et compétences imbriqués (`/job-plans/`, `activate`, `obsolete` ; pas de révisions ni de duplication). **Lot 16.2** : `GET /pm-plans/forecast/?site=&start=&months=`, `GET /pm-plans/{id}/schedule/`, CRUD `/inspection-routes/` (arrêts imbriqués). |
| POST | `/pm-plans/{id}/activate/` · `suspend/` · `generate/` | |
| GET | `/pm-plans/{id}/next-dates/?count=5` | |
| GET | `/pm-plans/forecast/?from=&to=&site=` · `/pm-plans/compliance/` | |
| POST | `/pm-plans/run-generation/` | Admin. |

## 15. Catalogue de pièces (`inventory`) — phase 1

| Méthode | Chemin | Description | Lot |
|---|---|---|---|
| CRUD | `/item-categories/` · `/item-categories/{id}/attributes/` | Familles et sous-familles (`?parent=`, `?is_family=`, `?technical_family=`), dans l'ordre de l'arbre ; caractéristiques (`in_designation`), gabarit de désignation. Écriture : rôle valable sur tous les sites. | 4.1 |
| POST | `/item-categories/{id}/designation-preview/` | `{attributes}` → `{designation}` ; une lecture (droit `view_itemcategory`). | 4.1 |
| CRUD | `/items/` | Code attribué dans la sous-famille si vide ; filtres `category` (une famille inclut ses sous-familles), `technical_family`, `criticality`, `is_strategic`, `is_consumable`, `is_repairable`, `stock_policy`, `tracking`, `review_status`, `code`, `search` ; `/history/`. | 4.1 |
| CRUD | `/items/{id}/references/` · `/items/{id}/equivalences/` | Références : écriture `*_itemreference` (acheteur compris). Équivalences dans les deux sens (`can_replace_this`, `this_replaces`) : écriture `change_item`. | 4.1 |
| GET | `/items/by-reference/?ref=` | Recherche croisée : article, référence trouvée, autres références, équivalents ; fournisseurs et meilleur prix connu en phase 2A. | 4.1 |
| GET | `/items/{id}/where-used/` | Lignes et pièces de remplacement sur les sites de l'utilisateur ; servi par `assets`. | 4.2 |
| GET · POST | `/items/to-review/` · `/items/{id}/mark-reviewed/` | Articles signalés par la règle 12 ; « Marquer comme revu » `{note}`. | 4.2 |
| GET | `/items/export/` | Import via `/imports/` (ressource `items`). | 4.1 |

## 16. Stock (`inventory`)

| Méthode | Chemin | Description | Phase |
|---|---|---|---|
| CRUD | `/warehouses/` · `/warehouses/{id}/bins/` · POST `/warehouses/{id}/bins/generate/` | Emplacements codifiés allée-étagère-niveau-case, générés en grille (lot 8). | 2A |
| POST | `/bins/labels/` · `/items/labels/` | Étiquettes code-barres ou QR (PDF). | 2A |
| GET | `/stock/` | Soldes : physique, réservé, disponible, en commande, en réparation ; `?below_reorder=true`, `?below_safety=true`. | 2A |
| GET · PATCH | `/stock/{id}/policy/` | Paramètres de réappro ; le `PATCH` force des valeurs (`is_manual`). | 2A |
| POST | `/stock/{id}/policy/compute/` | Calcul proposé, avec le détail (consommation, σ, délai, z, modèle). | 2A |
| POST | `/stock/{id}/policy/apply/` | Applique la proposition. | 2A |
| GET | `/replenishment/proposals/` | Articles à commander et quantités proposées → création de DA. | 2A |
| GET | `/stock-movements/` | Lecture seule. | 2A |
| POST | `/stock-movements/issue/` · `return/` · `transfer/` · `adjust/` · `scrap/` | Imputation obligatoire (règle 7) ; motif obligatoire pour le rebut. | 2A |
| GET | `/reservations/` · POST `/reservations/{id}/release/` | | 2A |
| GET · POST | `/stock-counts/` (filtres `warehouse`, `status`, `mode`, `site`) · GET `/stock-counts/{id}/` (avec `lines`) | Inventaires (lot 11.2, E41) : création `{warehouse, mode, planned_on?, selection?}` ; `lines_count`, `counted_lines` ; `expected_qty`, `variance`, `variance_value`, `variance_lines` à `null` pour qui ne peut pas valider (comptage à l'aveugle). | 2A |
| POST | `/stock-counts/preview/` | Même corps que la création → nombre de lignes et 20 premières, sans créer. | 2A |
| POST | `/stock-counts/{id}/lines/{line_id}/count/` `{counted_qty}` · `/finish/` · `/cancel/` | Saisie (droit `change_stockcount`) ; « Terminer » exige toutes les lignes comptées. | 2A |
| POST | `/stock-counts/{id}/lines/{line_id}/recount/` · `/validate/` `{comment?}` | Droit `validate_stockcount` : recompter une ligne, valider les écarts (ajustements au CUMP, tout ou rien). | 2A |
| GET | `/stock/count-due/?warehouse=` | Lignes dues (inventaire tournant) par magasin et par classe d'importance. Les soldes `/stock/` donnent `last_counted_on` et `next_count_on`. | 2A |
| GET · PATCH | `/stock/{id}/replenishment/` | Seuils d'une ligne de stock (lot 11.3, E42) : `policy` (politique de l'article), `applied`, `proposal` (avec `explanation`), `is_manual`, `needs` (juste-à-temps et à la demande : prochains besoins des OT, date de commande, DA ouverte), `can_change`. PATCH = forcer (droit `change_replenishmentpolicy` ; max ≥ point de commande ≥ stock de sécurité). Les soldes `/stock/` donnent `supply_policy`, `reorder_point`, `safety_stock`, `below_reorder_point`, `below_safety_stock` (et filtres du même nom). | 2A |
| POST | `/stock/{id}/replenishment/recompute/` · `/stock/{id}/replenishment/apply/` | Recalculer la proposition ; l'appliquer (droit `change_replenishmentpolicy`). | 2A |
| GET | `/replenishment/proposals/?site&warehouse&policy` | Ce qui est à commander aujourd'hui (droit `purchasing.view_purchaserequest`) : `key`, `reason` (`SAFETY_STOCK`, `REORDER_POINT`, `CALENDAR`, `JUST_IN_TIME`, `ON_DEMAND`), article, magasin, disponible, en commande, seuil, `proposed_qty`, `needed_by`, fournisseur principal, `open_request`, `urgent`. | 2A |
| POST | `/replenishment/proposals/create-requests/` `{keys}` | DA brouillon, une par site et par origine, pour les lignes choisies sans DA ouverte (droit `purchasing.add_purchaserequest`) → 201 et la liste des DA créées. | 2A |
| GET | `/supply-risks/` | Règle 11 (lecture des achats) : `single_source`, `no_approved_supplier`, `long_lead_time` (> 60 jours). | 2A |
| GET · PUT | `/replenishment/settings/` | Paramètres du réapprovisionnement de l'organisation (2026-11-16) : `service_levels` et `default_lead_days` par criticité, `ordering_cost`, `holding_rate`, `poisson_max_mean`, `calendar_period_days`, `jit_margin_days`, `can_change` ; PUT avec un rôle valable sur tous les sites. `/stock/{id}/replenishment/` donne aussi `packaging` (conditionnement du fournisseur principal) et `next_order_qty` ; les propositions donnent `pack_stock_qty`. Historiques : chaque modification donne aussi `kind`, `old_display`, `new_display` (valeurs lisibles). La matrice de classification donne `importance`, `to_confirm`, `policies`. | 2A |
| CRUD | `/lots/` · GET `/serial-units/` · `/serial-units/{id}/history/` | Lots et péremptions ; parcours d'une unité sérialisée. | 2A |
| GET · PATCH | `/serial-units/` · `/serial-units/{id}/` · GET `…/events/` · `…/mountings/` · POST `/serial-units/labels/` | Unités sérialisées (lot 20.1, E74) : filtres `item`, `state` (plusieurs), `warehouse`, `site`, `machine`, `search` ; PATCH `warranty_end`, `notes` (droit `change_serialunit`) ; journal, poses ; étiquettes PDF `SN:<article>:<n°>`. `POST /items/{id}/convert-to-serial/` `{numbers: {magasin: [n°]}}` (droit `convert_serial`) ; `POST /assets/{id}/mounted-unit/` (déclarer l'unité montée) ; `serial_numbers` / `serial_units` sur les mouvements, réceptions, non-conformités et inventaires. | 3 (lot 20.1) |
| GET | `/inventory/valuation/?by=category\|warehouse\|machine` | Valeur au CUMP. | 2A |
| GET | `/inventory/analysis/abc-criticality/` · `/rotation/` · `/dormant/?months=` · `/service-level/` · `/stockouts/` · `/obsolete/` | Analyses. | 3 |

**Livré au lot 11.1 (E40).** `GET · PUT /item-scoring/` et `POST /item-scoring/preview/` (même forme que `/supplier-scoring/` ; écriture : magasinier, administrateur) ; `GET /item-classifications/` (filtres `importance`, `xyz`, `fsn`, `segment`, `category`, `item`, `to_confirm`, `policy_mismatch`, `search` ; tri `score`, `item__code`, `segment`) ; `GET /item-classifications/matrix/` (importance × XYZ : nombre d'articles et valeur consommée ; répartition FSN) ; `POST /item-classifications/recompute/` ; `POST /item-classifications/confirm/` `{items}` → `{confirmed}` ; `PATCH /items/{id}/supply-policy/` `{supply_policy?, count_frequency_days?}` ; la fiche article porte `supply_policy`, `count_frequency_days`, `supply_policy_confirmed_at`, `effective_policy`, `effective_count_days`.

## 17. Fournisseurs et achats (`purchasing`)

**Livré au lot 9 (E37).** `/supplier-items/` (filtres `item`, `supplier`, `active`) et `price-history/` ; `/contracts/` (filtres `site`, `company`, `asset`, `contract_type`, `expiring_within`, `active`) ; `/purchase-requests/` : lignes imbriquées dans le corps (pas de sous-ressource `lines/`), filtres `status`, `site`, `origin`, `priority`, `work_order`, `to_approve=true`, réponse `{…, lines, approvals, levels, can_approve, can_edit}` ; actions `submit/`, `approve/` `{comment}`, `reject/` `{comment}` (obligatoire), `back-to-draft/`, `cancel/` ; `/approval-rules/` (lecture ; écriture : administrateur) ; `/purchase-orders/` (lecture, `PATCH` de l'en-tête en brouillon, pas de `POST` direct), `from-requests/`, `send/`, `cancel/` `{reason}`, `close/`, `pdf/` ; `/purchase-orders/{id}/lines/{line_id}/` (`PATCH` quantité, prix, TVA, désignation, date ; `DELETE`) en brouillon ; `POST /work-orders/{id}/parts/{part_id}/request-purchase/` `{quantity?}` → `{id, code, status}` et le champ `purchase_request` de la pièce ; `history/` des DA et des BC ; pièces jointes `purchasing.contract|purchaserequest|purchaseorder:<id>`. Relances, accusés de réception, expéditions, réceptions et non-conformités : lot 10.

**Livré au lot 10.1 (E38).** `POST /purchase-orders/{id}/confirm/` `{supplier_order_ref, lines: [{id, promised_on}]}` ; `POST /purchase-orders/{id}/lines/{line_id}/reschedule/` `{new_promised_on, reason}` ; `POST /purchase-orders/{id}/remind/` `{comment?}` ; `GET · POST /purchase-orders/{id}/follow-ups/` (note ou relance manuelle) ; `GET · POST · PATCH /purchase-orders/{id}/shipments/` et `…/{shipment_id}/cancel/` ; `GET · POST /purchase-orders/{id}/receipts/` (erreurs sous `lines.<n>.<champ>`) ; `GET /receipts/` (filtres `site`, `supplier`, `purchase_order`, `received_from`, `received_to`, `search` ; valeurs en TND) ; `GET /order-tracking/` (lignes ouvertes ; filtres `supplier`, `buyer`, `site`, `warehouse`, `tracking_status`, `late`, `at_risk`, `expected_before`) ; `/non-conformities/` (liste, `POST` = déclaration après coup, `claim/`, `return/`, `close/` `{resolution, comment}`, `history/` ; pièces jointes `purchasing.nonconformity:<id>`) ; lignes de BC enrichies (suivi, retard, risque, prochaine relance, `unit_cost_tnd`, `amount_tnd`, refusé, suivi par lot) et totaux TND du BC ; champ `supply` des pièces d'OT. Tâche quotidienne `purchasing.send_order_reminders` (08:00).

**Livré au lot 10.2 (E39).** `GET /purchase-orders/{id}/quality/` ; `GET /companies/{id}/supplier-quality/?from&to` ; `GET /items/{id}/purchase-history/?supplier&from&to` (lignes paginées + `by_supplier`) ; `GET · PUT /supplier-scoring/` et `POST /supplier-scoring/preview/` ; `GET /items/{id}/supplier-ranking/` ; `GET /supplier-rankings/` (filtres `category`, `search`, `mismatch`) ; `GET /supplier-evaluation/?from&to` ; `POST /supplier-items/{id}/make-main/`.

| Méthode | Chemin | Description | Phase |
|---|---|---|---|
| CRUD | `/supplier-items/` | Conditions d'achat par article et fournisseur, rang de préférence. | 2A |
| GET | `/supplier-items/{id}/price-history/` | Courbe des prix. | 2A |
| GET | `/supply-risk/single-source/` | Pièces vitales à source unique (règle 11). | 2A (liste) ; 3 (tableau de bord) |
| CRUD | `/purchase-requests/` · `/purchase-requests/{id}/lines/` | Manuelle, réappro, stock de sécurité, depuis un OT. | 2A |
| POST | `/purchase-requests/{id}/submit/` · `approve/` · `reject/` · `cancel/` | | 2A |
| CRUD | `/approval-rules/` | | 2A |
| POST | `/purchase-orders/from-requests/` | `{line_ids, supplier}` → BC (sans demande de prix). | 2A |
| CRUD | `/purchase-orders/` · `/purchase-orders/{id}/lines/` | Dates promises par ligne. | 2A |
| POST | `/purchase-orders/{id}/send/` · `remind/` · `cancel/` · `close/` | L'envoi et les relances écrivent dans le journal de suivi. | 2A |
| GET | `/companies/{id}/order-tracking/` | **Suivi des commandes du fournisseur** : indicateurs, lignes ouvertes avec statut de suivi, retard et risque, prochaines arrivées, relances prévues, OT en attente concernés. | 2A |
| GET | `/order-tracking/?supplier=&tracking_status=&late=true&at_risk=true&buyer=` | La même vue pour tous les fournisseurs (acheteur, magasinier). | 2A |
| POST | `/purchase-orders/{id}/confirm/` | Accusé de réception : `{supplier_order_ref, lines: [{id, promised_on}]}`. | 2A |
| POST | `/purchase-order-lines/{id}/reschedule/` | `{new_promised_on, reason}` → report historisé, notification de l'acheteur et des OT concernés. | 2A |
| CRUD | `/purchase-orders/{id}/shipments/` | Expéditions : lignes et quantités, transporteur, n° et lien de suivi, transitaire, douane, arrivée prévue. | 2A |
| POST | `/shipments/{id}/update-status/` | `{status, customs_status, eta, comment}` | 2A |
| GET · POST | `/purchase-orders/{id}/follow-ups/` | Journal de suivi ; le `POST` ajoute une relance manuelle (appel, e-mail, visite) ou une note. | 2A |
| GET · POST | `/purchase-orders/{id}/receipts/` | Réception totale ou partielle, éventuellement à partir d'une expédition annoncée ; quantités acceptées et refusées, lots, numéros de série. | 2A |
| CRUD | `/non-conformities/` | | 2A |
| POST | `/non-conformities/{id}/claim/` · `return/` · `resolve/` | Réclamation, retour fournisseur, résolution. | 2A |
| CRUD | `/contracts/` | `?expiring_within=` · `?asset=` | 2A |
| CRUD | `/rfqs/` · `/rfqs/{id}/lines/` · `/rfqs/{id}/suppliers/` | | 3 |
| POST | `/rfqs/{id}/send/` | PDF et e-mail à chaque fournisseur consulté. | 3 |
| CRUD | `/rfqs/{id}/quotes/` · `/quotes/{id}/lines/` | Saisie des offres reçues. | 3 |
| GET | `/rfqs/{id}/comparison/` | Tableau comparatif (prix convertis, délais, conditions, équivalents proposés). | 3 |
| POST | `/quotes/{id}/select/` | Offre retenue → BC, mise à jour des conditions d'achat et des prix. | 3 |

**Livré au lot 21 (E76)** : `GET/POST /rfqs/` (filtres `status`, `site`, `supplier`, `open`, `overdue` ; création `{site, request_line_ids, items, supplier_ids, response_due_on, notes}`), `GET/PATCH /rfqs/{id}/` (date limite, notes), `POST /rfqs/{id}/send/`, `/close/`, `/cancel/` ; `GET /rfqs/{id}/comparison/`, `/suggestions/` ; lignes : `POST /rfqs/{id}/lines/`, `DELETE /rfqs/{id}/lines/{line_id}/` ; fournisseurs : `POST /rfqs/{id}/suppliers/`, `DELETE …/suppliers/{row_id}/`, `POST …/suppliers/{row_id}/send/` (envoi ou relance), `…/decline/`, `GET …/suppliers/{row_id}/pdf/` ; offres : `POST /rfqs/{id}/quotes/` **crée ou remplace** l'offre d'un fournisseur consulté (lignes comprises : pas de route `/quotes/{id}/lines/`) ; `GET /quotes/{id}/`, `POST /quotes/{id}/select/` `{rfq_line_ids?}` → `{purchase_order, purchase_order_code, supplier_items, rfq_status}`. BC : champs `quote`, `rfq`, `rfq_code` ; ligne de DA : `open_rfq`, `open_rfq_code`.
| GET | `/supplier-evaluations/?period=` · `/suppliers/ranking/` | Évaluation automatique et classement. | 3 |

## 18. Fiabilité (`reliability`) — phase 3 (Weibull en phase 4)

| Méthode | Chemin | Description |
|---|---|---|
| CRUD | `/fmea-grids/` · `/fmeas/` · `/fmeas/{id}/lines/` | AMDEC d'une machine, d'un composant ou générique d'un type. |
| POST | `/fmeas/{id}/lines/{lid}/create-pm-plan/` · `/fmeas/{id}/new-revision/` | |
| GET | `/fmeas/{id}/export/` | |
| GET | `/reliability/pareto/?by=asset\|failure_mode\|cost` | |
| GET | `/reliability/metrics/?asset=&location=&site=&component_type=` | MTBF, MTTR, disponibilité ; par type de composant toutes machines confondues. |
| GET | `/reliability/top-assets/?limit=10` | |
| POST | `/reliability/weibull/` · GET `/reliability/weibull/{id}/` | |

**Livré au lot 22 (E77)** : `GET/PATCH /fmea-grid/` (grille unique) ; `GET/POST /fmeas/` (filtres `asset`, `include_components`, `asset_class`, `site`, `status`, `generic`, `overdue_actions`, recherche), `GET/PATCH /fmeas/{id}/`, `POST /fmeas/{id}/validate/`, `/new-revision/`, `GET /fmeas/{id}/export/` (xlsx), `GET /fmeas/{id}/history/` ; lignes : `POST /fmeas/{id}/lines/`, `PATCH/DELETE /fmeas/{id}/lines/{line_id}/`, `POST /fmeas/{id}/lines/{line_id}/create-pm-plan/` ; `GET /fmeas/failure-modes/?asset=`. Les analyses restent sous `/kpis/` (lot 7.1) : `GET /kpis/failure-pareto/?by=machine|cost`, `GET /kpis/component-types/`, `GET /kpis/top-assets/?by=failures|downtime|cost` (+ `cost`, `criticality`, `fmea_max_criticality`, `fmea`) ; Pareto par mode : `GET /kpis/failures/` (bloc 1.2).

**Livré au lot 29.2 (E85)** : `GET /reliability/weibull/` (filtres `asset`, `asset_class`, `site`, `for_asset` — analyses de la machine, ou de la machine d'un composant, puis de son type sur son site), `POST /reliability/weibull/` `{asset | asset_class + site, period_start?, period_end?, method?: MLE|RANK_REGRESSION, target_reliability?: 0,5–0,99}` → 201 (analyse enregistrée ; 400 `weibull_too_few_failures` avec le nombre trouvé dans `errors.complete`, `weibull_no_machine`, `weibull_target_reliability`, `weibull_degenerate`, `weibull_period`), `GET /reliability/weibull/{id}/` ; ni modification ni suppression.

## 19. Tableaux de bord, KPI, rapports (`analytics`)

| Méthode | Chemin | Description | Phase |
|---|---|---|---|
| GET | `/dashboard/widgets/{code}/` | `my_work_orders`, `overdue_work_orders`, `pending_approvals`, `requests_to_triage`, `wo_by_status`, `basic_kpis` ; puis `low_stock`, `open_alerts`, `pending_parameter_changes` (2A), `pm_this_week`, `expiring_certifications` (2B), `supply_risk`, `late_deliveries` (3). **Livré en 2A (lot 12.2, E45)** : `stock_alerts`, `expected_receipts`, `counts_to_do`, `purchase_requests_to_process`, `purchase_request_approvals`, `late_orders`, `supply_risks`, `supplier_on_time` ; éléments de type `spare_part`, `purchase_request`, `purchase_order`, `stock_count`. | 1 ; 2A |
| GET · PUT · DELETE | `/dashboard/` · `/dashboard/layout/` | Livré (E35) : `GET /dashboard/` rend la disposition (modèle des rôles puis disposition personnelle) et le catalogue des widgets accessibles ; `PUT /dashboard/layout/` `{widgets: [{code, visible}]}` ; `DELETE` rétablit le modèle. Données : `{code, total, items, values}`, 404 code inconnu, 403 widget inaccessible. | 1 |
| GET · POST · PUT · DELETE | `/dashboard/widgets/{code}/?site&family&machine&period&from&to` · `/dashboard/widgets/{code}/filter-options/` · `/dashboard/views/` · `/dashboard/views/{id}/` · `/dashboard/active-view/` | E43 : données sur le filtre de la carte, avec `title` calculé (400 champ hors de la carte ou valeur non lisible) ; valeurs proposées (`fields`, `sites`, `families`, `machines` avec site et famille, `periods`) ; `GET /dashboard/` → `{widgets: [{code, title, visible, fields, filters}], views, active_view}` ; `POST /dashboard/views/` `{name, widgets}` → 201 (vue choisie) ; `PUT /dashboard/views/{id}/` `{name?, widgets?}` ; `DELETE` ; `PUT /dashboard/active-view/` `{view: id \| null}`. | 1 |
| GET | `/kpis/summary/` · `/kpis/costs-by-month/` · `/kpis/top-assets/?limit=` · `/kpis/cost-breakdown/?by=line\|machine` | Filtres `site`, `location`, `asset`, `include_components`, `from`, `to` (dernier jour inclus ; 12 mois civils par défaut ; 36 mois au plus) ; `work.view_workorder` ; fiabilité, coûts (règle 3), ratio coût / valeur de remplacement d'une machine (E34). | 1 |
| GET | `/kpis/?codes=&site=&from=&to=&asset=` · `/kpis/timeseries/` | | 3 |
| GET | `/reports/` · POST `/reports/{code}/export/` · GET `/report-exports/{id}/` | | 3 |

**Livré au lot 25 (E80)** : `GET /reports/` (catalogue selon les droits), `POST /reports/{code}/export/` (`{format, params}`), `GET /report-exports/` (mes exports), `GET /report-exports/{id}/download/` (demandeur seul ; 410 si expiré) ; `GET /kpis/advanced/` ; `GET /stock-analyses/?site=&months=` ; `GET /sites/map/` ; `GET /floor-plans/{id}/heatmap/?metric=failures|costs&from=&to=`.

## 20. Mobile (`core`) — phase 3

| Méthode | Chemin | Description |
|---|---|---|
| GET | `/mobile/bootstrap/?since=` | Données du technicien (OT, machines, nomenclatures, plan, référentiels), complètes ou changements depuis le curseur. |
| POST | `/mobile/sync/` | Lot d'opérations idempotentes → résultat par opération. |

**Livré au lot 26 (E81)**, dans l'app `work` : `GET /mobile/bootstrap/` (instantané complet ; `since` non géré) ; `POST /mobile/sync/` `{operations: [{key, kind, at, payload}]}` (1 à 50 ; types `work_order.start`, `work_order.complete`, `timer.start`, `timer.stop`, `loto.complete`, `task.result`, `part.issue`, `closure.save`, `closure.sign`, `request.create`) → `{results: [{key, status: APPLIED|CONFLICT|REJECTED|HELD, entity, code, message, errors, detail, result}]}` ; `POST /mobile/photos/` multipart `{key, target: work_order|work_request, target_id, phase: BEFORE|AFTER, at, file}` → 201 (200 si rejouée, 400 si refusée).

## 21. Surveillance et prédictif (`monitoring`) — phase 4

| Méthode | Chemin | Description |
|---|---|---|
| CRUD | `/measurement-points/` | |
| GET · POST | `/measurement-points/{id}/measurements/` | `GET ?from=&to=&resample=1h` pour les courbes. |
| POST | `/measurements/import/` · `/iot/measurements/` | CSV ; API par clé (lot repéré par `external_tag`). |
| GET | `/assets/{id}/health/` · `/health/matrix/?site=` · `/assets/{id}/predictions/` | |
| GET · POST | `/ml/models/` · `/ml/models/train/` | Admin. |

**Livré au lot 27 (E82)** : `/measurement-points/` (CRUD, filtres `asset`, `site`, `location`, `last_status`), `GET|POST /measurement-points/{id}/measurements/`, `GET /measurement-points/{id}/series/?from=&to=` (agrégé heure, jour ou semaine, avec les seuils), `POST /measurements/round/` `{site, rows: [{point, value}]}`, `POST /measurements/import/` (multipart `site`, `file`), `/measurement-alerts/` (`status`, `level`, `site`, `asset`, `open`) + `POST …/{id}/acknowledge/`, `…/{id}/close/` `{comment}`, `POST /iot/measurements/` (clé d'API, portée `iot.measurements`, `{measurements: [{tag, value, measured_at}]}` → `{results: [{index, tag, status, message}]}` ; 500 relevés au plus par envoi, débit de 60 envois/min par clé partagé avec l'ERP : les passerelles regroupent), `/machine-templates/{id}/measurement-points/` ; `PMTrigger` : `trigger_type` `CONDITION`, `measurement_point`, `condition_level`. Prédictions et modèles d'apprentissage : lot 29.

**Livré au lot 29.1 (E85)** : `GET /assets/{id}/predictions/` (machine, ou machine d'un composant ; lecture des points de mesure, 404 sinon) → `{computed_at, summary: {points, anomalous_points, shortest_rul}, points: [{point, anomaly: {status, since, recent, score, threshold, train_from, train_to, train_days}, rul: {status, day, days, low, high, threshold, model, r2}, series: [{day, mean, score, is_anomaly}], projection: [{day, value}]}]}` ; `POST /assets/{id}/predictions/refresh/` (droit de modifier les points, 403 sinon) → même réponse ; `GET /ml/models/?asset=&site=` (lecture ; pas de `train/` : l'entraînement est celui de la nuit ou du recalcul d'une machine) ; widget `predictive`.

**Livré au lot 28 (E83)** : `GET /assets/{id}/health/` (machine, ou machine d'un composant : `score`, `band` `CRITICAL` | `WATCH` | `GOOD`, `weights` des composantes comptées, `components` détaillées avec les plafonds `caps`, `method_version`, `history` des 6 derniers mois, score d'il y a 30 jours) ; `GET /health/matrix/?site=` (`cells` : 9 cases criticité A, B, C × bande avec `count` et `priority` — A-rouge, A-ambre, B-rouge ; `machines` lisibles triées par score ; criticité vide comptée en C) ; droit `monitoring.view_measurementpoint` sur le site (pas le demandeur) ; `GET /floor-plans/{id}/live/` : chaque machine porte `health` `{score, band}`, calculé en un lot pour les machines placées, `null` sans ce droit ; widget `machine_health`.

## 22. Assistant IA — phase 4 (optionnel)

| Méthode | Chemin | Description |
|---|---|---|
| POST | `/assistant/search/` | `{question}` → filtres structurés et résultats. La question est traduite en filtres de l'API, jamais en SQL libre : les droits restent appliqués. |
| POST | `/assistant/suggest-causes/` | `{asset, description}` → causes et remèdes probables, avec les OT similaires qui les justifient. |
