import type { QueryClient } from "@tanstack/react-query";
import {
  createRootRouteWithContext,
  createRoute,
  createRouter,
  lazyRouteComponent,
  Outlet,
  redirect,
} from "@tanstack/react-router";
import { AppShell } from "@/components/layout/AppShell";
import { ForgotPasswordPage } from "@/features/auth/ForgotPasswordPage";
import { LoginPage } from "@/features/auth/LoginPage";
import { ResetPasswordPage } from "@/features/auth/ResetPasswordPage";
import { HomePage } from "@/features/home/HomePage";
import { RolePage } from "@/features/roles/RolePage";
import { CompanyPage } from "@/features/companies/CompanyPage";
import { LocationsPage, type ExplorerSearch } from "@/features/locations/LocationsPage";
import type { FloorPlanSearch } from "@/features/floor-plans/FloorPlansPage";
import { KpiPage, type KpiSearch } from "@/features/kpis/KpiPage";
import { CountSheetPage } from "@/features/stock/CountSheetPage";
import { SerialUnitPage } from "@/features/serials/SerialUnitPage";
import { StockPage, type StockSearch } from "@/features/stock/StockPage";
import { NonConformitiesPage } from "@/features/purchasing/NonConformitiesPage";
import { PurchaseOrderPage } from "@/features/purchasing/PurchaseOrderPage";
import { PurchaseRequestPage } from "@/features/purchasing/PurchaseRequestPage";
import { RfqPage } from "@/features/purchasing/rfqs/RfqPage";
import { FmeaPage } from "@/features/reliability/FmeaPage";
import { WeibullPage } from "@/features/reliability/weibull/WeibullPage";
import { PERIOD_PRESETS } from "@/features/kpis/api";
import { ItemPage } from "@/features/items/ItemPage";
import { EmployeePage } from "@/features/employees/EmployeePage";
import { ReferenceSearchPage } from "@/features/items/ReferenceSearchPage";
import { AssetPage } from "@/features/assets/AssetPage";
import { TemplatePage } from "@/features/machine-templates/TemplatePage";
import { WorkOrderPage } from "@/features/work-orders/WorkOrderPage";
import { MonitoringPage, type MonitoringSearch } from "@/features/monitoring/MonitoringPage";
import { MyWorkOrdersPage } from "@/features/terrain/MyWorkOrdersPage";
import { checkSession, type TerrainUser } from "@/features/terrain/offline/session";
import { TerrainRequestPage } from "@/features/terrain/RequestPage";
import { TerrainScanPage } from "@/features/terrain/ScanPage";
import { TerrainShell } from "@/features/terrain/TerrainShell";
import { TerrainSyncPage } from "@/features/terrain/SyncPage";
import { TerrainWorkOrderPage } from "@/features/terrain/WorkOrderPage";
import { WorkOrdersPage, type WorkOrdersSearch } from "@/features/work-orders/WorkOrdersPage";
import { hasPerm } from "@/lib/auth/permissions";
import { ensureSession, meQuery } from "@/lib/auth/session";

export type RouterContext = { queryClient: QueryClient };

const rootRoute = createRootRouteWithContext<RouterContext>()({ component: Outlet });

export const loginRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/login",
  validateSearch: (search: Record<string, unknown>): { redirect?: string } => ({
    redirect: typeof search.redirect === "string" ? search.redirect : undefined,
  }),
  component: LoginPage,
});

/** Pages publiques du mot de passe (hors zone connectée). */
const passwordResetRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/password-reset",
  component: ForgotPasswordPage,
});

const passwordResetConfirmRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/password-reset/confirm",
  validateSearch: (search: Record<string, unknown>): { uid?: string; token?: string } => ({
    uid: typeof search.uid === "string" ? search.uid : undefined,
    token: typeof search.token === "string" ? search.token : undefined,
  }),
  component: ResetPasswordPage,
});

/** Zone connectée : toutes les pages de l'application en sont des enfants. */
export const appRoute = createRoute({
  getParentRoute: () => rootRoute,
  id: "app",
  beforeLoad: async ({ context, location }) => {
    const me = await ensureSession(context.queryClient);
    if (!me) throw redirect({ to: "/login", search: { redirect: location.href } });
  },
  component: AppShell,
});

const homeRoute = createRoute({ getParentRoute: () => appRoute, path: "/", component: HomePage });

/**
 * Application terrain (lot 26.3, E81) : hors de la zone connectée, avec sa propre garde. Une panne
 * de réseau ne renvoie pas vers la connexion : le dernier utilisateur du téléphone continue avec
 * ses données locales.
 */
export const terrainRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/terrain",
  beforeLoad: async ({ context, location }): Promise<{ terrainUser: TerrainUser }> => {
    const session = await checkSession(context.queryClient);
    if (session.state === "anonymous") {
      throw redirect({ to: "/login", search: { redirect: location.href } });
    }
    return {
      terrainUser:
        session.state === "online"
          ? { id: session.me.id, full_name: session.me.full_name }
          : session.user,
    };
  },
  component: TerrainShell,
});

const terrainHomeRoute = createRoute({
  getParentRoute: () => terrainRoute,
  path: "/",
  component: MyWorkOrdersPage,
});

const terrainWorkOrderRoute = createRoute({
  getParentRoute: () => terrainRoute,
  path: "work-orders/$workOrderId",
  component: TerrainWorkOrderPage,
});

const terrainScanRoute = createRoute({
  getParentRoute: () => terrainRoute,
  path: "scan",
  component: TerrainScanPage,
});

const terrainRequestRoute = createRoute({
  getParentRoute: () => terrainRoute,
  path: "request",
  validateSearch: (search: Record<string, unknown>): { asset?: string } => ({
    asset: typeof search.asset === "string" ? search.asset : undefined,
  }),
  component: TerrainRequestPage,
});

const terrainSyncRoute = createRoute({
  getParentRoute: () => terrainRoute,
  path: "sync",
  component: TerrainSyncPage,
});

/** Garde de route : renvoie vers l'accueil sans la permission (sur au moins un site). */
function requirePermission(perm: string) {
  return async ({ context }: { context: RouterContext }) => {
    const me = await context.queryClient.ensureQueryData(meQuery);
    if (!hasPerm(me, perm)) throw redirect({ to: "/" });
  };
}

/** L'une des permissions suffit (ex. personnel : tout, son équipe ou sa propre fiche). */
function requireAnyPermission(perms: string[]) {
  return async ({ context }: { context: RouterContext }) => {
    const me = await context.queryClient.ensureQueryData(meQuery);
    if (!perms.some((perm) => hasPerm(me, perm))) throw redirect({ to: "/" });
  };
}

const EMPLOYEE_READ = [
  "people.view_employee",
  "people.view_team_employee",
  "people.view_own_employee",
];

const sitesRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/administration/sites",
  beforeLoad: requirePermission("core.change_site"),
  component: lazyRouteComponent(() => import("@/features/sites/SitesPage"), "SitesPage"),
});

const usersRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/administration/users",
  beforeLoad: requirePermission("core.view_user"),
  component: lazyRouteComponent(() => import("@/features/users/UsersPage"), "UsersPage"),
});

const rolesRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/administration/roles",
  beforeLoad: requirePermission("core.view_role"),
  component: lazyRouteComponent(() => import("@/features/roles/RolesPage"), "RolesPage"),
});

const roleRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/administration/roles/$roleId",
  beforeLoad: requirePermission("core.view_role"),
  component: function RoleRoute() {
    const { roleId } = roleRoute.useParams();
    return <RolePage roleId={roleId} />;
  },
});

const lookupsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/administration/lookups",
  beforeLoad: requirePermission("core.change_lookupvalue"),
  component: lazyRouteComponent(
    () => import("@/features/reference/lookups/LookupsPage"),
    "LookupsPage",
  ),
});

const unitsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/administration/units",
  beforeLoad: requirePermission("core.change_unitofmeasure"),
  component: lazyRouteComponent(() => import("@/features/reference/units/UnitsPage"), "UnitsPage"),
});

/** Administration › Clés d'API (lot 24.3). */
const integrationClientsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/administration/integrations",
  beforeLoad: requirePermission("core.view_integrationclient"),
  component: lazyRouteComponent(
    () => import("@/features/integrations/IntegrationClientsPage"),
    "IntegrationClientsPage",
  ),
});

const costCentersRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/administration/cost-centers",
  beforeLoad: requirePermission("core.view_costcenter"),
  component: lazyRouteComponent(
    () => import("@/features/reference/cost-centers/CostCentersPage"),
    "CostCentersPage",
  ),
});

const organisationRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/administration/organisation",
  beforeLoad: requirePermission("core.view_organisation"),
  component: lazyRouteComponent(
    () => import("@/features/reference/organisation/OrganisationPage"),
    "OrganisationPage",
  ),
});

const numberingRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/administration/numbering",
  beforeLoad: requirePermission("core.view_numberingsequence"),
  component: lazyRouteComponent(
    () => import("@/features/reference/numbering/NumberingPage"),
    "NumberingPage",
  ),
});

const auditLogRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/administration/audit-log",
  beforeLoad: requirePermission("core.view_auditlogentry"),
  component: lazyRouteComponent(() => import("@/features/audit/AuditLogPage"), "AuditLogPage"),
});

const companiesRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/companies",
  beforeLoad: requirePermission("core.view_company"),
  component: lazyRouteComponent(
    () => import("@/features/companies/CompaniesPage"),
    "CompaniesPage",
  ),
});

const companyRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/companies/$companyId",
  beforeLoad: requirePermission("core.view_company"),
  component: function CompanyRoute() {
    const { companyId } = companyRoute.useParams();
    return <CompanyPage companyId={companyId} />;
  },
});

const notificationPreferencesRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/account/notifications",
  component: lazyRouteComponent(
    () => import("@/features/notifications/NotificationPreferencesPage"),
    "NotificationPreferencesPage",
  ),
});

const importsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/administration/imports",
  component: lazyRouteComponent(() => import("@/features/imports/ImportsPage"), "ImportsPage"),
});

const optionalString = (value: unknown) => (typeof value === "string" ? value : undefined);

/** Explorateur des emplacements ; l'élément choisi est dans l'adresse (lien, recherche Ctrl+K). */
const locationsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/locations",
  validateSearch: (search: Record<string, unknown>): ExplorerSearch => ({
    site: optionalString(search.site),
    location: optionalString(search.location),
    asset: optionalString(search.asset),
  }),
  beforeLoad: requirePermission("locations.view_location"),
  component: function LocationsRoute() {
    return <LocationsPage search={locationsRoute.useSearch()} />;
  },
});

const floorPlansRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/floor-plans",
  validateSearch: (search: Record<string, unknown>): FloorPlanSearch => ({
    site: optionalString(search.site),
    plan: optionalString(search.plan),
    asset: optionalString(search.asset),
  }),
  beforeLoad: requirePermission("locations.view_floorplan"),
  component: lazyRouteComponent(
    () => import("@/features/floor-plans/FloorPlansRoute"),
    "FloorPlansRoute",
  ),
});

const assetClassesRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/administration/asset-classes",
  beforeLoad: requirePermission("assets.view_assetclass"),
  component: lazyRouteComponent(
    () => import("@/features/asset-classes/AssetClassesPage"),
    "AssetClassesPage",
  ),
});

const itemCategoriesRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/administration/item-categories",
  beforeLoad: requirePermission("inventory.view_itemcategory"),
  component: lazyRouteComponent(
    () => import("@/features/item-categories/ItemCategoriesPage"),
    "ItemCategoriesPage",
  ),
});

const criticalityGridRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/administration/criticality-grid",
  beforeLoad: requirePermission("assets.view_criticalitygrid"),
  component: lazyRouteComponent(
    () => import("@/features/asset-classes/CriticalityGridPage"),
    "CriticalityGridPage",
  ),
});

const assetsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/assets",
  beforeLoad: requirePermission("assets.view_asset"),
  component: lazyRouteComponent(() => import("@/features/assets/AssetsPage"), "AssetsPage"),
});

const assetRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/assets/$assetId",
  beforeLoad: requirePermission("assets.view_asset"),
  // Onglet à ouvrir (ex. « Paramètres et recettes » depuis une alerte, lot 18).
  validateSearch: (search: Record<string, unknown>): { tab?: string } => ({
    tab: typeof search.tab === "string" ? search.tab : undefined,
  }),
  component: function AssetRoute() {
    const { assetId } = assetRoute.useParams();
    const { tab } = assetRoute.useSearch();
    return <AssetPage key={assetId} assetId={assetId} initialTab={tab} />;
  },
});

const parameterChangesRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/parameter-changes",
  beforeLoad: requirePermission("assets.view_parameterchange"),
  component: lazyRouteComponent(
    () => import("@/features/parameters/ParameterChangesPage"),
    "ParameterChangesPage",
  ),
});

const productsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/administration/products",
  beforeLoad: requirePermission("assets.view_product"),
  component: lazyRouteComponent(() => import("@/features/parameters/ProductsPage"), "ProductsPage"),
});

const laborRatesRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/administration/labor-rates",
  beforeLoad: requirePermission("people.view_laborrate"),
  component: lazyRouteComponent(
    () => import("@/features/labor-rates/LaborRatesPage"),
    "LaborRatesPage",
  ),
});

const peopleSettingsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/administration/people-settings",
  beforeLoad: requirePermission("people.view_department"),
  component: lazyRouteComponent(
    () => import("@/features/people-settings/PeopleSettingsPage"),
    "PeopleSettingsPage",
  ),
});

const teamSchedulesRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/teams/schedules",
  beforeLoad: requirePermission("people.view_workcalendar"),
  component: lazyRouteComponent(
    () => import("@/features/calendars/ShiftCalendarsPage"),
    "ShiftCalendarsPage",
  ),
});

const pmPlansRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/preventive/plans",
  beforeLoad: requirePermission("preventive.view_pmplan"),
  component: lazyRouteComponent(() => import("@/features/preventive/PmPlansPage"), "PmPlansPage"),
});

const forecastRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/preventive/forecast",
  beforeLoad: requirePermission("preventive.view_pmplan"),
  component: lazyRouteComponent(() => import("@/features/preventive/ForecastPage"), "ForecastPage"),
});

const routesRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/preventive/routes",
  beforeLoad: requirePermission("preventive.view_inspectionroute"),
  component: lazyRouteComponent(() => import("@/features/preventive/RoutesPage"), "RoutesPage"),
});

const jobPlansRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/preventive/job-plans",
  beforeLoad: requirePermission("preventive.view_jobplan"),
  component: lazyRouteComponent(() => import("@/features/preventive/JobPlansPage"), "JobPlansPage"),
});

const certificationsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/certifications",
  beforeLoad: requirePermission("people.view_certification"),
  component: lazyRouteComponent(
    () => import("@/features/certifications/CertificationsPage"),
    "CertificationsPage",
  ),
});

/** Mon espace (lot 24.3) : pour tout compte ; vide sans fiche du personnel. */
const mySpaceRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/me",
  component: lazyRouteComponent(() => import("@/features/me/MySpacePage"), "MySpacePage"),
});

/** Feuilles de temps (lot 24.2) : ma semaine, feuilles à valider. */
const timesheetsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/timesheets",
  beforeLoad: requireAnyPermission([
    "work.fill_own_timesheet",
    "work.validate_timesheet",
    "work.validate_team_timesheet",
  ]),
  component: lazyRouteComponent(
    () => import("@/features/timesheets/TimesheetsPage"),
    "TimesheetsPage",
  ),
});

/** Formations (lot 24.1) : plan annuel, formations, règle 20. */
const trainingsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/trainings",
  beforeLoad: requirePermission("people.view_training"),
  component: lazyRouteComponent(
    () => import("@/features/trainings/TrainingsPage"),
    "TrainingsPage",
  ),
});

const skillsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/skills",
  beforeLoad: requirePermission("people.view_employeeskill"),
  component: lazyRouteComponent(
    () => import("@/features/skills/SkillsMatrixPage"),
    "SkillsMatrixPage",
  ),
});

const onCallRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/on-call",
  beforeLoad: requirePermission("people.view_oncallshift"),
  component: lazyRouteComponent(() => import("@/features/calendars/OnCallPage"), "OnCallPage"),
});

const holidaysRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/administration/holidays",
  beforeLoad: requirePermission("people.view_holiday"),
  component: lazyRouteComponent(() => import("@/features/calendars/HolidaysPage"), "HolidaysPage"),
});

const teamsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/teams",
  beforeLoad: requirePermission("people.view_team"),
  component: lazyRouteComponent(() => import("@/features/teams/TeamsPage"), "TeamsPage"),
});

const employeesRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/employees",
  beforeLoad: requireAnyPermission(EMPLOYEE_READ),
  component: lazyRouteComponent(
    () => import("@/features/employees/EmployeesPage"),
    "EmployeesPage",
  ),
});

const employeeRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/employees/$employeeId",
  beforeLoad: requireAnyPermission(EMPLOYEE_READ),
  component: function EmployeeRoute() {
    const { employeeId } = employeeRoute.useParams();
    return <EmployeePage key={employeeId} employeeId={employeeId} />;
  },
});

const orgChartRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/org-chart",
  validateSearch: (search: Record<string, unknown>): { focus?: string } => ({
    focus: typeof search.focus === "string" ? search.focus : undefined,
  }),
  beforeLoad: requireAnyPermission(EMPLOYEE_READ),
  component: lazyRouteComponent(() => import("@/features/employees/OrgChartPage"), "OrgChartPage"),
});

const itemsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/items",
  beforeLoad: requirePermission("inventory.view_item"),
  component: lazyRouteComponent(() => import("@/features/items/ItemsPage"), "ItemsPage"),
});

const stockRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/stock",
  beforeLoad: requirePermission("inventory.view_itemstock"),
  validateSearch: (search: Record<string, unknown>): StockSearch => ({
    alert:
      search.alert === "below_reorder_point" || search.alert === "below_safety_stock"
        ? search.alert
        : undefined,
  }),
  component: function StockRoute() {
    return <StockPage search={stockRoute.useSearch()} />;
  },
});

const movementsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/stock/movements",
  beforeLoad: requirePermission("inventory.view_stockmovement"),
  component: lazyRouteComponent(() => import("@/features/stock/MovementsPage"), "MovementsPage"),
});

const contractsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/purchasing/contracts",
  beforeLoad: requirePermission("purchasing.view_contract"),
  component: lazyRouteComponent(
    () => import("@/features/purchasing/ContractsPage"),
    "ContractsPage",
  ),
});

const purchaseRequestsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/purchasing/requests",
  beforeLoad: requirePermission("purchasing.view_purchaserequest"),
  component: lazyRouteComponent(
    () => import("@/features/purchasing/PurchaseRequestsPage"),
    "PurchaseRequestsPage",
  ),
});

const purchaseRequestRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/purchasing/requests/$requestId",
  beforeLoad: requirePermission("purchasing.view_purchaserequest"),
  component: function PurchaseRequestRoute() {
    const { requestId } = purchaseRequestRoute.useParams();
    return <PurchaseRequestPage key={requestId} requestId={requestId} />;
  },
});

const purchaseOrdersRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/purchasing/orders",
  beforeLoad: requirePermission("purchasing.view_purchaseorder"),
  component: lazyRouteComponent(
    () => import("@/features/purchasing/PurchaseOrdersPage"),
    "PurchaseOrdersPage",
  ),
});

const receptionsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/stock/receptions",
  beforeLoad: requirePermission("purchasing.view_receipt"),
  component: lazyRouteComponent(
    () => import("@/features/purchasing/ReceptionsPage"),
    "ReceptionsPage",
  ),
});

const nonConformitiesRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/purchasing/non-conformities",
  beforeLoad: requirePermission("purchasing.view_nonconformity"),
  validateSearch: (search: Record<string, unknown>): { nc?: string } => ({
    nc: typeof search.nc === "string" ? search.nc : undefined,
  }),
  component: function NonConformitiesRoute() {
    const { nc } = nonConformitiesRoute.useSearch();
    return <NonConformitiesPage openId={nc} />;
  },
});

const supplierRankingRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/purchasing/supplier-ranking",
  beforeLoad: requirePermission("purchasing.view_supplieritem"),
  component: lazyRouteComponent(
    () => import("@/features/purchasing/SupplierRankingPage"),
    "SupplierRankingPage",
  ),
});

/** Carte des sites (lot 25.3) : sites géolocalisés et leur résumé. */
const sitesMapRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/sites-map",
  beforeLoad: requirePermission("work.view_workorder"),
  component: lazyRouteComponent(() => import("@/features/maps/SitesMapPage"), "SitesMapPage"),
});

/** Surveillance (lot 27.1) : alertes de mesure, tournée de relevés, import CSV. */
const monitoringRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/monitoring",
  validateSearch: (search: Record<string, unknown>): MonitoringSearch => ({
    tab:
      search.tab === "round" || search.tab === "import" || search.tab === "alerts"
        ? search.tab
        : undefined,
    alert: typeof search.alert === "string" ? search.alert : undefined,
  }),
  beforeLoad: requireAnyPermission([
    "monitoring.view_measurementalert",
    "monitoring.add_measurement",
  ]),
  component: function MonitoringRoute() {
    const search = monitoringRoute.useSearch();
    return <MonitoringPage search={search} />;
  },
});

/** Santé des machines (lot 28.2) : matrice Santé × Criticité, machines d'une case. */
const healthRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/health",
  beforeLoad: requirePermission("monitoring.view_measurementpoint"),
  component: lazyRouteComponent(() => import("@/features/health/HealthPage"), "HealthPage"),
});

/** Rapports (lot 25.2) : catalogue, export PDF ou Excel en tâche de fond. */
const reportsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/reports",
  component: lazyRouteComponent(() => import("@/features/reports/ReportsPage"), "ReportsPage"),
});

/** Stock › Analyses (lot 25.1) : valeur, rotation, service, ruptures, ABC × criticité, dormant. */
const stockAnalysesRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/stock/analyses",
  beforeLoad: requirePermission("inventory.view_stockmovement"),
  component: lazyRouteComponent(() => import("@/features/stock/AnalysesPage"), "AnalysesPage"),
});

const classificationRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/stock/classification",
  beforeLoad: requirePermission("inventory.view_item"),
  component: lazyRouteComponent(
    () => import("@/features/stock/ClassificationPage"),
    "ClassificationPage",
  ),
});

const countsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/stock/counts",
  beforeLoad: requirePermission("inventory.view_stockcount"),
  component: lazyRouteComponent(() => import("@/features/stock/CountsPage"), "CountsPage"),
});

const proposalsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/stock/proposals",
  beforeLoad: requirePermission("purchasing.view_purchaserequest"),
  component: lazyRouteComponent(() => import("@/features/stock/ProposalsPage"), "ProposalsPage"),
});

const replenishmentSettingsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/stock/replenishment/settings",
  beforeLoad: requirePermission("inventory.view_itemstock"),
  component: lazyRouteComponent(
    () => import("@/features/stock/ReplenishmentSettingsPage"),
    "ReplenishmentSettingsPage",
  ),
});

const supplyRisksRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/purchasing/supply-risks",
  beforeLoad: requirePermission("purchasing.view_supplieritem"),
  component: lazyRouteComponent(
    () => import("@/features/purchasing/SupplyRisksPage"),
    "SupplyRisksPage",
  ),
});

const countSheetRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/stock/counts/$countId",
  beforeLoad: requirePermission("inventory.view_stockcount"),
  component: function CountSheetRoute() {
    const { countId } = countSheetRoute.useParams();
    return <CountSheetPage key={countId} countId={countId} />;
  },
});

const serialUnitRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/stock/serial-units/$unitId",
  beforeLoad: requirePermission("inventory.view_serialunit"),
  component: function SerialUnitRoute() {
    const { unitId } = serialUnitRoute.useParams();
    return <SerialUnitPage key={unitId} unitId={unitId} />;
  },
});

const rotablesRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/stock/rotables",
  beforeLoad: requirePermission("inventory.view_serialunit"),
  component: lazyRouteComponent(() => import("@/features/serials/RotablesPage"), "RotablesPage"),
});

const itemScoringRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/stock/classification/weights",
  beforeLoad: requirePermission("inventory.view_itemscoring"),
  component: lazyRouteComponent(
    () => import("@/features/stock/ItemScoringPage"),
    "ItemScoringPage",
  ),
});

const scoringRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/purchasing/scoring",
  beforeLoad: requirePermission("purchasing.view_supplierscoring"),
  component: lazyRouteComponent(() => import("@/features/purchasing/ScoringPage"), "ScoringPage"),
});

const orderTrackingRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/purchasing/tracking",
  beforeLoad: requirePermission("purchasing.view_purchaseorder"),
  component: lazyRouteComponent(
    () => import("@/features/purchasing/OrderTrackingPage"),
    "OrderTrackingPage",
  ),
});

/** Incidents et presque-accidents (lot 23.2). */
const incidentsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/safety/incidents",
  beforeLoad: requirePermission("work.view_safetyincident"),
  component: lazyRouteComponent(
    () => import("@/features/safety/incidents/IncidentsPage"),
    "IncidentsPage",
  ),
});

/** Fiabilité (lot 22) : AMDEC et grille. */
const fmeasRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/reliability/fmeas",
  beforeLoad: requirePermission("reliability.view_fmea"),
  component: lazyRouteComponent(() => import("@/features/reliability/FmeasPage"), "FmeasPage"),
});

/** Loi de Weibull (lot 29.2). */
const weibullRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/reliability/weibull",
  beforeLoad: requirePermission("reliability.view_weibullanalysis"),
  validateSearch: (search: Record<string, unknown>): { asset?: string; assetClass?: string } => ({
    asset: typeof search.asset === "string" ? search.asset : undefined,
    assetClass: typeof search.assetClass === "string" ? search.assetClass : undefined,
  }),
  component: function WeibullRoute() {
    const search = weibullRoute.useSearch();
    return <WeibullPage asset={search.asset} assetClass={search.assetClass} />;
  },
});

const fmeaRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/reliability/fmeas/$fmeaId",
  beforeLoad: requirePermission("reliability.view_fmea"),
  component: function FmeaRoute() {
    const { fmeaId } = fmeaRoute.useParams();
    return <FmeaPage key={fmeaId} fmeaId={fmeaId} />;
  },
});

const fmeaGridRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/administration/fmea-grid",
  beforeLoad: requirePermission("reliability.view_fmeagrid"),
  component: lazyRouteComponent(
    () => import("@/features/reliability/FmeaGridPage"),
    "FmeaGridPage",
  ),
});

/** Demandes de prix (lot 21) : « ?new=1 » ouvre la création (avec `item` ou `lines`). */
const rfqsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/purchasing/rfqs",
  beforeLoad: requirePermission("purchasing.view_rfq"),
  validateSearch: (
    search: Record<string, unknown>,
  ): { new?: string; item?: string; lines?: string } => ({
    new: search.new != null ? String(search.new) : undefined,
    item: optionalString(search.item),
    lines: optionalString(search.lines),
  }),
  component: lazyRouteComponent(() => import("@/features/purchasing/rfqs/RfqsPage"), "RfqsPage"),
});

const rfqRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/purchasing/rfqs/$rfqId",
  beforeLoad: requirePermission("purchasing.view_rfq"),
  component: function RfqRoute() {
    const { rfqId } = rfqRoute.useParams();
    return <RfqPage key={rfqId} rfqId={rfqId} />;
  },
});

const purchaseOrderRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/purchasing/orders/$orderId",
  beforeLoad: requirePermission("purchasing.view_purchaseorder"),
  component: function PurchaseOrderRoute() {
    const { orderId } = purchaseOrderRoute.useParams();
    return <PurchaseOrderPage key={orderId} orderId={orderId} />;
  },
});

const warehousesRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/administration/warehouses",
  beforeLoad: requirePermission("inventory.view_warehouse"),
  component: lazyRouteComponent(() => import("@/features/stock/WarehousesPage"), "WarehousesPage"),
});

const referenceSearchRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/items/by-reference",
  validateSearch: (search: Record<string, unknown>): { ref?: string } => ({
    ref: optionalString(search.ref),
  }),
  beforeLoad: requirePermission("inventory.view_item"),
  component: function ReferenceSearchRoute() {
    const { ref } = referenceSearchRoute.useSearch();
    return <ReferenceSearchPage reference={ref ?? ""} />;
  },
});

const itemRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/items/$itemId",
  beforeLoad: requirePermission("inventory.view_item"),
  // Onglet à ouvrir (ex. « Réapprovisionnement » depuis l'accueil : audit, défaut 104).
  validateSearch: (search: Record<string, unknown>): { tab?: string } => ({
    tab: typeof search.tab === "string" ? search.tab : undefined,
  }),
  component: function ItemRoute() {
    const { itemId } = itemRoute.useParams();
    const { tab } = itemRoute.useSearch();
    return <ItemPage key={itemId} itemId={itemId} initialTab={tab} />;
  },
});

const templatesRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/machine-templates",
  beforeLoad: requirePermission("assets.view_machinetemplate"),
  component: lazyRouteComponent(
    () => import("@/features/machine-templates/TemplatesPage"),
    "TemplatesPage",
  ),
});

const templateRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/machine-templates/$templateId",
  beforeLoad: requirePermission("assets.view_machinetemplate"),
  component: function TemplateRoute() {
    const { templateId } = templateRoute.useParams();
    return <TemplatePage key={templateId} templateId={templateId} />;
  },
});

const requestsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/requests",
  beforeLoad: requirePermission("work.add_workrequest"),
  component: lazyRouteComponent(
    () => import("@/features/work-requests/MyRequestsPage"),
    "MyRequestsPage",
  ),
});

const triageRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/requests/triage",
  beforeLoad: requirePermission("work.triage_workrequest"),
  component: lazyRouteComponent(() => import("@/features/work-requests/TriagePage"), "TriagePage"),
});

const toClassifyRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/failures/to-classify",
  beforeLoad: requirePermission("work.change_failurecode"),
  component: lazyRouteComponent(
    () => import("@/features/failures/ToClassifyPage"),
    "ToClassifyPage",
  ),
});

const planningRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/planning",
  beforeLoad: requireAnyPermission(["work.plan_workorder", "work.execute_team_workorder"]),
  component: lazyRouteComponent(() => import("@/features/planning/PlanningPage"), "PlanningPage"),
});

const workOrdersRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/work-orders",
  validateSearch: (search: Record<string, unknown>): WorkOrdersSearch => {
    const flag = (value: unknown) =>
      value === true || value === "true"
        ? true
        : value === false || value === "false"
          ? false
          : undefined;
    return { mine: flag(search.mine), open: flag(search.open), overdue: flag(search.overdue) };
  },
  beforeLoad: requirePermission("work.view_workorder"),
  component: function WorkOrdersRoute() {
    return <WorkOrdersPage search={workOrdersRoute.useSearch()} />;
  },
});

const workflowRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/administration/workflow",
  beforeLoad: requirePermission("work.view_workorderstatus"),
  component: lazyRouteComponent(() => import("@/features/workflow/WorkflowPage"), "WorkflowPage"),
});

const failureCodesRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/administration/failure-codes",
  beforeLoad: requirePermission("work.view_failurecode"),
  component: lazyRouteComponent(
    () => import("@/features/failure-codes/FailureCodesPage"),
    "FailureCodesPage",
  ),
});

const indicatorsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/indicators",
  validateSearch: (search: Record<string, unknown>): KpiSearch => {
    const period = optionalString(search.period);
    return {
      site: optionalString(search.site),
      location: optionalString(search.location),
      asset: optionalString(search.asset),
      period:
        period === "custom" || (PERIOD_PRESETS as readonly string[]).includes(period ?? "")
          ? (period as KpiSearch["period"])
          : undefined,
      from: optionalString(search.from),
      to: optionalString(search.to),
    };
  },
  beforeLoad: requirePermission("work.view_workorder"),
  component: function IndicatorsRoute() {
    return <KpiPage search={indicatorsRoute.useSearch()} />;
  },
});

const workOrderRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/work-orders/$workOrderId",
  beforeLoad: requirePermission("work.view_workorder"),
  component: function WorkOrderRoute() {
    const { workOrderId } = workOrderRoute.useParams();
    return <WorkOrderPage key={workOrderId} workOrderId={workOrderId} />;
  },
});

export const routeTree = rootRoute.addChildren([
  loginRoute,
  passwordResetRoute,
  passwordResetConfirmRoute,
  terrainRoute.addChildren([
    terrainHomeRoute,
    terrainWorkOrderRoute,
    terrainScanRoute,
    terrainRequestRoute,
    terrainSyncRoute,
  ]),
  appRoute.addChildren([
    homeRoute,
    sitesRoute,
    usersRoute,
    rolesRoute,
    roleRoute,
    lookupsRoute,
    unitsRoute,
    costCentersRoute,
    organisationRoute,
    numberingRoute,
    auditLogRoute,
    companiesRoute,
    companyRoute,
    notificationPreferencesRoute,
    importsRoute,
    locationsRoute,
    floorPlansRoute,
    assetClassesRoute,
    criticalityGridRoute,
    itemCategoriesRoute,
    assetsRoute,
    assetRoute,
    templatesRoute,
    parameterChangesRoute,
    productsRoute,
    templateRoute,
    itemsRoute,
    referenceSearchRoute,
    peopleSettingsRoute,
    laborRatesRoute,
    teamsRoute,
    teamSchedulesRoute,
    holidaysRoute,
    onCallRoute,
    skillsRoute,
    certificationsRoute,
    trainingsRoute,
    timesheetsRoute,
    mySpaceRoute,
    integrationClientsRoute,
    pmPlansRoute,
    jobPlansRoute,
    forecastRoute,
    routesRoute,
    employeesRoute,
    employeeRoute,
    orgChartRoute,
    itemRoute,
    requestsRoute,
    triageRoute,
    stockRoute,
    movementsRoute,
    warehousesRoute,
    contractsRoute,
    purchaseRequestsRoute,
    purchaseRequestRoute,
    purchaseOrdersRoute,
    purchaseOrderRoute,
    rfqsRoute,
    rfqRoute,
    fmeasRoute,
    weibullRoute,
    fmeaRoute,
    incidentsRoute,
    fmeaGridRoute,
    orderTrackingRoute,
    supplierRankingRoute,
    scoringRoute,
    receptionsRoute,
    classificationRoute,
    stockAnalysesRoute,
    reportsRoute,
    sitesMapRoute,
    monitoringRoute,
    healthRoute,
    itemScoringRoute,
    countsRoute,
    proposalsRoute,
    replenishmentSettingsRoute,
    supplyRisksRoute,
    countSheetRoute,
    serialUnitRoute,
    rotablesRoute,
    nonConformitiesRoute,
    indicatorsRoute,
    workOrdersRoute,
    planningRoute,
    toClassifyRoute,
    workOrderRoute,
    workflowRoute,
    failureCodesRoute,
  ]),
]);

export function createAppRouter(queryClient: QueryClient) {
  return createRouter({ routeTree, context: { queryClient }, defaultPreload: "intent" });
}

declare module "@tanstack/react-router" {
  interface Register {
    router: ReturnType<typeof createAppRouter>;
  }
}
