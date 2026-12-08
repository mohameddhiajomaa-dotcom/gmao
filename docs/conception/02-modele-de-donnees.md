# 02 — Modèle de données

> Proposition v0.5, à valider. Spécification de référence : [SPEC.md](../SPEC.md). Diagrammes en Mermaid (`erDiagram`), un ou deux par domaine ; une entité d'un autre domaine n'y apparaît que par son nom.

## 1. Conventions

- **Champs communs, non répétés dans les diagrammes.** Toute entité hérite de `BaseModel` : `id` (UUID v7, clé primaire), `created_at`, `created_by_id`, `updated_at`, `updated_by_id`. Exceptions à fort volume, en `bigint` : `Measurement`, `AuditLogEntry`, `PersonalDataAccessLog`.
- **Suppression logique** (`deleted_at`, `deleted_by_id`) : indiquée par le champ `deleted_at`. Le manager par défaut masque les lignes supprimées ; les contraintes d'unicité sont partielles (`WHERE deleted_at IS NULL`). Le personnel n'est jamais supprimé : il est désactivé, puis anonymisé sur demande.
- **Tables immuables**, sans modification ni suppression : `StockMovement`, `WorkOrderStatusHistory`, `ParameterChange`, `MeterReading`, `ParameterReading`, `Measurement`, `PriceHistory`, `OrderFollowUp`, `AuditLogEntry`, `PersonalDataAccessLog`. Une erreur se corrige par une écriture inverse.
- **Verrou optimiste** : un champ `version` sur les objets modifiables hors-ligne ou très concurrents (`WorkRequest`, `WorkOrder`, `WorkOrderTask`, `Asset`, `ItemStock`, `MachineParameter`).
- **Types** : `decimal` = `Decimal(14,3)` pour les montants (le TND a 3 décimales), `Decimal(12,3)` pour les quantités, `Decimal(8,2)` pour les heures. `datetime` = `timestamptz` en UTC. `array` = tableau PostgreSQL de valeurs fixes. Les champs à valeurs fixes sont des `TextChoices` Django (valeur en anglais, libellé traduit).
- **Rattachement** : les données transactionnelles portent `site_id` ; les référentiels portent `organisation_id`, avec une restriction facultative à certains sites (E2).
- **Clés étrangères « vers le haut »** : quelques FK pointent vers une app de niveau supérieur (ex. `StockMovement.work_order_id`, `MountingHistory.removal_work_order_id`, `Alert.asset_id`). Elles sont déclarées par chaîne, sans import de code (voir [01 § 2.3](01-architecture.md#23-dépendances-entre-apps)).

## 2. Correspondance SPEC.md → code

Les noms de gauche sont ceux de la section « Modèle de données » de [SPEC.md](../SPEC.md).

| SPEC.md | Modèle | App |
|---|---|---|
| Organisation, Site, Utilisateur | `Organisation`, `Site`, `User` | core |
| Rôle | `Role` + `SiteMembership` (rôle sur un site) | core |
| ListeValeurs | `LookupValue` (+ `UnitOfMeasure`) | core |
| Document, Notification | `Document`, `Notification` | core |
| JournalAudit | `AuditLogEntry` (fourni par django-auditlog) | core |
| Fournisseur, ContactFournisseur | `Company` (tiers, avec ses types), `CompanyContact` | core |
| Emplacement (arbre : bâtiment, niveau, zone, ligne, poste) | `Location` (`location_type`) | locations |
| PlanUsine, ZonePlan, PointSécurité | `FloorPlan`, `PlanZone`, `SafetyPoint` | locations |
| PositionMachine | `AssetPosition` (côté machine, pour que `locations` ne dépende pas de `assets`) | assets |
| FamilleMachine, AttributFamille | `AssetClass` (`kind` : famille de machine ou type de composant) + `AssetClassAttribute` | assets |
| Actif (machine / sous-ensemble / composant, en arbre) | `Asset` (`node_type` : machine, sous-ensemble, composant) | assets |
| MouvementActif | `AssetMovement` | assets |
| ModèleMachine | `MachineTemplate` + `TemplateNode`, `TemplateBomLine`, `TemplateParameter` | assets |
| MachineFournisseur | `AssetSupplier` | assets |
| Nomenclature | `BomLine` | assets |
| HistoriqueMontage | `MountingHistory` | assets |
| Compteur, RelevéCompteur | `Meter`, `MeterReading` | assets |
| ParamètreMachine, Recette, ValeurParamètre | `MachineParameter`, `Recipe`, `RecipeValue` (+ `Product`) | assets |
| HistoriqueParamètre | `ParameterChange` | assets |
| ProgrammeAutomate | `ControllerProgram` | assets |
| DemandeIntervention | `WorkRequest` | work |
| OrdreTravail, HistoriqueStatutOT, TâcheOT | `WorkOrder`, `WorkOrderStatusHistory`, `WorkOrderTask` | work |
| MainOeuvreOT, Pointage | `WorkOrderAssignment` (prévu), `TimeEntry` (réel) | work |
| PièceOT | `WorkOrderPart` | work |
| CodeDéfaillance | `FailureCode` (arbre Classe → Problème → Cause → Remède) | work |
| PermisTravail | `WorkPermit` (+ `LotoStep`) | work |
| RéparationComposant | `ComponentRepair` | work |
| Gamme, TâcheGamme, PlanPréventif | `JobPlan`, `JobPlanTask`, `PMPlan` + `PMTrigger` | preventive |
| KitPièces | `JobPlanPart` (lignes du kit de la gamme) | preventive |
| Personnel, IntervenantExterne | `Employee` (+ `ExternalWorkerProfile`) | people |
| Service, Fonction, Équipe | `Department`, `JobTitle`, `Team` | people |
| CalendrierTravail, RotationPoste | `WorkCalendar` + `ShiftType`, `CalendarAssignment` | people |
| Astreinte, JourFérié, Absence | `OnCallShift`, `Holiday`, `Absence` | people |
| Métier, coût horaire | `Trade` (+ `LaborRate` : coût standard ; `EmployeeRate` : taux individuel) | people |
| Compétence, NiveauCompétence, NiveauCible, CompétenceMachine | `Skill`, `EmployeeSkill`, `TargetSkillLevel`, `MachineQualification` | people |
| TypeHabilitation, Habilitation | `CertificationType`, `Certification` (+ `MedicalFitness`) | people |
| Formation, ParticipationFormation | `Training`, `TrainingParticipation` | people |
| DotationEPI, AccueilSécurité | `PpeIssue`, `SafetyInduction` | people |
| FeuilleTemps | `Timesheet` | people |
| Article, ArticleÉquivalence | `Item` (+ `ItemReference`), `ItemEquivalence` | inventory |
| Lot, NuméroSérie | `Lot` (+ `LotStock`), `SerialUnit` | inventory |
| Magasin, EmplacementStock, StockArticle | `Warehouse`, `Bin`, `ItemStock` | inventory |
| ParamètreRéappro | `ReplenishmentPolicy` | inventory |
| MouvementStock, Réservation, Inventaire | `StockMovement`, `Reservation`, `StockCount` (+ `StockCountLine`) | inventory |
| ArticleFournisseur, HistoriquePrix | `SupplierItem`, `PriceHistory` | purchasing |
| DemandeAchat + Ligne | `PurchaseRequest` + `PurchaseRequestLine` | purchasing |
| DemandePrix, Offre | `Rfq` (+ `RfqLine`, `RfqSupplier`), `Quote` (+ `QuoteLine`) | purchasing |
| BonCommande + Ligne, Réception | `PurchaseOrder` + `PurchaseOrderLine`, `Receipt` + `ReceiptLine` | purchasing |
| Suivi des commandes (date promise, relances, expéditions) | `Shipment` + `ShipmentLine`, `OrderFollowUp` | purchasing |
| NonConformitéRéception, ÉvaluationFournisseur, Contrat | `NonConformity`, `SupplierEvaluation`, `Contract` | purchasing |
| AMDEC, LigneAMDEC | `Fmea`, `FmeaLine` | reliability |
| PointDeMesure, Mesure | `MeasurementPoint`, `Measurement` | monitoring |

**Entités ajoutées** (nécessaires aux fonctions décrites) : `SiteMembership`, `LookupValue`, `UnitOfMeasure`, `NumberingSequence`, `CostCenter`, `Alert`, `Comment`, `SavedView`, `ImportJob`, `NotificationPreference`, `SyncOperation`, `CriticalityGrid`, `CriticalityAssessment`, `Product`, `ParameterReading`, `TemplatePmPlan`, `TemplateMeasurementPoint`, `WorkOrderStatus`, `WorkOrderTransition`, `WorkOrderRequiredSkill`, `WorkOrderTool`, `WorkOrderService`, `WorkPermit`, `LotoStep`, `SafetyIncident`, `JobPlanPart`, `JobPlanTool`, `JobPlanRequiredSkill`, `InspectionRoute`, `RouteStop`, `EmergencyContact`, `EmployeeTrade`, `LaborRate`, `EmployeeRate`, `Overtime`, `PersonalDataAccessLog`, `ItemCategory`, `ItemCategoryAttribute`, `StockoutEvent`, `StockCount`, `StockCountLine`, `ApprovalRule`, `PurchaseApproval`, `Shipment`, `ShipmentLine`, `OrderFollowUp`, `FmeaRatingGrid`, `WeibullAnalysis`, `IntegrationClient`, `AssetHealthSnapshot`, `MlModel`, `Prediction`, `KpiSnapshot`, `DashboardLayout`, `ReportExport`.

## 3. Vue d'ensemble

Les entités principales et leurs liens, sans attributs.

```mermaid
erDiagram
  Organisation ||--o{ Site : "regroupe"
  Site ||--o{ Location : "contient"
  Location ||--o{ Location : "bâtiment, niveau, zone, ligne"
  Location ||--o{ FloorPlan : "plan"
  FloorPlan ||--o{ AssetPosition : "positions"
  Location ||--o{ Asset : "accueille"
  Asset ||--o{ Asset : "sous-ensembles, composants"
  MachineTemplate ||--o{ Asset : "créée depuis"
  Asset ||--o{ AssetPosition : "localisée"
  Asset ||--o{ MountingHistory : "poses, déposes"
  SerialUnit ||--o{ MountingHistory : "parcours"
  Asset ||--o{ BomLine : "nomenclature"
  Item ||--o{ BomLine : "utilisé sur"
  Asset ||--o{ MachineParameter : "paramètres"
  Item ||--o{ ItemStock : "stocké"
  ItemStock ||--o{ StockMovement : "grand livre"
  Item ||--o{ SupplierItem : "conditions d'achat"
  Company ||--o{ SupplierItem : "fournit"
  Company ||--o{ PurchaseOrder : "fournisseur"
  Asset ||--o{ WorkRequest : "concerne"
  WorkRequest }o--o| WorkOrder : "convertie en"
  Asset ||--o{ WorkOrder : "cible"
  WorkOrder ||--o{ TimeEntry : "heures réelles"
  Employee ||--o{ TimeEntry : "pointe"
  Employee ||--o{ Certification : "habilitations"
  Employee ||--o{ EmployeeSkill : "compétences"
  JobPlan ||--o{ PMPlan : "exécutée par"
  PMPlan ||--o{ WorkOrder : "génère"
  Asset ||--o{ Fmea : "analysé par"
  Asset ||--o{ MeasurementPoint : "surveillé par"
  Asset ||--o{ Alert : "alertes"
```

## 4. Socle (`core`)

### 4.1 Organisation, accès et référentiels

```mermaid
erDiagram
  Organisation ||--o{ Site : "regroupe"
  Organisation ||--o{ User : "emploie"
  Organisation ||--o{ Role : "définit"
  User ||--o{ SiteMembership : "a"
  Site ||--o{ SiteMembership : "donne accès"
  Role ||--o{ SiteMembership : "attribué via"
  Role }o--o{ Permission : "contient"
  Organisation ||--o{ LookupValue : "paramètre"
  Organisation ||--o{ UnitOfMeasure : "définit"
  Organisation ||--o{ NumberingSequence : "numérote"
  Site ||--o{ CostCenter : "centres de coût"
  Organisation ||--o{ Company : "tiers"
  Company ||--o{ CompanyContact : "contacts"

  Organisation {
    uuid id PK
    string code UK
    string name
    string country "TN par défaut"
    string currency "TND par défaut"
    string timezone "Africa/Tunis"
    string default_language "fr"
    jsonb settings "contrôle des habilitations, seuil de fin de vie, poids d'évaluation, etc."
    datetime deleted_at
  }
  Site {
    uuid id PK
    uuid organisation_id FK
    string code "UK avec organisation"
    string name
    string site_type "PLANT, WAREHOUSE, HEADQUARTERS, MAINTENANCE_CENTER, OTHER (E24)"
    text address
    string country "ISO 3166-1 alpha-2, TN par défaut"
    string governorate "ISO 3166-2:TN, Tunisie seulement (E23)"
    decimal latitude
    decimal longitude
    string timezone
    bool is_active
    datetime deleted_at
  }
  User {
    uuid id PK
    uuid organisation_id FK
    string email UK "identifiant de connexion"
    string password "haché Argon2"
    string first_name
    string last_name
    string language "fr, en"
    uuid default_site_id FK
    bool is_active
    datetime last_login
  }
  Role {
    uuid id PK
    uuid organisation_id FK "nul pour un rôle système"
    string code
    string name
    bool is_system
  }
  SiteMembership {
    uuid id PK
    uuid user_id FK
    uuid site_id FK "nul = tous les sites"
    uuid role_id FK
  }
  Permission {
    int id PK
    string codename "ex. work.approve_workorder"
  }
  LookupValue {
    uuid id PK
    uuid organisation_id FK
    string domain "wo_type, priority, ppe, tool, measure_type, removal_reason, scrap_reason"
    string code
    string label_fr
    string label_en
    string system_category "ex. CORRECTIVE pour un type d'OT"
    int rank
    string color
    bool is_active
  }
  UnitOfMeasure {
    uuid id PK
    uuid organisation_id FK
    string code "pce, boîte, kg, L, m, h, cycle, bar, °C"
    string label
    string quantity_kind
  }
  NumberingSequence {
    uuid id PK
    uuid organisation_id FK
    uuid site_id FK "facultatif"
    string object_type "WO, WR, PR, PO, RFQ, RCPT, ITEM, PM, COMPANY"
    string scope_key "ex. sous-famille d'article"
    string pattern "OT-{YYYY}-{SEQ:5} ou {FAM}-{SFAM}-{SEQ:5}"
    string reset_policy "NEVER, YEARLY"
    int current_period
    int next_value
  }
  CostCenter {
    uuid id PK
    uuid site_id FK
    string code
    string name
    bool is_active
  }
  Company {
    uuid id PK
    uuid organisation_id FK
    string code
    string name "raison sociale"
    array types "MACHINE_BUILDER, COMPONENT_MANUFACTURER, DISTRIBUTOR, REPAIRER, SERVICE_PROVIDER, CARRIER, FORWARDER"
    string tax_id "identifiant fiscal"
    string country
    bool is_import "pays différent de celui de l'organisation"
    text address
    string phone
    string email
    string website
    string status "APPROVED, UNDER_EVALUATION, BLOCKED"
    text status_reason "motif d'un blocage"
    string payment_terms
    string currency
    string incoterm
    decimal min_order_amount
    decimal shipping_fee
    int manufacturing_days
    int transport_days
    int customs_days
    int total_lead_time_days "fabrication + transport + dédouanement"
    decimal score "évaluation automatique (phase 3)"
    jsonb reminder_policy "relances propres au fournisseur ; vide = paramètres de l'organisation"
    datetime deleted_at
  }
  CompanyContact {
    uuid id PK
    uuid company_id FK
    string full_name
    string role "COMMERCIAL, TECHNICAL, AFTER_SALES, ACCOUNTING, OTHER"
    string phone
    string mobile
    string email
    bool is_primary
  }
```

### 4.2 Services transverses

`Document` et `Comment` s'attachent à n'importe quel objet (relation générique `content_type` + `object_id`) ; ces liens ne sont pas dessinés.

```mermaid
erDiagram
  User ||--o{ Notification : "reçoit"
  User ||--o{ NotificationPreference : "règle"
  User ||--o{ SavedView : "enregistre"
  User ||--o{ ImportJob : "lance"
  User ||--o{ SyncOperation : "synchronise"
  Site ||--o{ Alert : "alertes"
  Asset |o--o{ Alert : "concerne"
  Organisation ||--o{ IntegrationClient : "clés d'API (ERP, IoT)"

  Document {
    uuid id PK
    uuid organisation_id FK "E25"
    uuid site_id FK "vide pour un objet commun à l'organisation"
    int content_type_id FK "objet cible"
    uuid object_id
    string kind "PHOTO, NAMEPLATE, MANUAL, ELECTRICAL_DIAGRAM, PNEUMATIC_DIAGRAM, HYDRAULIC_DIAGRAM, DRAWING, CE_CERTIFICATE, RISK_ASSESSMENT, DATASHEET, CATALOGUE, CONTRACT, CERTIFICATE, PLC_BACKUP, FLOOR_PLAN, SIGNATURE, OTHER"
    string title
    string file
    string mime_type
    int size_bytes
    date document_date
    datetime deleted_at
  }
  Comment {
    uuid id PK
    uuid organisation_id FK "E25"
    uuid site_id FK
    int content_type_id FK
    uuid object_id
    uuid author_id FK
    text body
    datetime deleted_at
  }
  Notification {
    uuid id PK
    uuid recipient_id FK
    string event_type "WO_ASSIGNED, APPROVAL_REQUIRED, LOW_STOCK, PM_OVERDUE, CERT_EXPIRING, PO_LATE, ON_CALL_URGENT_WR, ALERT_RAISED, ACCESS_GRANTED"
    string title
    text body
    string link "route du frontend"
    bool in_app "E25"
    bool email "E25"
    datetime read_at
    datetime emailed_at
  }
  NotificationPreference {
    uuid id PK
    uuid user_id FK
    string event_type
    bool in_app
    bool email
  }
  Alert {
    uuid id PK
    uuid site_id FK
    string alert_type "PARAMETER_DEVIATION, COMPONENT_LIFE, VITAL_STOCK_BELOW_SAFETY, MEASUREMENT_THRESHOLD"
    string severity "INFO, WARNING, HIGH, CRITICAL"
    string status "OPEN, ACKNOWLEDGED, CLOSED"
    string title
    text message
    int source_content_type_id FK "objet à l'origine"
    uuid source_object_id
    uuid asset_id FK "affichage sur la fiche et le plan"
    string dedup_key "une seule alerte ouverte par condition"
    int created_content_type_id FK "DI ou DA créée"
    uuid created_object_id
    uuid acknowledged_by_id FK
    datetime acknowledged_at
    datetime closed_at
  }
  SavedView {
    uuid id PK
    uuid organisation_id FK "E25"
    uuid user_id FK
    string resource "work_orders, assets, items"
    string name
    jsonb filters
    jsonb columns "ordre et visibilité"
    string ordering
    bool is_shared
    bool is_default
  }
  ImportJob {
    uuid id PK
    uuid organisation_id FK "E25"
    uuid user_id FK
    string resource "assets, components, items, bom, locations, suppliers, employees, labor_rates, employee_rates"
    string file
    string status "PENDING, RUNNING, DONE, FAILED"
    int rows_total
    int rows_ok
    jsonb errors "erreurs par ligne et par colonne"
  }
  IntegrationClient {
    uuid id PK
    uuid organisation_id FK
    uuid site_id FK "facultatif"
    string name "ex. ERP, passerelle capteurs atelier B"
    string key_prefix "affiché pour identifier la clé"
    string key_hash
    array scopes "erp.labor_rates (phase 3), iot.measurements (phase 4)"
    datetime last_used_at
    bool is_active
  }
  SyncOperation {
    uuid id PK "clé d'idempotence envoyée par le mobile"
    uuid user_id FK
    string operation "ex. work_order.add_time_entry"
    jsonb payload
    string result "APPLIED, CONFLICT, REJECTED"
    datetime received_at
  }
  AuditLogEntry {
    bigint id PK
    uuid organisation_id FK "cloisonnement du journal (E24)"
    int content_type_id FK
    string object_pk
    string object_repr "libellé lisible de l'objet"
    string action "CREATE, UPDATE, DELETE"
    jsonb changes "champ : ancienne et nouvelle valeur"
    uuid actor_id FK
    string remote_addr
    datetime timestamp
  }
```

## 5. Emplacements et plans d'usine (`locations`)

`AssetPosition` (position d'une machine sur un plan) est dessinée ici pour la lisibilité, mais vit dans l'app `assets` : `locations` ne dépend pas des machines.

```mermaid
erDiagram
  Site ||--o{ Location : "contient"
  Location ||--o{ Location : "parent de"
  Location ||--o{ FloorPlan : "plan du bâtiment ou du niveau"
  FloorPlan ||--o{ AssetPosition : "positions"
  Asset ||--o{ AssetPosition : "historique de position"
  FloorPlan ||--o{ PlanZone : "zones dessinées"
  Location |o--o{ PlanZone : "zone de l'arbre"
  FloorPlan ||--o{ SafetyPoint : "points localisés"
  Asset }o--o{ SafetyPoint : "points de consignation (M2M côté assets)"
  FloorPlan |o--o{ Warehouse : "magasins placés"

  Location {
    uuid id PK
    uuid site_id FK
    uuid parent_id FK
    string path "chemin matérialisé : UUID des ancêtres (E26)"
    string code "UK avec site"
    string name
    string location_type "BUILDING, FLOOR, ZONE (zone ou atelier), LINE, POSITION, OTHER"
    smallint floor_number "niveaux seulement : -1, 0, 1… (E26)"
    bool is_active
    datetime deleted_at
  }
  FloorPlan {
    uuid id PK
    uuid location_id FK "bâtiment ou niveau"
    string name
    int version
    uuid image_document_id FK "image affichée : PNG, JPG ou SVG"
    uuid source_document_id FK "fichier d'origine, ex. PDF"
    int width_px
    int height_px
    decimal meters_per_pixel "issu du calibrage"
    jsonb calibration "deux points et leur distance réelle"
    bool is_active
    datetime deleted_at
  }
  AssetPosition {
    uuid id PK
    uuid asset_id FK
    uuid floor_plan_id FK
    decimal x_m
    decimal y_m
    decimal rotation_deg
    jsonb footprint "polygone d'emprise, facultatif"
    datetime valid_from
    datetime valid_to "vide = position actuelle"
    uuid moved_by_id FK
  }
  PlanZone {
    uuid id PK
    uuid floor_plan_id FK
    uuid location_id FK "facultatif"
    string name
    string zone_type "WORKSHOP, LINE, DANGER, ATEX, STORAGE, OTHER"
    string atex_zone "0, 1, 2, 20, 21, 22"
    jsonb polygon "coordonnées en mètres"
    string color
  }
  SafetyPoint {
    uuid id PK
    uuid floor_plan_id FK
    string code
    string label
    string point_type "ELECTRICAL_ISOLATOR, VALVE, ELECTRICAL_CABINET, FIRE_EXTINGUISHER, EMERGENCY_SHOWER, FIRST_AID, ASSEMBLY_POINT, OTHER"
    string energy_type "ELECTRIC, PNEUMATIC, HYDRAULIC, THERMAL, MECHANICAL, CHEMICAL"
    decimal x_m
    decimal y_m
    datetime deleted_at
  }
```

Notes :
- Hiérarchie (SPEC 4.1) : Site → `BUILDING` → `FLOOR` → `ZONE` (zone ou atelier) → `LINE` → `POSITION`. **L'ordre est imposé** : un emplacement ne peut avoir pour parent qu'un type de rang inférieur (on peut sauter un niveau, par exemple pas d'étage). `OTHER` se place sous n'importe quel type. Les machines (`Asset` de type `MACHINE`) sont installées sur un emplacement ; leurs sous-ensembles et composants en héritent.
- **Calibrage** : l'utilisateur clique deux points du plan et saisit leur distance réelle ; toutes les coordonnées sont ensuite en mètres (Leaflet `CRS.Simple`). Remplacer l'image par une nouvelle version recalibrée conserve les positions.
- **Niveaux** : `floor_number` numérote les niveaux (−1 sous-sol, 0 rez-de-chaussée…) ; l'arbre trie les enfants par numéro d'étage puis par code (E26).
- **Chemin matérialisé maison** (E26) : `path` = UUID des ancêtres puis du nœud, chacun suivi de « / » ; descendants = préfixe (index `varchar_pattern_ops`) ; un déplacement réécrit les chemins du sous-arbre en une requête, lignes supprimées comprises.
- Un déplacement sur le plan clôt la position courante (`valid_to`) et en crée une nouvelle. Si la machine change aussi d'emplacement, un `AssetMovement` est créé dans la même transaction.
- Les étapes LOTO d'un OT pointent vers les `SafetyPoint` à consigner : le technicien les voit sur le plan.

## 6. Machines et composants (`assets`)

### 6.1 Machines, composants, nomenclature

```mermaid
erDiagram
  AssetClass ||--o{ AssetClass : "parent de"
  AssetClass ||--o{ AssetClassAttribute : "définit"
  AssetClass ||--o{ Asset : "famille ou type"
  Location ||--o{ Asset : "accueille"
  Asset ||--o{ Asset : "sous-ensembles, composants"
  Company ||--o{ Asset : "constructeur, intégrateur, fournisseur"
  Item |o--o{ Asset : "pièce de remplacement"
  Asset ||--o{ AssetSupplier : "fournisseurs et SAV"
  Company ||--o{ AssetSupplier : "rôle sur la machine"
  CompanyContact |o--o{ AssetSupplier : "contact"
  Asset ||--o{ BomLine : "nomenclature"
  Item ||--o{ BomLine : "utilisé sur"
  Asset ||--o{ AssetMovement : "mouvements"
  Asset ||--o{ CriticalityAssessment : "évaluations"
  CriticalityGrid ||--o{ CriticalityAssessment : "grille"
  Asset ||--o{ Meter : "compteurs"
  Meter ||--o{ MeterReading : "relevés"
  Asset ||--o{ MountingHistory : "poses et déposes"
  SerialUnit |o--o{ MountingHistory : "unité montée"

  AssetClass {
    uuid id PK
    uuid organisation_id FK
    uuid parent_id FK
    string kind "MACHINE_FAMILY, COMPONENT_TYPE"
    string code
    string name "presse, convoyeur, CNC ; moteur, réducteur, roulement"
    int expected_life_years "machines, pour le score de santé"
    decimal default_life_value "composants"
    string default_life_unit "HOURS, CYCLES"
    smallint life_alert_pct "vide = seuil de l'organisation"
  }
  AssetClassAttribute {
    uuid id PK
    uuid asset_class_id FK
    string code
    string label
    string data_type "TEXT, NUMBER, BOOL, DATE, CHOICE"
    uuid unit_id FK
    jsonb choices
    bool required
    int rank
  }
  Asset {
    uuid id PK
    uuid site_id FK
    uuid parent_id FK
    string path "chemin matérialisé"
    string node_type "MACHINE, SUB_ASSEMBLY, COMPONENT"
    uuid location_id FK "machines ; vide si hérité du parent"
    uuid asset_class_id FK "famille ou type de composant"
    string code "UK avec site"
    string name
    uuid manufacturer_id FK "constructeur ou fabricant"
    string manufacturer_ref "référence fabricant (composants)"
    string model
    smallint manufacture_year
    string serial_number "équipements ; unités montées : voir SerialUnit"
    uuid integrator_id FK
    uuid template_id FK
    int template_version
    decimal supply_voltage_v
    decimal installed_power_kw
    decimal compressed_air_bar "vide = pas d'air comprimé"
    bool water_required
    int length_mm
    int width_mm
    int height_mm
    decimal weight_kg
    decimal nominal_rate_per_hour "cadence en pièces/h"
    smallint shifts_per_day
    int annual_operating_hours "base du MTBF"
    string status "IN_SERVICE, BROKEN_DOWN, IN_MAINTENANCE, STOPPED, DECOMMISSIONED"
    text status_reason "motif du dernier changement (E26)"
    datetime status_changed_at
    string criticality "A, B, C (calculée)"
    decimal criticality_score
    decimal downtime_cost_per_hour "valorise les pertes de production"
    date purchase_date
    date commissioning_date
    date installed_on "date de montage (composants)"
    decimal acquisition_cost
    decimal replacement_value
    date warranty_end
    int expected_life_years
    decimal expected_life_value "composants : durée de vie prévue"
    string expected_life_unit "HOURS, CYCLES"
    decimal usage_since_install "calculé à partir du compteur de la machine"
    smallint life_alert_pct "vide = valeur du type"
    uuid spare_item_id FK "article qui le remplace"
    jsonb attributes "attributs de la famille ou du type"
    int version
    datetime deleted_at
  }
  AssetSupplier {
    uuid id PK
    uuid asset_id FK
    uuid company_id FK
    string role "AFTER_SALES, MAINTENANCE_CONTRACT, AUTHORIZED_PROVIDER (constructeur, intégrateur : champs de l'actif, E26)"
    uuid contact_id FK
    text notes
  }
  BomLine {
    uuid id PK
    uuid asset_id FK "machine ou composant"
    uuid item_id FK
    decimal installed_quantity
    string position_ref "repère sur la liste du constructeur"
    string source "MANUAL, IMPORT, TEMPLATE"
    text notes
  }
  AssetMovement {
    uuid id PK
    uuid asset_id FK
    uuid from_location_id FK
    uuid to_location_id FK
    uuid from_parent_id FK
    uuid to_parent_id FK
    datetime moved_at
    uuid moved_by_id FK
    uuid work_order_id FK
    text reason
  }
  CriticalityGrid {
    uuid id PK
    uuid organisation_id FK "UK : une grille par organisation (E26)"
    jsonb criteria "sécurité, production, qualité, environnement, coût : poids et échelle 1-4"
    decimal threshold_a
    decimal threshold_b
    bool is_active
  }
  CriticalityAssessment {
    uuid id PK
    uuid asset_id FK
    uuid grid_id FK
    jsonb scores
    decimal weighted_score
    string result "A, B, C"
    uuid assessed_by_id FK
    datetime assessed_at
    text comment
  }
  Meter {
    uuid id PK
    uuid asset_id FK
    string code
    string name
    string meter_type "RUNNING_HOURS, CYCLES, DISTANCE, OTHER"
    uuid unit_id FK
    decimal current_value
    datetime last_reading_at
    decimal avg_daily_usage "calculée, pour prévoir PM et fins de vie"
    datetime deleted_at
  }
  MeterReading {
    uuid id PK
    uuid meter_id FK
    decimal value "valeur cumulée, croissante"
    decimal delta
    datetime read_at
    string source "MANUAL, CSV, API, WORK_ORDER"
    bool is_reset
    uuid work_order_id FK
  }
  MountingHistory {
    uuid id PK
    uuid asset_id FK "nœud composant (la position)"
    uuid machine_id FK "machine porteuse au moment de la pose"
    uuid serial_unit_id FK "vide pour un composant non sérialisé"
    uuid item_id FK
    datetime mounted_at
    datetime removed_at
    uuid removal_reason_id FK "LookupValue : usure, casse, préventif, amélioration"
    uuid mount_work_order_id FK
    uuid removal_work_order_id FK
    decimal meter_at_mount
    decimal meter_at_removal
    decimal usage "heures ou cycles pendant ce montage"
  }
```

Notes :
- **Machine** = `Asset` de type `MACHINE` ; **sous-ensemble** et **composant** = `Asset` enfants. Le statut de chaque nœud s'affiche dans l'arbre (B1).
- **Composant suivi** (D16) : le nœud garde son code, son type, sa durée de vie et sa pièce de remplacement. L'unité physique d'un article sérialisé est un `SerialUnit` (§ 12), monté sur le nœud. Pour un composant non sérialisé, la pose remet à zéro `installed_on` et `usage_since_install`, et écrit une ligne de `MountingHistory` sans `serial_unit_id`.
- **Livré au lot 12.1 (E44)** : `MountingHistory` sans `serial_unit`, `meter_at_mount`, `meter_at_removal` ni `usage` (2B, 3) ; ajouts : `quantity`, `removal_comment`, `work_order_part` (la pièce d'OT de la sortie, pour le coût), `replaces` (OneToOne : la pose qui remplace une ligne déposée) ; `mounted_at` vide = date de pose inconnue. Le premier remplacement d'un composant crée la ligne de la pièce d'origine (pose = `installed_on`, article = `spare_item`). Contrainte `assets_mounting_one_open`.
- **Livré au lot 15 (E50)** : `Meter` (unité en texte), `MeterReading` (immuable, `created_by`), `Asset.usage_since_install`, `life_alert_pct`, `life_alert_sent_at`, `MountingHistory.meter_at_mount`, `meter_at_removal`, `usage` ; pas de `SerialUnit` (phase 3) ni de modèle `Alert` (notification `COMPONENT_LIFE`).
- **Usage** (D17) : à chaque relevé du compteur de la machine porteuse, le service ajoute le delta à `usage_since_install` des composants montés et à `cumulative_usage` de leurs `SerialUnit`. À `life_alert_pct` % de `expected_life_value` → `Alert` de type `COMPONENT_LIFE`.
- **Nomenclature** : `BomLine` relie un article à une machine ou à un composant, avec la quantité installée. « Où utilisé » = toutes les `BomLine` d'un article. L'import Excel de la liste du constructeur crée des `BomLine` (`source = IMPORT`) et propose de créer les articles inconnus.
- **Statut et déplacements (lot 3.1)** : le statut change avec un motif (`status_reason`) ; la réforme est définitive et réforme aussi les descendants. Un déplacement reste sur le site de la machine. Toute modification transmet `version` (verrou optimiste, 409 si périmée) (E26).
- **Criticité** : une grille par organisation ; note pondérée = Σ(poids × note) / Σ(poids), arrondie au centième ; A si ≥ seuil A, B si ≥ seuil B, sinon C ; la dernière évaluation fixe `criticality` et `criticality_score`.
- **Réforme** (règle 12) : passer une machine (ou un composant seul) à `DECOMMISSIONED` marque `TO_REVIEW`, avec le motif « <code> réformé le JJ/MM/AAAA : seul équipement à utiliser cet article. », les articles de ses lignes et pièces de remplacement qui ne servent plus sur aucun nœud non réformé ; la nomenclature d'un modèle ne compte pas (E29). « Marquer comme revu » remet `OK` et la note remplace le motif.
- **Nomenclature (lot 4.2)** : une ligne par (nœud, article, repère), repère comparé sans casse ; quantité > 0 ; figée sur un nœud réformé. `Asset.spare_item` (composants seulement) : l'article qui remplace le composant, compté dans « Où utilisé » et dans le refus de suppression d'un article. L'import du constructeur passe par un aperçu puis une validation tout ou rien (E29).

### 6.2 Modèles de machine

```mermaid
erDiagram
  AssetClass ||--o{ MachineTemplate : "famille"
  Company |o--o{ MachineTemplate : "constructeur"
  MachineTemplate ||--o{ Asset : "machines créées"
  MachineTemplate ||--o{ TemplateNode : "arbre"
  TemplateNode ||--o{ TemplateNode : "parent de"
  MachineTemplate ||--o{ TemplateBomLine : "nomenclature"
  TemplateNode |o--o{ TemplateBomLine : "au niveau du nœud"
  Item ||--o{ TemplateBomLine : "article"
  MachineTemplate ||--o{ TemplateParameter : "paramètres (2A)"
  MachineTemplate ||--o{ TemplatePmPlan : "plans PM (2B, app preventive)"
  MachineTemplate ||--o{ TemplateMeasurementPoint : "points de mesure (4, app monitoring)"

  MachineTemplate {
    uuid id PK
    uuid organisation_id FK
    uuid asset_class_id FK "famille"
    string code
    string name
    uuid manufacturer_id FK
    string model
    int version
    string status "DRAFT, ACTIVE, OBSOLETE"
    jsonb machine_defaults "caractéristiques et attributs par défaut"
    text description
    datetime deleted_at
  }
  TemplateNode {
    uuid id PK
    uuid template_id FK
    uuid parent_id FK
    int sequence
    string code_suffix "ex. -GM01, ajouté au code de la machine"
    string name
    string node_type "SUB_ASSEMBLY, COMPONENT"
    uuid asset_class_id FK
    uuid manufacturer_id FK
    string manufacturer_ref
    decimal expected_life_value
    string expected_life_unit
    uuid spare_item_id FK
    jsonb attributes
  }
  TemplateBomLine {
    uuid id PK
    uuid template_id FK
    uuid node_id FK "vide = niveau machine"
    uuid item_id FK
    decimal installed_quantity
  }
  TemplateParameter {
    uuid id PK
    uuid template_id FK
    uuid node_id FK
    string code
    string name
    string category "MECHANICAL, ELECTRICAL, PROCESS, SAFETY"
    uuid unit_id FK
    decimal nominal_value
    decimal min_value
    decimal max_value
    bool is_critical
  }
  TemplatePmPlan {
    uuid id PK
    uuid template_id FK
    uuid node_id FK
    uuid job_plan_id FK
    jsonb triggers "déclencheurs à créer"
    int lead_time_days
  }
  TemplateMeasurementPoint {
    uuid id PK
    uuid template_id FK
    uuid node_id FK
    uuid measure_type_id FK
    uuid unit_id FK
    jsonb thresholds
  }
```

Notes :
- **Création depuis un modèle** (D15) : une seule transaction copie l'arbre (codes = code machine + `code_suffix`), les nomenclatures, les paramètres, puis les plans PM et les points de mesure. Les apps `preventive` et `monitoring` s'enregistrent auprès d'`assets` pour ajouter leur part (inversion de dépendance, voir [01 § 2.3](01-architecture.md#23-dépendances-entre-apps)).
- **Copie figée** : la machine garde `template_id` et `template_version`. Une nouvelle version du modèle ne modifie pas les machines existantes ; un écran « écarts au modèle » pourra être ajouté plus tard.
- « Enregistrer comme modèle » fait l'opération inverse à partir d'une machine existante.
- **Cycle de vie (lot 3.2, E27)** : seul un brouillon (`DRAFT`) se modifie, nœuds compris ; « Activer » rend la version active et la version active précédente du même code obsolète (au plus une version active par code) ; « Nouvelle version » copie n'importe quelle version (nœuds compris) en brouillon, version suivante. Un modèle dont des machines ont été créées ne se supprime pas.
- **Code des composants** : code de la machine + `code_suffix` du nœud ; le suffixe est unique dans le modèle (sans casse). Les attributs obligatoires de la famille peuvent rester vides dans `attributes` du modèle ; ils sont exigés par la création de la machine. `machine_defaults` ne garde que les caractéristiques reprises (alimentation, dimensions, poids, cadence, régime, coût horaire d'arrêt, valeur de remplacement), décimaux stockés en chaîne (« 850.000 »).
- **Création** : tous les codes à créer sont vérifiés avant toute écriture ; une extension en échec annule toute la création (transaction).

## 7. Paramétrage machine (`assets`) — phase 2, livraison 2B

```mermaid
erDiagram
  Asset ||--o{ MachineParameter : "paramètres"
  UnitOfMeasure ||--o{ MachineParameter : "unité"
  Product ||--o{ Recipe : "recettes du produit"
  Asset ||--o{ Recipe : "recettes de la machine"
  Recipe ||--o{ RecipeValue : "valeurs"
  MachineParameter ||--o{ RecipeValue : "valeur par produit"
  MachineParameter ||--o{ ParameterChange : "modifications (MOC)"
  Recipe |o--o{ ParameterChange : "dans la recette"
  WorkOrder |o--o{ ParameterChange : "OT lié"
  MachineParameter ||--o{ ParameterReading : "relevés réels"
  Recipe |o--o{ ParameterReading : "recette en cours"
  ParameterReading |o--o| Alert : "écart hors tolérance"
  Asset ||--o{ ControllerProgram : "programmes et firmwares"

  Product {
    uuid id PK
    uuid organisation_id FK
    string code
    string name "référence fabriquée"
    bool is_active
  }
  MachineParameter {
    uuid id PK
    uuid asset_id FK "machine ou composant"
    string code
    string name
    string category "MECHANICAL, ELECTRICAL, PROCESS, SAFETY"
    uuid unit_id FK
    decimal nominal_value
    decimal min_value
    decimal max_value
    bool is_critical
    string deviation_action "ALERT, ALERT_AND_WR"
    int version
    datetime deleted_at
  }
  Recipe {
    uuid id PK
    uuid asset_id FK
    uuid product_id FK
    string code
    int revision
    string status "DRAFT, ACTIVE, ARCHIVED"
    uuid approved_by_id FK
    datetime approved_at
  }
  RecipeValue {
    uuid id PK
    uuid recipe_id FK
    uuid parameter_id FK "UK avec recette"
    decimal nominal_value
    decimal min_value
    decimal max_value
  }
  ParameterChange {
    uuid id PK
    uuid parameter_id FK
    uuid recipe_id FK "vide = valeur de base"
    string field "NOMINAL, MIN, MAX"
    decimal old_value
    decimal new_value
    text reason "obligatoire"
    uuid work_order_id FK
    uuid requested_by_id FK
    datetime requested_at
    string status "PENDING_APPROVAL, APPLIED, REJECTED"
    uuid decided_by_id FK
    datetime decided_at
    text decision_comment
  }
  ControllerProgram {
    uuid id PK
    uuid asset_id FK
    string program_type "PLC, HMI, ROBOT, CNC, DRIVE, FIRMWARE, OTHER"
    string device "ex. automate S7-1500"
    string version_label
    uuid backup_document_id FK "fichier de sauvegarde"
    string checksum_sha256
    datetime backed_up_at
    uuid author_id FK
    text change_note
    uuid work_order_id FK
    bool is_current
  }
  ParameterReading {
    uuid id PK
    uuid parameter_id FK
    uuid recipe_id FK
    decimal value
    datetime read_at
    string source "MANUAL, CSV, API"
    string status "IN_TOLERANCE, OUT_OF_TOLERANCE"
    uuid alert_id FK
    uuid read_by_id FK
  }
```

Notes :
- **Gestion des modifications** (règle 4) : la modification d'un paramètre non critique est appliquée tout de suite et historisée. Celle d'un paramètre critique crée une `ParameterChange` `PENDING_APPROVAL` ; la valeur ne change qu'à l'approbation. Motif obligatoire dans les deux cas ; une seule demande en attente par paramètre et par champ.
- **Valeur de référence d'un relevé** : celle de la recette active pour le produit en cours, sinon la valeur de base du paramètre.
- **Paramètres et points de mesure** (phase 4) sont deux notions distinctes : un paramètre est un *réglage* (consigne ± tolérance), un point de mesure un *indicateur d'état* (vibration, température) avec seuils d'alerte et d'alarme. Les deux produisent des `Alert`.

## 8. Interventions (`work`)

```mermaid
erDiagram
  Asset ||--o{ WorkRequest : "concerne"
  User ||--o{ WorkRequest : "demande"
  WorkRequest }o--o| WorkRequest : "fusionnée dans"
  WorkRequest }o--o| WorkOrder : "convertie en"
  Asset ||--o{ WorkOrder : "cible"
  Location ||--o{ WorkOrder : "cible"
  Asset |o--o{ WorkOrder : "composant défaillant"
  WorkOrder ||--o{ WorkOrder : "sous-OT"
  WorkOrderStatus ||--o{ WorkOrder : "statut"
  WorkOrderStatus ||--o{ WorkOrderTransition : "de, vers"
  WorkOrder ||--o{ WorkOrderStatusHistory : "historique"
  WorkOrder ||--o{ WorkOrderTask : "checklist"
  WorkOrder ||--o{ WorkOrderAssignment : "MO prévue"
  WorkOrder ||--o{ TimeEntry : "MO réelle"
  WorkOrder ||--o{ WorkOrderPart : "pièces"
  WorkOrder ||--o{ WorkOrderTool : "outillage"
  WorkOrder ||--o{ WorkOrderService : "sous-traitance"
  WorkOrder ||--o{ WorkPermit : "permis"
  WorkOrder ||--o{ LotoStep : "consignation"
  SafetyPoint |o--o{ LotoStep : "point à consigner"
  WorkOrder ||--o{ WorkOrderRequiredSkill : "compétences requises"
  WorkOrder }o--o{ CertificationType : "habilitations requises"
  WorkOrder }o--o{ LookupValue : "EPI requis"
  WorkOrder ||--o{ SafetyIncident : "incidents"
  FailureCode ||--o{ FailureCode : "classe, problème, cause, remède"
  FailureCode ||--o{ WorkOrder : "codes de clôture"
  Employee ||--o{ WorkOrderAssignment : "affecté"
  Employee ||--o{ TimeEntry : "pointe"
  Timesheet |o--o{ TimeEntry : "feuille de temps"
  Item ||--o{ WorkOrderPart : "article"
  Company ||--o{ WorkOrderService : "sous-traitant"
  SerialUnit ||--o{ ComponentRepair : "réparations"
  WorkOrder |o--o{ ComponentRepair : "réparation interne"

  WorkRequest {
    uuid id PK
    uuid site_id FK
    string code UK "DI-2026-00001"
    uuid asset_id FK
    uuid location_id FK
    string title
    text description
    string urgency "LOW, NORMAL, URGENT"
    bool production_stopped
    bool outside_working_hours "calculé : alerte de l'astreinte"
    string status "SUBMITTED, REJECTED, MERGED, CONVERTED, RESOLVED, CANCELLED"
    string source "WEB, MOBILE, QR, MONITORING, PARAMETER"
    uuid requested_by_id FK
    datetime requested_at
    uuid triaged_by_id FK
    datetime triaged_at "délai de prise en charge"
    text rejection_reason
    uuid merged_into_id FK
    uuid work_order_id FK
    int version
    datetime deleted_at
  }
  WorkOrder {
    uuid id PK
    uuid site_id FK
    string code UK "OT-2026-00001"
    string title
    text description
    uuid wo_type_id FK "LookupValue avec catégorie système"
    smallint priority "1 à 5"
    uuid asset_id FK
    uuid location_id FK "actif ou emplacement obligatoire"
    uuid failed_component_id FK "composant défaillant, saisi à la clôture"
    uuid parent_id FK
    uuid status_id FK
    string base_state "copie de l'état système, pour les filtres"
    uuid job_plan_id FK
    uuid pm_plan_id FK
    date pm_due_date "UK avec pm_plan : anti-doublon"
    uuid team_id FK
    uuid lead_employee_id FK
    uuid supervisor_id FK
    datetime planned_start
    datetime planned_end
    datetime due_date
    decimal estimated_hours
    datetime actual_start
    datetime actual_end
    bool production_stopped
    datetime downtime_start
    datetime downtime_end
    bool requires_loto
    bool requires_permit
    bool requires_machine_qualification
    uuid failure_class_id FK
    uuid failure_problem_id FK
    uuid failure_cause_id FK
    uuid failure_remedy_id FK
    text completion_report
    string signed_by_name
    datetime signed_at
    uuid signature_document_id FK
    decimal estimated_cost
    decimal labor_cost "au coût standard (D25)"
    decimal parts_cost
    decimal service_cost
    decimal total_cost
    decimal production_loss "arrêt × coût horaire d'arrêt"
    int version
    datetime deleted_at
  }
  WorkOrderStatus {
    uuid id PK
    uuid organisation_id FK
    string code
    string label
    string base_state "DRAFT, WAITING_APPROVAL, APPROVED, PLANNED, WAITING_PARTS, IN_PROGRESS, COMPLETED, CLOSED, CANCELLED"
    string color
    int rank
    bool is_initial
  }
  WorkOrderTransition {
    uuid id PK
    uuid from_status_id FK
    uuid to_status_id FK
    string required_permission
    bool comment_required
    jsonb wo_type_categories "vide = tous les types"
  }
  WorkOrderStatusHistory {
    uuid id PK
    uuid work_order_id FK
    uuid from_status_id FK
    uuid to_status_id FK
    uuid changed_by_id FK
    datetime changed_at
    text comment
  }
  WorkOrderTask {
    uuid id PK
    uuid work_order_id FK
    int sequence
    text description
    uuid asset_id FK "arrêt d'une route d'inspection"
    string result_type "CHECK, MEASURE, TEXT"
    uuid unit_id FK
    decimal expected_min
    decimal expected_max
    string result "OK, NOK, NA"
    decimal measured_value
    text comment
    uuid done_by_id FK
    datetime done_at
    uuid job_plan_task_id FK
    int version
  }
  WorkOrderRequiredSkill {
    uuid id PK
    uuid work_order_id FK
    uuid skill_id FK
    smallint min_level "1 à 4"
  }
  WorkOrderAssignment {
    uuid id PK
    uuid work_order_id FK
    uuid trade_id FK
    uuid employee_id FK "vide tant que non affecté"
    decimal planned_hours
    smallint headcount
    datetime scheduled_start
    datetime scheduled_end
    jsonb checks "habilitations, compétences, formation machine, disponibilité, accueil sécurité"
    string check_result "OK, WARNING, OVERRIDDEN"
    text override_reason
    uuid overridden_by_id FK
  }
  TimeEntry {
    uuid id PK
    uuid work_order_id FK
    uuid employee_id FK
    uuid timesheet_id FK "phase 3"
    datetime started_at
    datetime ended_at "vide = chronomètre en cours"
    decimal hours
    decimal hourly_rate "coût standard figé à la saisie"
    decimal cost
    string origin "MANUAL, TIMER"
  }
  WorkOrderPart {
    uuid id PK
    uuid work_order_id FK
    uuid item_id FK "vide = pièce non stockée"
    string description
    uuid warehouse_id FK "phase 2A"
    decimal quantity_planned
    decimal quantity_issued "sorties moins retours"
    decimal unit_cost "coût de référence (phase 1) puis CUMP"
    decimal cost
  }
  WorkOrderTool {
    uuid id PK
    uuid work_order_id FK
    uuid tool_id FK "LookupValue du domaine tool"
    int quantity
  }
  WorkOrderService {
    uuid id PK
    uuid work_order_id FK
    uuid company_id FK
    uuid contract_id FK
    text description
    decimal estimated_cost
    decimal actual_cost
    uuid purchase_order_line_id FK "phase 3"
  }
  WorkPermit {
    uuid id PK
    uuid work_order_id FK
    string permit_type "HOT_WORK, CONFINED_SPACE, ELECTRICAL, HEIGHT, OTHER"
    string number
    uuid issued_by_id FK
    datetime valid_from
    datetime valid_to
    string status "DRAFT, ISSUED, CLOSED"
  }
  LotoStep {
    uuid id PK
    uuid work_order_id FK
    int sequence
    string phase "LOCK, UNLOCK"
    uuid safety_point_id FK "sectionneur ou vanne sur le plan"
    string isolation_point "libellé si pas de point sur le plan"
    string energy_type
    text instruction
    uuid done_by_id FK
    datetime done_at
    uuid verified_by_id FK
  }
  FailureCode {
    uuid id PK
    uuid organisation_id FK
    uuid parent_id FK
    string level "CLASS, PROBLEM, CAUSE, REMEDY"
    string code
    string label
    uuid asset_class_id FK "niveau CLASS : familles ou types concernés"
    bool is_active
  }
  SafetyIncident {
    uuid id PK
    uuid site_id FK
    string code
    uuid work_order_id FK
    uuid asset_id FK
    string incident_type "NEAR_MISS, INCIDENT"
    string severity "LOW, MEDIUM, HIGH"
    datetime occurred_at
    uuid declared_by_id FK
    text description "sans donnée médicale"
    text immediate_actions
    string status "OPEN, ANALYSED, CLOSED"
  }
  ComponentRepair {
    uuid id PK
    uuid serial_unit_id FK
    uuid removal_id FK "MountingHistory de la dépose"
    string repair_type "INTERNAL, EXTERNAL"
    uuid repairer_id FK "Company, réparation externe"
    uuid work_order_id FK "OT de réparation interne"
    uuid purchase_order_line_id FK "commande de réparation externe"
    datetime sent_at
    date expected_return_on
    datetime returned_at
    decimal cost
    string result "REPAIRED, SCRAPPED, RETURNED_UNREPAIRED"
    text diagnosis
  }
```

Notes :
- **Chronomètre** : une `TimeEntry` sans `ended_at` ; « pause » la ferme, « reprise » en ouvre une nouvelle. Un seul chronomètre actif par personne.
- Une tâche `MEASURE` passe automatiquement à `NOK` si la valeur sort de l'intervalle attendu.
- Étapes LOTO `LOCK` faites avant « En cours », `UNLOCK` avant « Terminé ».
- **Remplacement de composant** (SPEC 3.4, règle 5) via l'action « Remplacer un composant » de l'OT : voir § 19.
- **Rotables** (B3, phase 3) : cycle *monté → déposé → en réparation → en stock réparé → remonté*, porté par `SerialUnit.state` et `ComponentRepair`. Une réparation externe passe par une ligne de BC adressée au réparateur.
- **Livré au lot 20.2 (E75)** : `ComponentRepair` avec `organisation`, `site`, `code`, `status` (en réparation, close, annulée), `origin_state`, `warehouse` (retour), `failure_description` ; `work_order` et `purchase_order_line` en un-à-un côté réparation (pas de `PurchaseOrderLine.component_repair_id`) ; résultats `REPAIRED`, `UNREPAIRED` (l'unité redevient déposée), `SCRAPPED` ; mouvements `SENT_TO_REPAIR` et `RETURN_FROM_REPAIR` au CUMP ; `ItemStock.qty_in_repair`.
- `production_loss` = durée d'arrêt × `downtime_cost_per_hour` de la machine.
- **Lot 6.1 (E32), champs livrés** : `WorkRequest` porte `organisation` (unicité du code) ; pas de `outside_working_hours` ni de source `MOBILE`/`MONITORING`/`PARAMETER` (astreinte : 2B ; PWA : 3 ; surveillance : 4) ; sources `WEB` et `QR`. `WorkOrder` porte `organisation`, `labor_cost_incomplete` ; pas encore `job_plan`, `pm_plan`, `pm_due_date`, `supervisor`, `requires_*`, codes de défaillance, rapport, signature (lot 6.2 et phase 2B). `WorkOrderStatusHistory` est en `bigint`, immuable. `TimeEntry` : contrainte d'un seul pointage sans fin par personne ; `hours` vide tant que le chronomètre tourne. `WorkOrderPart` : `quantity_used` (déclarée) au lieu de `quantity_issued` jusqu'à la phase 2A. `WorkOrderService` sans `contract` ni ligne de BC (phase 3). Gardes et crochets des états système : `services.workflow.register_guard` / `register_hook` (lot 6.1 : sous-OT ouverts à la clôture, chronomètre en cours à « Terminé », dates réelles, notification des approbateurs, DI résolue à la clôture).
- **Lot 6.2 (E33), champs livrés** : `WorkOrder` gagne `requires_loto`, `requires_permit`, `ppe` (M2M `LookupValue` du domaine `ppe`), `failure_class` … `failure_remedy`, `failed_component`, `completion_report`, `signed_by_name`, `signed_at`, `signature_document` (pas de `requires_machine_qualification` : 2B). `FailureCode` : code unique sans casse dans l'organisation, `asset_classes` au niveau classe, `is_active`. `WorkPermit` : `conditions`, `issued_at`, permission `issue_workpermit`. `LotoStep` : `energy_type` (électrique, pneumatique, hydraulique, mécanique, thermique, autre), `verified_at` ; pas encore de `safety_point` (plan d'usine, 2B). Gardes et crochets : consignation et permis à « En cours », déconsignation et permis fermés à « Terminé », règle 1 à « Clôturé », reconsignation à la reprise ; règle 2 par `services.breakdowns`.

## 9. Préventif (`preventive`) — phase 2B

```mermaid
erDiagram
  JobPlan ||--o{ JobPlanTask : "tâches"
  JobPlan ||--o{ JobPlanPart : "kit de pièces"
  JobPlan ||--o{ JobPlanTool : "outils"
  JobPlan ||--o{ JobPlanRequiredSkill : "compétences requises"
  JobPlan }o--o{ CertificationType : "habilitations requises"
  JobPlan }o--o{ Site : "restreinte à"
  Trade ||--o{ JobPlanTask : "métier"
  Item ||--o{ JobPlanPart : "article"
  AssetClass ||--o{ JobPlan : "applicable à"
  JobPlan ||--o{ PMPlan : "exécutée par"
  Asset ||--o{ PMPlan : "cible"
  Location ||--o{ PMPlan : "cible"
  InspectionRoute ||--o{ PMPlan : "cible"
  InspectionRoute ||--|{ RouteStop : "arrêts"
  Asset ||--o{ RouteStop : "visité"
  PMPlan ||--|{ PMTrigger : "déclencheurs"
  Meter ||--o{ PMTrigger : "compteur"
  MeasurementPoint ||--o{ PMTrigger : "condition (phase 4)"
  PMPlan ||--o{ WorkOrder : "génère"
  MachineTemplate ||--o{ TemplatePmPlan : "plans du modèle"
  JobPlan ||--o{ TemplatePmPlan : "gamme"

  JobPlan {
    uuid id PK
    uuid organisation_id FK
    string code "UK avec revision"
    int revision
    string name
    text description
    uuid asset_class_id FK
    decimal estimated_hours
    text safety_instructions
    bool requires_loto
    string status "DRAFT, ACTIVE, OBSOLETE"
    datetime deleted_at
  }
  JobPlanTask {
    uuid id PK
    uuid job_plan_id FK
    int sequence
    text description
    decimal duration_hours
    uuid trade_id FK
    smallint headcount
    string result_type "CHECK, MEASURE, TEXT"
    uuid unit_id FK
    decimal expected_min
    decimal expected_max
  }
  JobPlanPart {
    uuid id PK
    uuid job_plan_id FK
    uuid item_id FK
    decimal quantity
  }
  JobPlanTool {
    uuid id PK
    uuid job_plan_id FK
    uuid tool_id FK
    int quantity
  }
  JobPlanRequiredSkill {
    uuid id PK
    uuid job_plan_id FK
    uuid skill_id FK
    smallint min_level
  }
  PMPlan {
    uuid id PK
    uuid site_id FK
    string code UK
    string name
    uuid job_plan_id FK
    uuid asset_id FK
    uuid location_id FK
    uuid route_id FK "une seule des trois cibles"
    uuid wo_type_id FK
    smallint priority
    uuid team_id FK
    int lead_time_days "délai d'anticipation"
    bool skip_if_open "pas de nouvel OT si le précédent n'est pas clôturé"
    date last_completed_on
    date next_due_date "calculée"
    string status "ACTIVE, SUSPENDED"
    datetime deleted_at
  }
  PMTrigger {
    uuid id PK
    uuid pm_plan_id FK
    string trigger_type "TIME, METER, CONDITION"
    int interval_value
    string interval_unit "DAY, WEEK, MONTH, YEAR"
    string schedule_mode "FIXED (date fixe), FLOATING (depuis la dernière réalisation)"
    date anchor_date
    uuid meter_id FK
    decimal meter_interval "toutes les N heures ou N cycles"
    decimal last_meter_value
    uuid measurement_point_id FK
    string operator "GT, LT"
    decimal threshold
  }
  InspectionRoute {
    uuid id PK
    uuid site_id FK
    string code
    string name
    datetime deleted_at
  }
  RouteStop {
    uuid id PK
    uuid route_id FK
    int sequence
    uuid asset_id FK
    uuid location_id FK
    text instructions
  }
```

Notes :
- **Livré au lot 16.1 (E51)** : `JobPlan` sans `revision` ni `JobPlanTool` ; `JobPlanRequiredSkill` nommé `JobPlanSkill` ; `PMPlan` sans `route` (lot 16.2) ; `PMTrigger` sans condition (phase 4) ; `WorkOrder.pm_plan`, `pm_due_date` ; pas de `Reservation.source = PM_KIT` : le kit est réservé par le mécanisme de l'approbation.
- **Livré au lot 16.2 (E52)** : `InspectionRoute` avec une **zone** (`location_id`, cible de l'OT) ; `RouteStop` sans `location_id` (machines seulement) ; `PMPlan.route_id` ; `WorkOrderTask.asset_id` ; `TemplatePmPlan` sans `node_id` ni `triggers` JSON : `trigger_type`, `interval_value`, `interval_unit`, `meter_interval`, `wo_type_id`, `lead_time_days`.
- **Déclencheur combiné** = plusieurs `PMTrigger` sur un plan : le premier atteint génère l'OT ; sa clôture réarme tous les déclencheurs.
- **Anti-doublon** : unicité `(pm_plan_id, pm_due_date)` sur `WorkOrder`.
- **Kit** : à la génération de l'OT, les `JobPlanPart` deviennent des `WorkOrderPart` et sont **réservées aussitôt** (`Reservation.source = PM_KIT`), dans le magasin du site.
- **Échéance compteur** convertie en date estimée grâce à `Meter.avg_daily_usage`, pour le prévisionnel 12 mois.

## 10. Personnel : organisation et disponibilité (`people`)

```mermaid
erDiagram
  Organisation ||--o{ Department : "services"
  Department ||--o{ Department : "parent de"
  Department ||--o{ Employee : "rattache"
  JobTitle ||--o{ Employee : "fonction"
  Employee ||--o{ Employee : "responsable de"
  Site ||--o{ Team : "équipes"
  Team ||--o{ Employee : "membres"
  User |o--o| Employee : "compte"
  Company |o--o{ Employee : "employeur (externe)"
  Employee ||--o| EmergencyContact : "contact d'urgence"
  Employee ||--o| ExternalWorkerProfile : "profil externe"
  Employee ||--o{ EmployeeTrade : "métiers"
  Trade ||--o{ EmployeeTrade : "métier"
  Trade ||--o{ LaborRate : "coût standard"
  Employee ||--o{ EmployeeRate : "taux individuels (sensible)"
  Site ||--o{ ShiftType : "postes"
  Site ||--o{ WorkCalendar : "calendriers"
  WorkCalendar ||--o{ CalendarAssignment : "affecté via"
  Team |o--o{ CalendarAssignment : "équipe"
  Employee |o--o{ CalendarAssignment : "individuel"
  Organisation ||--o{ Holiday : "jours fériés"
  Employee ||--o{ Absence : "absences"
  Employee ||--o{ Overtime : "heures sup."
  Employee ||--o{ OnCallShift : "astreintes"
  Employee ||--o{ PersonalDataAccessLog : "accès journalisés"

  Department {
    uuid id PK
    uuid organisation_id FK
    uuid site_id FK "facultatif"
    uuid parent_id FK
    string code
    string name
    uuid head_id FK
  }
  JobTitle {
    uuid id PK
    uuid organisation_id FK
    string code
    string name "responsable, méthodes, chef d'équipe, technicien, magasinier"
    string default_category
  }
  Employee {
    uuid id PK
    uuid organisation_id FK "celle du site"
    uuid site_id FK "site de rattachement"
    string employee_number "matricule, UK avec organisation"
    string first_name
    string last_name
    uuid job_title_id FK
    uuid department_id FK
    uuid manager_id FK
    uuid team_id FK
    date hire_date
    string contract_type "PERMANENT, FIXED_TERM, TEMPORARY, INTERN, SUBCONTRACTOR"
    string category "OPERATOR, TECHNICIAN, SUPERVISOR, EXECUTIVE"
    string status "ACTIVE, INACTIVE ; absent est calculé"
    datetime status_changed_at
    string work_phone
    string work_email
    uuid user_id FK "UK, facultatif"
    uuid employer_company_id FK "externe : société prestataire"
    string external_ref "matricule dans l'ERP ou le logiciel de paie"
    datetime anonymized_at "phase 3"
  }
  EmergencyContact {
    uuid id PK
    uuid employee_id FK "UK ; sensible"
    string full_name
    string relationship
    string phone
  }
  ExternalWorkerProfile {
    uuid id PK
    uuid employee_id FK "UK"
    uuid prevention_plan_document_id FK
    date intervention_start
    date intervention_end
    string access_badge
  }
  Trade {
    uuid id PK
    uuid organisation_id FK
    string code
    string name "mécanique, électricité, automatisme, utilités"
  }
  EmployeeTrade {
    uuid id PK
    uuid employee_id FK
    uuid trade_id FK
    bool is_primary
  }
  LaborRate {
    uuid id PK
    uuid organisation_id FK
    uuid trade_id FK
    string category
    decimal hourly_cost
    date valid_from
    date valid_to
    string source "MANUAL, CONTRACT, ERP"
    string external_ref "référence dans l'ERP, si importé"
  }
  EmployeeRate {
    uuid id PK
    uuid employee_id FK "sensible"
    decimal hourly_cost
    date valid_from
    date valid_to
    string source "MANUAL, CONTRACT, ERP"
    string external_ref
  }
  Team {
    uuid id PK
    uuid site_id FK
    string code
    string name
    uuid specialty_trade_id FK
    uuid leader_id FK "chef d'équipe"
  }
  ShiftType {
    uuid id PK
    uuid site_id FK
    string code "J, M, AM, N"
    string label "journée, matin, après-midi, nuit"
    time start_time
    time end_time
    decimal paid_hours
  }
  WorkCalendar {
    uuid id PK
    uuid site_id FK
    string name
    string regime "DAY, TWO_SHIFTS, THREE_SHIFTS, CUSTOM"
    int cycle_days
    jsonb pattern "code de poste par jour du cycle, OFF = repos"
    string holiday_country "TN"
  }
  CalendarAssignment {
    uuid id PK
    uuid work_calendar_id FK
    uuid team_id FK
    uuid employee_id FK "équipe ou personne"
    date cycle_start "jour 1 du cycle : décalage des rotations"
    date valid_from
    date valid_to
  }
  Holiday {
    uuid id PK
    uuid organisation_id FK
    string country
    uuid site_id FK "vide = tout le pays"
    date day
    string name
  }
  Absence {
    uuid id PK
    uuid employee_id FK
    datetime starts_at
    datetime ends_at
    string absence_type "LEAVE, TRAINING, ABSENCE, OTHER"
    text comment "aucune information médicale"
  }
  Overtime {
    uuid id PK
    uuid employee_id FK
    datetime starts_at
    datetime ends_at
    text reason
    uuid approved_by_id FK
  }
  OnCallShift {
    uuid id PK
    uuid site_id FK
    uuid team_id FK
    uuid employee_id FK
    datetime starts_at
    datetime ends_at
    string contact_phone
  }
  PersonalDataAccessLog {
    bigint id PK
    uuid organisation_id FK
    uuid viewer_id FK "SET_NULL"
    uuid employee_id FK
    string action "VIEW, EXPORT, UPDATE, ANONYMIZE"
    string_array fields "champs concernés, jamais les valeurs"
    inet remote_addr "nullable"
    datetime at
  }
```

Notes :
- **Coûts horaires** : saisis par le responsable maintenance, ou importés depuis les contrats de travail ou l'ERP (fichier Excel/CSV dès la phase 1 ; API d'intégration avec clé, phase 3). Chaque taux est daté et indique sa source ; un import met à jour les taux sans effacer l'historique. Les OT sont valorisés au **coût standard** en vigueur à la date du pointage (D25) ; les taux individuels (`EmployeeRate`) sont des données sensibles.
- **Capacité** d'une personne sur un créneau = postes de son calendrier (individuel, sinon celui de son équipe) − jours fériés − absences + heures supplémentaires. Celle d'une équipe est la somme de ses membres. Elle est recalculée à chaque changement et alimente le planning.
- **Absence déclarée** → les affectations planifiées sur la période sont signalées « à réaffecter » au planificateur.
- **Astreinte** : une DI `URGENT` créée hors des heures ouvrées du site notifie la personne d'astreinte en cours (in-app et e-mail ; SMS ou notification push en option).
- Statut « absent » affiché quand une absence couvre l'instant présent ; il n'est pas stocké.
- **Lot 5.1 (E30)** : codes de service, de fonction et de métier uniques dans l'organisation, code d'équipe unique sur son site ; matricule saisi, unique dans l'organisation, non modifiable ensuite ; un compte utilisateur est lié à une fiche au plus. La photo d'une personne est son dernier document « Photo » (pas de `photo_document_id`, comme pour les machines et les articles). Un sous-traitant (`contract_type = SUBCONTRACTOR`) a une société, un interne n'en a pas ; l'équipe est sur le site de rattachement ; le chef d'équipe est une personne active du site ; un responsable ne peut pas être son propre subordonné (boucle refusée). Permissions d'objet `view_own_employee` (sa fiche) et `view_team_employee` (les fiches de son équipe), en plus de `view_employee` par site. Règle 17 : la suppression est refusée dès qu'il existe un historique (compte lié, subordonnés, équipe ou service dirigé, puis les vérifications enregistrées par les lots suivants).
- **Livré au lot 13.1 (E46)** : `ShiftType`, `WorkCalendar`, `CalendarAssignment` (sans `holiday_country` : pays du site), `Holiday`, `Absence` (suppression logique), `Overtime` (`status` `PENDING` / `APPROVED` / `REJECTED`, `decided_by`, `decided_at` au lieu de `approved_by`) ; `WorkOrderAssignment` + `to_reassign`, `to_reassign_reason` ; `EventType.ABSENCE_REASSIGN`. Capacité calculée par `people.services.availability` (rien de stocké). `OnCallShift` : livré au lot 13.2 (E47) ; `WorkRequest` + `alert_mode` (`ON_SHIFT`, `ON_CALL`, `MANAGERS`), `alert_employee`, `alert_phone` (pas de champ `outside_working_hours` : la règle se lit sur les calendriers).
- **Lot 5.2 (E31)** : `LaborRate` et `EmployeeRate` partagent les champs d'un taux daté (`hourly_cost` `Decimal(14,3)` > 0, `valid_from`, `valid_to` nullable = sans fin, `source`, `external_ref`) ; un seul taux par métier, catégorie et date d'effet. Un nouveau taux ferme la période ouverte précédente la veille de sa date d'effet ; tout autre chevauchement est refusé ; les dates ne se modifient pas ; supprimer un taux rend sa période à la précédente. Coût standard d'une personne (`standard_cost(employee, on)`) = taux de son métier principal et de sa catégorie à la date ; `null` sans métier ou sans taux ; le taux individuel ne valorise pas les OT. `EmergencyContact` (nom et téléphone obligatoires, lien facultatif) et `EmployeeRate` ne passent pas par le journal d'audit général : leur trace est `PersonalDataAccessLog`, immuable. Permissions sensibles (`view_emergencycontact`, `view_employeerate`, `view_personaldataaccesslog`) exclues de `VIEW_ALL` (Direction).

## 11. Personnel : compétences, habilitations, formation, sécurité, temps (`people`)

```mermaid
erDiagram
  Trade ||--o{ Skill : "compétences du métier"
  Skill ||--o{ EmployeeSkill : "niveaux"
  Employee ||--o{ EmployeeSkill : "maîtrise"
  JobTitle ||--o{ TargetSkillLevel : "niveau cible"
  Skill ||--o{ TargetSkillLevel : "cible"
  Employee ||--o{ MachineQualification : "formé sur"
  Asset ||--o{ MachineQualification : "intervenants formés"
  CertificationType ||--o{ Certification : "type"
  Employee ||--o{ Certification : "habilitations"
  Employee ||--o| MedicalFitness : "aptitude"
  Training ||--o{ TrainingParticipation : "participants"
  Employee ||--o{ TrainingParticipation : "formations suivies"
  Skill |o--o{ Training : "compétence visée"
  CertificationType |o--o{ Training : "habilitation visée"
  TrainingParticipation |o--o| Certification : "délivre"
  Employee ||--o{ PpeIssue : "dotation EPI"
  Employee ||--o{ SafetyInduction : "accueils sécurité"
  Employee ||--o{ Timesheet : "feuilles de temps"

  Skill {
    uuid id PK
    uuid organisation_id FK
    uuid trade_id FK
    string code
    string name "hydraulique, soudure, pneumatique, variateurs"
    bool is_critical "alerte si une seule personne la détient"
  }
  EmployeeSkill {
    uuid id PK
    uuid employee_id FK
    uuid skill_id FK "UK avec personne"
    smallint level "1 notions, 2 autonome avec aide, 3 autonome, 4 expert"
    date assessed_on
    uuid assessed_by_id FK
    string source "ASSESSMENT, TRAINING"
  }
  TargetSkillLevel {
    uuid id PK
    uuid job_title_id FK
    uuid skill_id FK
    smallint target_level
  }
  MachineQualification {
    uuid id PK
    uuid employee_id FK
    uuid asset_id FK "machine"
    string level "TRAINED, AUTHORIZED"
    date trained_on
    uuid authorized_by_id FK
    date valid_until
  }
  CertificationType {
    uuid id PK
    uuid organisation_id FK
    string code "B0, B1V, B2V, BR, BC, H0, CACES, ATEX, SST, PERMIS_FEU"
    string name
    string category "ELECTRICAL, VEHICLE, HEIGHT, ATEX, FIRST_AID, HOT_WORK, OTHER"
    string standard_ref "ex. NF C 18-510"
    int validity_months
    jsonb alert_days "60 et 30 par défaut"
  }
  Certification {
    uuid id PK
    uuid employee_id FK
    uuid certification_type_id FK
    string number
    date obtained_on
    date expires_on
    string issuing_body "organisme"
    uuid document_id FK "justificatif scanné"
    uuid training_participation_id FK
    datetime deleted_at
  }
  MedicalFitness {
    uuid id PK
    uuid employee_id FK "UK ; sensible"
    string status "FIT, UNFIT"
    date valid_until
  }
  Training {
    uuid id PK
    uuid organisation_id FK
    string title
    uuid provider_id FK "Company, facultatif"
    string provider_name
    smallint plan_year
    date starts_on
    decimal duration_hours
    decimal cost
    string status "PLANNED, DONE, CANCELLED"
    uuid skill_id FK
    smallint target_level
    uuid certification_type_id FK
  }
  TrainingParticipation {
    uuid id PK
    uuid training_id FK
    uuid employee_id FK
    string result "PASSED, FAILED, ATTENDED"
    smallint evaluation "1 à 5"
    text comment
    uuid validated_by_id FK
    datetime validated_at
  }
  PpeIssue {
    uuid id PK
    uuid employee_id FK
    uuid ppe_type_id FK "LookupValue du domaine ppe"
    string size
    date issued_on
    date renewal_due_on
    date returned_on
  }
  SafetyInduction {
    uuid id PK
    uuid employee_id FK
    uuid site_id FK
    date completed_on
    date valid_until
    uuid conducted_by_id FK
  }
  Timesheet {
    uuid id PK
    uuid employee_id FK
    date week_start "UK avec personne"
    string status "DRAFT, SUBMITTED, VALIDATED, REJECTED"
    decimal total_hours
    decimal overtime_hours
    datetime submitted_at
    uuid validated_by_id FK
    datetime validated_at
    text comment
  }
```

**Livré au lot 24 (E79)** : `Training` + `site`, `ends_on`, `notes` ; `TrainingParticipation` + `applied`, résultat `PENDING` par défaut ; `TrainingBudget` (site, année, montant) ; `Timesheet` dans l'app `work` (+ `TimesheetLine` : jour, nature, heures, commentaire), `overtime_hours` = heures au-delà du poste ; `Employee.anonymized_at` ; `IntegrationClient` (app `core`) : `organisation`, `name`, `key_prefix`, `key_hash` (SHA-256), `scopes`, `last_used_at`, `is_active`, `revoked_at` (sans `site`).

**Livré au lot 23 (E78)** : `PpeIssue` + `quantity`, `replaced_by`, `notes`, `alerts_sent` ; `SafetyInduction` + `notes`, `alerts_sent` (validité obligatoire, + 12 mois par défaut) ; `ExternalWorkerProfile` : `prevention_plan_ref` et `prevention_plan_valid_until` au lieu de `prevention_plan_document_id` (le plan se joint à la fiche), `notes` ; `SafetyIncident` (app `work`) + `organisation`, `involved` (personnes concernées), `causes`, `corrective_actions`, `analysed_at/by`, `closed_at/by`, OT facultatif.

Notes :
- **Livré au lot 14.2 (E49)** : `CertificationType`, `Certification` (sans `document_id` ni `training_participation_id` : justificatif en documents joints, formations en phase 3 ; + `alerts_sent`), `MedicalFitness` (+ `FIT_WITH_RESTRICTIONS`, `alerts_sent`) ; `WorkOrder.required_certifications`, `requires_machine_qualification`, `WorkOrderRequiredSkill`, `WorkOrderAssignment.checks`, `check_result`, `override_reason`, `overridden_by`.
- **Livré au lot 14.1 (E48)** : `Skill`, `EmployeeSkill` (sans `source` : les formations sont en phase 3), `TargetSkillLevel`, `MachineQualification` ; lectures calculées dans `people.selectors.skills`.
- **Matrice de polyvalence** : personnes × compétences, colorée par niveau ; l'écart avec `TargetSkillLevel` de la fonction devient un **besoin de formation**, proposé dans le plan de l'année.
- **Formation validée** (`PASSED`) → met à jour `EmployeeSkill` (niveau visé, `source = TRAINING`) ou crée la `Certification` correspondante.
- **Aptitude médicale** : statut et date de validité seulement ; « à renouveler » se déduit de la date.
- **Feuille de temps** : regroupe les `TimeEntry` de la semaine ; validée par le chef d'équipe (`Team.leader`). Les heures au-delà du calendrier sont comptées en heures supplémentaires.

## 12. Catalogue de pièces (`inventory`)

```mermaid
erDiagram
  ItemCategory ||--o{ ItemCategory : "famille, sous-famille"
  ItemCategory ||--o{ ItemCategoryAttribute : "caractéristiques"
  ItemCategory ||--o{ Item : "classe"
  UnitOfMeasure ||--o{ Item : "unités de sortie et d'achat"
  Item ||--o{ ItemReference : "références"
  Company |o--o{ ItemReference : "émetteur"
  Item ||--o{ ItemEquivalence : "article"
  Item ||--o{ ItemEquivalence : "équivalent"
  Item ||--o{ Lot : "lots"
  Item ||--o{ SerialUnit : "unités sérialisées"

  ItemCategory {
    uuid id PK
    uuid organisation_id FK
    uuid parent_id FK "vide : famille ; une famille : sous-famille (deux niveaux, E28)"
    string code "ex. MEC, puis ROU sous MEC (code complet MEC-ROU)"
    string name
    string technical_family "MECHANICAL, ELECTRICAL, ELECTRONIC, PNEUMATIC, HYDRAULIC, CONSUMABLE, TOOLING"
    string designation_template "ex. Roulement à billes {ref} {d}x{D}x{B}"
  }
  ItemCategoryAttribute {
    uuid id PK
    uuid category_id FK
    string code
    string label
    string data_type
    uuid unit_id FK
    bool required
    bool in_designation "entre dans la désignation normalisée"
    int rank
  }
  Item {
    uuid id PK
    uuid organisation_id FK
    string code UK "famille-sous-famille-n°, ex. MEC-ROU-00042"
    string name "désignation normalisée"
    uuid category_id FK "sous-famille"
    uuid stock_unit_id FK "unité de sortie"
    uuid purchase_unit_id FK
    decimal purchase_factor "unités de sortie par unité d'achat"
    jsonb attributes "caractéristiques de la famille"
    string criticality "VITAL, IMPORTANT, STANDARD"
    bool is_strategic "stock de sécurité obligatoire"
    bool is_consumable
    bool is_repairable
    string stock_policy "STOCKED, NON_STOCKED"
    string tracking "NONE, LOT, SERIAL"
    bool has_expiry
    int shelf_life_days
    text storage_conditions
    decimal reference_cost "phase 1, avant le CUMP"
    string review_status "OK, TO_REVIEW"
    text review_reason
    datetime deleted_at
  }
  ItemReference {
    uuid id PK
    uuid item_id FK
    string reference_type "OEM, MACHINE_BUILDER, SUPPLIER, OTHER"
    uuid company_id FK
    string reference
    string normalized "majuscules, sans espaces ni tirets : clé de recherche"
  }
  ItemEquivalence {
    uuid id PK
    uuid item_id FK
    uuid equivalent_item_id FK "peut remplacer item"
    string interchangeability "TOTAL, PARTIAL"
    bool two_way
    text conditions "limites d'une équivalence partielle"
    uuid validated_by_id FK
  }
  Lot {
    uuid id PK
    uuid item_id FK
    string lot_number
    date expiry_date
    uuid supplier_id FK
    date received_on
  }
  SerialUnit {
    uuid id PK
    uuid item_id FK
    string serial_number "UK avec article"
    string state "IN_STOCK, MOUNTED, REMOVED, IN_REPAIR, SCRAPPED"
    string condition "NEW, REPAIRED, USED"
    uuid warehouse_id FK "en stock"
    uuid bin_id FK
    decimal cumulative_usage "heures ou cycles, tous montages confondus"
    uuid supplier_id FK
    date received_on
    date warranty_end
  }
```

Notes :
- **Codification** : le code est généré par une `NumberingSequence` propre à chaque sous-famille (`MEC-ROU-00042`, portée `MEC-ROU`, créée depuis la séquence de base `{FAM}-{SFAM}-{SEQ:5}`). Un code saisi (import d'un catalogue existant) est accepté s'il est libre ; la numérotation saute ensuite les codes déjà pris, articles supprimés compris. Le code d'une famille ou d'un article ne change plus après la création (E28). La désignation normalisée est construite à partir du gabarit de la sous-famille (sinon de la famille) et des attributs, ou, sans gabarit, du nom de la sous-famille suivi des attributs marqués `in_designation` ; elle reste modifiable et, vidée, est reconstruite.
- **Caractéristiques (lot 4.1)** : deux niveaux, la sous-famille hérite des caractéristiques de sa famille et de sa famille technique ; un code de caractéristique est unique dans la famille et ses sous-familles. La validation des valeurs est partagée avec les familles de machines (`apps/common/attributes.py`). La photo, le plan et la fiche technique sont des documents de l'article (type « Photo » pour l'en-tête).
- **Équivalences** : `equivalent_item` peut remplacer `item` ; à double sens, l'inverse aussi. Refusés : un article équivalent à lui-même, une équivalence déjà déclarée (dans le même sens, ou en sens inverse si l'une des deux vaut dans les deux sens), une équivalence partielle sans conditions.
- **Recherche par référence** : toute saisie de référence est normalisée (`6205-2RS` → `62052RS` : majuscules, sans espaces, tirets, points, barres obliques ni « _ »). La recherche couvre code interne, références OEM, constructeur machine et fournisseurs (égalité, sinon contenance, 20 résultats au plus), puis ajoute les équivalents et, en phase 2A, leurs prix (§ 14) : c'est ainsi qu'une pièce « constructeur » chère apparaît à côté du standard équivalent.
- **Unités** (D21) : stock en unité de sortie ; `purchase_factor` convertit à la réception (ex. boîte de 10 → 10 pièces).
- **Traçabilité** : `tracking = LOT` impose un lot à chaque entrée et propose le lot qui périme le premier à chaque sortie ; `SERIAL` impose un `SerialUnit` par unité.
- **Livré au lot 20.1 (E74)** : `SerialUnit` sans `bin_id`, avec `site` (site courant), `usage_since_repair`, `usage_unit`, `notes` ; états `MISSING` et `RETURNED` en plus ; `SerialUnitEvent` (journal immuable) ; `StockMovement.serial_units` (plusieurs-à-plusieurs) au lieu de `serial_unit_id` ; `ReceiptLine.serial_numbers` (liste) ; `StockCountLine.expected_serials`, `counted_serials` ; `MountingHistory.serial_unit`, `removal_destination`, `usage_at_mount`. Invariant : unités en stock = physique dans chaque magasin.

## 13. Stock et mouvements (`inventory`) — phase 2, livraison 2A

```mermaid
erDiagram
  Site ||--o{ Warehouse : "magasins"
  Warehouse ||--o{ Bin : "emplacements de rangement"
  Item ||--o{ ItemStock : "stock par magasin"
  Warehouse ||--o{ ItemStock : "contient"
  Bin |o--o{ ItemStock : "emplacement par défaut"
  ItemStock ||--|| ReplenishmentPolicy : "paramètres de réappro"
  ItemStock ||--o{ StockMovement : "grand livre"
  ItemStock ||--o{ LotStock : "par lot"
  Lot ||--o{ LotStock : "quantités"
  ItemStock ||--o{ Reservation : "réservations"
  WorkOrder ||--o{ Reservation : "réserve"
  WorkOrder |o--o{ StockMovement : "imputation OT"
  Asset |o--o{ StockMovement : "imputation équipement"
  CostCenter |o--o{ StockMovement : "imputation consommables"
  SerialUnit |o--o{ StockMovement : "unité"
  ItemStock ||--o{ StockoutEvent : "ruptures"
  Warehouse ||--o{ StockCount : "inventaires"
  StockCount ||--|{ StockCountLine : "lignes"
  ItemStock ||--o{ StockCountLine : "compté"

  Warehouse {
    uuid id PK
    uuid site_id FK
    string code
    string name
    uuid manager_id FK
    uuid floor_plan_id FK "position sur le plan"
    decimal x_m
    decimal y_m
    datetime deleted_at
  }
  Bin {
    uuid id PK
    uuid warehouse_id FK
    string aisle "allée"
    string rack "étagère"
    string level "niveau"
    string slot "case"
    string code "UK avec magasin, ex. A-03-02-04"
    bool is_active
  }
  ItemStock {
    uuid id PK
    uuid item_id FK
    uuid warehouse_id FK "UK avec article"
    uuid default_bin_id FK
    decimal qty_on_hand "physique"
    decimal qty_reserved
    decimal qty_available "colonne générée : physique moins réservé"
    decimal qty_on_order "DA approuvées (2A), BC ouverts (3)"
    decimal qty_in_repair "rotables en réparation"
    decimal average_cost "CUMP"
    string abc_class
    date last_movement_on
    date last_issue_on
    date last_counted_on
    int version
  }
  ReplenishmentPolicy {
    uuid id PK
    uuid item_stock_id FK "UK"
    decimal min_qty
    decimal max_qty
    decimal safety_stock
    decimal reorder_point
    decimal order_up_to "niveau de recomplètement (méthode calendaire)"
    int review_period_days
    decimal service_level "taux de service visé"
    string order_qty_rule "UP_TO_MAX, FIXED, EOQ"
    decimal fixed_order_qty
    decimal eoq
    string demand_model "NORMAL, POISSON"
    jsonb computed "consommation moyenne, écart-type, délai, z, valeurs proposées"
    datetime computed_at
    bool is_manual "valeurs forcées par l'utilisateur"
    uuid applied_by FK
    datetime applied_at
    date last_reviewed_on "méthode calendaire"
    datetime safety_alert_at "règle 10 : alerte émise"
  }
  LotStock {
    uuid id PK
    uuid lot_id FK
    uuid item_stock_id FK
    uuid bin_id FK
    decimal quantity
  }
  StockMovement {
    uuid id PK
    uuid item_stock_id FK
    string movement_type "RECEIPT, ISSUE, RETURN, TRANSFER_OUT, TRANSFER_IN, ADJUSTMENT, SCRAP, SENT_TO_REPAIR, RETURN_FROM_REPAIR, RETURN_TO_SUPPLIER"
    decimal quantity "signée, en unité de sortie"
    decimal unit_cost
    decimal total_cost
    decimal qty_after
    decimal average_cost_after
    uuid work_order_id FK
    uuid work_order_part_id FK
    uuid asset_id FK "équipement imputé"
    uuid cost_center_id FK "consommables"
    uuid lot_id FK
    uuid serial_unit_id FK
    uuid bin_id FK
    uuid receipt_line_id FK
    uuid stock_count_line_id FK
    uuid transfer_group_id "relie les deux mouvements d'un transfert"
    uuid reason_id FK "motif de rebut ou d'ajustement"
    text comment
    uuid performed_by_id FK
    datetime performed_at
  }
  Reservation {
    uuid id PK
    uuid item_stock_id FK
    uuid work_order_id FK
    uuid work_order_part_id FK
    decimal quantity
    date needed_on
    string source "WO_APPROVED, PM_KIT"
    string status "ACTIVE, CONSUMED, RELEASED"
  }
  StockoutEvent {
    uuid id PK
    uuid item_stock_id FK
    uuid work_order_id FK
    decimal requested_qty
    decimal available_qty
    datetime occurred_at
    datetime resolved_at
  }
  StockCount {
    uuid id PK
    uuid warehouse_id FK
    string code
    string mode "CYCLE, ANNUAL, ON_DEMAND"
    string status "DRAFT, IN_PROGRESS, COUNTED, VALIDATED, CANCELLED"
    date planned_on
    json selection
    datetime counted_at
    uuid validated_by_id FK
    datetime validated_at
    text comment
  }
  StockCountLine {
    uuid id PK
    uuid stock_count_id FK
    uuid item_stock_id FK
    uuid lot_id FK
    decimal expected_qty "figée à la saisie"
    decimal counted_qty
    decimal variance
    decimal variance_value
    uuid counted_by_id FK
    datetime counted_at
    uuid adjustment_id FK
  }
```

Notes :
- **Lot 8 (E36), tel que livré** : `Warehouse` (site, code unique dans l'organisation, responsable, magasin principal unique par site), `Bin` (code calculé `A-03-02-04`), `ItemStock` (physique, réservé, en commande — lot 9 —, CUMP à 4 décimales ; contraintes : jamais négatif), `Lot` (numéro unique par article, péremption), `LotStock` (par magasin, sans emplacement), `StockMovement` immuable (types : entrée, sortie, retour, transferts, ajustement, rebut ; `performed_at`, `performed_by`, contrainte de la règle 7), `Reservation` (une active par pièce d'OT), `StockoutEvent` ; `WorkOrderPart.warehouse`. Pas encore : `qty_in_repair`, `abc_class`, `last_counted_on`, `ReplenishmentPolicy`, `StockCount` (lots 11 et phase 3), `SerialUnit` (phase 3).
- **CUMP** à la réception : `(qté × CUMP + qté reçue × prix converti en devise de l'organisation) / (qté + qté reçue)`. Les sorties, retours, transferts et rebuts sont valorisés au CUMP du magasin source. Un rotable réparé revient au CUMP de l'article ; le coût de réparation va à la réparation (Q14).
- **Imputation obligatoire** (règle 7) : contrainte CHECK sur `ISSUE` → (`work_order_id` et `asset_id`) ou `cost_center_id`.
- **Réservations** : à l'état « Approuvé » de l'OT (`WO_APPROVED`) ou dès la génération pour un kit de gamme (`PM_KIT`) ; consommées à la sortie, libérées si l'OT est annulé ou clôturé sans sortie.
- **Rupture** : une sortie demandée qui ne peut pas être servie en totalité crée un `StockoutEvent`. C'est la base du taux de service.
- **Inventaire** (livré au lot 11.2, E41) : tournant selon la fréquence de comptage de chaque article (choisie, sinon proposée par la classification du lot 11.1), annuel complet ou à la demande ; les écarts sont validés par le responsable, qui déclenche les ajustements.
- **Réapprovisionnement** (D19) — calculs proposés, appliqués par l'utilisateur :
  - consommation moyenne journalière *d* et écart-type σ sur 12 mois glissants ; délai *L* = délai du fournisseur principal (`SupplierItem`), sinon délai total du tiers ;
  - **SS = z × σ × √L**, avec z selon le taux de service visé par criticité (défaut : vitale 99 % → z ≈ 2,33 ; importante 95 % → 1,65 ; standard 90 % → 1,28) ;
  - **point de commande = d × L + SS** ;
  - **faible rotation** (demande moyenne sur le délai ≤ 5 unités) : loi de Poisson, point de commande = plus petit *s* tel que P(D_L ≤ s) ≥ taux de service ;
  - **Wilson** en option : Q* = √(2DS/H), avec D la consommation annuelle, S le coût de passation et H le coût de possession annuel unitaire (paramètres de l'organisation) ;
  - **article stratégique** : stock de sécurité d'au moins 1, même sans consommation.

**Livré au lot 11.1 (E40).** `ItemScoring` (organisation, comparaisons par paires de Saaty des six critères `VALUE`, `CRITICALITY`, `ASSET_CRITICALITY`, `LEAD_TIME`, `SUPPLY_RISK`, `SUBSTITUTABILITY`, poids, ratio de cohérence) ; `ItemClassification` (un par article : valeurs des critères et consommation mensuelle des 12 mois en JSON, notes des critères, note pondérée, `importance` A / B / C, `xyz` X / Y / Z, `fsn` F / S / N, `segment` « A-X-F », `proposed_policy`, `proposed_count_days`, `reason`, `computed_at`) ; `Item` + `supply_policy` (`JUST_IN_TIME`, `CALENDAR`, `REORDER_POINT`, `ON_DEMAND`, vide = suivre la proposition), `supply_policy_confirmed_at`, `supply_policy_confirmed_by`, `count_frequency_days` (7 à 730, vide = proposée) ; permission `inventory.set_supply_policy`. La classification remplace la classe ABC par ligne de stock prévue ci-dessus : l'inventaire tournant (lot 11.2) suit la fréquence de chaque article.

**Livré au lot 11.2 (E41).** `ItemStock.last_counted_on` (date du dernier comptage validé) ; `StockCount` (magasin, code `INV-AAAA-NNNNN`, `mode` `CYCLE` / `ANNUAL` / `ON_DEMAND`, `status` `DRAFT` → `IN_PROGRESS` → `COUNTED` → `VALIDATED`, ou `CANCELLED` ; `planned_on`, `selection` (critères d'un inventaire à la demande : articles, familles — sous-familles comprises —, emplacements, classes d'importance, segments, FSN, combinés en « et »), `counted_at`, `validated_by`, `validated_at`, `comment` ; un seul annuel ouvert par magasin ; permission `validate_stockcount`) ; `StockCountLine` (ligne de stock et lot — une ligne par lot en stock pour un article suivi par lot —, `expected_qty` figée à la saisie du comptage, `counted_qty`, `variance`, `variance_value` au CUMP, `counted_by`, `counted_at`, `adjustment` → mouvement d'ajustement ; unique par inventaire, ligne de stock et lot). Une ligne de stock n'est jamais dans deux inventaires ouverts ; un tournant prend au plus 50 lignes, jamais comptées puis les plus en retard d'abord. Comptage à l'aveugle et à chaud (aucun blocage des mouvements) ; à la validation, chaque écart non nul devient un `ADJUSTMENT` au CUMP (un manque peut faire descendre le physique sous le réservé, jamais sous zéro, et peut porter sur un lot périmé), tout ou rien.

**Livré au lot 11.3 (E42).** `ReplenishmentPolicy` (une par ligne de stock) sans champ `method` : la méthode est la politique de l'article (lot 11.1 : `JUST_IN_TIME`, `CALENDAR`, `REORDER_POINT`, `ON_DEMAND`). Valeurs appliquées (`min_qty`, `max_qty`, `safety_stock`, `reorder_point`, `order_up_to`, `review_period_days`, `order_qty_rule` `EOQ` / `FIXED` / `UP_TO_MAX`, `fixed_order_qty`, `eoq`, `service_level`, `demand_model` `NORMAL` / `POISSON`), proposition `computed` (demande moyenne et écart-type sur 365 jours, délai et sa source, z, modèle, seuils proposés, explication en clair) et `computed_at` ; `is_manual`, `applied_by`, `applied_at` ; `last_reviewed_on` (méthode calendaire) ; `safety_alert_at` (alerte de la règle 10 émise, remise à zéro quand la ligne repasse au-dessus). Le recalcul ne touche jamais les valeurs appliquées. `PurchaseRequest.origin` + `CALENDAR`, `JUST_IN_TIME`, `ON_DEMAND` ; `EventType.SAFETY_STOCK`. Aucun modèle `Alert` : l'alerte de haute priorité est une notification.

## 14. Fournisseurs et achats (`purchasing`)

**Livré au lot 9 (E37).** `SupplierItem` (article, fournisseur, référence fournisseur, prix à 4 décimales et devise, unité d'achat, conditionnement, quantité minimale, délai, validité du prix, rang de préférence, active ; unique article + fournisseur ; un seul rang 1 actif par article) et `PriceHistory` (prix, devise, date d'effet, origine `MANUAL` / `QUOTE` / `PURCHASE_ORDER`, objet d'origine) ; `Contract` (site, tiers, référence, type `MAINTENANCE` / `SUBCONTRACTING` / `SERVICE` / `WARRANTY`, objet, début, échéance, montant TND, préavis en jours, machines couvertes, date de la dernière alerte) ; `PurchaseRequest` (organisation, site, code `DA-AAAA-NNNNN`, origine `MANUAL` / `WORK_ORDER` (`REORDER`, `SAFETY_STOCK` au lot 11), priorité `NORMAL` / `URGENT`, statut `DRAFT` → `SUBMITTED` → `APPROVED` ou `REJECTED` → `ORDERED`, et `CANCELLED` ; demandeur, OT, fournisseur souhaité, date souhaitée, total estimé TND, niveau en cours, justification) et `PurchaseRequestLine` (article ou désignation, quantité, unité, prix estimé TND, magasin de destination, pièce d'OT, ligne de BC) ; `ApprovalRule` (organisation, niveau, montant au-delà duquel il s'applique, rôle) et `PurchaseApproval` (DA, niveau, règle, approbateur, décision, date, commentaire) ; `PurchaseOrder` (organisation, site, code `BC-AAAA-NNNNN`, fournisseur, acheteur, contact, statut `DRAFT` / `SENT` / `CONFIRMED` / `PARTIALLY_RECEIVED` / `RECEIVED` / `CLOSED` / `CANCELLED`, dates de commande et d'envoi, livraison souhaitée, devise, taux de change à 6 décimales, incoterm, port, conditions de paiement, totaux HT et TVA, notes, motif d'annulation) et `PurchaseOrderLine` (article, condition d'achat, désignation, quantités commandée et reçue, prix unitaire dans la devise du BC, TVA, magasin ou OT de destination, date souhaitée). `ItemStock.qty_on_order` est tenu par `purchasing.services.on_order`. Les demandes de prix, l'évaluation, le suivi, les expéditions, les réceptions et les non-conformités décrits ci-dessous restent à faire (lot 10, phase 3).

**Livré au lot 10.1 (E38).** `PurchaseOrder` + `supplier_order_ref`, `confirmed_at` ; `PurchaseOrderLine` + `initial_promised_on`, `promised_on`, `expected_on`, `reschedule_count`, `tracking_status` (`AWAITING_CONFIRMATION`, `CONFIRMED`, `SHIPPED`, `AT_CUSTOMS`, `PARTIALLY_RECEIVED`, `RECEIVED`, `CANCELLED`), `reminder_count` (relances sans réponse), `last_reminder_at` ; `quantity_received` = quantité acceptée cumulée ; `OrderFollowUp` (journal : événement, canal, automatique, contact, ancienne et nouvelle date, commentaire, auteur, date) ; `Shipment` + `ShipmentLine` (transporteur et transitaire en texte, n° et lien de suivi, douane, arrivée prévue, statut) ; `Receipt` (`REC-AAAA-NNNNN`, BC, expédition, date, par qui, bon de livraison) + `ReceiptLine` (reçu, accepté, refusé, coût unitaire TND, lot, péremption, mouvement de stock lié) ; `NonConformity` (`NC-AAAA-NNNNN`, ligne de réception, BC, fournisseur, article, type, quantité, description, en stock ou non, statut `OPEN` / `CLAIMED` / `RETURNED` / `CLOSED`, réclamée, retournée, n° de retour, mouvement de retour, entrée par dérogation, résolution `CREDIT_NOTE` / `REPLACEMENT` / `ACCEPTED_WITH_DEROGATION`) ; `MovementType.RETURN_TO_SUPPLIER`. Retard, risque, date de besoin et prochaine relance se calculent à la lecture. L'évaluation et le classement des fournisseurs : lot 10.2.

**Livré au lot 10.2 (E39).** `SupplierScoring` (organisation, comparaisons par paires de Saaty, poids, ratio de cohérence) ; pas de table `SupplierEvaluation` : qualité des BC, indicateurs des fournisseurs, historique des commandes d'un article et classements se calculent à la lecture (`purchasing.services.quality`, `ahp`, `ranking`).

### 14.1 Conditions d'achat, évaluation, contrats

```mermaid
erDiagram
  Company ||--o{ SupplierItem : "conditions d'achat"
  Item ||--o{ SupplierItem : "fournisseurs"
  UnitOfMeasure ||--o{ SupplierItem : "unité d'achat"
  SupplierItem ||--o{ PriceHistory : "historique des prix"
  Company ||--o{ SupplierEvaluation : "évaluations"
  Company ||--o{ Contract : "contrats"
  Contract }o--o{ Asset : "couvre"

  SupplierItem {
    uuid id PK
    uuid item_id FK
    uuid supplier_id FK
    string supplier_reference
    decimal unit_price
    string currency
    uuid purchase_unit_id FK
    decimal pack_quantity "conditionnement"
    decimal min_order_qty
    int lead_time_days
    date price_valid_until
    smallint preference_rank "1 = fournisseur principal"
    bool is_active
  }
  PriceHistory {
    uuid id PK
    uuid supplier_item_id FK
    decimal unit_price
    string currency
    date effective_on
    string source "MANUAL, QUOTE, PURCHASE_ORDER"
    uuid source_object_id
  }
  SupplierEvaluation {
    uuid id PK
    uuid company_id FK
    date period_start
    date period_end
    decimal on_time_rate
    decimal conformity_rate
    decimal lead_time_deviation_days
    decimal price_compliance_rate
    decimal weighted_score
    smallint rank
    jsonb details "données du calcul"
    text comment
  }
  Contract {
    uuid id PK
    uuid site_id FK
    uuid company_id FK
    string code
    string contract_type "SUBCONTRACTING, MAINTENANCE, SERVICE, WARRANTY"
    string title
    date starts_on
    date ends_on
    decimal amount
    int notice_days "préavis d'alerte"
    uuid document_id FK
    datetime deleted_at
  }
```

### 14.2 DA, demandes de prix, commandes, réceptions

```mermaid
erDiagram
  PurchaseRequest ||--|{ PurchaseRequestLine : "lignes"
  Item |o--o{ PurchaseRequestLine : "article"
  WorkOrder |o--o{ PurchaseRequest : "origine"
  PurchaseRequest ||--o{ PurchaseApproval : "approbations"
  ApprovalRule ||--o{ PurchaseApproval : "niveau"
  Role ||--o{ ApprovalRule : "approbateur"
  Rfq ||--|{ RfqLine : "lignes"
  Rfq ||--o{ RfqSupplier : "fournisseurs consultés"
  Rfq ||--o{ Quote : "offres"
  Quote ||--|{ QuoteLine : "lignes"
  RfqLine ||--o{ QuoteLine : "prix proposés"
  PurchaseRequestLine }o--o| RfqLine : "consultée via"
  Quote |o--o{ PurchaseOrder : "offre retenue"
  Company ||--o{ PurchaseOrder : "fournisseur"
  PurchaseOrder ||--|{ PurchaseOrderLine : "lignes"
  PurchaseRequestLine }o--o| PurchaseOrderLine : "commandée via"
  PurchaseOrder ||--o{ Receipt : "réceptions"
  Receipt ||--|{ ReceiptLine : "lignes"
  PurchaseOrderLine ||--o{ ReceiptLine : "reçue par"
  ReceiptLine ||--o{ NonConformity : "non-conformités"
  ReceiptLine |o--o| StockMovement : "entrée en stock"

  PurchaseRequest {
    uuid id PK
    uuid site_id FK
    string code UK "DA-2026-00001"
    string origin "MANUAL, REORDER, SAFETY_STOCK, WORK_ORDER"
    string priority "NORMAL, URGENT"
    string status "DRAFT, SUBMITTED, APPROVED, REJECTED, ORDERED, CANCELLED"
    uuid requested_by_id FK
    uuid work_order_id FK
    uuid preferred_supplier_id FK
    date needed_by
    decimal estimated_total
    smallint current_approval_level
    text justification
    datetime deleted_at
  }
  PurchaseRequestLine {
    uuid id PK
    uuid purchase_request_id FK
    uuid item_id FK "vide = hors stock"
    string description
    decimal quantity
    uuid unit_id FK
    decimal estimated_unit_price
    uuid warehouse_id FK "destination"
    uuid work_order_part_id FK
  }
  ApprovalRule {
    uuid id PK
    uuid organisation_id FK
    smallint level
    decimal min_amount
    decimal max_amount
    uuid approver_role_id FK
  }
  PurchaseApproval {
    uuid id PK
    uuid purchase_request_id FK
    uuid rule_id FK
    smallint level
    uuid approver_id FK
    string decision "APPROVED, REJECTED"
    datetime decided_at
    text comment
  }
  Rfq {
    uuid id PK
    uuid site_id FK
    string code UK "DP-2026-00001"
    string status "DRAFT, SENT, CLOSED, CANCELLED"
    date response_due_on
    uuid buyer_id FK
    text notes
  }
  RfqLine {
    uuid id PK
    uuid rfq_id FK
    uuid item_id FK
    string description
    decimal quantity
    uuid unit_id FK
    uuid purchase_request_line_id FK
  }
  RfqSupplier {
    uuid id PK
    uuid rfq_id FK
    uuid company_id FK
    uuid contact_id FK
    datetime sent_at
    string status "INVITED, RESPONDED, DECLINED"
  }
  Quote {
    uuid id PK
    uuid rfq_id FK
    uuid company_id FK
    date received_on
    date valid_until
    string currency
    string incoterm
    string payment_terms
    decimal shipping_fee
    int lead_time_days
    string status "RECEIVED, SELECTED, REJECTED"
    uuid document_id FK
  }
  QuoteLine {
    uuid id PK
    uuid quote_id FK
    uuid rfq_line_id FK
    uuid offered_item_id FK "équivalent proposé, facultatif"
    decimal quantity
    decimal unit_price
    int lead_time_days
    text comment
  }
  PurchaseOrder {
    uuid id PK
    uuid site_id FK
    string code UK "BC-2026-00001"
    uuid supplier_id FK
    uuid quote_id FK
    uuid buyer_id FK
    uuid supplier_contact_id FK "destinataire des envois et relances"
    string status "DRAFT, SENT, CONFIRMED, PARTIALLY_RECEIVED, RECEIVED, CLOSED, CANCELLED"
    date ordered_on
    datetime sent_at
    string supplier_order_ref "n° d'accusé de réception du fournisseur"
    datetime confirmed_at
    date requested_delivery_on "date de livraison souhaitée"
    string currency
    decimal exchange_rate "vers la devise de l'organisation"
    string incoterm
    decimal shipping_fee
    decimal total_excl_tax
    decimal total_tax
    text payment_terms
    datetime deleted_at
  }
  PurchaseOrderLine {
    uuid id PK
    uuid purchase_order_id FK
    uuid item_id FK
    uuid supplier_item_id FK
    string description
    decimal quantity_ordered
    decimal quantity_received
    decimal unit_price
    decimal vat_rate
    uuid warehouse_id FK
    uuid work_order_id FK "imputation directe d'un achat hors stock"
    uuid component_repair_id FK "réparation externe d'un rotable"
    date requested_on "date souhaitée"
    date initial_promised_on "première date promise : base de la ponctualité"
    date promised_on "date promise actuelle"
    date expected_on "arrivée prévue, mise à jour par les expéditions"
    smallint reschedule_count "nombre de reports"
    string tracking_status "AWAITING_CONFIRMATION, CONFIRMED, SHIPPED, AT_CUSTOMS, PARTIALLY_RECEIVED, RECEIVED, CANCELLED"
    bool is_at_risk "arrivée prévue après la date de besoin"
    smallint reminder_count
    datetime last_reminder_at
    date next_reminder_on
  }
  Receipt {
    uuid id PK
    uuid purchase_order_id FK
    uuid shipment_id FK "expédition réceptionnée, facultatif"
    string code
    datetime received_at
    uuid received_by_id FK
    string delivery_note_ref "n° de bon de livraison"
  }
  ReceiptLine {
    uuid id PK
    uuid receipt_id FK
    uuid purchase_order_line_id FK
    decimal quantity_received
    decimal quantity_accepted
    decimal quantity_rejected
    string conformity "CONFORM, NON_CONFORM"
    string lot_number
    date expiry_date
    jsonb serial_numbers
    uuid bin_id FK
  }
  NonConformity {
    uuid id PK
    uuid receipt_line_id FK
    string code
    string nc_type "QUANTITY, QUALITY, WRONG_ITEM, DAMAGED, DOCUMENTATION"
    decimal quantity
    text description
    string status "OPEN, CLAIMED, RETURNED, RESOLVED, CLOSED"
    datetime claimed_at
    string resolution "CREDIT_NOTE, REPLACEMENT, ACCEPTED_WITH_DEROGATION"
    uuid return_movement_id FK
  }
```

Notes :
- **Fournisseur bloqué** : impossible de lui envoyer une demande de prix ou un BC. **Fournisseur principal** = `SupplierItem` de rang 1 ; c'est lui qui reçoit la DA urgente de la règle 10.
- **Historique des prix** : une ligne à chaque changement de prix (saisie, offre retenue, BC envoyé), affichée en courbe.
- **Comparaison des offres** : tableau lignes × fournisseurs (prix converti, délai, conditions, frais de port, équivalent proposé) ; l'offre retenue crée le BC et met à jour `SupplierItem` et `PriceHistory`.
- **Livré au lot 21 (E76)** : `Rfq` (organisation, site, code, statut `DRAFT` / `SENT` / `CLOSED` / `CANCELLED`, acheteur, date limite de réponse, envoyée le, close le, notes, motif d'annulation) ; `RfqLine` (rang, article ou désignation, quantité, unité, date souhaitée, `request_lines` : **plusieurs-à-plusieurs** vers `PurchaseRequestLine`, au lieu d'une clé sur la ligne de DA, pour garder l'historique des consultations) ; `RfqSupplier` (contact, statut `INVITED` / `RESPONDED` / `DECLINED`, envoyée le, dernier envoi, relances, motif du déclin) ; `Quote` (rattachée au fournisseur consulté — une par fournisseur —, référence, reçue le, validité, devise, **taux de change**, incoterm, paiement, port, délai, statut `RECEIVED` / `SELECTED` / `REJECTED` ; pas de `document_id` : l'offre du fournisseur se joint à la demande) ; `QuoteLine` (équivalent proposé, quantité, prix, délai, commentaire, **retenue** : une seule par ligne de demande) ; `PurchaseOrder.quote`. Choix par ligne : un BC brouillon par « Retenir » pour les lignes issues de DA ; une ligne directe ne met à jour que la condition d'achat.
- **Relances et suivi** : voir § 14.3. Un OT « en attente de pièces » affiche la date promise, l'arrivée prévue et le retard éventuel des lignes de BC qui le concernent.
- **Réception** : seule la quantité acceptée entre en stock. Une quantité refusée crée une `NonConformity` (réclamation) ; un retour après coup crée un mouvement `RETURN_TO_SUPPLIER`.
- **Évaluation automatique** (mensuelle) : livraison à l'heure (reçu au plus tard à la **première** date promise, pour qu'un report ne masque pas un retard), conformité (quantité acceptée / reçue), écart de délai (réel − annoncé), respect des prix (prix du BC = prix convenu). Note pondérée (poids dans les paramètres de l'organisation) et classement.

### 14.3 Suivi des commandes

Le suivi se fait **par ligne de BC** : une même commande peut avoir des lignes confirmées, expédiées, reçues ou en retard. Il s'affiche dans l'onglet « Suivi des commandes » de la fiche fournisseur, et pour tous les fournisseurs dans le module Achats.

```mermaid
erDiagram
  PurchaseOrder ||--o{ PurchaseOrderLine : "lignes"
  PurchaseOrder ||--o{ Shipment : "expéditions"
  Shipment ||--|{ ShipmentLine : "lignes expédiées"
  PurchaseOrderLine ||--o{ ShipmentLine : "expédiée par"
  Company |o--o{ Shipment : "transporteur, transitaire"
  Shipment |o--o{ Receipt : "réceptionnée par"
  PurchaseOrder ||--o{ OrderFollowUp : "journal de suivi"
  PurchaseOrderLine |o--o{ OrderFollowUp : "ligne concernée"
  CompanyContact |o--o{ OrderFollowUp : "contact"

  Shipment {
    uuid id PK
    uuid purchase_order_id FK
    string supplier_shipment_ref "n° d'expédition ou de bon de livraison"
    date shipped_on
    string transport_mode "ROAD, SEA, AIR, EXPRESS, SUPPLIER_DELIVERY"
    uuid carrier_id FK "Company de type CARRIER, facultatif"
    string carrier_name
    string tracking_number
    string tracking_url "lien vers le suivi du transporteur"
    uuid forwarder_id FK "Company de type FORWARDER (import)"
    string customs_ref "n° de déclaration en douane"
    string customs_status "NOT_REQUIRED, PENDING, CLEARED, HELD"
    date eta "arrivée prévue"
    date arrived_on
    string status "ANNOUNCED, IN_TRANSIT, AT_CUSTOMS, DELIVERED, CANCELLED"
  }
  ShipmentLine {
    uuid id PK
    uuid shipment_id FK
    uuid purchase_order_line_id FK
    decimal quantity
  }
  OrderFollowUp {
    uuid id PK
    uuid purchase_order_id FK
    uuid purchase_order_line_id FK "vide = toute la commande"
    string event_type "SENT, CONFIRMATION_REQUESTED, CONFIRMED, REMINDER, DATE_CHANGED, SHIPPED, CUSTOMS_UPDATE, DELIVERED, ESCALATED, NOTE"
    string channel "EMAIL, PHONE, VISIT, OTHER"
    bool is_automatic
    uuid contact_id FK
    date old_date
    date new_date
    text comment
    uuid author_id FK
    datetime occurred_at
  }
```

Notes :
- **Statut de suivi d'une ligne**, recalculé à chaque événement : *en attente de confirmation* (BC envoyé sans accusé de réception) → *confirmée* (date promise reçue) → *expédiée* → *en douane* (import) → *reçue partiellement* → *reçue*. Le **retard** se calcule (aujourd'hui ou date de réception − date promise) ; il n'est pas stocké.
- **Accusé de réception** : l'acheteur enregistre le n° de confirmation du fournisseur et la date promise de chaque ligne. La première date promise est conservée dans `initial_promised_on`.
- **Report de date** : changer `promised_on` exige un motif. Il incrémente `reschedule_count`, écrit un `OrderFollowUp` `DATE_CHANGED` (ancienne et nouvelle date) et notifie l'acheteur ainsi que les responsables des OT qui attendent la pièce.
- **Ligne à risque** : arrivée prévue (`expected_on`) postérieure à la date de besoin (DA ou début prévu de l'OT lié). La ligne apparaît en tête du suivi, même si elle n'est pas encore en retard.
- **Relances automatiques** (paramètres de l'organisation, modifiables par fournisseur dans `reminder_policy`) :
  - demande de confirmation si aucun accusé de réception 2 jours ouvrés après l'envoi ;
  - rappel 3 jours avant la date promise ;
  - relance le jour de la date promise, puis tous les 2 jours ouvrés tant que la ligne n'est pas reçue ;
  - escalade au responsable de l'acheteur après 3 relances sans réponse.

  Chaque relance part par e-mail au contact du BC, avec l'acheteur en copie, et s'inscrit dans le journal (`is_automatic`). Les appels et les échanges manuels s'y ajoutent à la main.
- **Expéditions** : un fournisseur peut livrer en plusieurs fois ; chaque `Shipment` porte transporteur, n° de suivi, lien de suivi, transitaire et douane pour l'import, et date d'arrivée prévue. La réception peut partir d'une expédition annoncée (quantités pré-remplies). Pas d'interrogation automatique des transporteurs : le lien de suivi suffit dans un premier temps.
- **Indicateurs de l'onglet** (12 mois glissants) : commandes ouvertes (nombre et montant), lignes en retard et à risque, retard moyen, taux de livraison à l'heure, taux de confirmation sous 2 jours, nombre moyen de reports par ligne, délai réel moyen par rapport au délai annoncé, non-conformités ouvertes.
- **Source unique** (SPEC 11.8, règle 11) : article `VITAL` avec un seul `SupplierItem` actif d'un fournisseur non bloqué.

## 15. Fiabilité (`reliability`) — phase 3 (Weibull en phase 4)

```mermaid
erDiagram
  Asset |o--o{ Fmea : "AMDEC de la machine ou du composant"
  AssetClass |o--o{ Fmea : "AMDEC générique d'un type"
  FmeaRatingGrid ||--o{ Fmea : "grille"
  Fmea ||--|{ FmeaLine : "lignes"
  FailureCode |o--o{ FmeaLine : "mode de défaillance"
  FmeaLine }o--o| PMPlan : "convertie en"
  Asset |o--o{ WeibullAnalysis : "analysé"
  AssetClass |o--o{ WeibullAnalysis : "analysée"

  FmeaRatingGrid {
    uuid id PK
    uuid organisation_id FK
    string name
    jsonb severity_scale "niveaux et descriptions de G"
    jsonb occurrence_scale "niveaux et descriptions de F"
    jsonb detection_scale "niveaux et descriptions de D"
    int acceptable_threshold
    int critical_threshold
  }
  Fmea {
    uuid id PK
    uuid site_id FK
    uuid asset_id FK "ou asset_class_id"
    uuid asset_class_id FK
    string code
    string title
    int revision
    uuid grid_id FK
    string status "DRAFT, VALIDATED, ARCHIVED"
    date analysed_on
    text team
    datetime deleted_at
  }
  FmeaLine {
    uuid id PK
    uuid fmea_id FK
    int sequence
    text function
    uuid failure_mode_id FK "FailureCode de niveau PROBLEM"
    text failure_mode
    text effect
    text cause
    text detection_means
    smallint severity "G"
    smallint occurrence "F"
    smallint detection "D"
    int criticality "C = G × F × D"
    text recommended_action
    uuid action_owner_id FK
    date action_due_on
    string action_status "TODO, IN_PROGRESS, DONE"
    uuid pm_plan_id FK
    smallint severity_after
    smallint occurrence_after
    smallint detection_after
    int criticality_after
  }
  WeibullAnalysis {
    uuid id PK
    uuid asset_id FK
    uuid asset_class_id FK
    date period_start
    date period_end
    int sample_size
    decimal beta
    decimal eta_hours
    decimal r_squared
    string method "MLE, RANK_REGRESSION"
    decimal target_reliability
    decimal recommended_interval_hours
    datetime computed_at
  }
```

Notes :
- Les **modes de défaillance d'un composant** (B2) = lignes des AMDEC de ce composant et de l'AMDEC générique de son type.
- **MTBF par type de composant** : temps de fonctionnement cumulé des composants de ce type (somme des `MountingHistory.usage`) ÷ nombre de défaillances dont le `failed_component_id` est de ce type.
- Un intervalle préventif n'est recommandé que si β > 1 (usure) ; sinon l'écran oriente vers le conditionnel.
- **Livré au lot 22 (E77)** : `FmeaGrid` est **unique par organisation** (pas de `grid_id` sur `Fmea`) ; `Fmea` porte aussi `organisation`, `notes`, `validated_at`, `validated_by` ; `site` est vide pour une AMDEC générique d'un type ; contraintes : une seule cible, au plus un brouillon et une validée par cible, code + révision unique ; `FmeaLine.action_owner` = fiche du personnel (`people.Employee`). MTBF par type de composant : temps de fonctionnement des machines portant les composants du type (et non Σ `MountingHistory.usage`). `WeibullAnalysis` : phase 4.
- **Livré au lot 29.2 (E85)** : `WeibullAnalysis` + `organisation`, `site` (obligatoire : une analyse de type porte sur les machines du type d'un site), `observed_from`, `failure_count` (temps complets), `suspension_count`, `interval_days`, `interpretation` (`INFANT`, `RANDOM`, `WEAR_OUT`), `mtbf_hours`, `observed_mtbf_hours`, `data` (points du graphique, temps, machines, « peu de données »), `created_by` ; une seule cible (machine **ou** type, contrainte) ; `sample_size` remplacé par les deux nombres ; β, η, R² et intervalles en flottants.

## 16. Surveillance et prédictif (`monitoring`) — phase 4

```mermaid
erDiagram
  Asset ||--o{ MeasurementPoint : "surveillé par"
  MeasurementPoint ||--o{ Measurement : "série"
  Measurement |o--o| Alert : "déclenche"
  JobPlan |o--o{ MeasurementPoint : "gamme en cas d'alarme"
  Asset ||--o{ AssetHealthSnapshot : "santé"
  MeasurementPoint ||--o{ MlModel : "entraîné sur"
  MlModel ||--o{ Prediction : "produit"
  Asset ||--o{ Prediction : "concerne"
  MachineTemplate ||--o{ TemplateMeasurementPoint : "points du modèle"

  MeasurementPoint {
    uuid id PK
    uuid asset_id FK
    string code
    string name
    uuid measure_type_id FK "LookupValue : température, vibration, pression, courant"
    uuid unit_id FK
    decimal warning_low
    decimal warning_high
    decimal alarm_low
    decimal alarm_high
    string alarm_action "NONE, CREATE_WR, CREATE_WO"
    uuid job_plan_id FK
    string external_tag "identifiant du capteur"
    decimal last_value
    string last_status "NORMAL, WARNING, ALARM"
    datetime last_measured_at
    datetime deleted_at
  }
  Measurement {
    bigint id PK
    uuid point_id FK
    decimal value
    datetime measured_at "UK avec point ; index BRIN"
    string source "MANUAL, CSV, API, MQTT"
    string status "NORMAL, WARNING, ALARM"
  }
  AssetHealthSnapshot {
    uuid id PK
    uuid asset_id FK
    datetime computed_at
    smallint score "0 à 100"
    jsonb components "âge, mesures, pannes récentes, backlog"
    string method_version
  }
  MlModel {
    uuid id PK
    uuid point_id FK
    uuid asset_id FK
    string model_type "ISOLATION_FOREST, RUL"
    int version
    string artifact_path
    jsonb features
    jsonb metrics
    datetime trained_at
    bool is_active
  }
  Prediction {
    uuid id PK
    uuid model_id FK
    uuid asset_id FK
    datetime computed_at
    decimal anomaly_score
    bool is_anomaly
    decimal rul_days
    decimal rul_low
    decimal rul_high
  }
```

Note : les dépassements de seuil produisent des `Alert` (`MEASUREMENT_THRESHOLD`, § 4.2) ; la clé anti-doublon empêche une rafale de DI tant que l'alerte reste ouverte.

**Livré au lot 27 (E82)** : `MeasurementPoint` (+ `organisation`, `site`, `is_active`, sans `job_plan_id` : l'OT sur alarme passe par un plan préventif « Condition », `PMTrigger.measurement_point` + `condition_level`), `alarm_action` = `ALERT` ou `ALERT_AND_WR` ; `Measurement` (+ `recorded_by`, `created_at` ; source `MANUAL`, `ROUND`, `CSV`, `API`) ; alertes dans **`MeasurementAlert`** (app `monitoring`, et non `core.Alert`) : niveau, statut (ouverte, acquittée, close), valeurs au déclenchement, la plus forte et la dernière, passage en alarme, retour à la normale, DI créée ou note, acquittement et clôture ; une seule non close par point ; `TemplateMeasurementPoint` (seuils, action). `MlModel`, `Prediction` : lot 29.

**Livré au lot 29.1 (E85)** : `MlModel` **par point de mesure et par type** (unique `point` + `model_type`, `ISOLATION_FOREST` ou `RUL`) + `organisation`, `params` ; `artifact_path` vide (modèle ré-entraîné à chaque passage) ; `metrics` : état, début de l'épisode d'anomalie, jours anormaux récents, seuil, période d'entraînement (anomalies) ; état, modèle de tendance, R², seuil (durée de vie). `Prediction` + `point`, `day`, `value_mean`, `details` (état, seuil, modèle, R², projection) ; **unique par modèle et jour** (les 60 jours notés sont réécrits à chaque passage) ; `anomaly_score`, `rul_days`, `rul_low`, `rul_high` en flottants (`rul_high` vide = au-delà d'un an).

**Livré au lot 28 (E83)** : `AssetHealthSnapshot` dans l'app `monitoring` : identifiant entier, `asset` (la machine racine ; ses composants comptent pour elle), **`day`** (jour du fuseau de l'organisation, **unique avec la machine** : un seul instantané par jour, réécrit si la tâche repasse), `score` (0 à 100), `components` (les quatre composantes — mesures, pannes, backlog, usure — avec leur note et leur détail, les plafonds appliqués et les poids retenus), `method_version` (« 1 »), `computed_at`. Le score courant n'est pas stocké : il est **calculé à la demande** par lot de machines ; les instantanés (tâche de nuit à 4 h 10, historique reconstitué du jeu) servent à la tendance.

## 17. Pilotage (`analytics`)

```mermaid
erDiagram
  Site ||--o{ KpiSnapshot : "mesuré"
  Asset |o--o{ KpiSnapshot : "mesuré"
  User ||--o{ DashboardLayout : "personnalise"
  User ||--o{ DashboardView : "vues nommées (E43)"
  Role |o--o{ DashboardLayout : "modèle par défaut"
  User ||--o{ ReportExport : "demande"

  KpiSnapshot {
    uuid id PK
    uuid site_id FK
    uuid asset_id FK "vide = site entier"
    date period "premier jour du mois"
    string kpi_code "MTBF, MTTR, AVAILABILITY, PM_COMPLIANCE, SERVICE_LEVEL"
    decimal value
    jsonb details "numérateur, dénominateur"
  }
  DashboardLayout {
    uuid id PK
    uuid user_id FK "vide = modèle du rôle"
    uuid role_id FK
    jsonb widgets "code, position, taille, filtres"
  }
  ReportExport {
    uuid id PK
    uuid user_id FK
    string report_code
    jsonb params
    string format "PDF, XLSX"
    string status "PENDING, DONE, FAILED"
    string file
    datetime expires_at
  }
```

**Livré au lot 25 (E80)** : `ReportExport` (app `core`) + `organisation`, `error`, `filename`, `finished_at`, statut `RUNNING` et `EXPIRED`, `file_format` (`PDF`, `XLSX`) ; fichier effacé à l'expiration (7 jours).

**Lot 7.2 (E35)** : `DashboardLayout` livré avec `user` (unique) et `widgets` (liste ordonnée `{code, visible}`), sans `role_id` (modèles par rôle dans le code) ; `KpiSnapshot` et `ReportExport` restent en phase 3.

## 18. Définitions des KPI

Valeurs par défaut, paramétrables (phase 3). **Phase 1 (E34)** : définitions fixes, calculées à la demande par `analytics.services` ; défaillance sur une machine ou un composant non réformés, datée par le début de son arrêt ; heures par an à défaut : postes par jour × 1 760 h, sinon 1 760 h ; disponibilité = fonctionnement ÷ (fonctionnement + arrêts des défaillances) ; un OT compte dans le mois de sa fin réelle, annulés compris, brouillons exclus.

| Indicateur | Formule | Définition retenue |
|---|---|---|
| Défaillance | — | OT de catégorie `CORRECTIVE`, clôturé, avec codes de défaillance, sur l'actif (ou ses descendants pour un agrégat). |
| Temps de fonctionnement | — | `annual_operating_hours` de la machine ramenées à la période, moins les arrêts ; si la machine a un compteur d'heures de marche, différence des relevés. |
| MTBF | Temps de fonctionnement ÷ nombre de défaillances | Aussi par type de composant (§ 15). |
| MTTR | Σ durées d'arrêt des défaillances ÷ nombre de défaillances | Durée = `downtime_end − downtime_start`. |
| Disponibilité | MTBF ÷ (MTBF + MTTR) | |
| Pertes de production | Σ durée d'arrêt × `downtime_cost_per_hour` | Par machine, ligne, site et mois. |
| Part du préventif | Heures préventives ÷ (heures préventives + correctives) | Heures réelles ; variante en nombre d'OT. |
| Taux de réalisation des PM | OT PM clôturés dans la tolérance ÷ OT PM échus | Tolérance par défaut : 10 % de la périodicité. |

**Livré au lot 25 (E80)** : part du préventif, réalisation des PM (tolérance de 10 % de la plus courte périodicité calendaire, et au moins la semaine d'échéance ; plan à compteur : la semaine d'échéance), backlog en semaines, valeur, rotation et taux de service (en lignes ; « servies immédiatement » = sans rupture antérieure sur le même article, magasin et OT) calculés selon ce tableau ; définitions non paramétrables dans ce lot.

| Backlog en semaines | Σ heures prévues restantes des OT approuvés non terminés ÷ capacité hebdomadaire | Capacité : § 10. |
| Coût par équipement | Σ (MO + pièces + sous-traitance) par mois | Cumulé sur les descendants (règle 3). |
| Coût / valeur de remplacement | Σ coûts sur 12 mois glissants ÷ `replacement_value` | |
| Délai de prise en charge des DI | Moyenne de `triaged_at − requested_at` | Heures calendaires. |
| Valeur du stock | Σ `qty_on_hand × average_cost` | Par famille, magasin et machine (Q15). |
| Rotation du stock | Valeur des sorties sur 12 mois ÷ valeur moyenne du stock | |
| Taux de service | Sorties servies immédiatement ÷ sorties demandées | Demandées = servies + `StockoutEvent`. |
| Taux d'occupation (équipe) | Heures pointées sur OT ÷ heures disponibles | Disponibles = capacité calculée. |
| Temps réel / prévu | Σ heures réelles ÷ Σ heures prévues | Par équipe, type d'OT, gamme. |
| Indicateurs fournisseurs | Livraison à l'heure, conformité, écart de délai, respect des prix | § 14.2. La ponctualité se mesure par rapport à la **première** date promise. |
| Retard moyen de livraison | Moyenne de (date de réception − première date promise) des lignes livrées en retard | Par fournisseur, 12 mois glissants (§ 14.3). |
| Taux de confirmation | BC confirmés sous 2 jours ouvrés ÷ BC envoyés | Délai paramétrable. |
| Reports de date | Nombre moyen de `DATE_CHANGED` par ligne de BC | |

## 19. Règles métier : où et comment

Numérotation de [SPEC.md](../SPEC.md) (règles 1 à 18). Les règles 19 et suivantes viennent du texte des modules de SPEC.md ou de décisions de conception. Chaque règle a ses propres tests, nommés `test_rule_NN_…`.

| Règle | Où | Mise en œuvre |
|---|---|---|
| **1** — clôture d'un correctif | `work.workflow`, garde de l'état `CLOSED` | 4 codes cohérents (chaque code enfant du précédent), au moins une `TimeEntry`, arrêt complet si `production_stopped`, rapport et signature. Sinon : erreur 400 qui liste ce qui manque. |
| **2** — DI urgente avec arrêt | `work.services.requests` ; garde `CLOSED` | La machine passe `BROKEN_DOWN` ; elle revient `IN_SERVICE` à la clôture seulement si aucun autre OT ouvert ne la déclare à l'arrêt. L'arrêt de l'OT clôturé alimente MTBF, MTTR et disponibilité. |
| **3** — remontée des coûts | `analytics.services.costs` (E34) | Agrégat par préfixe de chemin : composant (seul ou avec ses sous-composants), machine (avec ses composants), emplacement (machines installées dessous et OT posés dessous ; « ligne » = emplacement de type Ligne, sinon « Hors ligne »), site ; perte de production à part. |
| **4** — paramètre critique | `assets.services.parameters` | Motif obligatoire ; `PENDING_APPROVAL` ; valeur appliquée à l'approbation ; historisée. |
| **5** — pose et dépose | `work.services.components.replace_component` | Une transaction : dépose (`MountingHistory.removed_at`, motif, usage), état de l'ancienne unité (déposée, en réparation ou au rebut), sortie de stock de la nouvelle (`ISSUE` imputée à l'OT et à la machine), pose (nouvelle `MountingHistory`, `installed_on`), mise à jour de l'arbre. **Lot 12.1 (E44), non sérialisés** : OT en cours, composant de l'arbre de l'OT ; la sortie passe par la pièce d'OT (réservation consommée, CUMP) ; refus sans trace si le stock ne sert pas toute la quantité ; article non stocké déclaré au coût de référence ; pas d'état d'unité (phase 3). |
| **6** — déplacement d'une machine | `assets.services.movements` | Changement d'emplacement → `AssetMovement` ; changement de position sur le plan → nouvelle `AssetPosition` (l'ancienne est close). Les deux dans la même transaction si les deux changent. |
| **7** — imputation des sorties | `inventory.services` + CHECK en base | Pas de sortie sans (OT et machine) ou centre de coût. |
| **8** — pièce consommée | `inventory.services.issue_to_work_order` | Une transaction : mouvement `ISSUE` → solde décrémenté (verrou de ligne) → réservation consommée → coût au CUMP sur `WorkOrderPart`, puis `WorkOrder.parts_cost` ; coût de la machine = agrégat de ses OT. |
| **9** — DA automatique | `purchasing.services.auto_requests.check` (`on_commit` après chaque mouvement ou réservation, E42) | Article en point de commande : disponible + en commande < point de commande appliqué, et aucune DA en brouillon, soumise ou approuvée pour l'article et le magasin ni quantité en commande → DA `REORDER` **en brouillon** (choix de l'utilisateur), quantité Wilson (sinon fixe, sinon jusqu'au max), au moins le minimum du fournisseur principal. Verrou de la ligne de stock. Les autres politiques : `calendar_review` et `just_in_time` (tâche quotidienne), `on_demand` (pièce d'OT). |
| **10** — pièce vitale sous le stock de sécurité | `purchasing.services.auto_requests.check` (`on_commit`, E42) | Notification `SAFETY_STOCK` « URGENT — … » aux magasiniers, acheteurs et responsables maintenance du site, une fois par passage sous le seuil (`safety_alert_at`) ; DA `SAFETY_STOCK` `URGENT` en brouillon vers le fournisseur principal, sauf DA urgente déjà ouverte. |
| **11** — source unique | `purchasing.selectors.supply_risks` (E42) | Page « Risques d'approvisionnement » : pièces vitales avec un seul fournisseur actif non bloqué, pièces vitales sans fournisseur agréé, délais du fournisseur principal > 60 jours ; calculée à la lecture. |
| **12** — réforme d'une machine | `assets.services.decommission` → `inventory.services.flag_orphan_items` | Articles dont toutes les nomenclatures actives sont sur cette machine → `TO_REVIEW`. |
| **13** — habilitation absente ou expirée | `work.services.requirements.check_assignment` appelé par `labor.save_assignment` (lot 14.2) ; liste des candidats au lot 17 | Habilitations exigées valides à la date du créneau, compétences au niveau minimum, formation « Autorisé » sur la machine si exigée. Mode `BLOCK` (défaut) : affectation refusée sauf forçage motivé d'un planificateur (`OVERRIDDEN`). Mode `WARN` : acceptée avec avertissement (`WARNING`). Manques, résultat, motif et auteur gardés sur l'affectation. |
| **14** — externe sans accueil sécurité valide | `people.services.assignment_checks` | Affectation toujours refusée. |
| **15** — absence déclarée | `people.services.absences.save_absence` → écouteur `work.services.reassign.flag_assignments` (dans la transaction, lot 13.1) | Capacité calculée à la lecture ; affectations planifiées de la période (OT non terminé) marquées `to_reassign` et notifiées aux planificateurs du site ; marque effacée quand l'absence disparaît ou que l'affectation change. |
| **16** — DI urgente hors heures | `work.services.requests.alert_on_call` (à la création, lot 13.2) | « Hors heures ouvrées » = personne de la maintenance en poste sur le site (`availability.on_shift`, choix du 2026-11-16) : sinon la personne d'astreinte en cours est notifiée ; quelqu'un en poste → les chefs des équipes en poste ; ni l'un ni l'autre → les responsables du site. La DI retient le mode, la personne et le téléphone. |
| **17** — personne avec historique | `people.services.employees` | Suppression refusée ; désactivation, puis anonymisation sur demande. |
| **18** — droits, sites, données personnelles | `core.api.base` (`SiteScopedViewSet`, `HasSitePermission`) + `people.api.sensitive` | Filtrage par site sur chaque requête ; données sensibles par endpoints dédiés, chaque accès écrit une `PersonalDataAccessLog`. Test paramétré sur tous les endpoints de liste. |
| **19** — fin de vie d'un composant (SPEC 3.4) | `assets.services.usage` | À `life_alert_pct` % de la durée de vie → `Alert` `COMPONENT_LIFE`. |
| **20** — formation validée (SPEC 9.6) | `people.services.trainings` | Met à jour la compétence ou crée l'habilitation. |
| **21** — forçage d'affectation (SPEC 9.9) | `work.services.assignments` | Motif obligatoire, auteur et date enregistrés ; visible dans l'historique de l'OT. |
| **22** — suivi des commandes (D27) | `purchasing.services.order_tracking` | Report de date : motif obligatoire, journalisé, notification de l'acheteur et des responsables des OT en attente. Statut de suivi recalculé à chaque confirmation, expédition et réception. Relances automatiques idempotentes (une seule par ligne et par jour). |

## 20. Index et contraintes principaux

| Table | Index / contrainte |
|---|---|
| `WorkOrder` | `(site_id, base_state, priority)` ; `(asset_id, actual_end)` ; `(lead_employee_id, planned_start)` ; unicité partielle `(pm_plan_id, pm_due_date)` ; trigramme sur `code`, `title` ; CHECK `asset_id OR location_id`, `priority BETWEEN 1 AND 5`, `downtime_end >= downtime_start`. |
| `Asset`, `Location` | Unicité partielle `(site_id, code)` ; `path` (`text_pattern_ops`) ; `(site_id, node_type, status)` ; `(site_id, criticality)` ; GIN sur `attributes` ; trigramme sur `code`, `name`, `serial_number`. |
| `AssetPosition` | Unicité partielle `(asset_id) WHERE valid_to IS NULL` ; `(floor_plan_id) WHERE valid_to IS NULL`. |
| `MountingHistory` | Unicité partielle `(asset_id) WHERE removed_at IS NULL` ; unicité partielle `(serial_unit_id) WHERE removed_at IS NULL`. |
| `ParameterChange` | Unicité partielle `(parameter_id, recipe_id, field) WHERE status = 'PENDING_APPROVAL'`. |
| `Item` | Unicité partielle `(organisation_id, code)` ; trigramme sur `name` ; GIN sur `attributes` ; `(criticality, is_strategic)`. |
| `ItemReference` | `(normalized)` ; unicité `(reference_type, company_id, normalized)`. |
| `ItemStock` | Unicité `(item_id, warehouse_id)` ; CHECK `qty_on_hand >= 0`, `qty_reserved >= 0` ; index sur `qty_available`. |
| `StockMovement` | `(item_stock_id, performed_at)` ; `(work_order_id)` ; `(asset_id)` ; CHECK imputation des `ISSUE` (règle 7). |
| `SerialUnit` | Unicité `(item_id, serial_number)` ; `(state)`. |
| `SupplierItem` | Unicité `(item_id, supplier_id, supplier_reference)` ; `(item_id, preference_rank)`. |
| `PurchaseOrderLine` | `(promised_on) WHERE quantity_received < quantity_ordered` ; `(tracking_status, expected_on)` ; `(next_reminder_on)`. |
| `Shipment`, `OrderFollowUp` | `(status, eta)` ; `(purchase_order_id, occurred_at)`. |
| `Employee` | Unicité `(organisation_id, employee_number)` ; unicité partielle `(user_id) WHERE user_id IS NOT NULL` ; `(site_id, status)`. |
| `Certification`, `SafetyInduction`, `PpeIssue` | Index sur la date d'expiration ou de renouvellement. |
| `TimeEntry` | `(employee_id, started_at)` ; unicité partielle `(employee_id) WHERE ended_at IS NULL`. |
| `Alert` | Unicité partielle `(dedup_key) WHERE status <> 'CLOSED'` ; `(site_id, status, severity)`. |
| `MeterReading`, `ParameterReading` | `(meter_id, read_at)`, `(parameter_id, read_at)`. |
| `Measurement` | Unicité `(point_id, measured_at)` ; BRIN sur `measured_at`. |
| `Notification`, `PersonalDataAccessLog`, `AuditLogEntry` | `(recipient_id, read_at)` ; `(employee_id, at)` ; `(content_type_id, object_pk)`. |

**Livré avec E43 (accueil).** `DashboardView` (utilisateur, nom unique sans casse, cartes `[{code, visible, filters: {sites, families, machines, period, from, to}}]`) ; `DashboardLayout.active_view` (vue rouverte à la connexion ; vide : « Vue par défaut »).
