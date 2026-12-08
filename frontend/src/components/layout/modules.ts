/** Modules de l'application (refonte du design, E84) : une seule configuration pour la barre
 *  latérale, la barre de module (fil d'Ariane + onglets des pages sœurs) et la palette Ctrl+K.
 *  Chaque page garde le droit de sa garde de route (`beforeLoad` de `router.tsx`). */
import {
  Activity,
  ArrowLeftRight,
  Award,
  BadgeCheck,
  Boxes,
  Briefcase,
  Bug,
  Building2,
  CalendarCheck,
  CalendarClock,
  CalendarCog,
  CalendarDays,
  CalendarRange,
  ChartColumn,
  ChartLine,
  ChartPie,
  ClipboardCheck,
  ClipboardList,
  Clock,
  Coins,
  Cog,
  Copy,
  Factory,
  FileCheck,
  FileSignature,
  FileText,
  FileUp,
  GitBranch,
  GraduationCap,
  Gauge,
  Hash,
  HeartPulse,
  History,
  House,
  IdCard,
  Inbox,
  KeyRound,
  Landmark,
  Layers,
  ListChecks,
  ListTodo,
  ListTree,
  Map as MapIcon,
  MapPinned,
  MessageSquareWarning,
  Network,
  Package,
  PackageCheck,
  PhoneCall,
  Recycle,
  RefreshCw,
  Route,
  Ruler,
  Scale,
  Settings,
  Shapes,
  ShieldAlert,
  ShieldCheck,
  ShoppingCart,
  SlidersHorizontal,
  Smartphone,
  TrendingDown,
  TriangleAlert,
  Trophy,
  Truck,
  UserRound,
  Users,
  UsersRound,
  Warehouse,
  Wrench,
  type LucideIcon,
} from "lucide-react";
import type { Me } from "@/lib/auth/session";
import { hasPerm } from "@/lib/auth/permissions";

/** Adresses des pages du menu (routes de `router.tsx`). */
export type ModulePath =
  | "/"
  | "/me"
  | "/requests"
  | "/requests/triage"
  | "/work-orders"
  | "/planning"
  | "/terrain"
  | "/preventive/plans"
  | "/preventive/forecast"
  | "/preventive/routes"
  | "/preventive/job-plans"
  | "/assets"
  | "/health"
  | "/monitoring"
  | "/machine-templates"
  | "/parameter-changes"
  | "/locations"
  | "/floor-plans"
  | "/sites-map"
  | "/failures/to-classify"
  | "/reliability/fmeas"
  | "/reliability/weibull"
  | "/safety/incidents"
  | "/items"
  | "/stock"
  | "/stock/movements"
  | "/stock/analyses"
  | "/stock/receptions"
  | "/stock/counts"
  | "/stock/proposals"
  | "/stock/rotables"
  | "/stock/classification"
  | "/administration/warehouses"
  | "/purchasing/requests"
  | "/purchasing/orders"
  | "/purchasing/rfqs"
  | "/purchasing/tracking"
  | "/purchasing/non-conformities"
  | "/purchasing/supplier-ranking"
  | "/purchasing/supply-risks"
  | "/purchasing/contracts"
  | "/companies"
  | "/employees"
  | "/org-chart"
  | "/teams"
  | "/teams/schedules"
  | "/on-call"
  | "/skills"
  | "/certifications"
  | "/trainings"
  | "/timesheets"
  | "/indicators"
  | "/reports"
  | "/administration/organisation"
  | "/administration/sites"
  | "/administration/users"
  | "/administration/roles"
  | "/administration/audit-log"
  | "/administration/integrations"
  | "/administration/lookups"
  | "/administration/units"
  | "/administration/cost-centers"
  | "/administration/numbering"
  | "/administration/holidays"
  | "/administration/imports"
  | "/administration/asset-classes"
  | "/administration/products"
  | "/administration/criticality-grid"
  | "/administration/item-categories"
  | "/administration/workflow"
  | "/administration/failure-codes"
  | "/administration/fmea-grid"
  | "/administration/people-settings"
  | "/administration/labor-rates";

export type AdminGroup = "access" | "reference" | "assets" | "work";

export type ModulePage = {
  to: ModulePath;
  labelKey: string;
  icon: LucideIcon;
  permission?: string;
  /** Variante « l'une de ces permissions ». */
  anyPermission?: string[];
  /** Autres adresses rattachées à la page (sous-écrans sans entrée propre). */
  also?: string[];
  /** Groupe de l'Administration. */
  group?: AdminGroup;
  /** Compteur affiché à côté du libellé (DI à trier). */
  badge?: "triage";
};

export type ModuleId =
  | "home"
  | "mySpace"
  | "interventions"
  | "preventive"
  | "machines"
  | "sites"
  | "reliability"
  | "stock"
  | "purchasing"
  | "people"
  | "steering"
  | "administration";

export type AppModule = { id: ModuleId; labelKey: string; icon: LucideIcon; pages: ModulePage[] };

const PEOPLE_READ = [
  "people.view_employee",
  "people.view_team_employee",
  "people.view_own_employee",
];

export const MODULES: AppModule[] = [
  {
    id: "home",
    labelKey: "nav.home",
    icon: House,
    pages: [{ to: "/", labelKey: "nav.home", icon: House }],
  },
  {
    id: "mySpace",
    labelKey: "nav.mySpace",
    icon: UserRound,
    pages: [{ to: "/me", labelKey: "nav.mySpace", icon: UserRound }],
  },
  {
    id: "interventions",
    labelKey: "nav.modules.interventions",
    icon: Wrench,
    pages: [
      {
        to: "/requests",
        labelKey: "nav.requests",
        icon: MessageSquareWarning,
        permission: "work.add_workrequest",
      },
      {
        to: "/requests/triage",
        labelKey: "nav.triage",
        icon: Inbox,
        permission: "work.triage_workrequest",
        badge: "triage",
      },
      {
        to: "/work-orders",
        labelKey: "nav.workOrders",
        icon: ClipboardList,
        permission: "work.view_workorder",
      },
      {
        to: "/planning",
        labelKey: "nav.planning",
        icon: CalendarCheck,
        anyPermission: ["work.plan_workorder", "work.execute_team_workorder"],
      },
      {
        to: "/terrain",
        labelKey: "nav.terrain",
        icon: Smartphone,
        anyPermission: [
          "work.execute_workorder",
          "work.execute_own_workorder",
          "work.execute_team_workorder",
        ],
      },
    ],
  },
  {
    id: "preventive",
    labelKey: "nav.preventive",
    icon: CalendarClock,
    pages: [
      {
        to: "/preventive/plans",
        labelKey: "nav.pmPlans",
        icon: CalendarClock,
        permission: "preventive.view_pmplan",
      },
      {
        to: "/preventive/forecast",
        labelKey: "nav.forecast",
        icon: CalendarRange,
        permission: "preventive.view_pmplan",
      },
      {
        to: "/preventive/routes",
        labelKey: "nav.routes",
        icon: Route,
        permission: "preventive.view_inspectionroute",
      },
      {
        to: "/preventive/job-plans",
        labelKey: "nav.jobPlans",
        icon: ListChecks,
        permission: "preventive.view_jobplan",
      },
    ],
  },
  {
    id: "machines",
    labelKey: "nav.modules.machines",
    icon: Cog,
    pages: [
      { to: "/assets", labelKey: "nav.assets", icon: Cog, permission: "assets.view_asset" },
      {
        to: "/health",
        labelKey: "nav.health",
        icon: HeartPulse,
        permission: "monitoring.view_measurementpoint",
      },
      {
        to: "/monitoring",
        labelKey: "nav.monitoring",
        icon: Activity,
        anyPermission: ["monitoring.view_measurementalert", "monitoring.add_measurement"],
      },
      {
        to: "/machine-templates",
        labelKey: "nav.machineTemplates",
        icon: Copy,
        permission: "assets.change_machinetemplate",
      },
      {
        to: "/parameter-changes",
        labelKey: "nav.parameterChanges",
        icon: SlidersHorizontal,
        permission: "assets.approve_parameterchange",
      },
    ],
  },
  {
    id: "sites",
    labelKey: "nav.modules.sites",
    icon: MapPinned,
    pages: [
      {
        to: "/locations",
        labelKey: "nav.locations",
        icon: Network,
        permission: "locations.view_location",
      },
      {
        to: "/floor-plans",
        labelKey: "nav.floorPlans",
        icon: MapIcon,
        permission: "locations.view_floorplan",
      },
      {
        to: "/sites-map",
        labelKey: "nav.sitesMap",
        icon: MapPinned,
        permission: "work.view_workorder",
      },
    ],
  },
  {
    id: "reliability",
    labelKey: "nav.modules.reliability",
    icon: ShieldCheck,
    pages: [
      {
        to: "/failures/to-classify",
        labelKey: "nav.failuresToClassify",
        icon: ListTodo,
        permission: "work.change_failurecode",
      },
      {
        to: "/reliability/fmeas",
        labelKey: "nav.reliability",
        icon: ShieldCheck,
        permission: "reliability.view_fmea",
      },
      {
        to: "/reliability/weibull",
        labelKey: "nav.weibull",
        icon: TrendingDown,
        permission: "reliability.view_weibullanalysis",
      },
      {
        to: "/safety/incidents",
        labelKey: "nav.incidents",
        icon: TriangleAlert,
        permission: "work.view_safetyincident",
      },
    ],
  },
  {
    id: "stock",
    labelKey: "nav.modules.stock",
    icon: Boxes,
    pages: [
      { to: "/items", labelKey: "nav.items", icon: Package, permission: "inventory.view_item" },
      { to: "/stock", labelKey: "nav.stock", icon: Boxes, permission: "inventory.view_itemstock" },
      {
        to: "/stock/movements",
        labelKey: "stock.nav.movements",
        icon: ArrowLeftRight,
        permission: "inventory.view_stockmovement",
      },
      {
        to: "/stock/analyses",
        labelKey: "stock.nav.analyses",
        icon: ChartPie,
        permission: "inventory.view_stockmovement",
      },
      {
        to: "/stock/receptions",
        labelKey: "nav.receptions",
        icon: PackageCheck,
        permission: "purchasing.view_receipt",
      },
      {
        to: "/stock/counts",
        labelKey: "nav.counts",
        icon: ClipboardCheck,
        permission: "inventory.view_stockcount",
      },
      {
        to: "/stock/proposals",
        labelKey: "nav.proposals",
        icon: RefreshCw,
        permission: "purchasing.view_purchaserequest",
        also: ["/stock/replenishment"],
      },
      {
        to: "/stock/rotables",
        labelKey: "stock.nav.rotables",
        icon: Recycle,
        permission: "inventory.view_serialunit",
        also: ["/stock/serial-units"],
      },
      {
        to: "/stock/classification",
        labelKey: "nav.itemClassification",
        icon: Layers,
        permission: "inventory.view_itemstock",
      },
      {
        to: "/administration/warehouses",
        labelKey: "nav.warehouses",
        icon: Warehouse,
        permission: "inventory.view_warehouse",
      },
    ],
  },
  {
    id: "purchasing",
    labelKey: "nav.purchasing",
    icon: ShoppingCart,
    pages: [
      {
        to: "/purchasing/requests",
        labelKey: "nav.purchaseRequests",
        icon: ShoppingCart,
        permission: "purchasing.view_purchaserequest",
      },
      {
        to: "/purchasing/orders",
        labelKey: "nav.purchaseOrders",
        icon: FileCheck,
        permission: "purchasing.view_purchaseorder",
      },
      {
        to: "/purchasing/rfqs",
        labelKey: "nav.rfqs",
        icon: Scale,
        permission: "purchasing.view_rfq",
      },
      {
        to: "/purchasing/tracking",
        labelKey: "nav.orderTracking",
        icon: Truck,
        permission: "purchasing.view_purchaseorder",
      },
      {
        to: "/purchasing/non-conformities",
        labelKey: "nav.nonconformities",
        icon: ShieldAlert,
        permission: "purchasing.view_nonconformity",
      },
      {
        to: "/purchasing/supplier-ranking",
        labelKey: "nav.supplierRanking",
        icon: Trophy,
        permission: "purchasing.view_supplieritem",
        also: ["/purchasing/scoring"],
      },
      {
        to: "/purchasing/supply-risks",
        labelKey: "nav.supplyRisks",
        icon: TriangleAlert,
        permission: "purchasing.view_supplieritem",
      },
      {
        to: "/purchasing/contracts",
        labelKey: "nav.contracts",
        icon: FileSignature,
        permission: "purchasing.view_contract",
      },
      { to: "/companies", labelKey: "nav.companies", icon: Truck, permission: "core.view_company" },
    ],
  },
  {
    id: "people",
    labelKey: "nav.people",
    icon: IdCard,
    pages: [
      { to: "/employees", labelKey: "nav.employees", icon: IdCard, anyPermission: PEOPLE_READ },
      { to: "/org-chart", labelKey: "nav.orgChart", icon: Network, anyPermission: PEOPLE_READ },
      { to: "/teams", labelKey: "nav.teams", icon: Users, permission: "people.view_team" },
      {
        to: "/teams/schedules",
        labelKey: "nav.teamSchedules",
        icon: CalendarCog,
        permission: "people.view_workcalendar",
      },
      {
        to: "/on-call",
        labelKey: "nav.onCall",
        icon: PhoneCall,
        permission: "people.view_oncallshift",
      },
      {
        to: "/skills",
        labelKey: "nav.skills",
        icon: Award,
        permission: "people.view_employeeskill",
      },
      {
        to: "/certifications",
        labelKey: "nav.certifications",
        icon: BadgeCheck,
        permission: "people.view_certification",
      },
      {
        to: "/trainings",
        labelKey: "nav.trainings",
        icon: GraduationCap,
        permission: "people.view_training",
      },
      {
        to: "/timesheets",
        labelKey: "nav.timesheets",
        icon: Clock,
        anyPermission: [
          "work.fill_own_timesheet",
          "work.validate_timesheet",
          "work.validate_team_timesheet",
        ],
      },
    ],
  },
  {
    id: "steering",
    labelKey: "nav.modules.steering",
    icon: ChartLine,
    pages: [
      {
        to: "/indicators",
        labelKey: "nav.indicators",
        icon: ChartColumn,
        permission: "work.view_workorder",
      },
      {
        to: "/reports",
        labelKey: "nav.reports",
        icon: FileText,
        anyPermission: [
          "work.view_workorder",
          "inventory.view_stockmovement",
          "purchasing.view_purchaseorder",
        ],
      },
    ],
  },
  {
    id: "administration",
    labelKey: "nav.administration",
    icon: Settings,
    pages: [
      {
        to: "/administration/organisation",
        labelKey: "nav.organisation",
        icon: Factory,
        permission: "core.view_organisation",
        group: "access",
      },
      {
        to: "/administration/sites",
        labelKey: "nav.sites",
        icon: Building2,
        permission: "core.change_site",
        group: "access",
      },
      {
        to: "/administration/users",
        labelKey: "nav.users",
        icon: UsersRound,
        permission: "core.view_user",
        group: "access",
      },
      {
        to: "/administration/roles",
        labelKey: "nav.roles",
        icon: ShieldCheck,
        permission: "core.view_role",
        group: "access",
      },
      {
        to: "/administration/audit-log",
        labelKey: "nav.auditLog",
        icon: History,
        permission: "core.view_auditlogentry",
        group: "access",
      },
      {
        to: "/administration/integrations",
        labelKey: "nav.integrations",
        icon: KeyRound,
        permission: "core.view_integrationclient",
        group: "access",
      },
      {
        to: "/administration/lookups",
        labelKey: "nav.lookups",
        icon: ListTree,
        permission: "core.change_lookupvalue",
        group: "reference",
      },
      {
        to: "/administration/units",
        labelKey: "nav.units",
        icon: Ruler,
        permission: "core.change_unitofmeasure",
        group: "reference",
      },
      {
        to: "/administration/cost-centers",
        labelKey: "nav.costCenters",
        icon: Landmark,
        permission: "core.view_costcenter",
        group: "reference",
      },
      {
        to: "/administration/numbering",
        labelKey: "nav.numbering",
        icon: Hash,
        permission: "core.view_numberingsequence",
        group: "reference",
      },
      {
        to: "/administration/holidays",
        labelKey: "nav.holidays",
        icon: CalendarDays,
        permission: "people.change_holiday",
        group: "reference",
      },
      {
        to: "/administration/imports",
        labelKey: "nav.imports",
        icon: FileUp,
        anyPermission: [
          "core.add_company",
          "locations.add_location",
          "assets.add_asset",
          "inventory.add_item",
          "people.add_employee",
          "people.add_laborrate",
          "people.add_employeerate",
        ],
        group: "reference",
      },
      {
        to: "/administration/asset-classes",
        labelKey: "nav.assetClasses",
        icon: Shapes,
        permission: "assets.change_assetclass",
        group: "assets",
      },
      {
        to: "/administration/products",
        labelKey: "nav.products",
        icon: Boxes,
        permission: "assets.change_product",
        group: "assets",
      },
      {
        to: "/administration/criticality-grid",
        labelKey: "nav.criticalityGrid",
        icon: Gauge,
        permission: "assets.change_criticalitygrid",
        group: "assets",
      },
      {
        to: "/administration/item-categories",
        labelKey: "nav.itemCategories",
        icon: Layers,
        permission: "inventory.change_itemcategory",
        group: "assets",
      },
      {
        to: "/administration/workflow",
        labelKey: "nav.workflow",
        icon: GitBranch,
        permission: "work.change_workorderstatus",
        group: "work",
      },
      {
        to: "/administration/failure-codes",
        labelKey: "nav.failureCodes",
        icon: Bug,
        permission: "work.change_failurecode",
        group: "work",
      },
      {
        to: "/administration/fmea-grid",
        labelKey: "nav.fmeaGrid",
        icon: SlidersHorizontal,
        permission: "reliability.view_fmeagrid",
        group: "work",
      },
      {
        to: "/administration/people-settings",
        labelKey: "nav.peopleSettings",
        icon: Briefcase,
        permission: "people.change_department",
        group: "work",
      },
      {
        to: "/administration/labor-rates",
        labelKey: "nav.laborRates",
        icon: Coins,
        permission: "people.view_laborrate",
        group: "work",
      },
    ],
  },
];

export const ADMIN_GROUPS: AdminGroup[] = ["access", "reference", "assets", "work"];

export function canSeePage(me: Me | undefined, page: ModulePage): boolean {
  return (
    (!page.permission || hasPerm(me, page.permission)) &&
    (!page.anyPermission || page.anyPermission.some((perm) => hasPerm(me, perm)))
  );
}

/** Modules et pages visibles de l'utilisateur ; un module sans page visible disparaît. */
export function visibleModules(me: Me | undefined): AppModule[] {
  return MODULES.map((module) => ({
    ...module,
    pages: module.pages.filter((page) => canSeePage(me, page)),
  })).filter((module) => module.pages.length > 0);
}

export function allPages(modules: AppModule[]): ModulePage[] {
  return modules.flatMap((module) => module.pages);
}

const covers = (prefix: string, pathname: string) =>
  prefix === "/" ? pathname === "/" : pathname === prefix || pathname.startsWith(`${prefix}/`);

/** Page (et son module) de l'adresse : le préfixe le plus long l'emporte (`/stock/movements`
 *  plutôt que `/stock`), fiches comprises (`/assets/…` → Machines). */
export function locate(
  pathname: string,
  modules: AppModule[],
): { module: AppModule; page: ModulePage } | null {
  let best: { module: AppModule; page: ModulePage; length: number } | null = null;
  for (const module of modules) {
    for (const page of module.pages) {
      for (const prefix of [page.to, ...(page.also ?? [])]) {
        if (covers(prefix, pathname) && (!best || prefix.length > best.length)) {
          best = { module, page, length: prefix.length };
        }
      }
    }
  }
  return best && { module: best.module, page: best.page };
}
