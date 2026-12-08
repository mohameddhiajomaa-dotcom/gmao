from datetime import timedelta
from pathlib import Path

import environ
from celery.schedules import crontab

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
# En local (hors Docker), lit le .env à la racine du dépôt s'il existe.
environ.Env.read_env(BASE_DIR.parent / ".env", overwrite=False)

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "django_filters",
    "corsheaders",
    "drf_spectacular",
    "django_celery_beat",
    # Pour ses traductions (noms des pays en français dans les exports et les imports).
    "django_countries",
    "apps.core",
    "apps.locations",
    "apps.inventory",
    "apps.assets",
    "apps.people",
    "apps.work",
    "apps.preventive",
    "apps.analytics",
    "apps.purchasing",
    "apps.reliability",
    "apps.monitoring",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.core.middleware.AuditContextMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {"default": env.db("DATABASE_URL")}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "core.User"

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "fr"
LANGUAGES = [("fr", "Français"), ("en", "English")]
LOCALE_PATHS = [BASE_DIR / "locale"]
TIME_ZONE = "Africa/Tunis"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = env.path("MEDIA_ROOT", default=str(BASE_DIR / "media"))
# Pièces jointes : taille maximale d'un fichier envoyé (octets).
DOCUMENT_MAX_SIZE = env.int("DOCUMENT_MAX_SIZE", default=20 * 1024 * 1024)
IMPORT_MAX_SIZE = env.int("IMPORT_MAX_SIZE", default=10 * 1024 * 1024)
DATA_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024

CACHES = {"default": env.cache("CACHE_URL", default="locmemcache://")}

REST_FRAMEWORK = {
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_FILTER_BACKENDS": [
        "apps.common.api.condition_filter.ConditionFilterBackend",
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "login": "5/min",
        "password_reset": "3/hour",
        "integration": "60/min",  # lot 24.3 : clés d'API (ERP)
    },
    # 0 : X-Forwarded-For ignoré (le client peut le falsifier pour contourner la limite).
    # Derrière N relais de confiance qui ajoutent l'en-tête, mettre N.
    "NUM_PROXIES": env.int("DRF_NUM_PROXIES", default=0),
    "DEFAULT_PAGINATION_CLASS": "apps.common.api.pagination.StandardPagination",
    "EXCEPTION_HANDLER": "apps.common.api.exceptions.exception_handler",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "GMAO Project API",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "SERVE_PERMISSIONS": ["rest_framework.permissions.AllowAny"],
    "ENUM_NAME_OVERRIDES": {
        # Lot 14.1 : niveau de compétence (1 à 4) et niveau de formation machine.
        "SkillLevelEnum": "apps.people.models.skills.SkillLevel.choices",
        "QualificationLevelEnum": "apps.people.models.skills.QualificationLevel.choices",
        "AuditActionEnum": "apps.core.models.audit.AuditAction",
        "LanguageEnum": LANGUAGES,
        "LookupDomainEnum": "apps.core.lookup_domains.DOMAIN_CHOICES",
        "QuantityKindEnum": "apps.core.models.reference.QuantityKind",
        "ObjectTypeEnum": "apps.core.models.numbering.ObjectType",
        "ResetPolicyEnum": "apps.core.models.numbering.ResetPolicy",
        "CompanyTypeEnum": "apps.core.models.companies.CompanyType",
        "CompanyStatusEnum": "apps.core.models.companies.CompanyStatus",
        "ContactRoleEnum": "apps.core.models.companies.ContactRole",
        "IncotermEnum": "apps.core.models.companies.Incoterm",
        "LifeUnitEnum": "apps.assets.models.classes.LifeUnit",
        "AssetStatusEnum": "apps.assets.models.assets.AssetStatus",
        "CriticalityEnum": "apps.assets.models.assets.Criticality",
        "NodeTypeEnum": "apps.assets.models.assets.NodeType",
        "TemplateNodeTypeEnum": "apps.assets.models.templates.TemplateNodeType",
        "ItemCriticalityEnum": "apps.inventory.models.items.ItemCriticality",
        "SupplyPolicyEnum": "apps.inventory.models.items.SupplyPolicy",
        "BomRowKindEnum": "apps.assets.models.bom.BomRowKind",
        "EmployeeCategoryEnum": "apps.people.models.organisation.EmployeeCategory",
        "RateSourceEnum": "apps.people.models.rates.RateSource",
        "SiteTypeEnum": "apps.core.models.organisation.SiteType",
        "DocumentKindEnum": "apps.core.models.documents.DocumentKind",
        "EventTypeEnum": "apps.core.models.notifications.EventType",
        "SavedViewResourceEnum": "apps.core.models.saved_views.SAVED_VIEW_RESOURCES",
        "ImportStatusEnum": "apps.core.models.imports.ImportStatus",
        "BaseStateEnum": "apps.work.models.workflow.BaseState",
        "UrgencyEnum": "apps.work.models.requests.Urgency",
        "RequestStatusEnum": "apps.work.models.requests.RequestStatus",
        "RequestSourceEnum": "apps.work.models.requests.RequestSource",
        "FailureLevelEnum": "apps.work.models.failures.FailureLevel",
        "PermitTypeEnum": "apps.work.models.safety.PermitType",
        "PermitStatusEnum": "apps.work.models.safety.PermitStatus",
        "LotoPhaseEnum": "apps.work.models.safety.LotoPhase",
        "EnergyTypeEnum": "apps.work.models.safety.EnergyType",
        "MovementTypeEnum": "apps.inventory.models.stock.MovementType",
        # Lot 20.1 (E74) : unités sérialisées.
        "SerialStateEnum": "apps.inventory.models.serials.SerialState",
        "RemovalDestinationEnum": "apps.assets.models.mounting.RemovalDestination",
        # Lot 20.2 (E75) : réparations.
        "RepairResultEnum": "apps.work.models.repairs.RepairResult",
        "RepairStatusEnum": "apps.work.models.repairs.RepairStatus",
        "RepairTypeEnum": "apps.work.models.repairs.RepairType",
        "RfqStatusEnum": "apps.purchasing.models.rfqs.RfqStatus",
        "InvitationStatusEnum": "apps.purchasing.models.rfqs.InvitationStatus",
        "QuoteStatusEnum": "apps.purchasing.models.rfqs.QuoteStatus",
        "FmeaStatusEnum": "apps.reliability.models.FmeaStatus",
        "FmeaActionStatusEnum": "apps.reliability.models.ActionStatus",
        "MeasurementPointStatusEnum": "apps.monitoring.models.PointStatus",
        "MeasurementSourceEnum": "apps.monitoring.models.MeasurementSource",
        "AlarmActionEnum": "apps.monitoring.models.AlarmAction",
        "MeasurementAlertLevelEnum": "apps.monitoring.models.AlertLevel",
        "MeasurementAlertStatusEnum": "apps.monitoring.models.AlertStatus",
        "IncidentTypeEnum": "apps.work.models.incidents.IncidentType",
        "TimesheetLineKindEnum": "apps.work.models.timesheets.TimesheetLineKind",
        "ReportFormatEnum": "apps.core.models.reports.ReportFormat",
        "ReportStatusEnum": "apps.core.models.reports.ReportStatus",
        "TimesheetStatusEnum": "apps.work.models.timesheets.TimesheetStatus",
        "IncidentSeverityEnum": "apps.work.models.incidents.IncidentSeverity",
        "IncidentStatusEnum": "apps.work.models.incidents.IncidentStatus",
        "StockCountModeEnum": "apps.inventory.models.counts.CountMode",
        "StockCountStatusEnum": "apps.inventory.models.counts.CountStatus",
        "DemandModelEnum": "apps.inventory.models.replenishment.DemandModel",
        "OrderQtyRuleEnum": "apps.inventory.models.replenishment.OrderQtyRule",
        "PurchaseRequestStatusEnum": "apps.purchasing.models.requests.PurchaseRequestStatus",
        "RequestOriginEnum": "apps.purchasing.models.requests.RequestOrigin",
        "RequestPriorityEnum": "apps.purchasing.models.requests.RequestPriority",
        "ApprovalDecisionEnum": "apps.purchasing.models.requests.ApprovalDecision",
        "ContractTypeEnum": "apps.people.models.employees.ContractType",
        "PurchaseContractTypeEnum": "apps.purchasing.models.contracts.ContractType",
        "PurchaseOrderStatusEnum": "apps.purchasing.models.orders.PurchaseOrderStatus",
        "LineTrackingStatusEnum": "apps.purchasing.models.orders.LineTracking",
        "FollowUpEventEnum": "apps.purchasing.models.tracking.FollowUpEvent",
        "FollowUpChannelEnum": "apps.purchasing.models.tracking.FollowUpChannel",
        "TransportModeEnum": "apps.purchasing.models.tracking.TransportMode",
        "CustomsStatusEnum": "apps.purchasing.models.tracking.CustomsStatus",
        "ShipmentStatusEnum": "apps.purchasing.models.tracking.ShipmentStatus",
        "NonConformityTypeEnum": "apps.purchasing.models.receipts.NonConformityType",
        "NonConformityStatusEnum": "apps.purchasing.models.receipts.NonConformityStatus",
        "NonConformityResolutionEnum": "apps.purchasing.models.receipts.Resolution",
    },
}

CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=[])
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])

CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="redis://redis:6379/0")
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_ALWAYS_EAGER = False
CELERY_BEAT_SCHEDULE = {
    # Lot 9 : contrats et garanties entrés dans leur préavis (SPEC 11.3).
    "purchasing-order-reminders": {
        "task": "purchasing.send_order_reminders",
        "schedule": crontab(hour=8, minute=0),
    },
    "inventory-classify-items": {
        "task": "inventory.classify_items",
        "schedule": crontab(day_of_month=1, hour=4, minute=30),
    },
    "inventory-recompute-replenishment": {
        "task": "inventory.recompute_replenishment",
        "schedule": crontab(day_of_month=1, hour=5, minute=0),
    },
    "purchasing-daily-replenishment": {
        "task": "purchasing.daily_replenishment",
        "schedule": crontab(hour=6, minute=0),
    },
    "purchasing-contracts-expiring": {
        "task": "purchasing.alert_expiring_contracts",
        "schedule": crontab(hour=7, minute=0),
    },
    # Lot 16.1 : génération des OT préventifs échus.
    "preventive-generate-due": {
        "task": "preventive.generate_due",
        "schedule": crontab(hour=5, minute=30),
    },
    # Lot 14.2 : habilitations et aptitudes qui expirent dans 60 et 30 jours (SPEC 9.5).
    "people-certification-alerts": {
        "task": "people.certification_alerts",
        "schedule": crontab(hour=7, minute=15),
    },
    # Lot 25.2 : effacement des rapports exportés expirés (7 jours).
    "analytics-purge-reports": {
        "task": "analytics.purge_reports",
        "schedule": crontab(hour=3, minute=30),
    },
    # Lot 26.1 : effacement des saisies synchronisées de plus de 30 jours.
    "work-purge-sync-operations": {
        "task": "work.purge_sync_operations",
        "schedule": crontab(hour=3, minute=40),
    },
    # Lot 28 : instantané quotidien de la santé des machines (tendance).
    "monitoring-snapshot-health": {
        "task": "monitoring.snapshot_health",
        "schedule": crontab(hour=4, minute=10),
    },
    # Lot 29.1 : anomalies et durée de vie résiduelle des points de mesure.
    "monitoring-run-predictions": {
        "task": "monitoring.run_predictions",
        "schedule": crontab(hour=4, minute=30),
    },
}

EMAIL_CONFIG = env.email("EMAIL_URL", default="consolemail://")
vars().update(EMAIL_CONFIG)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="GMAO Project <no-reply@gmao.local>")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
    # WeasyPrint détaille chaque étape de rendu au niveau INFO : avertissements seulement.
    "loggers": {
        "weasyprint": {"level": "WARNING"},
        "fontTools": {"level": "WARNING"},
    },
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

REFRESH_COOKIE = {
    "name": "gmao_refresh",
    "path": "/api/v1/auth/",
    "secure": env.bool("REFRESH_COOKIE_SECURE", default=True),
    "samesite": "Strict",
}

DEMO_PASSWORD = env("DEMO_PASSWORD", default="")

# Lien de réinitialisation du mot de passe : valable 1 h, construit sur l'adresse du frontend.
PASSWORD_RESET_TIMEOUT = 3600
FRONTEND_URL = env("FRONTEND_URL", default="http://localhost:5173").rstrip("/")
