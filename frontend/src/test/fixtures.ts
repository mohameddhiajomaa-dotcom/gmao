import type { Me } from "@/lib/auth/session";

export const SITE_SFX = "0193a1b2-0000-7000-8000-000000000001";
export const SITE_SOU = "0193a1b2-0000-7000-8000-000000000002";

/** Réponse paginée de l'API, telle que la renvoie DRF. */
export const page = <T>(results: T[]) => ({
  count: results.length,
  next: null,
  previous: null,
  results,
});

const MODELS = [
  "site",
  "user",
  "role",
  "sitemembership",
  "organisation",
  "lookupvalue",
  "unitofmeasure",
  "costcenter",
  "numberingsequence",
  "company",
  "companycontact",
];

const ACTIONS = ["view", "add", "change", "delete"];

/** Emplacements (lot 3). */
export const LOCATION_PERMISSIONS = ACTIONS.flatMap((a) => [
  `locations.${a}_location`,
  // Plan d'usine (lot 19.1).
  `locations.${a}_floorplan`,
]);

/** Machines, familles et grille de criticité (lot 3). */
export const ASSET_PERMISSIONS = [
  ...ACTIONS.flatMap((a) => [
    `assets.${a}_asset`,
    `assets.${a}_assetclass`,
    `assets.${a}_machinetemplate`,
    // Lot 18 : paramétrage machine.
    `assets.${a}_machineparameter`,
    `assets.${a}_product`,
    `assets.${a}_recipe`,
    `assets.${a}_controllerprogram`,
  ]),
  "assets.view_parameterchange",
  "assets.view_parameterreading",
  "assets.add_parameterreading",
  "assets.request_parameterchange",
  "assets.approve_parameterchange",
  "assets.view_criticalitygrid",
  "assets.change_criticalitygrid",
  // Nomenclatures (lot 4.2).
  "assets.add_bomline",
  "assets.change_bomline",
  "assets.delete_bomline",
];

/** Catalogue de pièces (lot 4.1). */
export const CATALOG_PERMISSIONS = ACTIONS.flatMap((a) => [
  `inventory.${a}_item`,
  `inventory.${a}_itemcategory`,
  `inventory.${a}_itemreference`,
]);

/** Magasins, stock et mouvements (lot 8). */
export const STOCK_PERMISSIONS = [
  ...ACTIONS.flatMap((a) => [`inventory.${a}_warehouse`, `inventory.${a}_bin`]),
  "inventory.view_itemstock",
  "inventory.view_stockmovement",
  "inventory.view_lot",
  "inventory.view_reservation",
  "inventory.receive_stock",
  "inventory.issue_stock",
  "inventory.transfer_stock",
  "inventory.adjust_stock",
  "inventory.view_itemscoring",
  "inventory.change_itemscoring",
  "inventory.set_supply_policy",
  "inventory.view_stockcount",
  "inventory.add_stockcount",
  "inventory.change_stockcount",
  "inventory.validate_stockcount",
  "inventory.view_replenishmentpolicy",
  "inventory.change_replenishmentpolicy",
  "inventory.view_serialunit",
  "inventory.change_serialunit",
  "inventory.convert_serial",
  "work.view_componentrepair",
  "work.add_componentrepair",
  "work.change_componentrepair",
];

/** Personnel (lots 5.1 et 5.2) : référentiels, équipes, fiches, coûts, données sensibles. */
export const PEOPLE_PERMISSIONS = [
  ...ACTIONS.flatMap((a) => [
    `people.${a}_department`,
    `people.${a}_jobtitle`,
    `people.${a}_trade`,
    `people.${a}_team`,
    `people.${a}_employee`,
    `people.${a}_laborrate`,
    `people.${a}_employeerate`,
    `people.${a}_emergencycontact`,
    `people.${a}_shifttype`,
    `people.${a}_workcalendar`,
    `people.${a}_calendarassignment`,
    `people.${a}_holiday`,
    `people.${a}_absence`,
    `people.${a}_overtime`,
    `people.${a}_oncallshift`,
    `people.${a}_skill`,
    `people.${a}_employeeskill`,
    `people.${a}_targetskilllevel`,
    `people.${a}_machinequalification`,
    `people.${a}_certificationtype`,
    `people.${a}_certification`,
    `people.${a}_medicalfitness`,
  ]),
  "people.approve_overtime",
  "people.manage_team_absence",
  "people.manage_team_overtime",
  "people.manage_team_skill",
  "people.manage_team_qualification",
  "people.view_own_employee",
  "people.view_team_employee",
  "people.view_personaldataaccesslog",
];

/** Demandes et ordres de travail (lot 6.1). */
export const WORK_PERMISSIONS = [
  ...ACTIONS.flatMap((a) => [
    `work.${a}_workrequest`,
    `work.${a}_workorder`,
    `work.${a}_workorderstatus`,
    `work.${a}_workordertransition`,
  ]),
  "work.view_own_workrequest",
  "work.triage_workrequest",
  "work.approve_workorder",
  "work.plan_workorder",
  "work.execute_workorder",
  "work.execute_own_workorder",
  "work.execute_team_workorder",
  "work.close_workorder",
  "work.cancel_workorder",
  // Lot 6.2 : permis de travail et codes de défaillance.
  "work.issue_workpermit",
  ...ACTIONS.map((a) => `work.${a}_failurecode`),
];

/** Préventif (lot 16.1) : gammes et plans. */
export const PREVENTIVE_PERMISSIONS = ACTIONS.flatMap((a) => [
  `preventive.${a}_jobplan`,
  `preventive.${a}_pmplan`,
  `preventive.${a}_inspectionroute`,
]);

/** Achats (lot 9) : conditions d'achat, contrats, DA, BC. */
export const PURCHASING_PERMISSIONS = [
  ...ACTIONS.flatMap((a) => [
    `purchasing.${a}_supplieritem`,
    `purchasing.${a}_contract`,
    `purchasing.${a}_purchaserequest`,
    `purchasing.${a}_purchaseorder`,
    `purchasing.${a}_shipment`,
    `purchasing.${a}_receipt`,
    `purchasing.${a}_nonconformity`,
    `purchasing.${a}_rfq`,
  ]),
  "purchasing.view_pricehistory",
  "purchasing.view_approvalrule",
  "purchasing.view_supplierscoring",
  "purchasing.change_supplierscoring",
];

/** Sécurité du personnel (lot 23.1) : EPI, accueils, profils externes. */
export const SAFETY_PERMISSIONS = ACTIONS.flatMap((a) => [
  `work.${a}_safetyincident`,
  `people.${a}_ppeissue`,
  `people.${a}_safetyinduction`,
  `people.${a}_externalworkerprofile`,
]);

/** Formations (lot 24.1). */
export const TRAINING_PERMISSIONS = [
  ...ACTIONS.flatMap((a) => [
    `people.${a}_training`,
    `people.${a}_trainingparticipation`,
    `people.${a}_trainingbudget`,
  ]),
  "people.validate_trainingparticipation",
];

/** Feuilles de temps et indicateurs (lot 24.2). */
export const TIMESHEET_PERMISSIONS = [
  "work.view_timesheet",
  "work.view_team_timesheet",
  "work.fill_own_timesheet",
  "work.validate_timesheet",
  "work.validate_team_timesheet",
  "work.view_individual_indicators",
  "work.view_team_indicators",
  "people.export_employee_data",
  "people.anonymize_employee",
  "core.view_integrationclient",
  "core.add_integrationclient",
  "core.change_integrationclient",
];

/** Fiabilité (lot 22) : AMDEC, lignes, grille. */
export const RELIABILITY_PERMISSIONS = [
  ...ACTIONS.flatMap((a) => [`reliability.${a}_fmea`, `reliability.${a}_fmealine`]),
  "reliability.view_fmeagrid",
  "reliability.change_fmeagrid",
  // Lot 29.2 : loi de Weibull.
  "reliability.view_weibullanalysis",
  "reliability.add_weibullanalysis",
];

/** Lecture des emplacements, des machines et du catalogue (technicien, chef d'équipe…). */
export const READER_PERMISSIONS = [
  "locations.view_location",
  "locations.view_floorplan",
  "assets.view_asset",
  "assets.view_assetclass",
  "assets.view_criticalitygrid",
  "assets.view_machinetemplate",
  "inventory.view_item",
  "inventory.view_itemcategory",
  "people.view_own_employee",
  "people.view_shifttype",
  "people.view_workcalendar",
  "people.view_calendarassignment",
  "people.view_holiday",
  "people.view_oncallshift",
  "people.view_skill",
  "people.view_employeeskill",
  "people.view_targetskilllevel",
  "people.view_machinequalification",
  "people.view_certificationtype",
  "people.view_certification",
  "preventive.view_jobplan",
  "preventive.view_pmplan",
  "preventive.view_inspectionroute",
];

/** Surveillance (lot 27). */
export const MONITORING_PERMISSIONS = [
  ...["measurementpoint", "measurementalert"].flatMap((model) =>
    ["view", "add", "change", "delete"].map((action) => `monitoring.${action}_${model}`),
  ),
  "monitoring.view_measurement",
  "monitoring.add_measurement",
];

/** Toutes les permissions (rôle « Administrateur »). */
export const ADMIN_PERMISSIONS = [
  ...MODELS.flatMap((model) => ACTIONS.map((a) => `core.${a}_${model}`)),
  "core.view_auditlogentry",
  ...LOCATION_PERMISSIONS,
  ...ASSET_PERMISSIONS,
  ...CATALOG_PERMISSIONS,
  ...PEOPLE_PERMISSIONS,
  ...WORK_PERMISSIONS,
  ...STOCK_PERMISSIONS,
  ...PURCHASING_PERMISSIONS,
  ...PREVENTIVE_PERMISSIONS,
  ...RELIABILITY_PERMISSIONS,
  ...SAFETY_PERMISSIONS,
  ...TRAINING_PERMISSIONS,
  ...TIMESHEET_PERMISSIONS,
  ...MONITORING_PERMISSIONS,
];

export const meFixture: Me = {
  id: "0193a1b2-0000-7000-8000-0000000000aa",
  email: "admin@demo.gmao",
  first_name: "Nadia",
  last_name: "Ben Salah",
  full_name: "Nadia Ben Salah",
  language: "fr",
  is_superuser: false,
  organisation: {
    id: "0193a1b2-0000-7000-8000-0000000000bb",
    code: "DEMO",
    name: "Équipementier Démo SA",
    currency: "TND",
    timezone: "Africa/Tunis",
  },
  default_site: null,
  sites: [
    { id: SITE_SFX, code: "SFX", name: "Usine de Sfax" },
    { id: SITE_SOU, code: "SOU", name: "Usine de Sousse" },
  ],
  roles: [{ code: "admin", name: "Administrateur", site_id: null }],
  permissions: { "*": ADMIN_PERMISSIONS },
};

/** Administrateur dont le rôle ne vaut que sur le site SFX. */
export const siteAdminFixture: Me = {
  ...meFixture,
  email: "admin.sfx@demo.gmao",
  first_name: "Hela",
  last_name: "Trabelsi",
  full_name: "Hela Trabelsi",
  sites: [{ id: SITE_SFX, code: "SFX", name: "Usine de Sfax" }],
  roles: [{ code: "admin", name: "Administrateur", site_id: SITE_SFX }],
  permissions: { [SITE_SFX]: ADMIN_PERMISSIONS },
};

export const technicianFixture: Me = {
  ...meFixture,
  email: "technicien@demo.gmao",
  first_name: "Amine",
  last_name: "Mansour",
  full_name: "Amine Mansour",
  sites: [{ id: SITE_SFX, code: "SFX", name: "Usine de Sfax" }],
  roles: [{ code: "technician", name: "Technicien", site_id: SITE_SFX }],
  permissions: { [SITE_SFX]: ["core.view_site", ...READER_PERMISSIONS] },
};
