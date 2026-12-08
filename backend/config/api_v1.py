from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.analytics.api.custom import CustomWidgetViewSet
from apps.analytics.api.dashboard import (
    ActiveViewView,
    DashboardLayoutView,
    DashboardView,
    DashboardViewDetailView,
    DashboardViewsView,
    RoleViewView,
    WidgetDataView,
    WidgetFilterOptionsView,
)
from apps.analytics.api.maps import SitesMapView
from apps.analytics.api.reports import (
    ReportCatalogueView,
    ReportExportRequestView,
    ReportExportViewSet,
)
from apps.analytics.api.team_indicators import EmployeeIndicatorsView, TeamIndicatorsView
from apps.analytics.api.views import KpiViewSet
from apps.assets.api.assets import AssetViewSet
from apps.assets.api.bom import BomLineViewSet, ItemWhereUsedView
from apps.assets.api.classes import AssetClassAttributeViewSet, AssetClassViewSet
from apps.assets.api.criticality import CriticalityGridView
from apps.assets.api.floor_plans import FloorPlanViewSet, PlanZoneViewSet, SafetyPointViewSet
from apps.assets.api.meters import MeterViewSet
from apps.assets.api.parameters import (
    ControllerProgramViewSet,
    MachineParameterViewSet,
    ParameterChangeViewSet,
    ProductViewSet,
    RecipeViewSet,
)
from apps.assets.api.suppliers import AssetSupplierViewSet
from apps.assets.api.templates import (
    MachineTemplateViewSet,
    TemplateBomLineViewSet,
    TemplateNodeViewSet,
)
from apps.common.api import conditions as conditions_api
from apps.core.api.audit import AuditLogViewSet
from apps.core.api.auth import LoginView, LogoutView, RefreshView
from apps.core.api.comments import CommentViewSet
from apps.core.api.companies import CompanyContactViewSet, CompanyViewSet
from apps.core.api.cost_centers import CostCenterViewSet
from apps.core.api.documents import DocumentViewSet
from apps.core.api.imports import ImportJobViewSet
from apps.core.api.integrations import IntegrationClientViewSet
from apps.core.api.lookups import LookupValueViewSet
from apps.core.api.me import MeView
from apps.core.api.memberships import SiteMembershipViewSet
from apps.core.api.notifications import NotificationPreferencesView, NotificationViewSet
from apps.core.api.numbering import NumberingSequenceViewSet
from apps.core.api.organisation import OrganisationView
from apps.core.api.passwords import (
    PasswordChangeView,
    PasswordResetConfirmView,
    PasswordResetRequestView,
)
from apps.core.api.roles import PermissionCatalogView, RoleViewSet
from apps.core.api.saved_views import SavedViewViewSet
from apps.core.api.search import SearchView
from apps.core.api.sites import SiteViewSet
from apps.core.api.units import UnitOfMeasureViewSet
from apps.core.api.users import UserViewSet
from apps.inventory.api.analyses import StockAnalysesView
from apps.inventory.api.categories import ItemCategoryAttributeViewSet, ItemCategoryViewSet
from apps.inventory.api.classification import (
    ItemClassificationViewSet,
    ItemScoringPreviewView,
    ItemScoringView,
)
from apps.inventory.api.counts import StockCountViewSet
from apps.inventory.api.items import ItemViewSet
from apps.inventory.api.references import ItemEquivalenceViewSet, ItemReferenceViewSet
from apps.inventory.api.replenishment import (
    CreateRequestsView,
    ProposalsView,
    ReplenishmentSettingsView,
)
from apps.inventory.api.scan import BinLabelsView, ItemLabelsView, ScanView
from apps.inventory.api.serials import SerialUnitViewSet
from apps.inventory.api.stock import LotViewSet, StockMovementViewSet, StockViewSet, ValuationView
from apps.inventory.api.warehouses import BinViewSet, WarehouseViewSet
from apps.locations.api.views import LocationViewSet
from apps.monitoring import api as monitoring_api
from apps.people.api.absences import AbsenceViewSet, OvertimeViewSet
from apps.people.api.calendars import (
    CalendarAssignmentViewSet,
    HolidayViewSet,
    ShiftTypeViewSet,
    WorkCalendarViewSet,
)
from apps.people.api.certifications import (
    CertificationTypeViewSet,
    CertificationViewSet,
    MedicalFitnessView,
)
from apps.people.api.employees import EmployeeViewSet, TeamViewSet
from apps.people.api.erp import ErpLaborRatesView
from apps.people.api.oncall import OnCallShiftViewSet
from apps.people.api.org_chart import OrgChartView
from apps.people.api.organisation import DepartmentViewSet, JobTitleViewSet, TradeViewSet
from apps.people.api.rates import EmployeeRateViewSet, LaborRateViewSet
from apps.people.api.safety import (
    ExternalProfileView,
    ExternalWorkerViewSet,
    PpeIssueViewSet,
    SafetyInductionViewSet,
)
from apps.people.api.sensitive import EmployeeAccessLogView, EmployeeSensitiveView
from apps.people.api.skills import (
    AssetQualificationsView,
    EmployeeSkillViewSet,
    MachineQualificationViewSet,
    SkillViewSet,
    TargetSkillLevelViewSet,
)
from apps.people.api.trainings import (
    TrainingBudgetViewSet,
    TrainingParticipationViewSet,
    TrainingPlanView,
    TrainingViewSet,
)
from apps.preventive.api import (
    InspectionRouteViewSet,
    JobPlanViewSet,
    MachineMaintenanceView,
    PMPlanViewSet,
    TemplatePmPlanViewSet,
    WorkOrderOpportunitiesView,
)
from apps.purchasing.api.conditions import SupplierItemViewSet
from apps.purchasing.api.contracts import ContractViewSet
from apps.purchasing.api.nonconformities import NonConformityViewSet
from apps.purchasing.api.orders import PurchaseOrderLineViewSet, PurchaseOrderViewSet
from apps.purchasing.api.quality import ItemPurchaseHistoryView, SupplierQualityView
from apps.purchasing.api.receipts import OrderReceiptViewSet, ReceiptViewSet
from apps.purchasing.api.requests import ApprovalRuleViewSet, PurchaseRequestViewSet
from apps.purchasing.api.rfqs import QuoteViewSet, RfqViewSet
from apps.purchasing.api.risks import SupplyRisksView
from apps.purchasing.api.scoring import (
    ItemSupplierRankingView,
    SupplierEvaluationView,
    SupplierRankingsView,
    SupplierScoringPreviewView,
    SupplierScoringView,
)
from apps.purchasing.api.tracking import (
    OrderFollowUpViewSet,
    OrderTrackingViewSet,
    ShipmentViewSet,
)
from apps.reliability.api import FmeaGridView, FmeaViewSet, WeibullAnalysisViewSet
from apps.work.api import mobile as mobile_api
from apps.work.api import planning as planning_api
from apps.work.api.failure_triage import ToClassifyView
from apps.work.api.failures import FailureCodeViewSet
from apps.work.api.incidents import SafetyIncidentViewSet
from apps.work.api.labor import TimeEntryViewSet, WorkOrderAssignmentViewSet
from apps.work.api.machine_safety import MachineSafetyView
from apps.work.api.me_space import MySpaceView
from apps.work.api.orders import WorkOrderViewSet
from apps.work.api.privacy import EmployeeAnonymizeView, EmployeeExportView
from apps.work.api.repairs import ComponentRepairViewSet
from apps.work.api.requests import WorkRequestViewSet
from apps.work.api.resources import (
    WorkOrderPartViewSet,
    WorkOrderServiceViewSet,
    WorkOrderToolViewSet,
)
from apps.work.api.safety import LotoStepViewSet, WorkPermitViewSet
from apps.work.api.tasks import WorkOrderTaskViewSet
from apps.work.api.timesheets import TimesheetViewSet
from apps.work.api.workflow import WorkOrderStatusViewSet, WorkOrderTransitionViewSet

router = DefaultRouter(trailing_slash=True)
router.register("sites", SiteViewSet, basename="site")
router.register("audit-log", AuditLogViewSet, basename="audit-log")
router.register("users", UserViewSet, basename="user")
router.register("roles", RoleViewSet, basename="role")
router.register("lookups", LookupValueViewSet, basename="lookup")
router.register("units", UnitOfMeasureViewSet, basename="unit")
router.register("cost-centers", CostCenterViewSet, basename="cost-center")
router.register("numbering-sequences", NumberingSequenceViewSet, basename="numbering-sequence")
router.register("companies", CompanyViewSet, basename="company")
router.register("documents", DocumentViewSet, basename="document")
router.register("comments", CommentViewSet, basename="comment")
router.register("notifications", NotificationViewSet, basename="notification")
router.register("saved-views", SavedViewViewSet, basename="saved-view")
router.register("imports", ImportJobViewSet, basename="import")
router.register(
    r"companies/(?P<company_pk>[^/.]+)/contacts", CompanyContactViewSet, basename="company-contact"
)
router.register("site-memberships", SiteMembershipViewSet, basename="site-membership")
router.register("locations", LocationViewSet, basename="location")
router.register("floor-plans", FloorPlanViewSet, basename="floor-plan")
router.register("plan-zones", PlanZoneViewSet, basename="plan-zone")
router.register("safety-points", SafetyPointViewSet, basename="safety-point")
router.register("asset-classes", AssetClassViewSet, basename="asset-class")
router.register("assets", AssetViewSet, basename="asset")
router.register("meters", MeterViewSet, basename="meter")
router.register("job-plans", JobPlanViewSet, basename="job-plan")
router.register("pm-plans", PMPlanViewSet, basename="pm-plan")
router.register("inspection-routes", InspectionRouteViewSet, basename="inspection-route")
router.register("machine-templates", MachineTemplateViewSet, basename="machine-template")
router.register(
    r"machine-templates/(?P<template_pk>[^/.]+)/nodes",
    TemplateNodeViewSet,
    basename="machine-template-node",
)
router.register(
    r"machine-templates/(?P<template_pk>[^/.]+)/pm-plans",
    TemplatePmPlanViewSet,
    basename="machine-template-pm-plan",
)
router.register(
    r"machine-templates/(?P<template_pk>[^/.]+)/bom",
    TemplateBomLineViewSet,
    basename="machine-template-bom",
)
router.register(
    r"assets/(?P<asset_pk>[^/.]+)/suppliers", AssetSupplierViewSet, basename="asset-supplier"
)
router.register(r"assets/(?P<asset_pk>[^/.]+)/bom", BomLineViewSet, basename="asset-bom")
router.register(
    r"asset-classes/(?P<asset_class_pk>[^/.]+)/attributes",
    AssetClassAttributeViewSet,
    basename="asset-class-attribute",
)
router.register("item-categories", ItemCategoryViewSet, basename="item-category")
router.register(
    r"item-categories/(?P<category_pk>[^/.]+)/attributes",
    ItemCategoryAttributeViewSet,
    basename="item-category-attribute",
)
router.register("items", ItemViewSet, basename="item")
router.register("item-classifications", ItemClassificationViewSet, basename="item-classification")
router.register("warehouses", WarehouseViewSet, basename="warehouse")
router.register("stock", StockViewSet, basename="stock")
router.register("stock-movements", StockMovementViewSet, basename="stock-movement")
router.register("stock-counts", StockCountViewSet, basename="stock-count")
router.register("lots", LotViewSet, basename="lot")
router.register("serial-units", SerialUnitViewSet, basename="serial-unit")
router.register("component-repairs", ComponentRepairViewSet, basename="component-repair")
router.register("safety-incidents", SafetyIncidentViewSet, basename="safety-incident")
router.register("trainings", TrainingViewSet, basename="training")
router.register("timesheets", TimesheetViewSet, basename="timesheet")
router.register("report-exports", ReportExportViewSet, basename="report-export")
router.register("integration-clients", IntegrationClientViewSet, basename="integration-client")
router.register(
    "training-participations", TrainingParticipationViewSet, basename="training-participation"
)
router.register("training-budgets", TrainingBudgetViewSet, basename="training-budget")
router.register("supplier-items", SupplierItemViewSet, basename="supplier-item")
router.register("contracts", ContractViewSet, basename="contract")
router.register("purchase-requests", PurchaseRequestViewSet, basename="purchase-request")
router.register("approval-rules", ApprovalRuleViewSet, basename="approval-rule")
router.register("purchase-orders", PurchaseOrderViewSet, basename="purchase-order")
router.register("rfqs", RfqViewSet, basename="rfq")
router.register("quotes", QuoteViewSet, basename="quote")
router.register("fmeas", FmeaViewSet, basename="fmea")
router.register("reliability/weibull", WeibullAnalysisViewSet, basename="weibull-analysis")
router.register(
    r"purchase-orders/(?P<order_pk>[^/.]+)/lines",
    PurchaseOrderLineViewSet,
    basename="purchase-order-line",
)
router.register(
    r"purchase-orders/(?P<order_pk>[^/.]+)/follow-ups",
    OrderFollowUpViewSet,
    basename="purchase-order-follow-up",
)
router.register(
    r"purchase-orders/(?P<order_pk>[^/.]+)/shipments",
    ShipmentViewSet,
    basename="purchase-order-shipment",
)
router.register(
    r"purchase-orders/(?P<order_pk>[^/.]+)/receipts",
    OrderReceiptViewSet,
    basename="purchase-order-receipt",
)
router.register("receipts", ReceiptViewSet, basename="receipt")
router.register("order-tracking", OrderTrackingViewSet, basename="order-tracking")
router.register("non-conformities", NonConformityViewSet, basename="non-conformity")
router.register(r"warehouses/(?P<warehouse_pk>[^/.]+)/bins", BinViewSet, basename="warehouse-bin")
router.register("departments", DepartmentViewSet, basename="department")
router.register("job-titles", JobTitleViewSet, basename="job-title")
router.register("trades", TradeViewSet, basename="trade")
router.register("teams", TeamViewSet, basename="team")
router.register("employees", EmployeeViewSet, basename="employee")
router.register("labor-rates", LaborRateViewSet, basename="labor-rate")
router.register("shift-types", ShiftTypeViewSet, basename="shift-type")
router.register("work-calendars", WorkCalendarViewSet, basename="work-calendar")
router.register("calendar-assignments", CalendarAssignmentViewSet, basename="calendar-assignment")
router.register("holidays", HolidayViewSet, basename="holiday")
router.register("absences", AbsenceViewSet, basename="absence")
router.register("overtime", OvertimeViewSet, basename="overtime")
router.register("on-call-shifts", OnCallShiftViewSet, basename="on-call-shift")
router.register("skills", SkillViewSet, basename="skill")
router.register("certification-types", CertificationTypeViewSet, basename="certification-type")
router.register("certifications", CertificationViewSet, basename="certification")
router.register("ppe-issues", PpeIssueViewSet, basename="ppe-issue")
router.register("safety-inductions", SafetyInductionViewSet, basename="safety-induction")
router.register("external-workers", ExternalWorkerViewSet, basename="external-worker")
router.register("employee-skills", EmployeeSkillViewSet, basename="employee-skill")
router.register("target-skill-levels", TargetSkillLevelViewSet, basename="target-skill-level")
router.register(
    "machine-qualifications", MachineQualificationViewSet, basename="machine-qualification"
)
router.register(
    r"employees/(?P<employee_pk>[^/.]+)/rates", EmployeeRateViewSet, basename="employee-rate"
)
router.register("work-requests", WorkRequestViewSet, basename="work-request")
# Surveillance (lot 27.1, E82).
router.register(
    "measurement-points", monitoring_api.MeasurementPointViewSet, basename="measurement-point"
)
router.register(
    "measurement-alerts", monitoring_api.MeasurementAlertViewSet, basename="measurement-alert"
)
router.register(
    r"machine-templates/(?P<template_pk>[^/.]+)/measurement-points",
    monitoring_api.TemplateMeasurementPointViewSet,
    basename="machine-template-measurement-point",
)
router.register("failure-codes", FailureCodeViewSet, basename="failure-code")
router.register("kpis", KpiViewSet, basename="kpi")
router.register("custom-widgets", CustomWidgetViewSet, basename="custom-widget")
# Lot 18 : paramétrage machine.
router.register("products", ProductViewSet, basename="product")
router.register("machine-parameters", MachineParameterViewSet, basename="machine-parameter")
router.register("parameter-changes", ParameterChangeViewSet, basename="parameter-change")
router.register("recipes", RecipeViewSet, basename="recipe")
router.register("controller-programs", ControllerProgramViewSet, basename="controller-program")
router.register("work-orders", WorkOrderViewSet, basename="work-order")
router.register(
    r"work-orders/(?P<work_order_pk>[^/.]+)/tasks", WorkOrderTaskViewSet, basename="work-order-task"
)
router.register(
    r"work-orders/(?P<work_order_pk>[^/.]+)/assignments",
    WorkOrderAssignmentViewSet,
    basename="work-order-assignment",
)
router.register(
    r"work-orders/(?P<work_order_pk>[^/.]+)/time-entries",
    TimeEntryViewSet,
    basename="work-order-time-entry",
)
router.register(
    r"work-orders/(?P<work_order_pk>[^/.]+)/parts", WorkOrderPartViewSet, basename="work-order-part"
)
router.register(
    r"work-orders/(?P<work_order_pk>[^/.]+)/tools", WorkOrderToolViewSet, basename="work-order-tool"
)
router.register(
    r"work-orders/(?P<work_order_pk>[^/.]+)/services",
    WorkOrderServiceViewSet,
    basename="work-order-service",
)
router.register(
    r"work-orders/(?P<work_order_pk>[^/.]+)/permits",
    WorkPermitViewSet,
    basename="work-order-permit",
)
router.register(
    r"work-orders/(?P<work_order_pk>[^/.]+)/loto-steps", LotoStepViewSet, basename="work-order-loto"
)
router.register("work-order-statuses", WorkOrderStatusViewSet, basename="work-order-status")
router.register(
    "work-order-transitions", WorkOrderTransitionViewSet, basename="work-order-transition"
)
router.register(
    r"items/(?P<item_pk>[^/.]+)/references", ItemReferenceViewSet, basename="item-reference"
)
router.register(
    r"items/(?P<item_pk>[^/.]+)/equivalences", ItemEquivalenceViewSet, basename="item-equivalence"
)

urlpatterns = [
    # Surveillance : tournée et import CSV (lot 27.1, E82).
    path("measurements/round/", monitoring_api.RoundView.as_view(), name="measurements-round"),
    path("measurements/import/", monitoring_api.ImportView.as_view(), name="measurements-import"),
    # Santé des machines (lot 28, E83).
    path("assets/<uuid:pk>/health/", monitoring_api.AssetHealthView.as_view(), name="asset-health"),
    path("health/matrix/", monitoring_api.HealthMatrixView.as_view(), name="health-matrix"),
    path(
        "assets/<uuid:pk>/predictions/",
        monitoring_api.AssetPredictionsView.as_view(),
        name="asset-predictions",
    ),
    path(
        "assets/<uuid:pk>/predictions/refresh/",
        monitoring_api.RefreshPredictionsView.as_view(),
        name="asset-predictions-refresh",
    ),
    path("ml/models/", monitoring_api.MlModelListView.as_view(), name="ml-models"),
    # Capteurs : relevés par clé d'API (lot 27.2).
    path(
        "iot/measurements/", monitoring_api.IotMeasurementsView.as_view(), name="iot-measurements"
    ),
    # Application terrain hors-ligne (lot 26.1, E81).
    path("mobile/bootstrap/", mobile_api.MobileBootstrapView.as_view(), name="mobile-bootstrap"),
    path("mobile/sync/", mobile_api.MobileSyncView.as_view(), name="mobile-sync"),
    path("mobile/photos/", mobile_api.MobilePhotoView.as_view(), name="mobile-photos"),
    # Filtres sur mesure (bloc 6.3).
    path(
        "filters/<str:resource>/schema/",
        conditions_api.FilterSchemaView.as_view(),
        name="filters-schema",
    ),
    path(
        "filters/<str:resource>/options/<str:field>/",
        conditions_api.FilterOptionsView.as_view(),
        name="filters-options",
    ),
    path(
        "filters/<str:resource>/suggest/",
        conditions_api.FilterSuggestView.as_view(),
        name="filters-suggest",
    ),
    # Défaillances à classer (bloc 1).
    path("failures/to-classify/", ToClassifyView.as_view(), name="failures-to-classify"),
    path("fmea-grid/", FmeaGridView.as_view(), name="fmea-grid"),
    # Planning (lot 17).
    path("planning/backlog/", planning_api.BacklogView.as_view(), name="planning-backlog"),
    path("planning/events/", planning_api.EventsView.as_view(), name="planning-events"),
    path(
        "planning/assignments/",
        planning_api.ScheduleView.as_view(),
        name="planning-assignments",
    ),
    path(
        "planning/assignments/<uuid:pk>/",
        planning_api.ScheduleDetailView.as_view(),
        name="planning-assignment",
    ),
    path(
        "planning/candidates/",
        planning_api.CandidatesView.as_view(),
        name="planning-candidates",
    ),
    path(
        "planning/load-capacity/",
        planning_api.LoadCapacityView.as_view(),
        name="planning-load-capacity",
    ),
    path(
        "planning/to-reassign/",
        planning_api.ToReassignView.as_view(),
        name="planning-to-reassign",
    ),
    path("auth/login/", LoginView.as_view(), name="auth-login"),
    path("auth/refresh/", RefreshView.as_view(), name="auth-refresh"),
    path("auth/logout/", LogoutView.as_view(), name="auth-logout"),
    path("auth/password/reset/", PasswordResetRequestView.as_view(), name="auth-password-reset"),
    path(
        "auth/password/reset/confirm/",
        PasswordResetConfirmView.as_view(),
        name="auth-password-reset-confirm",
    ),
    path("auth/password/change/", PasswordChangeView.as_view(), name="auth-password-change"),
    path("me/", MeView.as_view(), name="me"),
    path("me/space/", MySpaceView.as_view(), name="me-space"),
    path("dashboard/", DashboardView.as_view(), name="dashboard"),
    path("inventory/valuation/", ValuationView.as_view(), name="inventory-valuation"),
    path("bins/labels/", BinLabelsView.as_view(), name="bin-labels"),
    path("items/labels/", ItemLabelsView.as_view(), name="item-labels"),
    path("scan/", ScanView.as_view(), name="scan"),
    path("dashboard/layout/", DashboardLayoutView.as_view(), name="dashboard-layout"),
    path("dashboard/views/", DashboardViewsView.as_view(), name="dashboard-views"),
    path(
        "dashboard/views/<uuid:pk>/",
        DashboardViewDetailView.as_view(),
        name="dashboard-view-detail",
    ),
    path("dashboard/active-view/", ActiveViewView.as_view(), name="dashboard-active-view"),
    path("dashboard/role-view/", RoleViewView.as_view(), name="dashboard-role-view"),
    path("dashboard/widgets/<str:code>/", WidgetDataView.as_view(), name="dashboard-widget"),
    path(
        "dashboard/widgets/<str:code>/filter-options/",
        WidgetFilterOptionsView.as_view(),
        name="dashboard-widget-filter-options",
    ),
    path(
        "employees/<uuid:pk>/external-profile/",
        ExternalProfileView.as_view(),
        name="employee-external-profile",
    ),
    path("training-plan/", TrainingPlanView.as_view(), name="training-plan"),
    path("team-indicators/", TeamIndicatorsView.as_view(), name="team-indicators"),
    path("stock-analyses/", StockAnalysesView.as_view(), name="stock-analyses"),
    path("sites/map/", SitesMapView.as_view(), name="sites-map"),
    path("reports/", ReportCatalogueView.as_view(), name="reports"),
    path(
        "reports/<str:code>/export/",
        ReportExportRequestView.as_view(),
        name="report-export-request",
    ),
    path("integrations/erp/labor-rates/", ErpLaborRatesView.as_view(), name="erp-labor-rates"),
    path("employees/<uuid:pk>/export/", EmployeeExportView.as_view(), name="employee-export"),
    path(
        "employees/<uuid:pk>/anonymize/",
        EmployeeAnonymizeView.as_view(),
        name="employee-anonymize",
    ),
    path(
        "employees/<uuid:pk>/indicators/",
        EmployeeIndicatorsView.as_view(),
        name="employee-indicators",
    ),
    path(
        "employees/<uuid:pk>/medical-fitness/",
        MedicalFitnessView.as_view(),
        name="employee-medical-fitness",
    ),
    path(
        "assets/<uuid:pk>/qualifications/",
        AssetQualificationsView.as_view(),
        name="asset-qualifications",
    ),
    path("assets/<uuid:pk>/safety/", MachineSafetyView.as_view(), name="asset-safety"),
    path(
        "assets/<uuid:pk>/maintenance/",
        MachineMaintenanceView.as_view(),
        name="asset-maintenance",
    ),
    path(
        "work-orders/<uuid:pk>/opportunities/",
        WorkOrderOpportunitiesView.as_view(),
        name="work-order-opportunities",
    ),
    path(
        "employees/<uuid:pk>/sensitive/",
        EmployeeSensitiveView.as_view(),
        name="employee-sensitive",
    ),
    path(
        "employees/<uuid:pk>/access-log/",
        EmployeeAccessLogView.as_view(),
        name="employee-access-log",
    ),
    path(
        "me/notification-preferences/",
        NotificationPreferencesView.as_view(),
        name="me-notification-preferences",
    ),
    path("organisation/", OrganisationView.as_view(), name="organisation"),
    path("permissions/", PermissionCatalogView.as_view(), name="permission-catalog"),
    path("search/", SearchView.as_view(), name="search"),
    path("criticality-grid/", CriticalityGridView.as_view(), name="criticality-grid"),
    path("org-chart/", OrgChartView.as_view(), name="org-chart"),
    # Déclarée avant le routeur des articles : « Où utilisé » est servi par `assets`.
    path(
        "items/<uuid:item_pk>/where-used/",
        ItemWhereUsedView.as_view(),
        name="item-where-used",
    ),
    # Servis par `purchasing` (lot 10.2) : historique des commandes, évaluation du fournisseur.
    path(
        "items/<uuid:item_pk>/purchase-history/",
        ItemPurchaseHistoryView.as_view(),
        name="item-purchase-history",
    ),
    path("supplier-scoring/", SupplierScoringView.as_view(), name="supplier-scoring"),
    path("supplier-rankings/", SupplierRankingsView.as_view(), name="supplier-rankings"),
    path("supplier-evaluation/", SupplierEvaluationView.as_view(), name="supplier-evaluation"),
    path(
        "items/<uuid:item_pk>/supplier-ranking/",
        ItemSupplierRankingView.as_view(),
        name="item-supplier-ranking",
    ),
    path(
        "supplier-scoring/preview/",
        SupplierScoringPreviewView.as_view(),
        name="supplier-scoring-preview",
    ),
    # Réapprovisionnement et risques d'approvisionnement (lot 11.3).
    path("replenishment/proposals/", ProposalsView.as_view(), name="replenishment-proposals"),
    path(
        "replenishment/proposals/create-requests/",
        CreateRequestsView.as_view(),
        name="replenishment-create-requests",
    ),
    path("supply-risks/", SupplyRisksView.as_view(), name="supply-risks"),
    path(
        "replenishment/settings/",
        ReplenishmentSettingsView.as_view(),
        name="replenishment-settings",
    ),
    # Classification des articles (lot 11.1).
    path("item-scoring/", ItemScoringView.as_view(), name="item-scoring"),
    path(
        "item-scoring/preview/",
        ItemScoringPreviewView.as_view(),
        name="item-scoring-preview",
    ),
    path(
        "companies/<uuid:company_pk>/supplier-quality/",
        SupplierQualityView.as_view(),
        name="company-supplier-quality",
    ),
    *router.urls,
]
