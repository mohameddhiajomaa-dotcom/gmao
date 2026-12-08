from dataclasses import dataclass

# Apps dont les permissions sont distribuées aux rôles. Chaque lot ajoute la sienne.
MANAGED_APPS: tuple[str, ...] = (
    "core",
    "locations",
    "inventory",
    "assets",
    "people",
    "work",
    "purchasing",
    "preventive",
    "reliability",
    "monitoring",
)

ALL = "__all__"  # toutes les permissions des MANAGED_APPS
VIEW_ALL = "__view_all__"  # toutes les permissions view_* des MANAGED_APPS
# Données personnelles sensibles (SPEC 9.12, lot 5.2) : jamais par VIEW_ALL (rôle Direction).
# Déclarées ici car `core` n'importe pas `people` (E31).
SENSITIVE_PERMISSIONS: tuple[str, ...] = (
    "people.view_emergencycontact",
    "people.view_employeerate",
    "people.view_personaldataaccesslog",
    "people.view_medicalfitness",
    # Lot 24.2 : feuilles de temps (matrice 01 : Direction –) et indicateurs individuels
    # (SPEC 9.10 : responsable seulement).
    "work.view_timesheet",
    "work.view_timesheetline",
    "work.view_team_timesheet",
    "work.view_individual_indicators",
    # Lot 24.3 : clés d'API (administrateur seulement).
    "core.view_integrationclient",
)


@dataclass(frozen=True)
class SystemRole:
    code: str
    name: str
    permissions: tuple[str, ...] | str


# Briques réutilisées par plusieurs rôles.
# Astreinte en cours (lot 13.2) : lisible par tout utilisateur du site.
SITE_READ = ("core.view_site", "people.view_oncallshift")
# Lecture des référentiels : nécessaire aux formulaires de tous les modules.
REFERENCE_READ = ("core.view_lookupvalue", "core.view_unitofmeasure")
ADMIN_READ = (
    "core.view_site",
    "people.view_oncallshift",
    "core.view_user",
    "core.view_role",
    "core.view_sitemembership",
    "core.view_organisation",
)
# « Listes de valeurs, numérotation, workflow : M » pour le responsable et les méthodes.
REFERENCE_EDIT = (
    "core.add_lookupvalue",
    "core.change_lookupvalue",
    "core.add_unitofmeasure",
    "core.change_unitofmeasure",
    "core.view_numberingsequence",
    "core.change_numberingsequence",
)
COST_CENTER_READ = ("core.view_costcenter",)
COMPANY_READ = ("core.view_company",)
COMPANY_ALL = (
    "core.view_company",
    "core.add_company",
    "core.change_company",
    "core.delete_company",
)
# Emplacements (lot 3) : « Tout » pour l'administration, le responsable et les méthodes.
# Plan d'usine (lot 19.1) : lu avec les emplacements, modifié par qui gère les emplacements.
LOCATION_READ = ("locations.view_location", "locations.view_floorplan")
LOCATION_ALL = LOCATION_READ + (
    "locations.add_location",
    "locations.change_location",
    "locations.delete_location",
    "locations.add_floorplan",
    "locations.change_floorplan",
    "locations.delete_floorplan",
)
# Machines, composants, familles, grille de criticité (lot 3). Les codes d'un modèle pas encore
# créé sont ignorés par `resolve_permissions` et rattachés au post_migrate suivant.
ASSET_READ = (
    "assets.view_asset",
    "assets.view_assetclass",
    "assets.view_criticalitygrid",
    "assets.view_machinetemplate",
    # Lot 18 : paramétrage machine (lecture).
    "assets.view_machineparameter",
    "assets.view_parameterchange",
    "assets.view_parameterreading",
    "assets.view_product",
    "assets.view_recipe",
    "assets.view_controllerprogram",
)
# Lot 18 : sur le terrain, on demande une modification et on saisit un relevé.
PARAMETER_FIELD = ("assets.request_parameterchange", "assets.add_parameterreading")
ASSET_ALL = (
    ASSET_READ
    + PARAMETER_FIELD
    + (
        "assets.add_machineparameter",
        "assets.change_machineparameter",
        "assets.delete_machineparameter",
        "assets.approve_parameterchange",
        "assets.add_product",
        "assets.change_product",
        "assets.delete_product",
        "assets.add_recipe",
        "assets.change_recipe",
        "assets.add_controllerprogram",
        "assets.change_controllerprogram",
        "assets.add_asset",
        "assets.change_asset",
        "assets.delete_asset",
        "assets.add_assetclass",
        "assets.change_assetclass",
        "assets.delete_assetclass",
        "assets.change_criticalitygrid",
        "assets.add_machinetemplate",
        "assets.change_machinetemplate",
        "assets.delete_machinetemplate",
        "assets.add_bomline",
        "assets.change_bomline",
        "assets.delete_bomline",
    )
)

# Catalogue de pièces (lot 4.1) : « Tout » pour le responsable, les méthodes et le magasinier ;
# l'acheteur modifie les références (fournisseurs) d'un article, pas l'article.
# Classification des articles (lot 11.1) : lecture avec le catalogue, poids par qui gère le stock.
CATALOG_READ = ("inventory.view_item", "inventory.view_itemcategory", "inventory.view_itemscoring")
WAREHOUSE_READ = ("inventory.view_warehouse", "inventory.view_bin")
WAREHOUSE_ALL = WAREHOUSE_READ + tuple(
    f"inventory.{action}_{model}"
    for model in ("warehouse", "bin")
    for action in ("add", "change", "delete")
)
STOCK_READ = (
    WAREHOUSE_READ
    + tuple(
        f"inventory.view_{model}"
        for model in (
            "itemstock",
            "stockmovement",
            "lot",
            "stockoutevent",
            "reservation",
            "stockcount",
            "replenishmentpolicy",
            "serialunit",
        )
    )
    + ("work.view_componentrepair",)
)
STOCK_ALL = (
    STOCK_READ
    + WAREHOUSE_ALL
    + (
        "inventory.receive_stock",
        "inventory.issue_stock",
        "inventory.transfer_stock",
        "inventory.adjust_stock",
        "inventory.add_lot",
        "inventory.change_lot",
        "inventory.change_itemscoring",
        "inventory.set_supply_policy",
        "inventory.add_stockcount",
        "inventory.change_stockcount",
        "inventory.change_replenishmentpolicy",
        "inventory.change_serialunit",
        "inventory.convert_serial",
        "work.view_componentrepair",
        "work.add_componentrepair",
        "work.change_componentrepair",
    )
)
# Inventaires (lot 11.2, matrice : responsable maintenance « L + valider les écarts »).
COUNT_VALIDATE = ("inventory.validate_stockcount",)
# Achats (lot 9, matrice : fournisseurs et conditions d'achat, DA, BC).
PURCHASING_READ = (
    "purchasing.view_supplieritem",
    "purchasing.view_pricehistory",
    "purchasing.view_contract",
    "purchasing.view_purchaseorder",
    "purchasing.view_shipment",
    "purchasing.view_receipt",
    "purchasing.view_nonconformity",
    "purchasing.view_supplierscoring",
)
# Réception des commandes (lot 10.1, matrice : magasinier « réceptions, non-conformités ;
# expéditions »), aussi donnée à l'acheteur.
RECEIVING = (
    "purchasing.add_shipment",
    "purchasing.change_shipment",
    "purchasing.add_receipt",
    "purchasing.add_nonconformity",
    "purchasing.change_nonconformity",
)
# DA (matrice) : création par les rôles de terrain, tout pour l'acheteur ; l'approbation
# dépend des règles (rôle du niveau), pas d'un droit.
PR_CREATE = (
    "purchasing.view_purchaserequest",
    "purchasing.add_purchaserequest",
    "purchasing.view_approvalrule",
)
# AMDEC et fiabilité (lot 22, matrice : tout pour le responsable maintenance et les méthodes,
# lecture pour le chef d'équipe et le technicien ; Direction par VIEW_ALL).
# Loi de Weibull (lot 29.2, E85) : lecture avec l'AMDEC, calcul avec l'écriture de l'AMDEC.
FMEA_READ = (
    "reliability.view_fmea",
    "reliability.view_fmealine",
    "reliability.view_fmeagrid",
    "reliability.view_weibullanalysis",
)
FMEA_ALL = (
    FMEA_READ
    + tuple(
        f"reliability.{action}_{model}"
        for model in ("fmea", "fmealine")
        for action in ("add", "change", "delete")
    )
    + ("reliability.change_fmeagrid", "reliability.add_weibullanalysis")
)
# Surveillance (lot 27, E82) : relevés pour le terrain, tout pour le responsable maintenance
# et les méthodes, lecture pour la HSE (Direction par VIEW_ALL).
MONITORING_READ = (
    "monitoring.view_measurementpoint",
    "monitoring.view_measurement",
    "monitoring.view_measurementalert",
)
MONITORING_FIELD = MONITORING_READ + ("monitoring.add_measurement",)
MONITORING_ALL = MONITORING_FIELD + tuple(
    f"monitoring.{action}_{model}"
    for model in ("measurementpoint", "measurementalert")
    for action in ("add", "change", "delete")
)
# Demandes de prix (lot 21, matrice : tout pour l'acheteur, lecture pour le responsable
# maintenance, les méthodes et la Direction).
RFQ_READ = ("purchasing.view_rfq",)
RFQ_ALL = RFQ_READ + ("purchasing.add_rfq", "purchasing.change_rfq", "purchasing.delete_rfq")
PURCHASING_ALL = (
    PURCHASING_READ
    + PR_CREATE
    + RFQ_ALL
    + (
        "purchasing.change_purchaserequest",
        "purchasing.delete_purchaserequest",
        "purchasing.add_supplieritem",
        "purchasing.change_supplieritem",
        "purchasing.delete_supplieritem",
        "purchasing.add_contract",
        "purchasing.change_contract",
        "purchasing.delete_contract",
        "purchasing.add_purchaseorder",
        "purchasing.change_purchaseorder",
        "purchasing.delete_purchaseorder",
        "purchasing.change_supplierscoring",
    )
    + RECEIVING
)
REFERENCE_WRITE = (
    "inventory.add_itemreference",
    "inventory.change_itemreference",
    "inventory.delete_itemreference",
)
CATALOG_ALL = (
    CATALOG_READ
    + (
        "inventory.add_item",
        "inventory.change_item",
        "inventory.delete_item",
        "inventory.add_itemcategory",
        "inventory.change_itemcategory",
        "inventory.delete_itemcategory",
    )
    + REFERENCE_WRITE
)

# Organisation du personnel (lot 5.1) : services, fonctions, métiers, équipes.
PEOPLE_REFERENCE_READ = (
    "people.view_department",
    "people.view_jobtitle",
    "people.view_trade",
    "people.view_team",
)
PEOPLE_REFERENCE_ALL = PEOPLE_REFERENCE_READ + tuple(
    f"people.{action}_{model}"
    for model in ("department", "jobtitle", "trade", "team")
    for action in ("add", "change", "delete")
)

# Fiches du personnel (lot 5.1). « Son équipe » et « sa fiche » : permissions d'objet (E30).
PEOPLE_READ = PEOPLE_REFERENCE_READ + ("people.view_employee",)
PEOPLE_ALL = PEOPLE_REFERENCE_ALL + tuple(
    f"people.{action}_employee" for action in ("view", "add", "change", "delete")
)

# Temps de travail (lot 13.1) : postes, calendriers et affectations par site ; jours fériés
# (référentiel de l'organisation) ; absences et heures supplémentaires (données personnelles,
# lues selon les droits de la fiche). « Son équipe » : permissions d'objet.
CALENDAR_READ = (
    "people.view_shifttype",
    "people.view_workcalendar",
    "people.view_calendarassignment",
    "people.view_holiday",
)
CALENDAR_ALL = CALENDAR_READ + tuple(
    f"people.{action}_{model}"
    for model in ("shifttype", "workcalendar", "calendarassignment")
    for action in ("add", "change", "delete")
)
HOLIDAY_ALL = ("people.view_holiday",) + tuple(
    f"people.{action}_holiday" for action in ("add", "change", "delete")
)
ABSENCE_ALL = tuple(f"people.{action}_absence" for action in ("view", "add", "change", "delete"))
OVERTIME_ALL = tuple(
    f"people.{action}_overtime" for action in ("view", "add", "change", "delete")
) + ("people.approve_overtime",)
TEAM_TIME = ("people.manage_team_absence", "people.manage_team_overtime")
# Compétences et formation machine (lot 14.1).
SKILL_MODELS = ("skill", "employeeskill", "targetskilllevel", "machinequalification")
SKILL_READ = tuple(f"people.view_{model}" for model in SKILL_MODELS)
SKILL_ALL = SKILL_READ + tuple(
    f"people.{action}_{model}" for model in SKILL_MODELS for action in ("add", "change", "delete")
)
SKILL_REFERENCE = tuple(
    f"people.{action}_{model}"
    for model in ("skill", "targetskilllevel")
    for action in ("add", "change", "delete")
)
TEAM_SKILLS = ("people.manage_team_skill", "people.manage_team_qualification")
# Formations (lot 24.1, matrice 01 : comme les compétences et habilitations ; la validation
# d'une participation applique la règle 20).
TRAINING_MODELS = ("training", "trainingparticipation", "trainingbudget")
TRAINING_READ = tuple(f"people.view_{model}" for model in TRAINING_MODELS)
TRAINING_ALL = (
    TRAINING_READ
    + tuple(
        f"people.{action}_{model}"
        for model in TRAINING_MODELS
        for action in ("add", "change", "delete")
    )
    + ("people.validate_trainingparticipation",)
)
# Feuilles de temps et indicateurs individuels (lot 24.2, matrice 01 « Feuilles de temps »).
TIMESHEET_OWN = ("work.fill_own_timesheet",)
TIMESHEET_READ = ("work.view_timesheet", "work.view_timesheetline")
TIMESHEET_TEAM = ("work.view_team_timesheet", "work.validate_team_timesheet")
TIMESHEET_SITE = TIMESHEET_READ + ("work.validate_timesheet",)
INDIVIDUAL_INDICATORS = ("work.view_individual_indicators",)
TEAM_INDICATORS = ("work.view_team_indicators",)
# Export et anonymisation des données d'une personne (lot 24.3, SPEC 9.12) : RH (et admin).
PRIVACY = ("people.export_employee_data", "people.anonymize_employee")
# Habilitations et aptitude médicale (lot 14.2).
# EPI, accueils sécurité et profils externes (lot 23.1, matrice : comme les habilitations ;
# le Responsable HSE les gère aussi).
SAFETY_PEOPLE_READ = (
    "people.view_ppeissue",
    "people.view_safetyinduction",
    "people.view_externalworkerprofile",
)
SAFETY_PEOPLE_ALL = SAFETY_PEOPLE_READ + tuple(
    f"people.{action}_{model}"
    for model in ("ppeissue", "safetyinduction", "externalworkerprofile")
    for action in ("add", "change", "delete")
)
CERT_READ = ("people.view_certificationtype", "people.view_certification")
CERT_ALL = CERT_READ + tuple(
    f"people.{action}_{model}"
    for model in ("certificationtype", "certification")
    for action in ("add", "change", "delete")
)
FITNESS_READ = ("people.view_medicalfitness",)
FITNESS_ALL = FITNESS_READ + ("people.change_medicalfitness", "people.add_medicalfitness")
# Préventif (lot 16.1) : gammes et plans ; méthodes et responsable écrivent.
PM_MODELS = ("jobplan", "pmplan", "inspectionroute")
PM_READ = tuple(f"preventive.view_{model}" for model in PM_MODELS)
PM_ALL = PM_READ + tuple(
    f"preventive.{action}_{model}" for model in PM_MODELS for action in ("add", "change", "delete")
)
ON_CALL_ALL = tuple(f"people.{action}_oncallshift" for action in ("add", "change", "delete"))

# Coûts horaires standard (lot 5.2) : Admin, Resp. maint. : tout ; RH, Direction : lecture.
# Montants de main-d'œuvre au salaire réel (E56) : responsable maintenance ; la Direction par
# VIEW_ALL (la permission commence par `view_`), l'administrateur par ALL.
LABOR_COST_READ = ("work.view_labor_cost",)
# Sécurité de la machine (bloc 3.1, E57) : responsable, méthodes et HSE la modifient ; elle se
# lit avec la machine (`assets.view_asset`).
MACHINE_SAFETY_EDIT = ("work.change_machinesafetyprofile",)
LABOR_RATE_READ = ("people.view_laborrate",)
LABOR_RATE_ALL = LABOR_RATE_READ + tuple(
    f"people.{action}_laborrate" for action in ("add", "change", "delete")
)

# Données sensibles (lot 5.2) : le responsable lit le contact d'urgence ; les RH le gèrent et lisent
# le journal des accès ; le taux individuel reste à l'administrateur (SPEC 9.1, 9.12).
EMERGENCY_CONTACT_READ = ("people.view_emergencycontact",)
EMERGENCY_CONTACT_ALL = EMERGENCY_CONTACT_READ + tuple(
    f"people.{action}_emergencycontact" for action in ("add", "change", "delete")
)

# Workflow des OT (lot 6.1) : « Listes de valeurs, numérotation, workflow » — Admin Tout ;
# Resp. maint., Méthodes : M ; Direction : L ; les lecteurs des OT lisent les statuts.
WORKFLOW_READ = ("work.view_workorderstatus", "work.view_workordertransition")
WORKFLOW_EDIT = WORKFLOW_READ + (
    "work.change_workorderstatus",
    "work.change_workordertransition",
)

# Demandes d'intervention (lot 6.1) : tout le monde signale ; le responsable et les méthodes
# trient ; le demandeur ne voit que les siennes (droit d'objet, E32).
WR_REQUEST = ("work.add_workrequest", "work.view_workrequest")
WR_OWN = ("work.add_workrequest", "work.view_own_workrequest")
WR_TRIAGE = WR_REQUEST + ("work.change_workrequest", "work.triage_workrequest")

# Ordres de travail (lot 6.1) : exécution selon l'OT pour le technicien (les siens) et le chef
# d'équipe (son équipe) ; approuver, clôturer, annuler : le responsable (E32).
# Codes de défaillance (lot 6.2) : lus avec les OT ; Resp. maint. et Méthodes les complètent.
FAILURE_READ = ("work.view_failurecode",)
FAILURE_EDIT = FAILURE_READ + ("work.add_failurecode", "work.change_failurecode")
# Réparations de rotables (lot 20.2) : lues avec les OT et le stock ; envoyées et reçues par le
# responsable, les méthodes et le magasinier.
REPAIR_READ = ("work.view_componentrepair",)
REPAIR_EDIT = REPAIR_READ + ("work.add_componentrepair", "work.change_componentrepair")
# Incidents (lot 23.2) : lus avec les OT ; déclarés par qui exécute ou planifie ; analysés et
# clos par le responsable maintenance et le Responsable HSE.
INCIDENT_READ = ("work.view_safetyincident",)
INCIDENT_DECLARE = ("work.add_safetyincident",)
INCIDENT_MANAGE = INCIDENT_DECLARE + ("work.change_safetyincident",)
WO_READ = ("work.view_workorder",) + WORKFLOW_READ + FAILURE_READ + REPAIR_READ + INCIDENT_READ
WO_EXECUTE_OWN = WO_READ + ("work.execute_own_workorder",) + INCIDENT_DECLARE
WO_EXECUTE_TEAM = (
    WO_READ + ("work.execute_team_workorder", "work.execute_own_workorder") + INCIDENT_DECLARE
)
WO_PLAN = (
    WO_READ
    + ("work.add_workorder", "work.change_workorder", "work.plan_workorder")
    + REPAIR_EDIT[1:]
    + INCIDENT_DECLARE
)
WO_ALL = WO_PLAN + (
    "work.delete_workorder",
    "work.approve_workorder",
    "work.execute_workorder",
    "work.close_workorder",
    "work.cancel_workorder",
    "work.issue_workpermit",
    "work.change_safetyincident",
)

# Matrice : docs/conception/01-architecture.md § 3.1. Complétée à chaque lot.
SYSTEM_ROLES: tuple[SystemRole, ...] = (
    SystemRole("admin", "Administrateur", ALL),
    SystemRole(
        "maintenance_manager",
        "Responsable maintenance",
        ADMIN_READ
        + REFERENCE_READ
        + REFERENCE_EDIT
        + COST_CENTER_READ
        + COMPANY_READ
        + LOCATION_ALL
        + ASSET_ALL
        + CATALOG_ALL
        + PEOPLE_ALL
        + CALENDAR_ALL
        + HOLIDAY_ALL
        + ABSENCE_ALL
        + OVERTIME_ALL
        + ON_CALL_ALL
        + SKILL_ALL
        + CERT_ALL
        + TRAINING_ALL
        + SAFETY_PEOPLE_ALL
        + PM_ALL
        + FITNESS_READ
        + LABOR_RATE_ALL
        + LABOR_COST_READ
        + MACHINE_SAFETY_EDIT
        + EMERGENCY_CONTACT_READ
        + WORKFLOW_EDIT
        + WR_TRIAGE
        + WO_ALL
        + FAILURE_EDIT
        + STOCK_READ
        + COUNT_VALIDATE
        + PURCHASING_READ
        + RFQ_READ
        + FMEA_ALL
        + MONITORING_ALL
        + PR_CREATE
        + TIMESHEET_SITE
        + TIMESHEET_OWN
        + INDIVIDUAL_INDICATORS
        + TEAM_INDICATORS,
    ),
    SystemRole(
        "planner",
        "Méthodes / Planificateur",
        ADMIN_READ
        + REFERENCE_READ
        + REFERENCE_EDIT
        + COST_CENTER_READ
        + COMPANY_READ
        + LOCATION_ALL
        + ASSET_ALL
        + CATALOG_ALL
        + PEOPLE_READ
        + CALENDAR_READ
        + SKILL_READ
        + CERT_READ
        + TRAINING_READ
        + SAFETY_PEOPLE_READ
        + PM_ALL
        + MACHINE_SAFETY_EDIT
        + ("people.view_absence", "people.view_overtime")
        + WORKFLOW_EDIT
        + WR_TRIAGE
        + WO_PLAN
        + FAILURE_EDIT
        + STOCK_READ
        + PURCHASING_READ
        + RFQ_READ
        + FMEA_ALL
        + MONITORING_ALL
        + PR_CREATE
        + TIMESHEET_READ
        + TIMESHEET_OWN
        + TEAM_INDICATORS,
    ),
    SystemRole(
        "team_leader",
        "Chef d'équipe",
        SITE_READ
        + REFERENCE_READ
        + LOCATION_READ
        + ASSET_READ
        + PARAMETER_FIELD
        + CATALOG_READ
        + ("people.view_team", "people.view_team_employee", "people.view_own_employee")
        + CALENDAR_READ
        + TEAM_TIME
        + SKILL_READ
        + TEAM_SKILLS
        + CERT_READ
        + TRAINING_READ
        + SAFETY_PEOPLE_READ
        + PM_READ
        + WO_EXECUTE_TEAM
        + WR_REQUEST
        + STOCK_READ
        + FMEA_READ
        + MONITORING_FIELD
        + PR_CREATE
        + TIMESHEET_TEAM
        + TIMESHEET_OWN,
    ),
    SystemRole(
        "technician",
        "Technicien",
        SITE_READ
        + REFERENCE_READ
        + LOCATION_READ
        + ASSET_READ
        + PARAMETER_FIELD
        + CATALOG_READ
        + ("people.view_own_employee",)
        + CALENDAR_READ
        + SKILL_READ
        + CERT_READ
        + TRAINING_READ
        + SAFETY_PEOPLE_READ
        + PM_READ
        + WO_EXECUTE_OWN
        + WR_REQUEST
        + STOCK_READ
        + FMEA_READ
        + MONITORING_FIELD
        + TIMESHEET_OWN,
    ),
    SystemRole(
        "storekeeper",
        "Magasinier",
        SITE_READ
        + REFERENCE_READ
        + COST_CENTER_READ
        + COMPANY_READ
        + LOCATION_READ
        + ASSET_READ
        + CATALOG_ALL
        + WO_READ
        + WR_REQUEST
        + STOCK_ALL
        + PURCHASING_READ
        + PR_CREATE
        + RECEIVING,
    ),
    SystemRole(
        "buyer",
        "Acheteur",
        SITE_READ
        + REFERENCE_READ
        + COST_CENTER_READ
        + COMPANY_ALL
        + ASSET_READ
        + CATALOG_READ
        + REFERENCE_WRITE
        + WO_READ
        + WR_REQUEST
        + STOCK_READ
        + PURCHASING_ALL,
    ),
    SystemRole(
        "hr",
        "RH",
        SITE_READ
        + REFERENCE_READ
        + ("core.view_user",)
        + PEOPLE_ALL
        + CALENDAR_READ
        + HOLIDAY_ALL
        + ABSENCE_ALL
        + ("people.view_overtime",)
        + SKILL_READ
        + SKILL_REFERENCE
        + CERT_ALL
        + TRAINING_ALL
        + SAFETY_PEOPLE_ALL
        + FITNESS_ALL
        + LABOR_RATE_READ
        + EMERGENCY_CONTACT_ALL
        + ("people.view_personaldataaccesslog",)
        + WR_REQUEST
        + TIMESHEET_READ
        + PRIVACY,
    ),
    SystemRole(
        "requester",
        "Demandeur",
        SITE_READ + REFERENCE_READ + LOCATION_READ + ASSET_READ + WR_OWN,
    ),
    SystemRole(
        "hse",
        "Responsable HSE",
        SITE_READ
        + REFERENCE_READ
        + LOCATION_READ
        + ASSET_READ
        + CERT_READ
        + TRAINING_READ
        + SAFETY_PEOPLE_ALL
        + PEOPLE_READ
        + WO_READ
        + INCIDENT_MANAGE
        + WR_REQUEST
        + MACHINE_SAFETY_EDIT
        + MONITORING_READ,
    ),
    SystemRole("management", "Direction", VIEW_ALL),
)
