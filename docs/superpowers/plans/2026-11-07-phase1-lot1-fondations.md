# Phase 1 — Lot 1 : Fondations — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Choix de l'utilisateur (2026-11-07) :** exécution native (une seule session, relecture globale à la fin) ; **aucun commit** : ignorer les étapes `git init` et `git commit` (l'utilisateur commite lui-même) ; projet déplacé dans `C:\gmao project` avant l'exécution.

**Goal:** Livrer un squelette qui fonctionne de bout en bout : `docker compose up` démarre la base, Redis, le backend Django, Celery et le frontend React ; on se connecte avec un compte de démo, on voit ses sites selon son rôle, et un administrateur gère les sites.

**Architecture:** Monorepo `backend/` (Django 5.2 + DRF, paquet technique `common`, app `core`) et `frontend/` (React + TypeScript + Vite). La logique métier vit dans des services ; le cloisonnement par site et le RBAC sont appliqués côté API par une vue de base (`SiteScopedViewSet`). Authentification JWT : jeton d'accès en mémoire, refresh en cookie `httpOnly`.

**Tech Stack:** Python 3.13 (≥ 3.12), Django 5.2, DRF, SimpleJWT, drf-spectacular, django-filter, Celery + Redis, PostgreSQL 16, uv ; React 19, TypeScript, Vite, Tailwind CSS v4, shadcn/ui, TanStack Router/Query/Table, React Hook Form + Zod, i18next, openapi-fetch ; pytest + factory_boy, Vitest + Testing Library + MSW ; ruff, ESLint, Prettier ; Docker Compose.

**Spec:** [docs/SPEC.md](../../SPEC.md) (fait foi) et conception v0.5 : [00-synthese](../../conception/00-synthese.md), [01-architecture](../../conception/01-architecture.md), [02-modele-de-donnees](../../conception/02-modele-de-donnees.md) § 1 et § 4, [03-api](../../conception/03-api.md) § 1 à 3, [04-ecrans](../../conception/04-ecrans.md) § 2 et § 3.1.

## Global Constraints

- Backend : « Python 3.12+, Django 5 + Django REST Framework, PostgreSQL 16 » ; « Celery + Redis pour les tâches planifiées » ; « Authentification JWT (SimpleJWT) et documentation OpenAPI (drf-spectacular) ».
- Frontend : « React + TypeScript + Vite, Tailwind CSS + shadcn/ui » ; « TanStack Query + TanStack Table, React Hook Form + Zod ».
- Infrastructure : « Docker Compose (db, redis, backend, worker, beat, frontend), fichier .env et script de seed ».
- Qualité : « pytest + factory_boy, Vitest + Testing Library » ; « Lint : ruff, eslint, prettier ».
- « Interface en français, avec i18n FR/EN prévue. Devise par défaut : TND (configurable). Fuseau horaire : Africa/Tunis. »
- Sécurité : « mots de passe hachés, JWT avec refresh ; CORS configuré, limitation de débit sur la connexion ; aucun secret dans le code ».
- Règle 18 : « Les permissions sont contrôlées dans l'API, pas seulement dans l'interface. Un utilisateur ne voit que les données de ses sites. »
- Rôles (SPEC § 1) : Administrateur, Responsable maintenance, Méthodes / Planificateur, Chef d'équipe, Technicien, Magasinier, Acheteur, RH, Demandeur, Direction (lecture seule).
- Conventions de conception : clés primaires UUID v7 ; suppression logique ; code en anglais, interface en français ; jeton d'accès 15 min en mémoire, refresh 7 jours en cookie `httpOnly` `SameSite=Strict` avec rotation et liste noire ; connexion limitée à 5 essais par minute (IP + e-mail) ; format d'erreur unique `{type, code, detail, errors}`.
- Nom de l'application : « GMAO Project » (nom technique `gmao`).
- Poste de développement : Windows 11, Docker Desktop **démarré**, Node 20.19+ ; les commandes backend s'exécutent dans le conteneur (`docker compose run --rm …`).

## Review Focus

- **E-mail saisi avec des majuscules** (« Admin@Demo.GMAO ») : la connexion doit réussir, l'e-mail étant stocké en minuscules → test dans la tâche 4.
- **Compte désactivé alors qu'un cookie de refresh est encore valide** : le rafraîchissement doit être refusé (401) → test dans la tâche 4.
- **Utilisateur sans aucun rôle** : `/me/` renvoie des listes vides et les ressources protégées répondent 403 au format standard, jamais 500 → tests dans les tâches 4 et 5.
- **Plusieurs requêtes qui reçoivent un 401 en même temps** (jeton expiré) : un seul appel de rafraîchissement, puis toutes les requêtes sont rejouées → test dans la tâche 7.
- **Code d'un site supprimé réutilisé** : créer un site avec le code d'un site supprimé logiquement doit être accepté → test dans la tâche 5.

## Structure des fichiers

```text
gmao (dossier gamo)/
├── .gitignore  .gitattributes  .editorconfig  .dockerignore  .env.example
├── docker-compose.yml               # db, redis, backend, worker, beat, frontend
├── docker-compose.override.yml      # dev : montages, ports, mailpit, Vite
├── infra/docker/
│   ├── backend.Dockerfile           # image Python + uv
│   ├── entrypoint.sh                # migrations + seed au démarrage
│   ├── frontend.Dockerfile          # dev (Vite) et prod (build + Nginx)
│   └── nginx.conf                   # SPA + relais /api, /admin, /static
├── backend/
│   ├── pyproject.toml  uv.lock  manage.py  conftest.py  schema.yml
│   ├── config/
│   │   ├── __init__.py              # expose l'app Celery
│   │   ├── celery.py
│   │   ├── settings/{__init__,base,dev,test,prod}.py
│   │   ├── urls.py                  # admin, santé, schéma, /api/v1/
│   │   ├── api_v1.py                # routeur et routes de l'API v1
│   │   └── wsgi.py  asgi.py
│   └── apps/
│       ├── common/                  # paquet technique, sans modèle concret ; ne dépend d'aucune app
│       │   ├── models.py            # BaseModel (UUID v7), SoftDeleteModel
│       │   ├── exceptions.py        # BusinessRuleError
│       │   └── api/{pagination,exceptions}.py
│       └── core/
│           ├── apps.py              # synchronisation des rôles système
│           ├── models.py            # Organisation, Site, User, Role, SiteMembership
│           ├── admin.py
│           ├── system_roles.py      # définition des 10 rôles
│           ├── rbac.py              # SiteAccess, site_access(), has_site_perm()
│           ├── seed.py  tasks.py
│           ├── management/commands/seed_demo.py
│           ├── api/{health,auth,me,sites,serializers,base}.py   # base = SiteScopedViewSet
│           ├── migrations/
│           └── tests/{factories,test_*}.py
└── frontend/
    ├── package.json  vite.config.ts  tsconfig*.json  eslint.config.js  .prettierrc  components.json  index.html
    └── src/
        ├── main.tsx  router.tsx  index.css
        ├── components/ui/           # généré par shadcn
        ├── components/layout/{AppShell,Sidebar,Topbar}.tsx
        ├── lib/api/{client,schema.d.ts,errors}.ts
        ├── lib/auth/{token-store,session,permissions}.ts
        ├── lib/i18n.ts  lib/utils.ts
        ├── locales/{fr,en}/common.json
        ├── features/auth/LoginPage.tsx
        ├── features/home/HomePage.tsx
        ├── features/sites/{SitesPage,SiteFormDialog,api,schema}.tsx|ts
        └── test/{setup.ts,server.ts,handlers.ts,render.tsx}
```

---

### Task 1: Dépôt, Docker et squelette backend avec point de santé

**Files:**
- Create: `.gitignore`, `.gitattributes`, `.editorconfig`, `.dockerignore`, `.env.example`
- Create: `backend/pyproject.toml`, `backend/manage.py`, `backend/conftest.py`
- Create: `backend/config/__init__.py`, `backend/config/settings/__init__.py`, `backend/config/settings/base.py`, `backend/config/settings/dev.py`, `backend/config/settings/test.py`, `backend/config/settings/prod.py`, `backend/config/urls.py`, `backend/config/api_v1.py`, `backend/config/wsgi.py`, `backend/config/asgi.py`
- Create: `backend/apps/__init__.py`, `backend/apps/common/__init__.py`, `backend/apps/core/__init__.py`, `backend/apps/core/apps.py`, `backend/apps/core/api/__init__.py`, `backend/apps/core/api/health.py`
- Create: `infra/docker/backend.Dockerfile`, `infra/docker/entrypoint.sh`, `docker-compose.yml`, `docker-compose.override.yml`
- Test: `backend/apps/core/tests/__init__.py`, `backend/apps/core/tests/test_health.py`

**Interfaces:**
- Consumes: rien.
- Produces: `GET /api/health/` → `200 {"status": "ok", "database": "ok", "cache": "ok"}` (ou `503` avec `"error"`). Commande de test : `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest`. Réglages Django dans `config.settings.{dev,test,prod}`.

> ⚠ Ne pas lancer `docker compose up` avant la fin de la tâche 2 : le modèle utilisateur personnalisé doit exister avant la première migration de la base de développement.

- [ ] **Step 1: Créer les fichiers du dépôt**

`.gitignore` :

```gitignore
# Python
__pycache__/
*.py[cod]
.venv/
.pytest_cache/
.ruff_cache/
.coverage
htmlcov/
backend/staticfiles/
backend/media/
# Node
node_modules/
frontend/dist/
frontend/coverage/
# Environnement
.env
# Éditeurs / OS
.idea/
.vscode/
*.swp
Thumbs.db
.DS_Store
```

`.gitattributes` :

```gitattributes
* text=auto
*.sh text eol=lf
*.py text eol=lf
Dockerfile text eol=lf
*.Dockerfile text eol=lf
```

`.editorconfig` :

```ini
root = true

[*]
charset = utf-8
end_of_line = lf
insert_final_newline = true
indent_style = space
indent_size = 2
trim_trailing_whitespace = true

[*.py]
indent_size = 4
```

`.dockerignore` :

```text
.git
.env
**/__pycache__
**/.pytest_cache
**/.ruff_cache
**/node_modules
frontend/dist
docs
```

`.env.example` (copier en `.env` ; toutes les valeurs ci-dessous sont des valeurs de **développement**) :

```dotenv
# Django
DJANGO_SETTINGS_MODULE=config.settings.dev
DJANGO_SECRET_KEY=dev-only-change-me-0123456789abcdefghijklmnopqrstuvwxyz
DJANGO_DEBUG=true
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,backend
CORS_ALLOWED_ORIGINS=http://localhost:5173,http://localhost
CSRF_TRUSTED_ORIGINS=http://localhost:5173,http://localhost

# Base de données
POSTGRES_DB=gmao
POSTGRES_USER=gmao
POSTGRES_PASSWORD=gmao-dev-password
DATABASE_URL=postgres://gmao:gmao-dev-password@db:5432/gmao

# Redis / Celery / cache
CACHE_URL=redis://redis:6379/1
CELERY_BROKER_URL=redis://redis:6379/0

# E-mail (Mailpit en développement)
EMAIL_URL=smtp://mailpit:1025
DEFAULT_FROM_EMAIL=GMAO Project <no-reply@gmao.local>

# Cookie de refresh : false en HTTP local, true derrière HTTPS
REFRESH_COOKIE_SECURE=false

# Seed de démonstration
SEED_DEMO=true
DEMO_PASSWORD=Demo-2026!
```

Puis copier : `Copy-Item .env.example .env`

- [ ] **Step 2: Créer `backend/pyproject.toml`**

```toml
[project]
name = "gmao-backend"
version = "0.1.0"
description = "GMAO Project — API"
requires-python = ">=3.12"
dependencies = [
  "django>=5.2,<6.0",
  "djangorestframework>=3.16",
  "djangorestframework-simplejwt>=5.5",
  "drf-spectacular>=0.28",
  "django-filter>=25.1",
  "django-cors-headers>=4.7",
  "django-environ>=0.12",
  "django-celery-beat>=2.8",
  "celery[redis]>=5.5",
  "redis>=5.2",
  "psycopg[binary]>=3.2",
  "argon2-cffi>=23.1",
  "uuid6>=2024.7.10",
  "gunicorn>=23.0",
  "whitenoise>=6.8",
]

[dependency-groups]
dev = [
  "pytest>=8.3",
  "pytest-django>=4.9",
  "pytest-cov>=6.0",
  "factory-boy>=3.3",
  "ruff>=0.8",
]

[tool.uv]
package = false

[tool.pytest.ini_options]
DJANGO_SETTINGS_MODULE = "config.settings.test"
python_files = ["test_*.py"]
addopts = "-ra --strict-markers"

[tool.ruff]
line-length = 100
target-version = "py312"
extend-exclude = ["**/migrations/**"]

[tool.ruff.lint]
select = ["E", "F", "W", "I", "B", "UP", "DJ", "S", "N"]
ignore = ["S101"]

[tool.ruff.lint.per-file-ignores]
"**/tests/**" = ["S105", "S106"]
"config/settings/test.py" = ["S105"]
```

- [ ] **Step 3: Créer les réglages Django**

`backend/manage.py` :

```python
#!/usr/bin/env python
import os
import sys


def main() -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
```

`backend/config/__init__.py`, `backend/config/settings/__init__.py`, `backend/apps/__init__.py`, `backend/apps/common/__init__.py`, `backend/apps/core/__init__.py`, `backend/apps/core/api/__init__.py`, `backend/apps/core/tests/__init__.py` : fichiers vides.

`backend/config/settings/base.py` :

```python
from datetime import timedelta
from pathlib import Path

import environ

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
    "django_filters",
    "corsheaders",
    "drf_spectacular",
    "apps.core",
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

CACHES = {"default": env.cache("CACHE_URL", default="locmemcache://")}

REST_FRAMEWORK = {
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "GMAO Project API",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "SERVE_PERMISSIONS": ["rest_framework.permissions.AllowAny"],
}

CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=[])
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])

CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="redis://redis:6379/0")
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_ALWAYS_EAGER = False

EMAIL_CONFIG = env.email("EMAIL_URL", default="consolemail://")
vars().update(EMAIL_CONFIG)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="GMAO Project <no-reply@gmao.local>")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}

# Complété dans les tâches suivantes : AUTH_USER_MODEL (tâche 2), JWT (tâche 4),
# pagination et format d'erreur (tâche 5).
JWT_ACCESS_LIFETIME = timedelta(minutes=15)
JWT_REFRESH_LIFETIME = timedelta(days=7)
```

`backend/config/settings/dev.py` :

```python
from .base import *  # noqa: F403

DEBUG = True
```

`backend/config/settings/test.py` :

```python
from .base import *  # noqa: F403

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
```

`backend/config/settings/prod.py` :

```python
from .base import *  # noqa: F403

DEBUG = False
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=0)  # noqa: F405
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
```

`backend/config/wsgi.py` :

```python
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")
application = get_wsgi_application()
```

`backend/config/asgi.py` :

```python
import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")
application = get_asgi_application()
```

`backend/apps/core/apps.py` :

```python
from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class CoreConfig(AppConfig):
    name = "apps.core"
    label = "core"
    verbose_name = _("Socle")
```

- [ ] **Step 4: Écrire le test du point de santé (il doit échouer)**

`backend/conftest.py` :

```python
import pytest
from django.core.cache import cache
from rest_framework.test import APIClient


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()
```

`backend/apps/core/tests/test_health.py` :

```python
import pytest


@pytest.mark.django_db
def test_health_reports_database_and_cache_ok(api_client):
    response = api_client.get("/api/health/")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok", "cache": "ok"}
```

- [ ] **Step 5: Créer l'image Docker et le Compose**

`infra/docker/backend.Dockerfile` :

```dockerfile
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy \
    PATH="/opt/venv/bin:$PATH"

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir uv

WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock* ./
RUN uv sync --no-install-project --group dev
COPY backend/ ./
COPY infra/docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
EXPOSE 8000
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3"]
```

`infra/docker/entrypoint.sh` :

```sh
#!/bin/sh
set -e

if [ "${RUN_MIGRATIONS:-0}" = "1" ]; then
  python manage.py migrate --noinput
  if [ "${SEED_DEMO:-false}" = "true" ]; then
    python manage.py seed_demo --if-empty
  fi
fi

exec "$@"
```

`docker-compose.yml` :

```yaml
name: gmao

x-backend: &backend
  build:
    context: .
    dockerfile: infra/docker/backend.Dockerfile
  env_file: .env
  depends_on:
    db:
      condition: service_healthy
    redis:
      condition: service_healthy

services:
  db:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: ${POSTGRES_DB:-gmao}
      POSTGRES_USER: ${POSTGRES_USER:-gmao}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?définir POSTGRES_PASSWORD dans .env}
    volumes:
      - pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U $${POSTGRES_USER} -d $${POSTGRES_DB}"]
      interval: 5s
      timeout: 5s
      retries: 20

  redis:
    image: redis:7-alpine
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 3s
      retries: 20

  backend:
    <<: *backend
    environment:
      RUN_MIGRATIONS: "1"
    healthcheck:
      test: ["CMD", "curl", "-fsS", "http://localhost:8000/api/health/"]
      interval: 10s
      timeout: 5s
      retries: 30

volumes:
  pgdata:
```

`docker-compose.override.yml` :

```yaml
services:
  db:
    ports:
      - "5432:5432"

  backend:
    command: python manage.py runserver 0.0.0.0:8000
    volumes:
      - ./backend:/app
    ports:
      - "8000:8000"

  mailpit:
    image: axllent/mailpit:latest
    ports:
      - "8025:8025"
      - "1025:1025"
```

- [ ] **Step 6: Générer le fichier de verrouillage et lancer le test (échec attendu)**

```powershell
docker compose build backend
docker compose run --rm -e RUN_MIGRATIONS=0 backend uv lock
docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/core/tests/test_health.py -v
```

Expected : `backend/uv.lock` apparaît sur l'hôte (montage du dossier) ; le test échoue avec `404` (aucune URL `/api/health/`).

- [ ] **Step 7: Implémenter le point de santé et les URL**

`backend/apps/core/api/health.py` :

```python
from django.core.cache import cache
from django.db import connection
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


def _check_database() -> str:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        return "ok"
    except Exception:  # noqa: BLE001 - un point de santé ne doit jamais lever
        return "error"


def _check_cache() -> str:
    try:
        cache.set("health:ping", "pong", timeout=5)
        return "ok" if cache.get("health:ping") == "pong" else "error"
    except Exception:  # noqa: BLE001
        return "error"


class HealthView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]

    @extend_schema(exclude=True)
    def get(self, request):
        checks = {"database": _check_database(), "cache": _check_cache()}
        healthy = all(value == "ok" for value in checks.values())
        return Response(
            {"status": "ok" if healthy else "error", **checks},
            status=200 if healthy else 503,
        )
```

`backend/config/api_v1.py` :

```python
from rest_framework.routers import DefaultRouter

router = DefaultRouter(trailing_slash=True)

urlpatterns = [*router.urls]
```

`backend/config/urls.py` :

```python
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)

from apps.core.api.health import HealthView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", HealthView.as_view(), name="health"),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
    path("api/v1/", include("config.api_v1")),
]
```

- [ ] **Step 8: Relancer le test et le lint**

```powershell
docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/core/tests/test_health.py -v
docker compose run --rm -e RUN_MIGRATIONS=0 backend ruff check .
docker compose run --rm -e RUN_MIGRATIONS=0 backend ruff format --check .
```

Expected : `1 passed` ; ruff sans erreur (lancer `ruff format .` si le contrôle de format échoue).

- [ ] **Step 9: Commit**

```powershell
git init
git add .gitignore .gitattributes .editorconfig .dockerignore .env.example docker-compose.yml docker-compose.override.yml infra backend
git commit -m "chore: socle du dépôt, Docker et point de santé du backend"
```

### Task 2: Modèles de base (`common`) et modèles du socle (`core`)

**Files:**
- Create: `backend/apps/common/models.py`
- Create: `backend/apps/core/models.py`, `backend/apps/core/admin.py`
- Create: `backend/apps/core/migrations/__init__.py`, `backend/apps/core/migrations/0001_initial.py` (généré), `backend/apps/core/migrations/0002_postgres_extensions.py`
- Modify: `backend/config/settings/base.py` (ajout de `AUTH_USER_MODEL`)
- Test: `backend/apps/core/tests/factories.py`, `backend/apps/core/tests/test_models.py`

**Interfaces:**
- Consumes: réglages de la tâche 1.
- Produces:
  - `apps.common.models.uuid7() -> uuid.UUID` ; `BaseModel` (abstrait : `id` UUID v7, `created_at`, `updated_at`, `created_by`, `updated_by`) ; `SoftDeleteModel` (abstrait : `deleted_at`, `deleted_by`, `objects` = vivants seulement, `all_objects` = tout, `delete(user=None)` logique, `restore()`, `hard_delete()`).
  - `apps.core.models` : `Organisation(code, name, country, currency, timezone, default_language, settings)`, `Site(organisation, code, name, address, country, latitude, longitude, timezone, is_active)`, `User(id, organisation, email, first_name, last_name, language, default_site, is_active, is_staff, full_name)`, `Role(organisation|None, code, name, is_system, permissions → auth.Permission, related_name="gmao_roles")`, `SiteMembership(user, site|None, role)` (`related_name="memberships"` sur `User`, `Site` et `Role`).
  - Factories : `OrganisationFactory`, `SiteFactory`, `UserFactory` (mot de passe `DEFAULT_PASSWORD = "Mot-de-passe-1"`), `RoleFactory`.

- [ ] **Step 1: Écrire les tests des modèles (ils doivent échouer)**

`backend/apps/core/tests/factories.py` :

```python
import factory
from factory.django import DjangoModelFactory

from apps.core.models import Organisation, Role, Site, User

DEFAULT_PASSWORD = "Mot-de-passe-1"


class OrganisationFactory(DjangoModelFactory):
    class Meta:
        model = Organisation

    code = factory.Sequence(lambda n: f"ORG{n}")
    name = factory.Sequence(lambda n: f"Organisation {n}")


class SiteFactory(DjangoModelFactory):
    class Meta:
        model = Site

    organisation = factory.SubFactory(OrganisationFactory)
    code = factory.Sequence(lambda n: f"S{n:02d}")
    name = factory.Sequence(lambda n: f"Site {n}")


class UserFactory(DjangoModelFactory):
    class Meta:
        model = User
        skip_postgeneration_save = True

    organisation = factory.SubFactory(OrganisationFactory)
    email = factory.Sequence(lambda n: f"user{n}@example.com")
    first_name = "Amira"
    last_name = factory.Sequence(lambda n: f"Test{n}")

    @factory.post_generation
    def password(obj, create, extracted, **kwargs):
        obj.set_password(extracted or DEFAULT_PASSWORD)
        if create:
            obj.save(update_fields=["password"])


class RoleFactory(DjangoModelFactory):
    class Meta:
        model = Role

    code = factory.Sequence(lambda n: f"role_{n}")
    name = factory.Sequence(lambda n: f"Rôle {n}")
```

`backend/apps/core/tests/test_models.py` :

```python
import pytest
from django.db import IntegrityError, transaction

from apps.core.models import Site, SiteMembership, User
from apps.core.tests.factories import (
    OrganisationFactory,
    RoleFactory,
    SiteFactory,
    UserFactory,
)

pytestmark = pytest.mark.django_db


def test_primary_keys_are_uuid_version_7():
    site = SiteFactory()
    assert site.id.version == 7


def test_uuid7_ids_are_ordered_by_creation():
    first, second = SiteFactory(), SiteFactory()
    assert first.id < second.id


def test_soft_delete_hides_row_from_default_manager_but_keeps_it():
    site = SiteFactory()
    deleter = UserFactory(organisation=site.organisation)

    site.delete(user=deleter)

    assert not Site.objects.filter(pk=site.pk).exists()
    stored = Site.all_objects.get(pk=site.pk)
    assert stored.deleted_at is not None
    assert stored.deleted_by == deleter


def test_restore_brings_a_soft_deleted_row_back():
    site = SiteFactory()
    site.delete()
    site.restore()
    assert Site.objects.filter(pk=site.pk).exists()


def test_site_code_is_unique_within_an_organisation():
    site = SiteFactory(code="SFX")
    with pytest.raises(IntegrityError), transaction.atomic():
        SiteFactory(code="SFX", organisation=site.organisation)


def test_site_code_can_be_reused_after_soft_delete():
    site = SiteFactory(code="SFX")
    site.delete()
    SiteFactory(code="SFX", organisation=site.organisation)


def test_same_site_code_is_allowed_in_another_organisation():
    SiteFactory(code="SFX")
    SiteFactory(code="SFX", organisation=OrganisationFactory())


def test_user_email_is_stored_in_lowercase():
    user = User.objects.create_user(email="Admin@Demo.GMAO", password="x" * 12)
    assert user.email == "admin@demo.gmao"


def test_create_user_requires_an_email():
    with pytest.raises(ValueError, match="obligatoire"):
        User.objects.create_user(email="", password="x" * 12)


def test_full_name_falls_back_to_email():
    user = UserFactory(first_name="", last_name="")
    assert user.full_name == user.email


def test_membership_without_site_is_unique_per_user_and_role():
    user, role = UserFactory(), RoleFactory()
    SiteMembership.objects.create(user=user, site=None, role=role)
    with pytest.raises(IntegrityError), transaction.atomic():
        SiteMembership.objects.create(user=user, site=None, role=role)
```

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/core/tests/test_models.py -v`
Expected : FAIL à l'import (`cannot import name 'Organisation' from 'apps.core.models'`).

- [ ] **Step 2: Écrire `backend/apps/common/models.py`**

```python
import uuid

import uuid6
from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


def uuid7() -> uuid.UUID:
    """UUID version 7 : unique et ordonné dans le temps (index B-tree efficace)."""
    return uuid.UUID(str(uuid6.uuid7()))


class BaseModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    created_at = models.DateTimeField(_("créé le"), auto_now_add=True)
    updated_at = models.DateTimeField(_("modifié le"), auto_now=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("créé par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        editable=False,
        related_name="+",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("modifié par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        editable=False,
        related_name="+",
    )

    class Meta:
        abstract = True


class SoftDeleteQuerySet(models.QuerySet):
    def delete(self):
        """Suppression logique en masse."""
        return self.update(deleted_at=timezone.now())

    def hard_delete(self):
        return super().delete()


class AliveManager(models.Manager.from_queryset(SoftDeleteQuerySet)):
    def get_queryset(self):
        return super().get_queryset().filter(deleted_at__isnull=True)


class SoftDeleteModel(models.Model):
    deleted_at = models.DateTimeField(
        _("supprimé le"), null=True, blank=True, editable=False, db_index=True
    )
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("supprimé par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        editable=False,
        related_name="+",
    )

    objects = AliveManager()
    all_objects = models.Manager.from_queryset(SoftDeleteQuerySet)()

    class Meta:
        abstract = True

    def delete(self, using=None, keep_parents=False, *, user=None):
        self.deleted_at = timezone.now()
        self.deleted_by = user
        self.save(using=using, update_fields=["deleted_at", "deleted_by"])

    def restore(self) -> None:
        self.deleted_at = None
        self.deleted_by = None
        self.save(update_fields=["deleted_at", "deleted_by"])

    def hard_delete(self, using=None, keep_parents=False):
        return super().delete(using=using, keep_parents=keep_parents)
```

- [ ] **Step 3: Écrire `backend/apps/core/models.py`**

```python
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel, SoftDeleteModel, uuid7


class Organisation(BaseModel, SoftDeleteModel):
    code = models.CharField(_("code"), max_length=30)
    name = models.CharField(_("nom"), max_length=200)
    country = models.CharField(_("pays"), max_length=2, default="TN")
    currency = models.CharField(_("devise"), max_length=3, default="TND")
    timezone = models.CharField(_("fuseau horaire"), max_length=64, default="Africa/Tunis")
    default_language = models.CharField(_("langue par défaut"), max_length=5, default="fr")
    settings = models.JSONField(_("paramètres"), default=dict, blank=True)

    class Meta:
        verbose_name = _("organisation")
        verbose_name_plural = _("organisations")
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(
                fields=["code"],
                condition=Q(deleted_at__isnull=True),
                name="core_org_code_uniq_alive",
            )
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"


class Site(BaseModel, SoftDeleteModel):
    organisation = models.ForeignKey(
        Organisation,
        verbose_name=_("organisation"),
        on_delete=models.PROTECT,
        related_name="sites",
    )
    code = models.CharField(_("code"), max_length=30)
    name = models.CharField(_("nom"), max_length=200)
    address = models.TextField(_("adresse"), blank=True)
    country = models.CharField(_("pays"), max_length=2, default="TN")
    latitude = models.DecimalField(
        _("latitude"), max_digits=9, decimal_places=6, null=True, blank=True
    )
    longitude = models.DecimalField(
        _("longitude"), max_digits=9, decimal_places=6, null=True, blank=True
    )
    timezone = models.CharField(_("fuseau horaire"), max_length=64, default="Africa/Tunis")
    is_active = models.BooleanField(_("actif"), default=True)

    class Meta:
        verbose_name = _("site")
        verbose_name_plural = _("sites")
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(
                fields=["organisation", "code"],
                condition=Q(deleted_at__isnull=True),
                name="core_site_code_uniq_alive",
            )
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError(_("L'adresse e-mail est obligatoire."))
        user = self.model(email=self.normalize_email(email).lower(), **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        return self._create_user(email, password, **extra_fields)

    def get_by_natural_key(self, username):
        return self.get(**{f"{self.model.USERNAME_FIELD}__iexact": username})


class User(AbstractBaseUser, PermissionsMixin):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    organisation = models.ForeignKey(
        Organisation,
        verbose_name=_("organisation"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="users",
        help_text=_("Vide uniquement pour un super-administrateur de la plateforme."),
    )
    email = models.EmailField(_("adresse e-mail"), unique=True)
    first_name = models.CharField(_("prénom"), max_length=150, blank=True)
    last_name = models.CharField(_("nom"), max_length=150, blank=True)
    language = models.CharField(_("langue"), max_length=5, default="fr")
    default_site = models.ForeignKey(
        Site,
        verbose_name=_("site par défaut"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    is_active = models.BooleanField(_("actif"), default=True)
    is_staff = models.BooleanField(_("accès à l'administration technique"), default=False)
    date_joined = models.DateTimeField(_("date d'inscription"), default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []

    class Meta:
        verbose_name = _("utilisateur")
        verbose_name_plural = _("utilisateurs")
        ordering = ["email"]

    def __str__(self) -> str:
        return self.email

    def save(self, *args, **kwargs):
        self.email = (self.email or "").lower()
        super().save(*args, **kwargs)

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip() or self.email


class Role(BaseModel):
    organisation = models.ForeignKey(
        Organisation,
        verbose_name=_("organisation"),
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="roles",
        help_text=_("Vide pour un rôle système."),
    )
    code = models.CharField(_("code"), max_length=50)
    name = models.CharField(_("nom"), max_length=100)
    is_system = models.BooleanField(_("rôle système"), default=False)
    permissions = models.ManyToManyField(
        "auth.Permission",
        verbose_name=_("permissions"),
        blank=True,
        related_name="gmao_roles",
    )

    class Meta:
        verbose_name = _("rôle")
        verbose_name_plural = _("rôles")
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["code"],
                condition=Q(organisation__isnull=True),
                name="core_role_system_code_uniq",
            ),
            models.UniqueConstraint(
                fields=["organisation", "code"],
                condition=Q(organisation__isnull=False),
                name="core_role_org_code_uniq",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class SiteMembership(BaseModel):
    user = models.ForeignKey(
        User, verbose_name=_("utilisateur"), on_delete=models.CASCADE, related_name="memberships"
    )
    site = models.ForeignKey(
        Site,
        verbose_name=_("site"),
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="memberships",
        help_text=_("Vide = tous les sites de l'organisation."),
    )
    role = models.ForeignKey(
        Role, verbose_name=_("rôle"), on_delete=models.PROTECT, related_name="memberships"
    )

    class Meta:
        verbose_name = _("rôle sur un site")
        verbose_name_plural = _("rôles sur les sites")
        constraints = [
            models.UniqueConstraint(
                fields=["user", "site", "role"],
                nulls_distinct=False,
                name="core_membership_uniq",
            )
        ]

    def clean(self) -> None:
        if self.site_id and self.site.organisation_id != self.user.organisation_id:
            raise ValidationError(
                {"site": _("Ce site n'appartient pas à l'organisation de l'utilisateur.")}
            )
```

- [ ] **Step 4: Déclarer le modèle utilisateur et l'administration**

Dans `backend/config/settings/base.py`, ajouter juste après `DEFAULT_AUTO_FIELD` :

```python
AUTH_USER_MODEL = "core.User"
```

`backend/apps/core/admin.py` :

```python
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.utils.translation import gettext_lazy as _

from apps.core.models import Organisation, Role, Site, SiteMembership, User


@admin.register(Organisation)
class OrganisationAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "country", "currency", "timezone")
    search_fields = ("code", "name")


@admin.register(Site)
class SiteAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "organisation", "is_active")
    list_filter = ("organisation", "is_active")
    search_fields = ("code", "name")


class SiteMembershipInline(admin.TabularInline):
    model = SiteMembership
    fk_name = "user"
    extra = 0


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    ordering = ("email",)
    list_display = ("email", "full_name", "organisation", "is_active", "is_superuser")
    list_filter = ("organisation", "is_active", "is_superuser")
    search_fields = ("email", "first_name", "last_name")
    inlines = [SiteMembershipInline]
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        (_("Identité"), {"fields": ("first_name", "last_name", "language")}),
        (_("Organisation"), {"fields": ("organisation", "default_site")}),
        (_("Droits"), {"fields": ("is_active", "is_staff", "is_superuser")}),
        (_("Dates"), {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("email", "organisation", "password1", "password2")}),
    )


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "organisation", "is_system")
    list_filter = ("is_system",)
    filter_horizontal = ("permissions",)
```

- [ ] **Step 5: Générer les migrations**

```powershell
docker compose run --rm -e RUN_MIGRATIONS=0 backend python manage.py makemigrations core
```

Expected : `backend/apps/core/migrations/0001_initial.py` créé (Organisation, Site, User, Role, SiteMembership).

Créer `backend/apps/core/migrations/0002_postgres_extensions.py` :

```python
from django.contrib.postgres.operations import TrigramExtension, UnaccentExtension
from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("core", "0001_initial")]

    operations = [TrigramExtension(), UnaccentExtension()]
```

- [ ] **Step 6: Lancer les tests**

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -v`
Expected : tous les tests passent (santé + 11 tests de modèles).

- [ ] **Step 7: Vérifier les migrations et le lint, puis commit**

```powershell
docker compose run --rm -e RUN_MIGRATIONS=0 backend python manage.py makemigrations --check --dry-run
docker compose run --rm -e RUN_MIGRATIONS=0 backend ruff check .
git add backend
git commit -m "feat(core): modèles de base UUID v7 et suppression logique, organisation, sites, utilisateurs, rôles"
```

Expected : `No changes detected` ; ruff sans erreur.

---

### Task 3: Rôles système et contrôle d'accès par site

**Files:**
- Create: `backend/apps/core/system_roles.py`, `backend/apps/core/rbac.py`
- Modify: `backend/apps/core/apps.py` (connexion de la synchronisation des rôles)
- Test: `backend/apps/core/tests/test_rbac.py`, ajout de `grant()` dans `backend/apps/core/tests/factories.py`

**Interfaces:**
- Consumes: `Role`, `SiteMembership`, `User` (tâche 2).
- Produces:
  - `apps.core.system_roles` : `SYSTEM_ROLES: tuple[SystemRole, ...]` (10 rôles, codes `admin`, `maintenance_manager`, `planner`, `team_leader`, `technician`, `storekeeper`, `buyer`, `hr`, `requester`, `management`), `MANAGED_APPS: tuple[str, ...]`.
  - `apps.core.rbac` : `SiteAccess(all_sites: bool, site_ids: frozenset[UUID])` avec `.allows(site_id) -> bool` et `.is_empty` ; `site_access(user, perm: str) -> SiteAccess` ; `has_site_perm(user, perm, site_id) -> bool` ; `has_perm_somewhere(user, perm) -> bool` ; `permissions_by_site(user) -> dict[str, list[str]]` (clé `"*"` = tous les sites) ; `sync_system_roles() -> None`.
  - Factories : `grant(user, role_code: str, site=None) -> SiteMembership`.

- [ ] **Step 1: Ajouter l'aide `grant` aux factories**

À la fin de `backend/apps/core/tests/factories.py` :

```python
def grant(user, role_code: str, site=None):
    """Donne à `user` le rôle système `role_code` sur `site` (None = tous les sites)."""
    from apps.core.models import SiteMembership

    role = Role.objects.get(code=role_code, organisation__isnull=True)
    return SiteMembership.objects.create(user=user, site=site, role=role)
```

- [ ] **Step 2: Écrire les tests (ils doivent échouer)**

`backend/apps/core/tests/test_rbac.py` :

```python
import pytest

from apps.core.models import Role
from apps.core.rbac import (
    has_perm_somewhere,
    has_site_perm,
    permissions_by_site,
    site_access,
    sync_system_roles,
)
from apps.core.tests.factories import SiteFactory, UserFactory, grant

pytestmark = pytest.mark.django_db

EXPECTED_ROLES = {
    "admin",
    "maintenance_manager",
    "planner",
    "team_leader",
    "technician",
    "storekeeper",
    "buyer",
    "hr",
    "requester",
    "management",
}


def test_the_ten_system_roles_exist_after_migrations():
    codes = set(Role.objects.filter(organisation__isnull=True).values_list("code", flat=True))
    assert codes == EXPECTED_ROLES


def test_sync_system_roles_is_idempotent():
    sync_system_roles()
    sync_system_roles()
    assert Role.objects.filter(organisation__isnull=True).count() == 10


def test_admin_role_has_every_core_permission():
    admin = Role.objects.get(code="admin")
    codenames = set(admin.permissions.values_list("codename", flat=True))
    assert {"add_site", "change_site", "delete_site", "view_site", "add_user"} <= codenames


def test_management_role_is_read_only():
    management = Role.objects.get(code="management")
    codenames = list(management.permissions.values_list("codename", flat=True))
    assert codenames
    assert all(codename.startswith("view_") for codename in codenames)


def test_membership_on_one_site_gives_access_to_that_site_only():
    site_a = SiteFactory()
    site_b = SiteFactory(organisation=site_a.organisation)
    user = UserFactory(organisation=site_a.organisation)
    grant(user, "technician", site=site_a)

    assert has_site_perm(user, "core.view_site", site_a.id)
    assert not has_site_perm(user, "core.view_site", site_b.id)
    assert not has_site_perm(user, "core.add_site", site_a.id)


def test_membership_without_site_covers_all_sites():
    site = SiteFactory()
    user = UserFactory(organisation=site.organisation)
    grant(user, "admin", site=None)

    access = site_access(user, "core.change_site")
    assert access.all_sites
    assert access.allows(site.id)


def test_user_without_membership_has_no_access():
    user = UserFactory()
    assert site_access(user, "core.view_site").is_empty
    assert not has_perm_somewhere(user, "core.view_site")


def test_inactive_user_has_no_access():
    site = SiteFactory()
    user = UserFactory(organisation=site.organisation, is_active=False)
    grant(user, "admin")
    assert site_access(user, "core.view_site").is_empty


def test_superuser_has_full_access():
    user = UserFactory(is_superuser=True)
    assert site_access(user, "core.delete_site").all_sites


def test_membership_on_a_deleted_site_gives_no_access():
    site = SiteFactory()
    user = UserFactory(organisation=site.organisation)
    grant(user, "technician", site=site)
    site.delete()
    assert not has_perm_somewhere(user, "core.view_site")


def test_permissions_by_site_groups_permissions_per_site():
    site = SiteFactory()
    user = UserFactory(organisation=site.organisation)
    grant(user, "technician", site=site)
    grant(user, "management", site=None)

    result = permissions_by_site(user)

    assert "core.view_site" in result[str(site.id)]
    assert "core.view_user" in result["*"]
```

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/core/tests/test_rbac.py -v`
Expected : FAIL à l'import (`No module named 'apps.core.rbac'`).

- [ ] **Step 3: Écrire `backend/apps/core/system_roles.py`**

```python
from dataclasses import dataclass

# Apps dont les permissions sont distribuées aux rôles. Chaque lot ajoute la sienne.
MANAGED_APPS: tuple[str, ...] = ("core",)

ALL = "__all__"  # toutes les permissions des MANAGED_APPS
VIEW_ALL = "__view_all__"  # toutes les permissions view_* des MANAGED_APPS


@dataclass(frozen=True)
class SystemRole:
    code: str
    name: str
    permissions: tuple[str, ...] | str


# Matrice : docs/conception/01-architecture.md § 3.1. Complétée à chaque lot.
SYSTEM_ROLES: tuple[SystemRole, ...] = (
    SystemRole("admin", "Administrateur", ALL),
    SystemRole(
        "maintenance_manager",
        "Responsable maintenance",
        ("core.view_site", "core.view_user", "core.view_role", "core.view_sitemembership"),
    ),
    SystemRole(
        "planner",
        "Méthodes / Planificateur",
        ("core.view_site", "core.view_user", "core.view_role"),
    ),
    SystemRole("team_leader", "Chef d'équipe", ("core.view_site",)),
    SystemRole("technician", "Technicien", ("core.view_site",)),
    SystemRole("storekeeper", "Magasinier", ("core.view_site",)),
    SystemRole("buyer", "Acheteur", ("core.view_site",)),
    SystemRole("hr", "RH", ("core.view_site", "core.view_user")),
    SystemRole("requester", "Demandeur", ("core.view_site",)),
    SystemRole("management", "Direction", VIEW_ALL),
)
```

- [ ] **Step 4: Écrire `backend/apps/core/rbac.py`**

```python
from dataclasses import dataclass, field
from uuid import UUID

from django.contrib.auth.models import Permission
from django.db.models import Q, QuerySet

from apps.core.models import Role, SiteMembership
from apps.core.system_roles import ALL, MANAGED_APPS, SYSTEM_ROLES, VIEW_ALL


@dataclass(frozen=True)
class SiteAccess:
    """Sites sur lesquels un utilisateur détient une permission."""

    all_sites: bool = False
    site_ids: frozenset[UUID] = field(default_factory=frozenset)

    def allows(self, site_id) -> bool:
        return self.all_sites or site_id in self.site_ids

    @property
    def is_empty(self) -> bool:
        return not self.all_sites and not self.site_ids


NO_ACCESS = SiteAccess()
FULL_ACCESS = SiteAccess(all_sites=True)


def _split(perm: str) -> tuple[str, str]:
    app_label, codename = perm.split(".", 1)
    return app_label, codename


def resolve_permissions(spec: tuple[str, ...] | str) -> QuerySet[Permission]:
    managed = Permission.objects.filter(content_type__app_label__in=MANAGED_APPS)
    if spec == ALL:
        return managed
    if spec == VIEW_ALL:
        return managed.filter(codename__startswith="view_")
    query = Q(pk__in=[])
    for perm in spec:
        app_label, codename = _split(perm)
        query |= Q(content_type__app_label=app_label, codename=codename)
    return Permission.objects.filter(query)


def sync_system_roles() -> None:
    """Crée ou met à jour les rôles système et leurs permissions (idempotent)."""
    for spec in SYSTEM_ROLES:
        role, _ = Role.objects.update_or_create(
            organisation=None,
            code=spec.code,
            defaults={"name": spec.name, "is_system": True},
        )
        role.permissions.set(resolve_permissions(spec.permissions))


def sync_system_roles_handler(sender, **kwargs) -> None:
    sync_system_roles()


def site_access(user, perm: str) -> SiteAccess:
    if not getattr(user, "is_authenticated", False) or not user.is_active:
        return NO_ACCESS
    if user.is_superuser:
        return FULL_ACCESS
    cache: dict[str, SiteAccess] = user.__dict__.setdefault("_site_access_cache", {})
    if perm in cache:
        return cache[perm]
    app_label, codename = _split(perm)
    rows = (
        SiteMembership.objects.filter(
            user=user,
            role__permissions__content_type__app_label=app_label,
            role__permissions__codename=codename,
        )
        .filter(Q(site__isnull=True) | Q(site__deleted_at__isnull=True))
        .values_list("site_id", flat=True)
        .distinct()
    )
    ids = set(rows)
    access = SiteAccess(
        all_sites=None in ids,
        site_ids=frozenset(site_id for site_id in ids if site_id is not None),
    )
    cache[perm] = access
    return access


def has_site_perm(user, perm: str, site_id) -> bool:
    return site_access(user, perm).allows(site_id)


def has_perm_somewhere(user, perm: str) -> bool:
    return not site_access(user, perm).is_empty


def permissions_by_site(user) -> dict[str, list[str]]:
    """Permissions groupées par site pour `/me/` ; la clé « * » vaut pour tous les sites."""
    rows = (
        SiteMembership.objects.filter(user=user)
        .filter(Q(site__isnull=True) | Q(site__deleted_at__isnull=True))
        .values_list(
            "site_id",
            "role__permissions__content_type__app_label",
            "role__permissions__codename",
        )
        .distinct()
    )
    grouped: dict[str, set[str]] = {}
    for site_id, app_label, codename in rows:
        if codename is None:
            continue
        key = "*" if site_id is None else str(site_id)
        grouped.setdefault(key, set()).add(f"{app_label}.{codename}")
    return {key: sorted(perms) for key, perms in grouped.items()}
```

- [ ] **Step 5: Synchroniser les rôles après chaque migration**

Remplacer `backend/apps/core/apps.py` :

```python
from django.apps import AppConfig
from django.db.models.signals import post_migrate
from django.utils.translation import gettext_lazy as _


class CoreConfig(AppConfig):
    name = "apps.core"
    label = "core"
    verbose_name = _("Socle")

    def ready(self) -> None:
        from apps.core.rbac import sync_system_roles_handler

        # Sans `sender` : le dernier appel voit les permissions de toutes les apps.
        post_migrate.connect(sync_system_roles_handler, dispatch_uid="core.sync_system_roles")
```

- [ ] **Step 6: Lancer les tests et le lint**

```powershell
docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -v
docker compose run --rm -e RUN_MIGRATIONS=0 backend ruff check .
```

Expected : tous les tests passent (santé, modèles, 11 tests RBAC) ; ruff sans erreur.

- [ ] **Step 7: Commit**

```powershell
git add backend
git commit -m "feat(core): 10 rôles système et contrôle d'accès par site"
```

### Task 4: Authentification (connexion, rafraîchissement, déconnexion, profil)

**Files:**
- Create: `backend/apps/core/api/serializers.py`, `backend/apps/core/api/auth.py`, `backend/apps/core/api/me.py`
- Modify: `backend/apps/core/rbac.py` (ajout de `accessible_sites`), `backend/config/settings/base.py`, `backend/config/settings/test.py`, `backend/config/api_v1.py`
- Test: `backend/apps/core/tests/test_auth.py`

**Interfaces:**
- Consumes: `User`, `Site`, `SiteMembership`, `site_access`, `permissions_by_site` (tâches 2 et 3) ; `grant`, `UserFactory`, `SiteFactory`, `DEFAULT_PASSWORD`.
- Produces:
  - `POST /api/v1/auth/login/` `{email, password}` → `200 {access, user: Me}` + cookie `gmao_refresh` (`HttpOnly`, `SameSite=Strict`, `Path=/api/v1/auth/`) ; `401 {"detail": "Identifiants invalides."}` ; `429` au 6ᵉ essai en une minute.
  - `POST /api/v1/auth/refresh/` (cookie) → `200 {access}` + nouveau cookie ; l'ancien refresh passe sur liste noire ; `401` sans cookie, cookie invalide ou compte désactivé ; `403` si l'en-tête `Origin` n'est pas autorisé.
  - `POST /api/v1/auth/logout/` → `204`, refresh sur liste noire, cookie effacé.
  - `GET /api/v1/me/` → `Me = {id, email, first_name, last_name, full_name, language, is_superuser, organisation: {id, code, name, currency, timezone} | null, default_site, sites: [{id, code, name}], roles: [{code, name, site_id}], permissions: {"*" | "<site_id>": ["app.codename", …]}}` ; `PATCH /api/v1/me/` `{language?, default_site?}`.
  - `apps.core.rbac.accessible_sites(user) -> QuerySet[Site]`.

- [ ] **Step 1: Écrire les tests (ils doivent échouer)**

`backend/apps/core/tests/test_auth.py` :

```python
import pytest

from apps.core.tests.factories import (
    DEFAULT_PASSWORD,
    OrganisationFactory,
    SiteFactory,
    UserFactory,
    grant,
)

pytestmark = pytest.mark.django_db

LOGIN = "/api/v1/auth/login/"
REFRESH = "/api/v1/auth/refresh/"
LOGOUT = "/api/v1/auth/logout/"
ME = "/api/v1/me/"
COOKIE = "gmao_refresh"


def login(client, email, password=DEFAULT_PASSWORD):
    return client.post(LOGIN, {"email": email, "password": password}, format="json")


def test_login_returns_access_token_and_sets_httponly_refresh_cookie(api_client):
    user = UserFactory()

    response = login(api_client, user.email)

    assert response.status_code == 200
    body = response.json()
    assert body["access"]
    assert "refresh" not in body
    assert body["user"]["email"] == user.email
    cookie = response.cookies[COOKIE]
    assert cookie["httponly"]
    assert cookie["samesite"] == "Strict"
    assert cookie["path"] == "/api/v1/auth/"


def test_login_accepts_an_email_typed_with_uppercase(api_client):
    UserFactory(email="amira@example.com")
    assert login(api_client, "Amira@Example.COM").status_code == 200


def test_login_with_wrong_password_is_rejected_in_french(api_client):
    user = UserFactory()
    response = login(api_client, user.email, "mauvais-mot-de-passe")
    assert response.status_code == 401
    assert response.json()["detail"] == "Identifiants invalides."


def test_login_of_an_inactive_user_is_rejected(api_client):
    user = UserFactory(is_active=False)
    assert login(api_client, user.email).status_code == 401


def test_login_is_throttled_after_five_attempts(api_client):
    user = UserFactory()
    for _ in range(5):
        assert login(api_client, user.email, "mauvais").status_code == 401
    assert login(api_client, user.email, "mauvais").status_code == 429


def test_refresh_returns_a_new_access_token_and_rotates_the_cookie(api_client):
    user = UserFactory()
    login(api_client, user.email)
    old_refresh = api_client.cookies[COOKIE].value

    response = api_client.post(REFRESH)

    assert response.status_code == 200
    assert response.json()["access"]
    assert response.cookies[COOKIE].value != old_refresh
    api_client.cookies[COOKIE] = old_refresh
    assert api_client.post(REFRESH).status_code == 401


def test_refresh_without_cookie_is_rejected(api_client):
    assert api_client.post(REFRESH).status_code == 401


def test_refresh_is_rejected_once_the_user_is_deactivated(api_client):
    user = UserFactory()
    login(api_client, user.email)
    user.is_active = False
    user.save(update_fields=["is_active"])
    assert api_client.post(REFRESH).status_code == 401


def test_refresh_from_a_foreign_origin_is_rejected(api_client):
    user = UserFactory()
    login(api_client, user.email)
    response = api_client.post(REFRESH, HTTP_ORIGIN="https://evil.example")
    assert response.status_code == 403


def test_logout_blacklists_the_refresh_token_and_clears_the_cookie(api_client):
    user = UserFactory()
    login(api_client, user.email)
    old_refresh = api_client.cookies[COOKIE].value

    response = api_client.post(LOGOUT)

    assert response.status_code == 204
    assert response.cookies[COOKIE].value == ""
    api_client.cookies[COOKIE] = old_refresh
    assert api_client.post(REFRESH).status_code == 401


def test_me_requires_authentication(api_client):
    assert api_client.get(ME).status_code == 401


def test_me_returns_profile_sites_roles_and_permissions(api_client):
    site = SiteFactory()
    user = UserFactory(organisation=site.organisation)
    grant(user, "technician", site=site)
    api_client.force_authenticate(user)

    data = api_client.get(ME).json()

    assert data["email"] == user.email
    assert data["organisation"]["currency"] == "TND"
    assert [s["code"] for s in data["sites"]] == [site.code]
    assert data["roles"] == [{"code": "technician", "name": "Technicien", "site_id": str(site.id)}]
    assert "core.view_site" in data["permissions"][str(site.id)]


def test_me_for_a_user_without_any_role_has_no_site(api_client):
    api_client.force_authenticate(UserFactory())
    data = api_client.get(ME).json()
    assert data["sites"] == []
    assert data["roles"] == []
    assert data["permissions"] == {}


def test_me_lists_every_site_of_the_organisation_for_an_organisation_wide_role(api_client):
    site_a = SiteFactory(code="A")
    SiteFactory(code="B", organisation=site_a.organisation)
    SiteFactory(code="X", organisation=OrganisationFactory())
    user = UserFactory(organisation=site_a.organisation)
    grant(user, "admin", site=None)
    api_client.force_authenticate(user)

    codes = [s["code"] for s in api_client.get(ME).json()["sites"]]

    assert codes == ["A", "B"]


def test_patch_me_updates_language_and_rejects_a_foreign_default_site(api_client):
    site = SiteFactory()
    user = UserFactory(organisation=site.organisation)
    grant(user, "technician", site=site)
    api_client.force_authenticate(user)

    ok = api_client.patch(ME, {"language": "en", "default_site": str(site.id)}, format="json")
    foreign = api_client.patch(ME, {"default_site": str(SiteFactory().id)}, format="json")

    assert ok.status_code == 200
    assert ok.json()["language"] == "en"
    assert foreign.status_code == 400
```

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/core/tests/test_auth.py -v`
Expected : FAIL (`404` sur `/api/v1/auth/login/`).

- [ ] **Step 2: Configurer SimpleJWT**

Dans `backend/config/settings/base.py` :
1. Dans `INSTALLED_APPS`, ajouter `"rest_framework_simplejwt.token_blacklist",` juste après `"rest_framework",`.
2. Dans `REST_FRAMEWORK`, ajouter :

```python
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_THROTTLE_RATES": {"login": "5/min"},
```

3. Remplacer les deux dernières lignes (`JWT_ACCESS_LIFETIME`, `JWT_REFRESH_LIFETIME`) et le commentaire qui les précède par :

```python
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
```

Dans `backend/config/settings/test.py`, ajouter :

```python
REFRESH_COOKIE = {**REFRESH_COOKIE, "secure": False}  # noqa: F405
```

- [ ] **Step 3: Ajouter `accessible_sites` à `backend/apps/core/rbac.py`**

Ajouter `Site` à l'import des modèles (`from apps.core.models import Role, Site, SiteMembership`), puis à la fin du fichier :

```python
def accessible_sites(user) -> QuerySet[Site]:
    """Sites où l'utilisateur détient au moins un rôle (tous ceux de l'organisation si un
    rôle porte sur « tous les sites »)."""
    if not getattr(user, "is_authenticated", False) or not user.is_active:
        return Site.objects.none()
    sites = Site.objects.all()
    if user.organisation_id is not None:
        sites = sites.filter(organisation_id=user.organisation_id)
    if user.is_superuser:
        return sites
    memberships = SiteMembership.objects.filter(user=user)
    if memberships.filter(site__isnull=True).exists():
        return sites
    return sites.filter(id__in=memberships.values("site_id"))
```

- [ ] **Step 4: Écrire les sérialiseurs**

`backend/apps/core/api/serializers.py` :

```python
from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.core.models import Organisation, Site, User
from apps.core.rbac import accessible_sites, permissions_by_site


class OrganisationSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Organisation
        fields = ["id", "code", "name", "currency", "timezone"]


class SiteSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Site
        fields = ["id", "code", "name"]


class RoleGrantSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()
    site_id = serializers.UUIDField(allow_null=True)


class MeSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    organisation = OrganisationSummarySerializer(read_only=True)
    sites = serializers.SerializerMethodField()
    roles = serializers.SerializerMethodField()
    permissions = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "first_name",
            "last_name",
            "full_name",
            "language",
            "is_superuser",
            "organisation",
            "default_site",
            "sites",
            "roles",
            "permissions",
        ]
        read_only_fields = fields

    @extend_schema_field(SiteSummarySerializer(many=True))
    def get_sites(self, user):
        return SiteSummarySerializer(accessible_sites(user), many=True).data

    @extend_schema_field(RoleGrantSerializer(many=True))
    def get_roles(self, user):
        memberships = user.memberships.select_related("role").order_by("role__name")
        return [
            {
                "code": m.role.code,
                "name": m.role.name,
                "site_id": str(m.site_id) if m.site_id else None,
            }
            for m in memberships
        ]

    @extend_schema_field(
        serializers.DictField(child=serializers.ListField(child=serializers.CharField()))
    )
    def get_permissions(self, user):
        return permissions_by_site(user)


class MeUpdateSerializer(serializers.ModelSerializer):
    language = serializers.ChoiceField(choices=[("fr", "Français"), ("en", "English")])

    class Meta:
        model = User
        fields = ["language", "default_site"]

    def validate_default_site(self, site):
        if site is not None and not accessible_sites(self.instance).filter(pk=site.pk).exists():
            raise serializers.ValidationError(_("Ce site ne fait pas partie de vos sites."))
        return site


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)


class LoginResponseSerializer(serializers.Serializer):
    access = serializers.CharField()
    user = MeSerializer()


class AccessTokenSerializer(serializers.Serializer):
    access = serializers.CharField()
```

- [ ] **Step 5: Écrire les vues d'authentification et de profil**

`backend/apps/core/api/auth.py` :

```python
from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.models import update_last_login
from django.utils.translation import gettext as _
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed, NotAuthenticated, PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.api.serializers import (
    AccessTokenSerializer,
    LoginResponseSerializer,
    LoginSerializer,
    MeSerializer,
)
from apps.core.models import User


class LoginRateThrottle(SimpleRateThrottle):
    """5 essais par minute pour un couple (adresse IP, e-mail)."""

    scope = "login"

    def get_cache_key(self, request, view):
        email = str(request.data.get("email", "")).strip().lower()
        return self.cache_format % {"scope": self.scope, "ident": f"{self.get_ident(request)}:{email}"}


def _set_refresh_cookie(response: Response, token: str) -> None:
    cfg = settings.REFRESH_COOKIE
    response.set_cookie(
        cfg["name"],
        token,
        max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
        httponly=True,
        secure=cfg["secure"],
        samesite=cfg["samesite"],
        path=cfg["path"],
    )


def _clear_refresh_cookie(response: Response) -> None:
    cfg = settings.REFRESH_COOKIE
    response.delete_cookie(cfg["name"], path=cfg["path"], samesite=cfg["samesite"])


def _origin_is_allowed(request) -> bool:
    origin = request.headers.get("Origin")
    if not origin:
        return True
    allowed = set(settings.CORS_ALLOWED_ORIGINS) | set(settings.CSRF_TRUSTED_ORIGINS)
    allowed.add(f"{request.scheme}://{request.get_host()}")
    return origin in allowed


class LoginView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [LoginRateThrottle]

    @extend_schema(request=LoginSerializer, responses=LoginResponseSerializer)
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = authenticate(
            request,
            email=serializer.validated_data["email"].lower(),
            password=serializer.validated_data["password"],
        )
        if user is None:
            raise AuthenticationFailed(_("Identifiants invalides."))
        refresh = RefreshToken.for_user(user)
        update_last_login(None, user)
        response = Response({"access": str(refresh.access_token), "user": MeSerializer(user).data})
        _set_refresh_cookie(response, str(refresh))
        return response


class RefreshView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]

    @extend_schema(request=None, responses=AccessTokenSerializer)
    def post(self, request):
        if not _origin_is_allowed(request):
            raise PermissionDenied(_("Origine de la requête non autorisée."))
        raw = request.COOKIES.get(settings.REFRESH_COOKIE["name"])
        if not raw:
            raise NotAuthenticated(_("Session expirée. Reconnectez-vous."))
        try:
            old = RefreshToken(raw)
        except TokenError as exc:
            raise AuthenticationFailed(_("Session expirée. Reconnectez-vous.")) from exc
        user = User.objects.filter(pk=old.get(api_settings.USER_ID_CLAIM), is_active=True).first()
        if user is None:
            raise AuthenticationFailed(_("Session expirée. Reconnectez-vous."))
        old.blacklist()
        new = RefreshToken.for_user(user)
        response = Response({"access": str(new.access_token)})
        _set_refresh_cookie(response, str(new))
        return response


class LogoutView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]

    @extend_schema(request=None, responses={204: None})
    def post(self, request):
        raw = request.COOKIES.get(settings.REFRESH_COOKIE["name"])
        if raw:
            try:
                RefreshToken(raw).blacklist()
            except TokenError:
                pass
        response = Response(status=status.HTTP_204_NO_CONTENT)
        _clear_refresh_cookie(response)
        return response
```

`backend/apps/core/api/me.py` :

```python
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.api.serializers import MeSerializer, MeUpdateSerializer


class MeView(APIView):
    @extend_schema(responses=MeSerializer)
    def get(self, request):
        return Response(MeSerializer(request.user).data)

    @extend_schema(request=MeUpdateSerializer, responses=MeSerializer)
    def patch(self, request):
        serializer = MeUpdateSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(MeSerializer(request.user).data)
```

- [ ] **Step 6: Déclarer les routes**

Remplacer `backend/config/api_v1.py` :

```python
from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.core.api.auth import LoginView, LogoutView, RefreshView
from apps.core.api.me import MeView

router = DefaultRouter(trailing_slash=True)

urlpatterns = [
    path("auth/login/", LoginView.as_view(), name="auth-login"),
    path("auth/refresh/", RefreshView.as_view(), name="auth-refresh"),
    path("auth/logout/", LogoutView.as_view(), name="auth-logout"),
    path("me/", MeView.as_view(), name="me"),
    *router.urls,
]
```

- [ ] **Step 7: Lancer les tests et le lint**

```powershell
docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -v
docker compose run --rm -e RUN_MIGRATIONS=0 backend ruff check .
```

Expected : tous les tests passent (dont 15 tests d'authentification) ; ruff sans erreur.

- [ ] **Step 8: Commit**

```powershell
git add backend
git commit -m "feat(core): connexion JWT avec refresh en cookie httpOnly, déconnexion et profil"
```

---

### Task 5: Socle d'API et ressource Sites

**Files:**
- Create: `backend/apps/common/exceptions.py`, `backend/apps/common/api/__init__.py`, `backend/apps/common/api/pagination.py`, `backend/apps/common/api/exceptions.py`
- Create: `backend/apps/core/api/base.py`, `backend/apps/core/api/sites.py`
- Modify: `backend/config/settings/base.py` (`REST_FRAMEWORK`), `backend/config/api_v1.py`
- Test: `backend/apps/core/tests/test_sites_api.py`, `backend/apps/common/tests/__init__.py`, `backend/apps/common/tests/test_exception_handler.py`

**Interfaces:**
- Consumes: `site_access`, `has_perm_somewhere` (tâche 3), `Site` (tâche 2).
- Produces:
  - `apps.common.exceptions.BusinessRuleError(message, *, code="business_rule", errors=None)` → réponse `400 {"type": "business_rule", …}`.
  - `apps.common.api.exceptions.exception_handler` : toute erreur → `{"type", "code", "detail", "errors"}` ; types `validation_error`, `business_rule`, `authentication_error`, `permission_denied`, `not_found`, `method_not_allowed`, `conflict`, `throttled`.
  - `apps.common.api.pagination.StandardPagination` (25 par page, `page_size` jusqu'à 200).
  - `apps.core.api.base` : `scope_queryset(qs, user, perm, *, site_id_lookup="site_id", organisation_lookup="site__organisation")`, `HasSitePermission`, `SiteScopedViewSet` (attributs `permission_map: dict[action, "app.codename"]`, `site_id_lookup`, `organisation_lookup` ; suppression logique sur `destroy`). **Toutes les ressources des lots suivants héritent de `SiteScopedViewSet`.**
  - `GET/POST /api/v1/sites/`, `GET/PATCH/PUT/DELETE /api/v1/sites/{id}/` ; filtres `is_active`, `country`, `search`, `ordering`.

- [ ] **Step 1: Écrire les tests (ils doivent échouer)**

`backend/apps/common/tests/__init__.py` : fichier vide.

`backend/apps/common/tests/test_exception_handler.py` :

```python
from rest_framework.exceptions import NotFound, ValidationError

from apps.common.api.exceptions import exception_handler
from apps.common.exceptions import BusinessRuleError


def test_business_rule_error_becomes_a_400_with_its_code():
    response = exception_handler(
        BusinessRuleError("Clôture impossible.", code="wo_close", errors={"cause": ["Requise."]}),
        {},
    )
    assert response.status_code == 400
    assert response.data == {
        "type": "business_rule",
        "code": "wo_close",
        "detail": "Clôture impossible.",
        "errors": {"cause": ["Requise."]},
    }


def test_validation_error_lists_errors_by_field():
    response = exception_handler(ValidationError({"code": ["Obligatoire."]}), {})
    assert response.status_code == 400
    assert response.data["type"] == "validation_error"
    assert response.data["errors"] == {"code": ["Obligatoire."]}


def test_not_found_uses_the_standard_shape():
    response = exception_handler(NotFound(), {})
    assert response.status_code == 404
    assert response.data["type"] == "not_found"
    assert response.data["errors"] == {}
    assert response.data["detail"]
```

`backend/apps/core/tests/test_sites_api.py` :

```python
import pytest

from apps.core.models import Site
from apps.core.tests.factories import OrganisationFactory, SiteFactory, UserFactory, grant

pytestmark = pytest.mark.django_db

URL = "/api/v1/sites/"


@pytest.fixture
def org():
    return OrganisationFactory()


def make_user(org, role_code=None, site=None):
    user = UserFactory(organisation=org)
    if role_code:
        grant(user, role_code, site=site)
    return user


def test_admin_creates_a_site_in_its_organisation(api_client, org):
    api_client.force_authenticate(make_user(org, "admin"))

    response = api_client.post(URL, {"code": "sfx", "name": "Usine de Sfax"}, format="json")

    assert response.status_code == 201
    assert response.json()["code"] == "SFX"
    assert Site.objects.get(code="SFX").organisation == org


def test_duplicate_code_returns_a_french_validation_error(api_client, org):
    SiteFactory(organisation=org, code="SFX")
    api_client.force_authenticate(make_user(org, "admin"))

    body = api_client.post(URL, {"code": "SFX", "name": "Doublon"}, format="json").json()

    assert body["type"] == "validation_error"
    assert body["errors"]["code"] == ["Un site avec ce code existe déjà."]


def test_the_code_of_a_deleted_site_can_be_reused(api_client, org):
    SiteFactory(organisation=org, code="SFX").delete()
    api_client.force_authenticate(make_user(org, "admin"))
    response = api_client.post(URL, {"code": "SFX", "name": "Nouveau"}, format="json")
    assert response.status_code == 201


def test_latitude_out_of_range_is_rejected(api_client, org):
    api_client.force_authenticate(make_user(org, "admin"))
    response = api_client.post(URL, {"code": "A", "name": "A", "latitude": "120"}, format="json")
    assert response.status_code == 400
    assert "latitude" in response.json()["errors"]


def test_unknown_timezone_is_rejected(api_client, org):
    api_client.force_authenticate(make_user(org, "admin"))
    response = api_client.post(URL, {"code": "A", "name": "A", "timezone": "Mars/Base"}, format="json")
    assert response.json()["errors"]["timezone"] == ["Fuseau horaire inconnu."]


def test_list_only_returns_the_sites_of_the_user_memberships(api_client, org):
    site_a = SiteFactory(organisation=org, code="A")
    SiteFactory(organisation=org, code="B")
    api_client.force_authenticate(make_user(org, "technician", site=site_a))

    codes = [s["code"] for s in api_client.get(URL).json()["results"]]

    assert codes == ["A"]


def test_list_never_returns_sites_of_another_organisation(api_client, org):
    SiteFactory(organisation=org, code="A")
    SiteFactory(organisation=OrganisationFactory(), code="X")
    api_client.force_authenticate(make_user(org, "admin"))

    codes = [s["code"] for s in api_client.get(URL).json()["results"]]

    assert codes == ["A"]


def test_a_site_outside_the_user_scope_is_hidden_with_404(api_client, org):
    site_a = SiteFactory(organisation=org)
    site_b = SiteFactory(organisation=org)
    api_client.force_authenticate(make_user(org, "technician", site=site_a))

    response = api_client.get(f"{URL}{site_b.id}/")

    assert response.status_code == 404
    assert response.json()["type"] == "not_found"


def test_a_technician_cannot_create_a_site(api_client, org):
    site = SiteFactory(organisation=org)
    api_client.force_authenticate(make_user(org, "technician", site=site))

    response = api_client.post(URL, {"code": "N", "name": "N"}, format="json")

    assert response.status_code == 403
    assert response.json()["type"] == "permission_denied"


def test_an_admin_limited_to_one_site_cannot_create_a_site(api_client, org):
    site = SiteFactory(organisation=org)
    api_client.force_authenticate(make_user(org, "admin", site=site))
    response = api_client.post(URL, {"code": "N", "name": "N"}, format="json")
    assert response.status_code == 403


def test_delete_is_a_soft_delete(api_client, org):
    site = SiteFactory(organisation=org)
    api_client.force_authenticate(make_user(org, "admin"))

    response = api_client.delete(f"{URL}{site.id}/")

    assert response.status_code == 204
    assert Site.all_objects.get(pk=site.pk).deleted_at is not None
    assert api_client.get(URL).json()["count"] == 0


def test_a_user_without_any_role_gets_a_clean_403(api_client, org):
    SiteFactory(organisation=org)
    api_client.force_authenticate(make_user(org))
    response = api_client.get(URL)
    assert response.status_code == 403
    assert set(response.json()) == {"type", "code", "detail", "errors"}


def test_unauthenticated_requests_use_the_standard_error_format(api_client):
    response = api_client.get(URL)
    assert response.status_code == 401
    assert response.json()["type"] == "authentication_error"


def test_list_is_paginated(api_client, org):
    SiteFactory.create_batch(30, organisation=org)
    api_client.force_authenticate(make_user(org, "admin"))

    first_page = api_client.get(URL).json()
    big_page = api_client.get(URL, {"page_size": 50}).json()

    assert first_page["count"] == 30
    assert len(first_page["results"]) == 25
    assert first_page["next"]
    assert len(big_page["results"]) == 30


def test_search_filters_by_code_or_name(api_client, org):
    SiteFactory(organisation=org, code="SFX", name="Usine de Sfax")
    SiteFactory(organisation=org, code="SOU", name="Usine de Sousse")
    api_client.force_authenticate(make_user(org, "admin"))

    codes = [s["code"] for s in api_client.get(URL, {"search": "sfax"}).json()["results"]]

    assert codes == ["SFX"]
```

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/common apps/core/tests/test_sites_api.py -v`
Expected : FAIL (modules et routes absents).

- [ ] **Step 2: Écrire le format d'erreur et la pagination**

`backend/apps/common/exceptions.py` :

```python
class BusinessRuleError(Exception):
    """Règle métier non respectée ; renvoyée au client en 400 avec un code stable."""

    def __init__(self, message: str, *, code: str = "business_rule", errors: dict | None = None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.errors = errors or {}
```

`backend/apps/common/api/__init__.py` : fichier vide.

`backend/apps/common/api/pagination.py` :

```python
from rest_framework.pagination import PageNumberPagination


class StandardPagination(PageNumberPagination):
    page_size = 25
    page_size_query_param = "page_size"
    max_page_size = 200
```

`backend/apps/common/api/exceptions.py` :

```python
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.translation import gettext as _
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.serializers import as_serializer_error
from rest_framework.views import exception_handler as drf_exception_handler

from apps.common.exceptions import BusinessRuleError

_TYPES = {
    400: "validation_error",
    401: "authentication_error",
    403: "permission_denied",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    429: "throttled",
}


def exception_handler(exc, context):
    if isinstance(exc, BusinessRuleError):
        return Response(
            {"type": "business_rule", "code": exc.code, "detail": exc.message, "errors": exc.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if isinstance(exc, DjangoValidationError):
        exc = exceptions.ValidationError(as_serializer_error(exc))

    response = drf_exception_handler(exc, context)
    if response is None:
        return None

    if isinstance(exc, exceptions.ValidationError):
        errors = response.data if isinstance(response.data, dict) else {"non_field_errors": response.data}
        response.data = {
            "type": "validation_error",
            "code": "invalid",
            "detail": _("Les données envoyées sont invalides."),
            "errors": errors,
        }
        return response

    detail = response.data.get("detail", "") if isinstance(response.data, dict) else response.data
    code = getattr(detail, "code", None) or getattr(exc, "default_code", "error")
    response.data = {
        "type": _TYPES.get(response.status_code, "error"),
        "code": str(code),
        "detail": str(detail),
        "errors": {},
    }
    return response
```

Dans `backend/config/settings/base.py`, ajouter dans `REST_FRAMEWORK` :

```python
    "DEFAULT_PAGINATION_CLASS": "apps.common.api.pagination.StandardPagination",
    "EXCEPTION_HANDLER": "apps.common.api.exceptions.exception_handler",
```

- [ ] **Step 3: Écrire la vue de base cloisonnée par site**

`backend/apps/core/api/base.py` :

```python
from django.db.models import QuerySet
from django.utils.translation import gettext_lazy as _
from rest_framework import viewsets
from rest_framework.permissions import BasePermission, IsAuthenticated

from apps.core.rbac import has_perm_somewhere, site_access


def scope_queryset(
    qs: QuerySet,
    user,
    perm: str,
    *,
    site_id_lookup: str = "site_id",
    organisation_lookup: str = "site__organisation",
) -> QuerySet:
    """Limite `qs` à l'organisation de l'utilisateur et aux sites où il détient `perm`."""
    if user.is_superuser and user.organisation_id is None:
        return qs
    qs = qs.filter(**{organisation_lookup: user.organisation_id})
    access = site_access(user, perm)
    if access.all_sites:
        return qs
    return qs.filter(**{f"{site_id_lookup}__in": access.site_ids})


class HasSitePermission(BasePermission):
    message = _("Vous n'avez pas les droits nécessaires pour cette action.")

    def has_permission(self, request, view) -> bool:
        perm = view.get_required_permission()
        return perm is not None and has_perm_somewhere(request.user, perm)


class SiteScopedViewSet(viewsets.ModelViewSet):
    """Base de toutes les ressources : droits par action et cloisonnement par site (règle 18).

    Un objet hors du périmètre de l'utilisateur renvoie 404 (son existence n'est pas révélée).
    """

    permission_classes = [IsAuthenticated, HasSitePermission]
    permission_map: dict[str, str] = {}
    site_id_lookup = "site_id"
    organisation_lookup = "site__organisation"

    def get_required_permission(self) -> str | None:
        return self.permission_map.get(self.action)

    def get_queryset(self):
        qs = super().get_queryset()
        if getattr(self, "swagger_fake_view", False):
            return qs.none()
        perm = self.get_required_permission() or self.permission_map["list"]
        return scope_queryset(
            qs,
            self.request.user,
            perm,
            site_id_lookup=self.site_id_lookup,
            organisation_lookup=self.organisation_lookup,
        )

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)

    def perform_destroy(self, instance):
        instance.delete(user=self.request.user)
```

- [ ] **Step 4: Écrire la ressource Sites**

`backend/apps/core/api/sites.py` :

```python
import re
from zoneinfo import available_timezones

from django.utils.translation import gettext as _
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied

from apps.common.exceptions import BusinessRuleError
from apps.core.api.base import SiteScopedViewSet
from apps.core.models import Site
from apps.core.rbac import site_access

CODE_PATTERN = re.compile(r"[A-Z0-9][A-Z0-9_-]{0,29}")


class SiteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Site
        fields = [
            "id",
            "code",
            "name",
            "address",
            "country",
            "latitude",
            "longitude",
            "timezone",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]
        extra_kwargs = {
            "latitude": {"min_value": -90, "max_value": 90},
            "longitude": {"min_value": -180, "max_value": 180},
        }

    def validate_code(self, value: str) -> str:
        value = value.strip().upper()
        if not CODE_PATTERN.fullmatch(value):
            raise serializers.ValidationError(
                _("Le code ne peut contenir que des lettres majuscules, des chiffres, « - » et « _ ».")
            )
        siblings = Site.objects.filter(
            organisation_id=self.context["request"].user.organisation_id, code=value
        )
        if self.instance is not None:
            siblings = siblings.exclude(pk=self.instance.pk)
        if siblings.exists():
            raise serializers.ValidationError(_("Un site avec ce code existe déjà."))
        return value

    def validate_country(self, value: str) -> str:
        value = value.strip().upper()
        if not re.fullmatch(r"[A-Z]{2}", value):
            raise serializers.ValidationError(_("Code pays à deux lettres attendu (ex. TN)."))
        return value

    def validate_timezone(self, value: str) -> str:
        if value not in available_timezones():
            raise serializers.ValidationError(_("Fuseau horaire inconnu."))
        return value


class SiteViewSet(SiteScopedViewSet):
    queryset = Site.objects.all()
    serializer_class = SiteSerializer
    site_id_lookup = "id"
    organisation_lookup = "organisation"
    permission_map = {
        "list": "core.view_site",
        "retrieve": "core.view_site",
        "create": "core.add_site",
        "update": "core.change_site",
        "partial_update": "core.change_site",
        "destroy": "core.delete_site",
    }
    filterset_fields = ["is_active", "country"]
    search_fields = ["code", "name"]
    ordering_fields = ["code", "name", "created_at"]
    ordering = ["code"]

    def perform_create(self, serializer):
        user = self.request.user
        if user.organisation_id is None:
            raise BusinessRuleError(
                _("Un super-administrateur de la plateforme crée les sites depuis l'administration technique."),
                code="no_organisation",
            )
        if not site_access(user, "core.add_site").all_sites:
            raise PermissionDenied(_("Créer un site exige des droits sur toute l'organisation."))
        serializer.save(organisation_id=user.organisation_id, created_by=user, updated_by=user)
```

Dans `backend/config/api_v1.py`, ajouter l'import `from apps.core.api.sites import SiteViewSet` et, juste après la création du routeur :

```python
router.register("sites", SiteViewSet, basename="site")
```

- [ ] **Step 5: Lancer les tests et le lint**

```powershell
docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -v
docker compose run --rm -e RUN_MIGRATIONS=0 backend ruff check .
```

Expected : tous les tests passent (dont 3 tests du format d'erreur et 15 tests de l'API Sites) ; ruff sans erreur.

- [ ] **Step 6: Commit**

```powershell
git add backend
git commit -m "feat(api): format d'erreur unique, pagination, vue cloisonnée par site et ressource Sites"
```

### Task 6: Schéma OpenAPI, Celery et seed de démonstration

**Files:**
- Create: `backend/config/celery.py`, `backend/apps/core/tasks.py`, `backend/apps/core/seed.py`
- Create: `backend/apps/core/management/__init__.py`, `backend/apps/core/management/commands/__init__.py`, `backend/apps/core/management/commands/seed_demo.py`
- Create (généré) : `backend/schema.yml`
- Modify: `backend/config/__init__.py`, `backend/config/settings/base.py`, `docker-compose.yml`, `docker-compose.override.yml`
- Test: `backend/apps/core/tests/test_schema.py`, `backend/apps/core/tests/test_tasks.py`, `backend/apps/core/tests/test_seed.py`

**Interfaces:**
- Consumes: toutes les routes des tâches 1 à 5 ; `Role` système (tâche 3).
- Produces:
  - `GET /api/schema/` (OpenAPI 3, public), `/api/docs/` (Swagger UI), `/api/redoc/` ; fichier `backend/schema.yml` versionné (source des types du frontend, tâche 7).
  - App Celery `config.celery_app` ; tâche `core.ping() -> "pong"` ; services `worker` et `beat` dans le Compose.
  - `python manage.py seed_demo [--if-empty]` : organisation `DEMO` « Équipementier Démo SA », sites `SFX` (Sfax) et `SOU` (Sousse), un compte `<rôle>@demo.gmao` par rôle avec le mot de passe `DEMO_PASSWORD`. Fonctions `apps.core.seed.seed_core(password) -> Organisation`, constantes `DEMO_USERS`.

- [ ] **Step 1: Écrire les tests (ils doivent échouer)**

`backend/apps/core/tests/test_schema.py` :

```python
import pytest


@pytest.mark.django_db
def test_openapi_schema_lists_the_api_routes(api_client):
    response = api_client.get("/api/schema/", {"format": "json"})

    assert response.status_code == 200
    paths = response.json()["paths"]
    assert "/api/v1/auth/login/" in paths
    assert "/api/v1/me/" in paths
    assert "/api/v1/sites/" in paths
```

`backend/apps/core/tests/test_tasks.py` :

```python
from apps.core.tasks import ping


def test_ping_task_answers_pong():
    assert ping.delay().get(timeout=5) == "pong"
```

`backend/apps/core/tests/test_seed.py` :

```python
import pytest
from django.core.management import CommandError, call_command

from apps.core.models import Organisation, SiteMembership, User
from apps.core.tests.factories import OrganisationFactory

pytestmark = pytest.mark.django_db

ALL_ROLES = {
    "admin",
    "maintenance_manager",
    "planner",
    "team_leader",
    "technician",
    "storekeeper",
    "buyer",
    "hr",
    "requester",
    "management",
}


@pytest.fixture(autouse=True)
def demo_password(settings):
    settings.DEMO_PASSWORD = "Demo-2026!"


def test_seed_creates_the_demo_organisation_sites_and_one_account_per_role():
    call_command("seed_demo")

    org = Organisation.objects.get(code="DEMO")
    assert set(org.sites.values_list("code", flat=True)) == {"SFX", "SOU"}
    roles = set(
        SiteMembership.objects.filter(user__organisation=org).values_list("role__code", flat=True)
    )
    assert roles == ALL_ROLES
    assert User.objects.get(email="technicien@demo.gmao").check_password("Demo-2026!")


def test_seed_is_idempotent():
    call_command("seed_demo")
    call_command("seed_demo")

    org = Organisation.objects.get(code="DEMO")
    assert org.sites.count() == 2
    assert User.objects.filter(organisation=org).count() == 10
    assert SiteMembership.objects.filter(user__organisation=org).count() == 10


def test_if_empty_does_nothing_when_an_organisation_already_exists():
    OrganisationFactory()
    call_command("seed_demo", "--if-empty")
    assert not Organisation.objects.filter(code="DEMO").exists()


def test_seed_refuses_to_run_without_a_demo_password(settings):
    settings.DEMO_PASSWORD = ""
    with pytest.raises(CommandError, match="DEMO_PASSWORD"):
        call_command("seed_demo")
```

Run: `docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest apps/core/tests/test_schema.py apps/core/tests/test_tasks.py apps/core/tests/test_seed.py -v`
Expected : le test du schéma passe déjà ; ceux de la tâche et du seed échouent (`No module named 'apps.core.tasks'`, `Unknown command: 'seed_demo'`).

- [ ] **Step 2: Configurer Celery**

`backend/config/celery.py` :

```python
import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

app = Celery("gmao")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
```

Remplacer `backend/config/__init__.py` :

```python
from .celery import app as celery_app

__all__ = ("celery_app",)
```

`backend/apps/core/tasks.py` :

```python
from celery import shared_task


@shared_task(name="core.ping")
def ping() -> str:
    """Tâche de diagnostic : vérifie que le worker répond."""
    return "pong"
```

Dans `backend/config/settings/base.py` : ajouter `"django_celery_beat",` dans `INSTALLED_APPS` (après `"drf_spectacular",`) et, à la fin du fichier :

```python
DEMO_PASSWORD = env("DEMO_PASSWORD", default="")
```

- [ ] **Step 3: Écrire le seed**

`backend/apps/core/seed.py` :

```python
from decimal import Decimal

from django.db import transaction

from apps.core.models import Organisation, Role, Site, SiteMembership, User

DEMO_ORGANISATION = {"code": "DEMO", "name": "Équipementier Démo SA"}

DEMO_SITES = (
    {
        "code": "SFX",
        "name": "Usine de Sfax",
        "address": "Zone industrielle de la Poudrière, Sfax",
        "latitude": Decimal("34.740600"),
        "longitude": Decimal("10.760300"),
    },
    {
        "code": "SOU",
        "name": "Usine de Sousse",
        "address": "Zone industrielle Sidi Abdelhamid, Sousse",
        "latitude": Decimal("35.825600"),
        "longitude": Decimal("10.636000"),
    },
)

# (e-mail, prénom, nom, rôle, code du site ou None pour tous les sites)
DEMO_USERS = (
    ("admin@demo.gmao", "Nadia", "Ben Salah", "admin", None),
    ("responsable@demo.gmao", "Karim", "Trabelsi", "maintenance_manager", None),
    ("methodes@demo.gmao", "Sonia", "Gharbi", "planner", None),
    ("chef.equipe@demo.gmao", "Hichem", "Jlassi", "team_leader", "SFX"),
    ("technicien@demo.gmao", "Amine", "Mansour", "technician", "SFX"),
    ("magasinier@demo.gmao", "Rim", "Ayari", "storekeeper", "SFX"),
    ("acheteur@demo.gmao", "Walid", "Khelifi", "buyer", None),
    ("rh@demo.gmao", "Ines", "Hammami", "hr", None),
    ("demandeur@demo.gmao", "Youssef", "Ben Ali", "requester", "SFX"),
    ("direction@demo.gmao", "Leila", "Bouaziz", "management", None),
)


@transaction.atomic
def seed_core(password: str) -> Organisation:
    """Organisation, sites et comptes de démonstration (idempotent)."""
    org, _ = Organisation.objects.update_or_create(
        code=DEMO_ORGANISATION["code"], defaults={"name": DEMO_ORGANISATION["name"]}
    )
    sites: dict[str, Site] = {}
    for data in DEMO_SITES:
        fields = {key: value for key, value in data.items() if key != "code"}
        site, _ = Site.objects.update_or_create(organisation=org, code=data["code"], defaults=fields)
        sites[site.code] = site

    for email, first_name, last_name, role_code, site_code in DEMO_USERS:
        site = sites.get(site_code) if site_code else None
        user, created = User.objects.get_or_create(
            email=email,
            defaults={
                "organisation": org,
                "first_name": first_name,
                "last_name": last_name,
                "default_site": site or sites["SFX"],
            },
        )
        if created:
            user.set_password(password)
            user.save(update_fields=["password"])
        role = Role.objects.get(code=role_code, organisation__isnull=True)
        SiteMembership.objects.get_or_create(user=user, role=role, site=site)
    return org
```

`backend/apps/core/management/__init__.py` et `backend/apps/core/management/commands/__init__.py` : fichiers vides.

`backend/apps/core/management/commands/seed_demo.py` :

```python
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.core.models import Organisation
from apps.core.seed import DEMO_USERS, seed_core


class Command(BaseCommand):
    help = "Crée ou complète le jeu de démonstration (idempotent)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--if-empty",
            action="store_true",
            help="Ne rien faire si une organisation existe déjà.",
        )

    def handle(self, *args, if_empty: bool = False, **options):
        if if_empty and Organisation.all_objects.exists():
            self.stdout.write("Des données existent déjà : seed ignoré.")
            return
        if not settings.DEMO_PASSWORD:
            raise CommandError("Définissez DEMO_PASSWORD dans le fichier .env.")
        org = seed_core(settings.DEMO_PASSWORD)
        self.stdout.write(
            self.style.SUCCESS(
                f"Jeu de démonstration prêt : {org.name}, {org.sites.count()} sites, "
                f"{len(DEMO_USERS)} comptes."
            )
        )
```

- [ ] **Step 4: Ajouter le worker et le beat au Compose**

Dans `docker-compose.yml`, ajouter sous `services:` (après `backend`) :

```yaml
  worker:
    <<: *backend
    command: celery -A config worker -l info
    depends_on:
      backend:
        condition: service_healthy

  beat:
    <<: *backend
    command: celery -A config beat -l info --scheduler django_celery_beat.schedulers:DatabaseScheduler
    depends_on:
      backend:
        condition: service_healthy
```

Dans `docker-compose.override.yml`, ajouter :

```yaml
  worker:
    volumes:
      - ./backend:/app

  beat:
    volumes:
      - ./backend:/app
```

- [ ] **Step 5: Lancer les tests, générer le schéma et le valider**

```powershell
docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest -v
docker compose run --rm -e RUN_MIGRATIONS=0 backend python manage.py spectacular --file schema.yml --validate --fail-on-warn
docker compose run --rm -e RUN_MIGRATIONS=0 backend ruff check .
```

Expected : tous les tests passent ; `backend/schema.yml` est créé sans avertissement ; ruff sans erreur.

- [ ] **Step 6: Démarrer la pile backend et vérifier**

```powershell
docker compose up -d --build db redis backend worker beat mailpit
docker compose ps
Invoke-RestMethod http://localhost:8000/api/health/
docker compose exec worker celery -A config inspect ping
$login = Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/v1/auth/login/ -ContentType "application/json" -Body '{"email":"admin@demo.gmao","password":"Demo-2026!"}'
$login.user.sites | Format-Table code, name
```

Expected : tous les services `healthy` ou `running` ; santé `status: ok` ; le worker répond `pong` ; la connexion renvoie un jeton et les sites `SFX` et `SOU`. Swagger s'ouvre sur http://localhost:8000/api/docs/.

- [ ] **Step 7: Commit**

```powershell
git add backend docker-compose.yml docker-compose.override.yml
git commit -m "feat: schéma OpenAPI, Celery (worker, beat) et seed de démonstration"
```

---

### Task 7: Squelette frontend et client API

**Files:**
- Create: `frontend/package.json`, `frontend/index.html`, `frontend/vite.config.ts`, `frontend/tsconfig.json`, `frontend/tsconfig.app.json`, `frontend/tsconfig.node.json`, `frontend/eslint.config.js`, `frontend/.prettierrc`, `frontend/.prettierignore`
- Create: `frontend/src/main.tsx`, `frontend/src/index.css` (complété par shadcn), `frontend/src/vite-env.d.ts`
- Create: `frontend/src/lib/auth/token-store.ts`, `frontend/src/lib/api/client.ts`, `frontend/src/lib/api/errors.ts`, `frontend/src/lib/api/schema.d.ts` (généré), `frontend/src/lib/i18n.ts`, `frontend/src/locales/fr/common.json`, `frontend/src/locales/en/common.json`
- Create (généré par shadcn) : `frontend/components.json`, `frontend/src/lib/utils.ts`, `frontend/src/components/ui/*`
- Test: `frontend/src/test/setup.ts`, `frontend/src/test/server.ts`, `frontend/src/lib/api/client.test.ts`, `frontend/src/lib/api/errors.test.ts`

**Interfaces:**
- Consumes: `backend/schema.yml` (tâche 6) ; routes `/api/v1/auth/refresh/`, `/api/v1/me/`.
- Produces:
  - `tokenStore: { get(): string | null; set(token: string | null): void; subscribe(listener): () => void }`.
  - `api` (client `openapi-fetch` typé par `paths`), `refreshAccessToken(): Promise<boolean>` (un seul appel en vol à la fois), `authMiddleware`.
  - `ApiErrorBody = { type: string; code: string; detail: string; errors: Record<string, unknown> }`, `isApiError(value)`, `applyFieldErrors(error, setError): string | null`.
  - i18n initialisé en français (`import "@/lib/i18n"`), espace de noms `common`.
  - Scripts npm : `dev`, `build`, `test`, `lint`, `format:check`, `typecheck`, `api:types`.

- [ ] **Step 1: Créer le projet et installer les dépendances**

`frontend/package.json` :

```json
{
  "name": "gmao-frontend",
  "private": true,
  "version": "0.1.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "tsc -b && vite build",
    "preview": "vite preview",
    "test": "vitest run",
    "test:watch": "vitest",
    "lint": "eslint .",
    "format": "prettier --write .",
    "format:check": "prettier --check .",
    "typecheck": "tsc -b",
    "api:types": "openapi-typescript ../backend/schema.yml -o src/lib/api/schema.d.ts"
  }
}
```

```powershell
cd frontend
npm install react react-dom @tanstack/react-query @tanstack/react-router @tanstack/react-table react-hook-form zod @hookform/resolvers i18next react-i18next openapi-fetch clsx tailwind-merge class-variance-authority lucide-react
npm install -D vite @vitejs/plugin-react typescript @types/react @types/react-dom @types/node tailwindcss @tailwindcss/vite vitest jsdom @testing-library/react @testing-library/user-event @testing-library/jest-dom msw openapi-typescript eslint @eslint/js typescript-eslint eslint-plugin-react-hooks eslint-plugin-react-refresh globals prettier
cd ..
```

- [ ] **Step 2: Écrire la configuration**

`frontend/index.html` :

```html
<!doctype html>
<html lang="fr">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>GMAO Project</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>
```

`frontend/vite.config.ts` :

```ts
import { fileURLToPath, URL } from "node:url";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  server: {
    host: true,
    port: 5173,
    proxy: {
      "/api": { target: process.env.VITE_API_PROXY ?? "http://localhost:8000" },
      "/admin": { target: process.env.VITE_API_PROXY ?? "http://localhost:8000" },
      "/static": { target: process.env.VITE_API_PROXY ?? "http://localhost:8000" },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    css: false,
  },
});
```

`frontend/tsconfig.json` :

```json
{
  "files": [],
  "references": [{ "path": "./tsconfig.app.json" }, { "path": "./tsconfig.node.json" }],
  "compilerOptions": {
    "baseUrl": ".",
    "paths": { "@/*": ["./src/*"] }
  }
}
```

`frontend/tsconfig.app.json` :

```json
{
  "compilerOptions": {
    "tsBuildInfoFile": "./node_modules/.tmp/tsconfig.app.tsbuildinfo",
    "target": "ES2022",
    "lib": ["ES2022", "DOM", "DOM.Iterable"],
    "module": "ESNext",
    "moduleResolution": "bundler",
    "jsx": "react-jsx",
    "strict": true,
    "noUnusedLocals": true,
    "noUnusedParameters": true,
    "noFallthroughCasesInSwitch": true,
    "resolveJsonModule": true,
    "isolatedModules": true,
    "skipLibCheck": true,
    "noEmit": true,
    "types": ["vitest/globals", "@testing-library/jest-dom"],
    "baseUrl": ".",
    "paths": { "@/*": ["./src/*"] }
  },
  "include": ["src"]
}
```

`frontend/tsconfig.node.json` :

```json
{
  "compilerOptions": {
    "tsBuildInfoFile": "./node_modules/.tmp/tsconfig.node.tsbuildinfo",
    "target": "ES2022",
    "lib": ["ES2023"],
    "module": "ESNext",
    "moduleResolution": "bundler",
    "strict": true,
    "skipLibCheck": true,
    "noEmit": true,
    "types": ["node"]
  },
  "include": ["vite.config.ts"]
}
```

`frontend/eslint.config.js` :

```js
import js from "@eslint/js";
import reactHooks from "eslint-plugin-react-hooks";
import reactRefresh from "eslint-plugin-react-refresh";
import globals from "globals";
import tseslint from "typescript-eslint";

export default tseslint.config(
  { ignores: ["dist", "coverage", "src/lib/api/schema.d.ts", "src/components/ui"] },
  {
    files: ["**/*.{ts,tsx}"],
    extends: [js.configs.recommended, ...tseslint.configs.recommended],
    languageOptions: { ecmaVersion: 2022, globals: globals.browser },
    plugins: { "react-hooks": reactHooks, "react-refresh": reactRefresh },
    rules: {
      ...reactHooks.configs.recommended.rules,
      "react-refresh/only-export-components": ["warn", { allowConstantExport: true }],
    },
  },
);
```

`frontend/.prettierrc` :

```json
{ "printWidth": 100, "semi": true, "singleQuote": false, "trailingComma": "all" }
```

`frontend/.prettierignore` :

```text
dist
coverage
node_modules
src/lib/api/schema.d.ts
src/components/ui
```

`frontend/src/vite-env.d.ts` :

```ts
/// <reference types="vite/client" />
```

`frontend/src/index.css` (avant shadcn) :

```css
@import "tailwindcss";
```

`frontend/src/main.tsx` (provisoire, remplacé à la tâche 8) :

```tsx
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@/index.css";
import "@/lib/i18n";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <h1 className="p-8 text-2xl font-semibold">GMAO Project</h1>
  </StrictMode>,
);
```

- [ ] **Step 3: Initialiser shadcn/ui et ajouter les composants**

```powershell
cd frontend
npx shadcn@latest init -d
npx shadcn@latest add button input label card dialog dropdown-menu table badge sonner select checkbox -y
cd ..
```

Expected : `components.json`, `src/lib/utils.ts` (fonction `cn`), `src/components/ui/*.tsx` créés ; `src/index.css` complété avec les variables de thème clair et sombre. Si l'outil pose des questions, choisir le style par défaut et la couleur de base « Neutral ».

- [ ] **Step 4: Écrire i18n et les textes**

`frontend/src/lib/i18n.ts` :

```ts
import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import en from "@/locales/en/common.json";
import fr from "@/locales/fr/common.json";

void i18n.use(initReactI18next).init({
  resources: { fr: { common: fr }, en: { common: en } },
  lng: "fr",
  fallbackLng: "fr",
  defaultNS: "common",
  interpolation: { escapeValue: false },
});

export default i18n;
```

`frontend/src/locales/fr/common.json` :

```json
{
  "app": { "name": "GMAO Project" },
  "common": {
    "save": "Enregistrer",
    "cancel": "Annuler",
    "delete": "Supprimer",
    "edit": "Modifier",
    "create": "Créer",
    "loading": "Chargement…",
    "unexpectedError": "Erreur inattendue. Réessayez.",
    "yes": "Oui",
    "no": "Non"
  },
  "validation": {
    "required": "Ce champ est obligatoire.",
    "email": "Adresse e-mail invalide.",
    "maxLength": "{{max}} caractères au maximum.",
    "siteCode": "Lettres majuscules, chiffres, « - » et « _ » uniquement.",
    "countryCode": "Code pays à deux lettres (ex. TN).",
    "latitude": "Latitude entre -90 et 90.",
    "longitude": "Longitude entre -180 et 180."
  },
  "auth": {
    "title": "Connexion",
    "subtitle": "Accédez à votre espace de maintenance.",
    "email": "Adresse e-mail",
    "password": "Mot de passe",
    "submit": "Se connecter",
    "submitting": "Connexion…",
    "invalid": "Identifiants invalides.",
    "throttled": "Trop de tentatives. Réessayez dans une minute.",
    "logout": "Se déconnecter"
  },
  "shell": {
    "allSites": "Tous les sites",
    "site": "Site",
    "theme": "Thème",
    "themeLight": "Clair",
    "themeDark": "Sombre",
    "themeSystem": "Système",
    "language": "Langue",
    "openMenu": "Ouvrir le menu"
  },
  "nav": {
    "home": "Accueil",
    "administration": "Administration",
    "sites": "Sites"
  },
  "home": {
    "greeting": "Bonjour {{name}}",
    "yourSites": "Vos sites",
    "yourRoles": "Vos rôles",
    "allSitesScope": "tous les sites",
    "noSite": "Aucun site ne vous est encore attribué. Contactez votre administrateur."
  },
  "sites": {
    "title": "Sites",
    "new": "Nouveau site",
    "editTitle": "Modifier le site",
    "createTitle": "Nouveau site",
    "code": "Code",
    "name": "Nom",
    "address": "Adresse",
    "country": "Pays",
    "timezone": "Fuseau horaire",
    "latitude": "Latitude",
    "longitude": "Longitude",
    "active": "Actif",
    "empty": "Aucun site.",
    "deleteConfirm": "Supprimer le site {{code}} ? Il restera dans l'historique.",
    "saved": "Site enregistré.",
    "deleted": "Site supprimé."
  }
}
```

`frontend/src/locales/en/common.json` :

```json
{
  "app": { "name": "GMAO Project" },
  "common": {
    "save": "Save",
    "cancel": "Cancel",
    "delete": "Delete",
    "edit": "Edit",
    "create": "Create",
    "loading": "Loading…",
    "unexpectedError": "Unexpected error. Please try again.",
    "yes": "Yes",
    "no": "No"
  },
  "validation": {
    "required": "This field is required.",
    "email": "Invalid email address.",
    "maxLength": "{{max}} characters maximum.",
    "siteCode": "Uppercase letters, digits, “-” and “_” only.",
    "countryCode": "Two-letter country code (e.g. TN).",
    "latitude": "Latitude between -90 and 90.",
    "longitude": "Longitude between -180 and 180."
  },
  "auth": {
    "title": "Sign in",
    "subtitle": "Access your maintenance workspace.",
    "email": "Email address",
    "password": "Password",
    "submit": "Sign in",
    "submitting": "Signing in…",
    "invalid": "Invalid credentials.",
    "throttled": "Too many attempts. Try again in a minute.",
    "logout": "Sign out"
  },
  "shell": {
    "allSites": "All sites",
    "site": "Site",
    "theme": "Theme",
    "themeLight": "Light",
    "themeDark": "Dark",
    "themeSystem": "System",
    "language": "Language",
    "openMenu": "Open menu"
  },
  "nav": { "home": "Home", "administration": "Administration", "sites": "Sites" },
  "home": {
    "greeting": "Hello {{name}}",
    "yourSites": "Your sites",
    "yourRoles": "Your roles",
    "allSitesScope": "all sites",
    "noSite": "No site has been assigned to you yet. Contact your administrator."
  },
  "sites": {
    "title": "Sites",
    "new": "New site",
    "editTitle": "Edit site",
    "createTitle": "New site",
    "code": "Code",
    "name": "Name",
    "address": "Address",
    "country": "Country",
    "timezone": "Time zone",
    "latitude": "Latitude",
    "longitude": "Longitude",
    "active": "Active",
    "empty": "No site.",
    "deleteConfirm": "Delete site {{code}}? It will remain in the history.",
    "saved": "Site saved.",
    "deleted": "Site deleted."
  }
}
```

- [ ] **Step 5: Générer les types de l'API**

```powershell
cd frontend
npm run api:types
cd ..
```

Expected : `frontend/src/lib/api/schema.d.ts` contient `"/api/v1/me/"` et `"/api/v1/sites/"`.

- [ ] **Step 6: Écrire les tests du client API (ils doivent échouer)**

`frontend/src/test/server.ts` :

```ts
import { setupServer } from "msw/node";

export const server = setupServer();
```

`frontend/src/test/setup.ts` :

```ts
import "@testing-library/jest-dom/vitest";
import { afterAll, afterEach, beforeAll } from "vitest";
import "@/lib/i18n";
import { server } from "./server";

beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());
```

`frontend/src/lib/api/client.test.ts` :

```ts
import { delay, http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { server } from "@/test/server";
import { api } from "./client";

describe("client API", () => {
  beforeEach(() => tokenStore.set("expired"));

  it("rafraîchit le jeton une seule fois et rejoue les requêtes simultanées", async () => {
    let refreshCalls = 0;
    server.use(
      http.post("*/api/v1/auth/refresh/", async () => {
        refreshCalls += 1;
        await delay(50);
        return HttpResponse.json({ access: "fresh" });
      }),
      http.get("*/api/v1/me/", ({ request }) =>
        request.headers.get("Authorization") === "Bearer fresh"
          ? HttpResponse.json({ email: "admin@demo.gmao" })
          : HttpResponse.json({ detail: "Jeton expiré." }, { status: 401 }),
      ),
    );

    const [first, second] = await Promise.all([api.GET("/api/v1/me/"), api.GET("/api/v1/me/")]);

    expect(first.response.status).toBe(200);
    expect(second.response.status).toBe(200);
    expect(refreshCalls).toBe(1);
    expect(tokenStore.get()).toBe("fresh");
  });

  it("vide la session quand le rafraîchissement échoue", async () => {
    server.use(
      http.post("*/api/v1/auth/refresh/", () => HttpResponse.json({}, { status: 401 })),
      http.get("*/api/v1/me/", () => HttpResponse.json({}, { status: 401 })),
    );

    const { response } = await api.GET("/api/v1/me/");

    expect(response.status).toBe(401);
    expect(tokenStore.get()).toBeNull();
  });

  it("envoie le jeton d'accès courant", async () => {
    tokenStore.set("abc");
    server.use(
      http.get("*/api/v1/me/", ({ request }) =>
        HttpResponse.json({ auth: request.headers.get("Authorization") }),
      ),
    );

    const { data } = await api.GET("/api/v1/me/");

    expect(data).toEqual({ auth: "Bearer abc" });
  });
});
```

`frontend/src/lib/api/errors.test.ts` :

```ts
import { describe, expect, it, vi } from "vitest";
import { applyFieldErrors, isApiError } from "./errors";

describe("erreurs de l'API", () => {
  it("reconnaît le format d'erreur standard", () => {
    expect(isApiError({ type: "not_found", code: "x", detail: "Introuvable", errors: {} })).toBe(true);
    expect(isApiError("boom")).toBe(false);
  });

  it("rattache les erreurs de validation aux champs du formulaire", () => {
    const setError = vi.fn();
    const message = applyFieldErrors(
      {
        type: "validation_error",
        code: "invalid",
        detail: "Les données envoyées sont invalides.",
        errors: { code: ["Un site avec ce code existe déjà."] },
      },
      setError,
    );
    expect(setError).toHaveBeenCalledWith("code", {
      type: "server",
      message: "Un site avec ce code existe déjà.",
    });
    expect(message).toBeNull();
  });

  it("renvoie le message global pour une autre erreur", () => {
    const message = applyFieldErrors(
      { type: "permission_denied", code: "x", detail: "Accès refusé.", errors: {} },
      vi.fn(),
    );
    expect(message).toBe("Accès refusé.");
  });
});
```

Run: `cd frontend; npm test; cd ..`
Expected : FAIL (`Cannot find module './client'`).

- [ ] **Step 7: Écrire le stockage du jeton, le client et les erreurs**

`frontend/src/lib/auth/token-store.ts` :

```ts
type Listener = () => void;

let accessToken: string | null = null;
const listeners = new Set<Listener>();

/** Jeton d'accès gardé en mémoire uniquement (jamais dans localStorage). */
export const tokenStore = {
  get: (): string | null => accessToken,
  set(token: string | null): void {
    accessToken = token;
    listeners.forEach((listener) => listener());
  },
  subscribe(listener: Listener): () => void {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
};
```

`frontend/src/lib/api/client.ts` :

```ts
import createClient, { type Middleware } from "openapi-fetch";
import { tokenStore } from "@/lib/auth/token-store";
import type { paths } from "./schema";

const AUTH_PATHS = new Set(["/api/v1/auth/login/", "/api/v1/auth/refresh/", "/api/v1/auth/logout/"]);

let refreshInFlight: Promise<boolean> | null = null;

/** Obtient un nouveau jeton d'accès à partir du cookie de refresh ; un seul appel à la fois. */
export function refreshAccessToken(): Promise<boolean> {
  refreshInFlight ??= fetch(new URL("/api/v1/auth/refresh/", window.location.origin), {
    method: "POST",
    credentials: "include",
  })
    .then(async (response) => {
      if (!response.ok) {
        tokenStore.set(null);
        return false;
      }
      const body = (await response.json()) as { access: string };
      tokenStore.set(body.access);
      return true;
    })
    .catch(() => {
      tokenStore.set(null);
      return false;
    })
    .finally(() => {
      refreshInFlight = null;
    });
  return refreshInFlight;
}

const replayCopies = new WeakMap<Request, Request>();

export const authMiddleware: Middleware = {
  onRequest({ request }) {
    const token = tokenStore.get();
    if (token) request.headers.set("Authorization", `Bearer ${token}`);
    replayCopies.set(request, request.clone());
    return request;
  },
  async onResponse({ request, response }) {
    const path = new URL(request.url).pathname;
    if (response.status !== 401 || AUTH_PATHS.has(path)) return response;
    const refreshed = await refreshAccessToken();
    const copy = replayCopies.get(request);
    if (!refreshed || !copy) return response;
    copy.headers.set("Authorization", `Bearer ${tokenStore.get()}`);
    return fetch(copy);
  },
};

export const api = createClient<paths>({
  baseUrl: window.location.origin,
  credentials: "include",
});
api.use(authMiddleware);
```

`frontend/src/lib/api/errors.ts` :

```ts
import type { FieldValues, Path, UseFormSetError } from "react-hook-form";
import i18n from "@/lib/i18n";

export type ApiErrorBody = {
  type: string;
  code: string;
  detail: string;
  errors: Record<string, unknown>;
};

export function isApiError(value: unknown): value is ApiErrorBody {
  return typeof value === "object" && value !== null && "type" in value && "detail" in value;
}

/**
 * Rattache les erreurs de champ renvoyées par l'API au formulaire.
 * Renvoie le message global à afficher, ou null s'il n'y a que des erreurs de champ.
 */
export function applyFieldErrors<T extends FieldValues>(
  error: unknown,
  setError: UseFormSetError<T>,
): string | null {
  if (!isApiError(error)) return i18n.t("common.unexpectedError");
  for (const [field, messages] of Object.entries(error.errors ?? {})) {
    if (Array.isArray(messages) && messages.length > 0) {
      setError(field as Path<T>, { type: "server", message: String(messages[0]) });
    }
  }
  return error.type === "validation_error" ? null : error.detail;
}
```

- [ ] **Step 8: Lancer les tests, le typage, le lint et le format**

```powershell
cd frontend
npm test
npm run typecheck
npm run lint
npm run format
npm run format:check
cd ..
```

Expected : 6 tests passent ; aucune erreur de typage ni de lint ; format conforme.

- [ ] **Step 9: Commit**

```powershell
git add frontend
git commit -m "feat(frontend): squelette Vite React TS, shadcn/ui, i18n et client API avec rafraîchissement du jeton"
```

### Task 8: Connexion, coquille de l'application et accueil

**Files:**
- Create: `frontend/src/lib/auth/session.ts`, `frontend/src/lib/auth/permissions.ts`, `frontend/src/lib/current-site.ts`, `frontend/src/lib/theme.ts`
- Create: `frontend/src/router.tsx`, `frontend/src/features/auth/LoginPage.tsx`, `frontend/src/features/home/HomePage.tsx`
- Create: `frontend/src/components/layout/AppShell.tsx`, `frontend/src/components/layout/Sidebar.tsx`, `frontend/src/components/layout/Topbar.tsx`
- Modify: `frontend/src/main.tsx`, `frontend/src/test/setup.ts` (compléments jsdom pour Radix)
- Test: `frontend/src/test/fixtures.ts`, `frontend/src/test/render.tsx`, `frontend/src/lib/auth/permissions.test.ts`, `frontend/src/features/auth/LoginPage.test.tsx`, `frontend/src/features/home/HomePage.test.tsx`, `frontend/src/components/layout/AppShell.test.tsx`

**Interfaces:**
- Consumes: `api`, `refreshAccessToken`, `tokenStore` (tâche 7) ; `/api/v1/auth/login/`, `/api/v1/auth/logout/`, `/api/v1/me/` (tâche 4).
- Produces:
  - `type Me = components["schemas"]["Me"]` ; `meQuery` (clé `["me"]`) ; `useMe()` ; `ensureSession(queryClient) -> Promise<Me | null>` ; `login(queryClient, email, password) -> Promise<LoginResult>` avec `LoginResult = { ok: true; me: Me } | { ok: false; reason: "invalid" | "throttled" | "error" }` ; `logout(queryClient) -> Promise<void>`.
  - `hasPerm(me, perm, siteId?) -> boolean` ; `usePermission(perm, siteId?) -> boolean`.
  - `useCurrentSite() -> readonly [string | null, (id: string | null) => void]` (mémorisé dans `localStorage`, clé `gmao.currentSite`).
  - `useTheme() -> readonly [Theme, (theme: Theme) => void]`, `Theme = "light" | "dark" | "system"`, `applyStoredTheme()`.
  - Routeur : `routeTree`, `createAppRouter(queryClient)`, `appRoute` (zone connectée, parent des pages des lots suivants), routes `/login` et `/`.
  - `navItems` dans `Sidebar.tsx` : liste `{ to, labelKey, icon, permission? }` que les lots suivants complètent.
  - Aides de test : `meFixture`, `renderWithRouter(path, options?) -> { router, queryClient, user }`.

- [ ] **Step 1: Écrire les aides de test**

Ajouter à la fin de `frontend/src/test/setup.ts` (jsdom n'implémente pas ces API utilisées par Radix) :

```ts
class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= ResizeObserverStub as unknown as typeof ResizeObserver;
if (!Element.prototype.hasPointerCapture) Element.prototype.hasPointerCapture = () => false;
if (!Element.prototype.releasePointerCapture) Element.prototype.releasePointerCapture = () => {};
if (!Element.prototype.scrollIntoView) Element.prototype.scrollIntoView = () => {};
```

`frontend/src/test/fixtures.ts` :

```ts
import type { Me } from "@/lib/auth/session";

export const SITE_SFX = "0193a1b2-0000-7000-8000-000000000001";
export const SITE_SOU = "0193a1b2-0000-7000-8000-000000000002";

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
  permissions: {
    "*": ["core.add_site", "core.change_site", "core.delete_site", "core.view_site"],
  },
};

export const technicianFixture: Me = {
  ...meFixture,
  email: "technicien@demo.gmao",
  first_name: "Amine",
  last_name: "Mansour",
  full_name: "Amine Mansour",
  sites: [{ id: SITE_SFX, code: "SFX", name: "Usine de Sfax" }],
  roles: [{ code: "technician", name: "Technicien", site_id: SITE_SFX }],
  permissions: { [SITE_SFX]: ["core.view_site"] },
};
```

`frontend/src/test/render.tsx` :

```tsx
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRouter, RouterProvider } from "@tanstack/react-router";
import { render } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { routeTree } from "@/router";

export function renderWithRouter(path = "/", options: { queryClient?: QueryClient } = {}) {
  const queryClient =
    options.queryClient ??
    new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  const router = createRouter({
    routeTree,
    context: { queryClient },
    history: createMemoryHistory({ initialEntries: [path] }),
  });
  const user = userEvent.setup();
  render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return { router, queryClient, user };
}
```

- [ ] **Step 2: Écrire les tests (ils doivent échouer)**

`frontend/src/lib/auth/permissions.test.ts` :

```ts
import { describe, expect, it } from "vitest";
import { meFixture, SITE_SFX, SITE_SOU, technicianFixture } from "@/test/fixtures";
import { hasPerm } from "./permissions";

describe("hasPerm", () => {
  it("accorde une permission portant sur tous les sites", () => {
    expect(hasPerm(meFixture, "core.add_site", SITE_SOU)).toBe(true);
  });

  it("limite une permission au site concerné", () => {
    expect(hasPerm(technicianFixture, "core.view_site", SITE_SFX)).toBe(true);
    expect(hasPerm(technicianFixture, "core.view_site", SITE_SOU)).toBe(false);
  });

  it("sans site précisé, cherche la permission sur au moins un site", () => {
    expect(hasPerm(technicianFixture, "core.view_site")).toBe(true);
    expect(hasPerm(technicianFixture, "core.add_site")).toBe(false);
  });

  it("refuse tout sans profil et accorde tout à un super-administrateur", () => {
    expect(hasPerm(undefined, "core.view_site")).toBe(false);
    expect(hasPerm({ ...technicianFixture, is_superuser: true }, "core.add_site")).toBe(true);
  });
});
```

`frontend/src/features/auth/LoginPage.test.tsx` :

```tsx
import { screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

describe("page de connexion", () => {
  it("affiche les erreurs de validation en français", async () => {
    tokenStore.set(null);
    server.use(http.post("*/api/v1/auth/refresh/", () => HttpResponse.json({}, { status: 401 })));
    const { user } = renderWithRouter("/login");

    await user.click(await screen.findByRole("button", { name: "Se connecter" }));

    expect(await screen.findAllByText("Ce champ est obligatoire.")).toHaveLength(2);
  });

  it("signale des identifiants invalides", async () => {
    server.use(
      http.post("*/api/v1/auth/login/", () =>
        HttpResponse.json({ type: "authentication_error", detail: "x" }, { status: 401 }),
      ),
    );
    const { user } = renderWithRouter("/login");

    await user.type(await screen.findByLabelText("Adresse e-mail"), "admin@demo.gmao");
    await user.type(screen.getByLabelText("Mot de passe"), "mauvais");
    await user.click(screen.getByRole("button", { name: "Se connecter" }));

    expect(await screen.findByText("Identifiants invalides.")).toBeInTheDocument();
  });

  it("connecte l'utilisateur et ouvre l'accueil", async () => {
    server.use(
      http.post("*/api/v1/auth/login/", () =>
        HttpResponse.json({ access: "token", user: meFixture }),
      ),
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
    );
    const { user } = renderWithRouter("/login");

    await user.type(await screen.findByLabelText("Adresse e-mail"), "admin@demo.gmao");
    await user.type(screen.getByLabelText("Mot de passe"), "Demo-2026!");
    await user.click(screen.getByRole("button", { name: "Se connecter" }));

    expect(await screen.findByRole("heading", { name: "Bonjour Nadia" })).toBeInTheDocument();
    expect(tokenStore.get()).toBe("token");
  });

  it("renvoie vers la connexion quand il n'y a pas de session", async () => {
    tokenStore.set(null);
    server.use(http.post("*/api/v1/auth/refresh/", () => HttpResponse.json({}, { status: 401 })));

    const { router } = renderWithRouter("/");

    expect(await screen.findByRole("button", { name: "Se connecter" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/login");
  });
});
```

`frontend/src/features/home/HomePage.test.tsx` :

```tsx
import { screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

describe("accueil", () => {
  it("salue l'utilisateur et liste ses sites et ses rôles", async () => {
    tokenStore.set("token");
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)));

    renderWithRouter("/");

    expect(await screen.findByRole("heading", { name: "Bonjour Nadia" })).toBeInTheDocument();
    expect(screen.getByText("Usine de Sfax")).toBeInTheDocument();
    expect(screen.getByText("Administrateur — tous les sites")).toBeInTheDocument();
  });

  it("explique quoi faire quand aucun site n'est attribué", async () => {
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () =>
        HttpResponse.json({ ...meFixture, sites: [], roles: [], permissions: {} }),
      ),
    );

    renderWithRouter("/");

    expect(
      await screen.findByText("Aucun site ne vous est encore attribué. Contactez votre administrateur."),
    ).toBeInTheDocument();
  });
});
```

`frontend/src/components/layout/AppShell.test.tsx` :

```tsx
import { screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

describe("coquille de l'application", () => {
  it("affiche le nom de l'application et l'utilisateur connecté", async () => {
    tokenStore.set("token");
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)));

    renderWithRouter("/");

    expect(await screen.findByText("Nadia Ben Salah")).toBeInTheDocument();
    expect(screen.getAllByText("GMAO Project").length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: "Accueil" })).toBeInTheDocument();
  });

  it("déconnecte l'utilisateur depuis le menu", async () => {
    tokenStore.set("token");
    let loggedOut = false;
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.post("*/api/v1/auth/logout/", () => {
        loggedOut = true;
        return new HttpResponse(null, { status: 204 });
      }),
      http.post("*/api/v1/auth/refresh/", () => HttpResponse.json({}, { status: 401 })),
    );
    const { user, router } = renderWithRouter("/");

    await user.click(await screen.findByRole("button", { name: "Nadia Ben Salah" }));
    await user.click(await screen.findByRole("menuitem", { name: "Se déconnecter" }));

    expect(await screen.findByRole("button", { name: "Se connecter" })).toBeInTheDocument();
    expect(loggedOut).toBe(true);
    expect(tokenStore.get()).toBeNull();
    expect(router.state.location.pathname).toBe("/login");
  });
});
```

Run: `cd frontend; npm test; cd ..`
Expected : FAIL (`Cannot find module '@/router'`).

- [ ] **Step 3: Écrire la session et les droits**

`frontend/src/lib/auth/session.ts` :

```ts
import { queryOptions, useQuery, type QueryClient } from "@tanstack/react-query";
import { api, refreshAccessToken } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { tokenStore } from "./token-store";

export type Me = components["schemas"]["Me"];

export const meQuery = queryOptions({
  queryKey: ["me"] as const,
  queryFn: async (): Promise<Me> => {
    const { data, error } = await api.GET("/api/v1/me/");
    if (error || !data) throw error ?? new Error("Profil indisponible");
    return data;
  },
  staleTime: 5 * 60_000,
});

export function useMe() {
  return useQuery(meQuery);
}

/** Session valide (en rafraîchissant le jeton si besoin) ou null. */
export async function ensureSession(queryClient: QueryClient): Promise<Me | null> {
  if (!tokenStore.get() && !(await refreshAccessToken())) return null;
  try {
    return await queryClient.ensureQueryData(meQuery);
  } catch {
    return null;
  }
}

export type LoginResult =
  | { ok: true; me: Me }
  | { ok: false; reason: "invalid" | "throttled" | "error" };

export async function login(
  queryClient: QueryClient,
  email: string,
  password: string,
): Promise<LoginResult> {
  const { data, response } = await api.POST("/api/v1/auth/login/", { body: { email, password } });
  if (data) {
    tokenStore.set(data.access);
    queryClient.setQueryData(meQuery.queryKey, data.user);
    return { ok: true, me: data.user };
  }
  if (response.status === 429) return { ok: false, reason: "throttled" };
  if (response.status === 400 || response.status === 401) return { ok: false, reason: "invalid" };
  return { ok: false, reason: "error" };
}

export async function logout(queryClient: QueryClient): Promise<void> {
  await api.POST("/api/v1/auth/logout/");
  tokenStore.set(null);
  queryClient.clear();
}
```

`frontend/src/lib/auth/permissions.ts` :

```ts
import { useMe, type Me } from "./session";

/** Vrai si l'utilisateur détient `perm` sur `siteId` (ou sur au moins un site si `siteId` est absent). */
export function hasPerm(me: Me | undefined, perm: string, siteId?: string | null): boolean {
  if (!me) return false;
  if (me.is_superuser) return true;
  if ((me.permissions["*"] ?? []).includes(perm)) return true;
  if (siteId) return (me.permissions[siteId] ?? []).includes(perm);
  return Object.values(me.permissions).some((perms) => perms.includes(perm));
}

export function usePermission(perm: string, siteId?: string | null): boolean {
  const { data } = useMe();
  return hasPerm(data, perm, siteId);
}
```

- [ ] **Step 4: Écrire le site courant et le thème**

`frontend/src/lib/current-site.ts` :

```ts
import { useSyncExternalStore } from "react";

const KEY = "gmao.currentSite";
const listeners = new Set<() => void>();

function read(): string | null {
  try {
    return localStorage.getItem(KEY);
  } catch {
    return null;
  }
}

let current = read();

function setCurrentSite(id: string | null): void {
  current = id;
  try {
    if (id) localStorage.setItem(KEY, id);
    else localStorage.removeItem(KEY);
  } catch {
    // stockage indisponible (navigation privée) : on garde la valeur en mémoire
  }
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** Site choisi dans la barre du haut ; null = tous les sites. */
export function useCurrentSite() {
  const siteId = useSyncExternalStore(subscribe, () => current);
  return [siteId, setCurrentSite] as const;
}
```

`frontend/src/lib/theme.ts` :

```ts
import { useSyncExternalStore } from "react";

export type Theme = "light" | "dark" | "system";

const KEY = "gmao.theme";
const listeners = new Set<() => void>();

function read(): Theme {
  try {
    const value = localStorage.getItem(KEY);
    return value === "light" || value === "dark" ? value : "system";
  } catch {
    return "system";
  }
}

let current: Theme = read();

function prefersDark(): boolean {
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ?? false;
}

export function applyStoredTheme(theme: Theme = current): void {
  const dark = theme === "dark" || (theme === "system" && prefersDark());
  document.documentElement.classList.toggle("dark", dark);
}

function setTheme(theme: Theme): void {
  current = theme;
  try {
    localStorage.setItem(KEY, theme);
  } catch {
    // stockage indisponible : thème gardé pour la session
  }
  applyStoredTheme(theme);
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function useTheme() {
  const theme = useSyncExternalStore(subscribe, () => current);
  return [theme, setTheme] as const;
}
```

- [ ] **Step 5: Écrire le routeur et les pages**

`frontend/src/router.tsx` :

```tsx
import type { QueryClient } from "@tanstack/react-query";
import {
  createRootRouteWithContext,
  createRoute,
  createRouter,
  Outlet,
  redirect,
} from "@tanstack/react-router";
import { AppShell } from "@/components/layout/AppShell";
import { LoginPage } from "@/features/auth/LoginPage";
import { HomePage } from "@/features/home/HomePage";
import { ensureSession } from "@/lib/auth/session";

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

export const routeTree = rootRoute.addChildren([loginRoute, appRoute.addChildren([homeRoute])]);

export function createAppRouter(queryClient: QueryClient) {
  return createRouter({ routeTree, context: { queryClient }, defaultPreload: "intent" });
}

declare module "@tanstack/react-router" {
  interface Register {
    router: ReturnType<typeof createAppRouter>;
  }
}
```

`frontend/src/features/auth/LoginPage.tsx` :

```tsx
import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import { useRouter, useSearch } from "@tanstack/react-router";
import type { TFunction } from "i18next";
import { useMemo, useState } from "react";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { login } from "@/lib/auth/session";

const makeSchema = (t: TFunction) =>
  z.object({
    email: z.string().trim().min(1, t("validation.required")).email(t("validation.email")),
    password: z.string().min(1, t("validation.required")),
  });

type LoginValues = z.infer<ReturnType<typeof makeSchema>>;

export function LoginPage() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const router = useRouter();
  const search = useSearch({ from: "/login" });
  const [formError, setFormError] = useState<string | null>(null);
  const schema = useMemo(() => makeSchema(t), [t]);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginValues>({ resolver: zodResolver(schema), defaultValues: { email: "", password: "" } });

  async function onSubmit(values: LoginValues) {
    setFormError(null);
    const result = await login(queryClient, values.email, values.password);
    if (result.ok) {
      router.history.push(search.redirect ?? "/");
      return;
    }
    const messages = { invalid: "auth.invalid", throttled: "auth.throttled", error: "common.unexpectedError" };
    setFormError(t(messages[result.reason]));
  }

  return (
    <main className="flex min-h-svh items-center justify-center bg-muted/40 p-4">
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle className="text-2xl">{t("app.name")}</CardTitle>
          <CardDescription>{t("auth.subtitle")}</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit(onSubmit)} noValidate className="grid gap-4">
            <div className="grid gap-2">
              <Label htmlFor="email">{t("auth.email")}</Label>
              <Input
                id="email"
                type="email"
                autoComplete="username"
                aria-invalid={Boolean(errors.email)}
                {...register("email")}
              />
              {errors.email && <p className="text-sm text-destructive">{errors.email.message}</p>}
            </div>
            <div className="grid gap-2">
              <Label htmlFor="password">{t("auth.password")}</Label>
              <Input
                id="password"
                type="password"
                autoComplete="current-password"
                aria-invalid={Boolean(errors.password)}
                {...register("password")}
              />
              {errors.password && (
                <p className="text-sm text-destructive">{errors.password.message}</p>
              )}
            </div>
            {formError && (
              <p role="alert" className="text-sm text-destructive">
                {formError}
              </p>
            )}
            <Button type="submit" disabled={isSubmitting}>
              {isSubmitting ? t("auth.submitting") : t("auth.submit")}
            </Button>
          </form>
        </CardContent>
      </Card>
    </main>
  );
}
```

`frontend/src/features/home/HomePage.tsx` :

```tsx
import { useTranslation } from "react-i18next";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useMe } from "@/lib/auth/session";

export function HomePage() {
  const { t } = useTranslation();
  const { data: me } = useMe();
  if (!me) return null;

  const siteCode = (siteId: string | null) =>
    siteId ? (me.sites.find((site) => site.id === siteId)?.code ?? "?") : t("home.allSitesScope");

  return (
    <div className="grid gap-6">
      <h1 className="text-2xl font-semibold">
        {t("home.greeting", { name: me.first_name || me.full_name })}
      </h1>
      {me.sites.length === 0 ? (
        <p className="text-muted-foreground">{t("home.noSite")}</p>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>{t("home.yourSites")}</CardTitle>
            </CardHeader>
            <CardContent>
              <ul className="grid gap-1">
                {me.sites.map((site) => (
                  <li key={site.id}>
                    <span className="font-mono text-sm text-muted-foreground">{site.code}</span>{" "}
                    {site.name}
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>{t("home.yourRoles")}</CardTitle>
            </CardHeader>
            <CardContent>
              <ul className="grid gap-1">
                {me.roles.map((role) => (
                  <li key={`${role.code}-${role.site_id ?? "all"}`}>
                    {role.name} — {siteCode(role.site_id)}
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
```

- [ ] **Step 6: Écrire la coquille (barre latérale, barre du haut)**

`frontend/src/components/layout/Sidebar.tsx` :

```tsx
import { Link } from "@tanstack/react-router";
import { House, type LucideIcon } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useMe } from "@/lib/auth/session";
import { hasPerm } from "@/lib/auth/permissions";

export type NavItem = {
  to: "/";
  labelKey: string;
  icon: LucideIcon;
  permission?: string;
  section?: "main" | "administration";
};

/** Entrées de la barre latérale ; chaque lot ajoute les siennes. */
export const navItems: NavItem[] = [{ to: "/", labelKey: "nav.home", icon: House, section: "main" }];

export function Sidebar() {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const visible = navItems.filter((item) => !item.permission || hasPerm(me, item.permission));
  const admin = visible.filter((item) => item.section === "administration");

  const renderItem = (item: NavItem) => (
    <Link
      key={item.to}
      to={item.to}
      className="flex items-center gap-2 rounded-md px-3 py-2 text-sm hover:bg-accent"
      activeProps={{ className: "bg-accent font-medium" }}
      activeOptions={{ exact: item.to === "/" }}
    >
      <item.icon className="size-4" aria-hidden />
      {t(item.labelKey)}
    </Link>
  );

  return (
    <nav className="flex w-60 shrink-0 flex-col gap-1 border-r bg-background p-3" aria-label="Navigation">
      {visible.filter((item) => item.section !== "administration").map(renderItem)}
      {admin.length > 0 && (
        <>
          <p className="mt-4 px-3 text-xs font-semibold uppercase text-muted-foreground">
            {t("nav.administration")}
          </p>
          {admin.map(renderItem)}
        </>
      )}
    </nav>
  );
}
```

`frontend/src/components/layout/Topbar.tsx` :

```tsx
import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { logout, useMe } from "@/lib/auth/session";
import { useCurrentSite } from "@/lib/current-site";
import { useTheme, type Theme } from "@/lib/theme";

const ALL = "__all__";

export function Topbar() {
  const { t } = useTranslation();
  const { data: me } = useMe();
  const queryClient = useQueryClient();
  const router = useRouter();
  const [siteId, setSiteId] = useCurrentSite();
  const [theme, setTheme] = useTheme();
  if (!me) return null;

  const knownSite = me.sites.some((site) => site.id === siteId) ? siteId : null;

  async function handleLogout() {
    await logout(queryClient);
    await router.navigate({ to: "/login", search: {} });
  }

  return (
    <header className="flex h-14 items-center gap-4 border-b bg-background px-4">
      <span className="font-semibold">{t("app.name")}</span>
      <Select value={knownSite ?? ALL} onValueChange={(value) => setSiteId(value === ALL ? null : value)}>
        <SelectTrigger className="w-56" aria-label={t("shell.site")}>
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value={ALL}>{t("shell.allSites")}</SelectItem>
          {me.sites.map((site) => (
            <SelectItem key={site.id} value={site.id}>
              {site.code} — {site.name}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      <div className="ml-auto">
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost">{me.full_name}</Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-56">
            <DropdownMenuLabel className="font-normal text-muted-foreground">{me.email}</DropdownMenuLabel>
            <DropdownMenuSeparator />
            <DropdownMenuLabel>{t("shell.theme")}</DropdownMenuLabel>
            <DropdownMenuRadioGroup value={theme} onValueChange={(value) => setTheme(value as Theme)}>
              <DropdownMenuRadioItem value="light">{t("shell.themeLight")}</DropdownMenuRadioItem>
              <DropdownMenuRadioItem value="dark">{t("shell.themeDark")}</DropdownMenuRadioItem>
              <DropdownMenuRadioItem value="system">{t("shell.themeSystem")}</DropdownMenuRadioItem>
            </DropdownMenuRadioGroup>
            <DropdownMenuSeparator />
            <DropdownMenuItem onSelect={() => void handleLogout()}>{t("auth.logout")}</DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  );
}
```

`frontend/src/components/layout/AppShell.tsx` :

```tsx
import { Outlet } from "@tanstack/react-router";
import { Sidebar } from "./Sidebar";
import { Topbar } from "./Topbar";

export function AppShell() {
  return (
    <div className="flex min-h-svh flex-col">
      <Topbar />
      <div className="flex flex-1">
        <Sidebar />
        <main className="flex-1 overflow-x-auto p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
```

Remplacer `frontend/src/main.tsx` :

```tsx
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { Toaster } from "@/components/ui/sonner";
import "@/index.css";
import "@/lib/i18n";
import { applyStoredTheme } from "@/lib/theme";
import { createAppRouter } from "@/router";

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
});
const router = createAppRouter(queryClient);
applyStoredTheme();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
      <Toaster richColors />
    </QueryClientProvider>
  </StrictMode>,
);
```

- [ ] **Step 7: Lancer les tests, le typage, le lint et le format**

```powershell
cd frontend
npm test
npm run typecheck
npm run lint
npm run format
npm run format:check
cd ..
```

Expected : tous les tests passent (client API, erreurs, droits, connexion, accueil, coquille) ; aucune erreur de typage ni de lint.

- [ ] **Step 8: Commit**

```powershell
git add frontend
git commit -m "feat(frontend): connexion, session, droits, coquille de l'application et accueil"
```

### Task 9: Administration des sites (frontend)

**Files:**
- Create: `frontend/src/features/sites/api.ts`, `frontend/src/features/sites/schema.ts`, `frontend/src/features/sites/SiteFormDialog.tsx`, `frontend/src/features/sites/SitesPage.tsx`
- Modify: `frontend/src/router.tsx`, `frontend/src/components/layout/Sidebar.tsx`, `frontend/src/locales/fr/common.json`, `frontend/src/locales/en/common.json`
- Test: `frontend/src/features/sites/SitesPage.test.tsx`, `frontend/src/features/sites/schema.test.ts`

**Interfaces:**
- Consumes: `api`, `applyFieldErrors`, `isApiError` (tâche 7) ; `appRoute`, `meQuery`, `hasPerm`, `usePermission`, `renderWithRouter`, `meFixture`, `technicianFixture`, `SITE_SFX` (tâche 8) ; `/api/v1/sites/` (tâche 5).
- Produces:
  - `type Site`, `type SiteInput`, `useSites({ page, search })`, `useSaveSite()`, `useDeleteSite()`, `sitesKeys`.
  - `makeSiteSchema(t)`, `type SiteFormValues`, `toSiteInput(values) -> SiteInput`, `toFormValues(site?) -> SiteFormValues`.
  - Route `/admin/sites` (réservée à `core.change_site`), entrée « Sites » dans la section Administration de la barre latérale.

- [ ] **Step 1: Compléter les textes**

Dans `frontend/src/locales/fr/common.json`, ajouter dans `"common"` : `"search": "Rechercher", "previous": "Page précédente", "next": "Page suivante", "total": "{{count}} au total"`.
Dans `frontend/src/locales/en/common.json`, ajouter dans `"common"` : `"search": "Search", "previous": "Previous page", "next": "Next page", "total": "{{count}} in total"`.

- [ ] **Step 2: Écrire les tests (ils doivent échouer)**

`frontend/src/features/sites/schema.test.ts` :

```ts
import { describe, expect, it } from "vitest";
import i18n from "@/lib/i18n";
import { makeSiteSchema, toFormValues, toSiteInput } from "./schema";

const schema = makeSiteSchema(i18n.t);

describe("formulaire de site", () => {
  it("accepte un site minimal et met le code en majuscules", () => {
    const values = schema.parse({ ...toFormValues(), code: "sfx", name: "Usine de Sfax" });
    expect(toSiteInput(values)).toMatchObject({ code: "SFX", latitude: null, longitude: null });
  });

  it("refuse une latitude hors limites", () => {
    const result = schema.safeParse({ ...toFormValues(), code: "A", name: "A", latitude: "120" });
    expect(result.success).toBe(false);
  });

  it("refuse un code avec des caractères interdits", () => {
    const result = schema.safeParse({ ...toFormValues(), code: "A B", name: "A" });
    expect(result.success).toBe(false);
  });
});
```

`frontend/src/features/sites/SitesPage.test.tsx` :

```tsx
import { screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, SITE_SFX, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import type { Site } from "./api";

const sfx: Site = {
  id: SITE_SFX,
  code: "SFX",
  name: "Usine de Sfax",
  address: "",
  country: "TN",
  latitude: "34.740600",
  longitude: "10.760300",
  timezone: "Africa/Tunis",
  is_active: true,
  created_at: "2026-11-07T08:00:00Z",
  updated_at: "2026-11-07T08:00:00Z",
};

const page = (results: Site[]) => ({ count: results.length, next: null, previous: null, results });

describe("administration des sites", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)));
  });

  it("liste les sites renvoyés par l'API", async () => {
    server.use(http.get("*/api/v1/sites/", () => HttpResponse.json(page([sfx]))));

    renderWithRouter("/admin/sites");

    expect(await screen.findByText("Usine de Sfax")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Nouveau site" })).toBeInTheDocument();
  });

  it("valide le formulaire avant l'envoi", async () => {
    server.use(http.get("*/api/v1/sites/", () => HttpResponse.json(page([]))));
    const { user } = renderWithRouter("/admin/sites");

    await user.click(await screen.findByRole("button", { name: "Nouveau site" }));
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    expect(await screen.findAllByText("Ce champ est obligatoire.")).toHaveLength(2);
  });

  it("affiche sous le champ l'erreur renvoyée par l'API", async () => {
    server.use(
      http.get("*/api/v1/sites/", () => HttpResponse.json(page([sfx]))),
      http.post("*/api/v1/sites/", () =>
        HttpResponse.json(
          {
            type: "validation_error",
            code: "invalid",
            detail: "Les données envoyées sont invalides.",
            errors: { code: ["Un site avec ce code existe déjà."] },
          },
          { status: 400 },
        ),
      ),
    );
    const { user } = renderWithRouter("/admin/sites");

    await user.click(await screen.findByRole("button", { name: "Nouveau site" }));
    await user.type(screen.getByLabelText("Code"), "SFX");
    await user.type(screen.getByLabelText("Nom"), "Doublon");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    expect(await screen.findByText("Un site avec ce code existe déjà.")).toBeInTheDocument();
  });

  it("renvoie vers l'accueil un utilisateur sans droit d'administration", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(technicianFixture)));

    const { router } = renderWithRouter("/admin/sites");

    expect(await screen.findByRole("heading", { name: "Bonjour Amine" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/");
  });
});
```

Run: `cd frontend; npm test; cd ..`
Expected : FAIL (`Cannot find module './schema'`).

- [ ] **Step 3: Écrire l'accès aux données et le schéma du formulaire**

`frontend/src/features/sites/api.ts` :

```ts
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type Site = components["schemas"]["Site"];
export type SiteInput = components["schemas"]["SiteRequest"];
export type SiteListParams = { page: number; search: string };

export const sitesKeys = {
  all: ["sites"] as const,
  list: (params: SiteListParams) => ["sites", "list", params] as const,
};

export function useSites(params: SiteListParams) {
  return useQuery({
    queryKey: sitesKeys.list(params),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/sites/", {
        params: { query: { page: params.page, search: params.search || undefined } },
      });
      if (error || !data) throw error ?? new Error("Sites indisponibles");
      return data;
    },
    placeholderData: keepPreviousData,
  });
}

export function useSaveSite() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, values }: { id?: string; values: SiteInput }) => {
      const result = id
        ? await api.PATCH("/api/v1/sites/{id}/", { params: { path: { id } }, body: values })
        : await api.POST("/api/v1/sites/", { body: values });
      if (result.error || !result.data) throw result.error ?? new Error("Enregistrement impossible");
      return result.data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: sitesKeys.all }),
  });
}

export function useDeleteSite() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await api.DELETE("/api/v1/sites/{id}/", { params: { path: { id } } });
      if (error) throw error;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: sitesKeys.all }),
  });
}
```

`frontend/src/features/sites/schema.ts` :

```ts
import type { TFunction } from "i18next";
import { z } from "zod";
import type { Site, SiteInput } from "./api";

const inRange = (min: number, max: number) => (value: string) => {
  if (value.trim() === "") return true;
  const number = Number(value);
  return !Number.isNaN(number) && number >= min && number <= max;
};

export function makeSiteSchema(t: TFunction) {
  return z.object({
    code: z
      .string()
      .trim()
      .min(1, t("validation.required"))
      .max(30, t("validation.maxLength", { max: 30 }))
      .regex(/^[A-Za-z0-9][A-Za-z0-9_-]*$/, t("validation.siteCode")),
    name: z
      .string()
      .trim()
      .min(1, t("validation.required"))
      .max(200, t("validation.maxLength", { max: 200 })),
    address: z.string(),
    country: z.string().trim().regex(/^[A-Za-z]{2}$/, t("validation.countryCode")),
    timezone: z.string().trim().min(1, t("validation.required")),
    latitude: z.string().refine(inRange(-90, 90), { message: t("validation.latitude") }),
    longitude: z.string().refine(inRange(-180, 180), { message: t("validation.longitude") }),
    is_active: z.boolean(),
  });
}

export type SiteFormValues = z.infer<ReturnType<typeof makeSiteSchema>>;

export function toFormValues(site?: Site): SiteFormValues {
  return {
    code: site?.code ?? "",
    name: site?.name ?? "",
    address: site?.address ?? "",
    country: site?.country ?? "TN",
    timezone: site?.timezone ?? "Africa/Tunis",
    latitude: site?.latitude ?? "",
    longitude: site?.longitude ?? "",
    is_active: site?.is_active ?? true,
  };
}

export function toSiteInput(values: SiteFormValues): SiteInput {
  return {
    ...values,
    code: values.code.toUpperCase(),
    country: values.country.toUpperCase(),
    latitude: values.latitude.trim() === "" ? null : values.latitude.trim(),
    longitude: values.longitude.trim() === "" ? null : values.longitude.trim(),
  };
}
```

- [ ] **Step 4: Écrire le formulaire et la page**

`frontend/src/features/sites/SiteFormDialog.tsx` :

```tsx
import { zodResolver } from "@hookform/resolvers/zod";
import { useMemo, useState, type ReactNode } from "react";
import { Controller, useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { applyFieldErrors } from "@/lib/api/errors";
import { useSaveSite, type Site } from "./api";
import { makeSiteSchema, toFormValues, toSiteInput, type SiteFormValues } from "./schema";

type Props = { open: boolean; onOpenChange: (open: boolean) => void; site?: Site };

function Field({ id, label, error, children }: { id: string; label: string; error?: string; children: ReactNode }) {
  return (
    <div className="grid gap-2">
      <Label htmlFor={id}>{label}</Label>
      {children}
      {error && <p className="text-sm text-destructive">{error}</p>}
    </div>
  );
}

export function SiteFormDialog({ open, onOpenChange, site }: Props) {
  const { t } = useTranslation();
  const schema = useMemo(() => makeSiteSchema(t), [t]);
  const defaults = useMemo(() => toFormValues(site), [site]);
  const form = useForm<SiteFormValues>({ resolver: zodResolver(schema), values: defaults });
  const save = useSaveSite();
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    control,
    formState: { errors, isSubmitting },
  } = form;

  async function onSubmit(values: SiteFormValues) {
    setFormError(null);
    try {
      await save.mutateAsync({ id: site?.id, values: toSiteInput(values) });
      toast.success(t("sites.saved"));
      onOpenChange(false);
    } catch (error) {
      setFormError(applyFieldErrors(error, form.setError));
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{site ? t("sites.editTitle") : t("sites.createTitle")}</DialogTitle>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(onSubmit)} noValidate className="grid gap-4">
          <div className="grid grid-cols-2 gap-4">
            <Field id="site-code" label={t("sites.code")} error={errors.code?.message}>
              <Input id="site-code" {...register("code")} />
            </Field>
            <Field id="site-country" label={t("sites.country")} error={errors.country?.message}>
              <Input id="site-country" maxLength={2} {...register("country")} />
            </Field>
          </div>
          <Field id="site-name" label={t("sites.name")} error={errors.name?.message}>
            <Input id="site-name" {...register("name")} />
          </Field>
          <Field id="site-address" label={t("sites.address")} error={errors.address?.message}>
            <Input id="site-address" {...register("address")} />
          </Field>
          <Field id="site-timezone" label={t("sites.timezone")} error={errors.timezone?.message}>
            <Input id="site-timezone" {...register("timezone")} />
          </Field>
          <div className="grid grid-cols-2 gap-4">
            <Field id="site-latitude" label={t("sites.latitude")} error={errors.latitude?.message}>
              <Input id="site-latitude" inputMode="decimal" {...register("latitude")} />
            </Field>
            <Field id="site-longitude" label={t("sites.longitude")} error={errors.longitude?.message}>
              <Input id="site-longitude" inputMode="decimal" {...register("longitude")} />
            </Field>
          </div>
          <div className="flex items-center gap-2">
            <Controller
              control={control}
              name="is_active"
              render={({ field }) => (
                <Checkbox
                  id="site-active"
                  checked={field.value}
                  onCheckedChange={(checked) => field.onChange(checked === true)}
                />
              )}
            />
            <Label htmlFor="site-active">{t("sites.active")}</Label>
          </div>
          {formError && (
            <p role="alert" className="text-sm text-destructive">
              {formError}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={isSubmitting}>
              {t("common.save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
```

`frontend/src/features/sites/SitesPage.tsx` :

```tsx
import { flexRender, getCoreRowModel, useReactTable, type ColumnDef } from "@tanstack/react-table";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { isApiError } from "@/lib/api/errors";
import { usePermission } from "@/lib/auth/permissions";
import { useDeleteSite, useSites, type Site } from "./api";
import { SiteFormDialog } from "./SiteFormDialog";

export function SitesPage() {
  const { t } = useTranslation();
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [dialog, setDialog] = useState<{ open: boolean; site?: Site }>({ open: false });
  const { data, isPending } = useSites({ page, search });
  const deleteSite = useDeleteSite();
  const canCreate = usePermission("core.add_site");
  const canEdit = usePermission("core.change_site");
  const canDelete = usePermission("core.delete_site");

  async function handleDelete(site: Site) {
    if (!window.confirm(t("sites.deleteConfirm", { code: site.code }))) return;
    try {
      await deleteSite.mutateAsync(site.id);
      toast.success(t("sites.deleted"));
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  const columns: ColumnDef<Site>[] = [
    {
      accessorKey: "code",
      header: t("sites.code"),
      cell: (info) => <span className="font-mono">{info.getValue<string>()}</span>,
    },
    { accessorKey: "name", header: t("sites.name") },
    { accessorKey: "country", header: t("sites.country") },
    {
      accessorKey: "is_active",
      header: t("sites.active"),
      cell: (info) => (
        <Badge variant={info.getValue<boolean>() ? "default" : "secondary"}>
          {info.getValue<boolean>() ? t("common.yes") : t("common.no")}
        </Badge>
      ),
    },
    {
      id: "actions",
      header: "",
      cell: ({ row }) => (
        <div className="flex justify-end gap-2">
          {canEdit && (
            <Button size="sm" variant="outline" onClick={() => setDialog({ open: true, site: row.original })}>
              {t("common.edit")}
            </Button>
          )}
          {canDelete && (
            <Button size="sm" variant="ghost" onClick={() => void handleDelete(row.original)}>
              {t("common.delete")}
            </Button>
          )}
        </div>
      ),
    },
  ];

  const table = useReactTable({
    data: data?.results ?? [],
    columns,
    getCoreRowModel: getCoreRowModel(),
    manualPagination: true,
    rowCount: data?.count ?? 0,
  });

  return (
    <div className="grid gap-4">
      <div className="flex items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">{t("sites.title")}</h1>
        {canCreate && <Button onClick={() => setDialog({ open: true })}>{t("sites.new")}</Button>}
      </div>
      <Input
        type="search"
        aria-label={t("common.search")}
        placeholder={`${t("common.search")}…`}
        value={search}
        onChange={(event) => {
          setSearch(event.target.value);
          setPage(1);
        }}
        className="max-w-sm"
      />
      <div className="rounded-md border">
        <Table>
          <TableHeader>
            {table.getHeaderGroups().map((group) => (
              <TableRow key={group.id}>
                {group.headers.map((header) => (
                  <TableHead key={header.id}>
                    {flexRender(header.column.columnDef.header, header.getContext())}
                  </TableHead>
                ))}
              </TableRow>
            ))}
          </TableHeader>
          <TableBody>
            {table.getRowModel().rows.length === 0 ? (
              <TableRow>
                <TableCell colSpan={columns.length} className="h-24 text-center text-muted-foreground">
                  {isPending ? t("common.loading") : t("sites.empty")}
                </TableCell>
              </TableRow>
            ) : (
              table.getRowModel().rows.map((row) => (
                <TableRow key={row.id}>
                  {row.getVisibleCells().map((cell) => (
                    <TableCell key={cell.id}>{flexRender(cell.column.columnDef.cell, cell.getContext())}</TableCell>
                  ))}
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </div>
      <div className="flex items-center justify-end gap-2 text-sm text-muted-foreground">
        <span>{t("common.total", { count: data?.count ?? 0 })}</span>
        <Button
          size="sm"
          variant="outline"
          aria-label={t("common.previous")}
          disabled={!data?.previous}
          onClick={() => setPage((current) => current - 1)}
        >
          ‹
        </Button>
        <Button
          size="sm"
          variant="outline"
          aria-label={t("common.next")}
          disabled={!data?.next}
          onClick={() => setPage((current) => current + 1)}
        >
          ›
        </Button>
      </div>
      <SiteFormDialog
        open={dialog.open}
        site={dialog.site}
        onOpenChange={(open) => setDialog((current) => ({ ...current, open }))}
      />
    </div>
  );
}
```

- [ ] **Step 5: Déclarer la route et l'entrée de menu**

Dans `frontend/src/router.tsx` :
1. Ajouter les imports `import { SitesPage } from "@/features/sites/SitesPage";`, `import { hasPerm } from "@/lib/auth/permissions";` et remplacer `import { ensureSession } from "@/lib/auth/session";` par `import { ensureSession, meQuery } from "@/lib/auth/session";`.
2. Après `homeRoute`, ajouter :

```tsx
const sitesRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/admin/sites",
  beforeLoad: async ({ context }) => {
    const me = await context.queryClient.ensureQueryData(meQuery);
    if (!hasPerm(me, "core.change_site")) throw redirect({ to: "/" });
  },
  component: SitesPage,
});
```

3. Remplacer la ligne `routeTree` par :

```tsx
export const routeTree = rootRoute.addChildren([
  loginRoute,
  appRoute.addChildren([homeRoute, sitesRoute]),
]);
```

Dans `frontend/src/components/layout/Sidebar.tsx` :
1. Remplacer l'import des icônes par `import { Building2, House, type LucideIcon } from "lucide-react";`.
2. Remplacer `to: "/";` dans le type `NavItem` par `to: "/" | "/admin/sites";`.
3. Remplacer la déclaration de `navItems` par :

```tsx
export const navItems: NavItem[] = [
  { to: "/", labelKey: "nav.home", icon: House, section: "main" },
  {
    to: "/admin/sites",
    labelKey: "nav.sites",
    icon: Building2,
    permission: "core.change_site",
    section: "administration",
  },
];
```

- [ ] **Step 6: Lancer les tests, le typage, le lint et le format**

```powershell
cd frontend
npm test
npm run typecheck
npm run lint
npm run format
npm run format:check
cd ..
```

Expected : tous les tests passent (dont 3 tests du schéma et 4 tests de la page Sites) ; aucune erreur.

- [ ] **Step 7: Commit**

```powershell
git add frontend
git commit -m "feat(frontend): administration des sites (liste, création, modification, suppression)"
```

---

### Task 10: Frontend dans Docker Compose, README et vérification de bout en bout

**Files:**
- Create: `infra/docker/frontend.Dockerfile`, `infra/docker/nginx.conf`, `README.md`
- Modify: `docker-compose.yml`, `docker-compose.override.yml`, `frontend/vite.config.ts`

**Interfaces:**
- Consumes: tout ce qui précède.
- Produces: `docker compose up -d --build` démarre les 7 services de développement (db, redis, backend, worker, beat, mailpit, frontend Vite sur http://localhost:5173) ; `docker compose -f docker-compose.yml up -d --build` démarre la variante proche de la production (frontend Nginx sur http://localhost, backend Gunicorn).

- [ ] **Step 1: Écrire l'image du frontend et la configuration Nginx**

`infra/docker/frontend.Dockerfile` :

```dockerfile
FROM node:24-alpine AS deps
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

FROM deps AS dev
COPY frontend/ ./
EXPOSE 5173
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]

FROM deps AS build
COPY frontend/ ./
RUN npm run build

FROM nginx:1.27-alpine AS prod
COPY infra/docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
```

`infra/docker/nginx.conf` :

```nginx
server {
  listen 80;
  server_name _;
  root /usr/share/nginx/html;
  client_max_body_size 25m;

  add_header X-Content-Type-Options "nosniff" always;
  add_header Referrer-Policy "strict-origin-when-cross-origin" always;
  add_header X-Frame-Options "DENY" always;

  location ~ ^/(api|admin|static)/ {
    proxy_pass http://backend:8000;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
  }

  location / {
    try_files $uri $uri/ /index.html;
  }
}
```

- [ ] **Step 2: Ajouter le frontend au Compose**

Dans `docker-compose.yml`, ajouter sous `services:` :

```yaml
  frontend:
    build:
      context: .
      dockerfile: infra/docker/frontend.Dockerfile
      target: prod
    ports:
      - "80:80"
    depends_on:
      backend:
        condition: service_healthy
```

Dans `docker-compose.override.yml`, ajouter sous `services:` :

```yaml
  frontend:
    build:
      target: dev
    environment:
      VITE_API_PROXY: http://backend:8000
      VITE_USE_POLLING: "true"
    volumes:
      - ./frontend:/app
      - frontend_node_modules:/app/node_modules
    ports: !override
      - "5173:5173"
```

et, à la fin du fichier :

```yaml
volumes:
  frontend_node_modules:
```

Dans `frontend/vite.config.ts`, dans `server`, ajouter (les montages Windows → conteneur ne propagent pas les événements de fichiers) :

```ts
    watch: process.env.VITE_USE_POLLING ? { usePolling: true, interval: 300 } : undefined,
```

- [ ] **Step 3: Écrire le README**

`README.md` :

````markdown
# GMAO Project

GMAO / EAM web pour PME et ETI industrielles multi-sites : machines et composants, pièces de rechange, fournisseurs, personnel, demandes d'intervention, ordres de travail, préventif, fiabilité et KPI. Interface en français (anglais prévu), devise TND, fuseau `Africa/Tunis`.

- Spécification de référence : [docs/SPEC.md](docs/SPEC.md)
- Conception : [docs/conception/](docs/conception/00-synthese.md)
- Plans d'implémentation : [docs/superpowers/plans/](docs/superpowers/plans/)

## Démarrer (développement)

Prérequis : Docker Desktop démarré, Git. Node.js 20.19+ seulement pour lancer les tests du frontend hors Docker.

```powershell
Copy-Item .env.example .env
docker compose up -d --build
```

| Service | Adresse |
|---|---|
| Application (Vite) | http://localhost:5173 |
| API et documentation | http://localhost:8000/api/docs/ |
| Administration technique Django | http://localhost:8000/admin/ |
| E-mails de développement (Mailpit) | http://localhost:8025 |

Au premier démarrage, le backend applique les migrations et crée le jeu de démonstration (`SEED_DEMO=true`).

## Comptes de démonstration

Mot de passe commun : valeur de `DEMO_PASSWORD` dans `.env` (`Demo-2026!` par défaut).

| Compte | Rôle | Périmètre |
|---|---|---|
| admin@demo.gmao | Administrateur | Tous les sites |
| responsable@demo.gmao | Responsable maintenance | Tous les sites |
| methodes@demo.gmao | Méthodes / Planificateur | Tous les sites |
| chef.equipe@demo.gmao | Chef d'équipe | Sfax |
| technicien@demo.gmao | Technicien | Sfax |
| magasinier@demo.gmao | Magasinier | Sfax |
| acheteur@demo.gmao | Acheteur | Tous les sites |
| rh@demo.gmao | RH | Tous les sites |
| demandeur@demo.gmao | Demandeur | Sfax |
| direction@demo.gmao | Direction (lecture seule) | Tous les sites |

## Tests et qualité

```powershell
# Backend (dans le conteneur)
docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest
docker compose run --rm -e RUN_MIGRATIONS=0 backend ruff check .

# Frontend
cd frontend
npm ci
npm test
npm run lint
npm run typecheck
```

Après une modification de l'API, régénérer le schéma et les types du frontend :

```powershell
docker compose run --rm -e RUN_MIGRATIONS=0 backend python manage.py spectacular --file schema.yml --validate --fail-on-warn
cd frontend; npm run api:types
```

## Variante proche de la production

```powershell
docker compose -f docker-compose.yml up -d --build
```

Application sur http://localhost (Nginx sert le build et relaie `/api`, `/admin`, `/static` vers Gunicorn). En production réelle : `DJANGO_SETTINGS_MODULE=config.settings.prod`, `DJANGO_DEBUG=false`, `REFRESH_COOKIE_SECURE=true`, HTTPS devant Nginx et des secrets propres dans `.env`.

## Architecture

- `backend/` : Django 5.2 + DRF. Paquet technique `common` (modèles de base UUID v7, suppression logique, format d'erreur, pagination) ; app `core` (organisation, sites, utilisateurs, 10 rôles système, droits par site, authentification JWT avec refresh en cookie `httpOnly`). La logique métier vit dans des services ; chaque ressource hérite de `SiteScopedViewSet`, qui applique les droits et le cloisonnement par site côté API.
- `frontend/` : React + TypeScript + Vite, Tailwind CSS + shadcn/ui, TanStack Router, Query et Table, React Hook Form + Zod, i18next. Types de l'API générés depuis `backend/schema.yml`.
- `infra/` : images Docker et configuration Nginx. Services : db (PostgreSQL 16), redis, backend, worker et beat (Celery), frontend, mailpit (dev).
````

- [ ] **Step 4: Démarrer toute la pile et vérifier**

```powershell
docker compose up -d --build
docker compose ps
Invoke-WebRequest http://localhost:5173 -UseBasicParsing | Select-Object StatusCode
$login = Invoke-RestMethod -Method Post -Uri http://localhost:5173/api/v1/auth/login/ -ContentType "application/json" -Body '{"email":"admin@demo.gmao","password":"Demo-2026!"}'
$login.user.roles
```

Expected : 7 services démarrés (`backend` en `healthy`) ; la page répond `200` ; la connexion via le relais Vite renvoie le rôle `admin`.

Vérification manuelle dans le navigateur (http://localhost:5173) :
1. `admin@demo.gmao` : connexion, accueil « Bonjour Nadia », menu Administration › Sites, créer le site `MON` puis le modifier, essayer de recréer `MON` (erreur sous le champ Code), le supprimer.
2. `technicien@demo.gmao` : pas de menu Administration ; l'adresse http://localhost:5173/admin/sites renvoie à l'accueil ; seul le site Sfax est proposé dans le sélecteur.
3. Recharger la page : la session est conservée (refresh par cookie) ; « Se déconnecter » ramène à la connexion et un rechargement ne reconnecte pas.
4. Changer le thème (clair, sombre) depuis le menu utilisateur.

- [ ] **Step 5: Vérifier la variante proche de la production**

```powershell
docker compose down
docker compose -f docker-compose.yml up -d --build
Invoke-WebRequest http://localhost -UseBasicParsing | Select-Object StatusCode
Invoke-RestMethod http://localhost/api/health/
docker compose -f docker-compose.yml down
docker compose up -d
```

Expected : `200` sur http://localhost ; santé `status: ok` à travers Nginx ; retour au mode développement.

- [ ] **Step 6: Lancer toutes les vérifications une dernière fois**

```powershell
docker compose run --rm -e RUN_MIGRATIONS=0 backend pytest
docker compose run --rm -e RUN_MIGRATIONS=0 backend ruff check .
docker compose run --rm -e RUN_MIGRATIONS=0 backend python manage.py makemigrations --check --dry-run
cd frontend
npm test
npm run lint
npm run typecheck
npm run build
cd ..
```

Expected : tout passe ; `npm run build` produit `frontend/dist`.

- [ ] **Step 7: Commit**

```powershell
git add infra docker-compose.yml docker-compose.override.yml frontend/vite.config.ts README.md
git commit -m "feat: frontend dans Docker Compose (Vite en dev, Nginx en prod) et README"
```

---

## Reste à faire après ce lot (lots 2 à 7 de la phase 1)

Voir [00-synthese § 5.2](../../conception/00-synthese.md#52-lots-de-la-phase-1). Chaque lot aura son propre plan détaillé : socle transverse (lot 2), emplacements et machines (lot 3), pièces (lot 4), personnel (lot 5), DI et OT (lot 6), tableau de bord, seed complet de la phase 1 et README final (lot 7).
