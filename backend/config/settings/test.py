from .base import *  # noqa: F403

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
# Pas de collectstatic en test : évite l’avertissement « No directory at staticfiles ».
WHITENOISE_AUTOREFRESH = True
REFRESH_COOKIE = {**REFRESH_COOKIE, "secure": False}  # noqa: F405

# Fichiers des tests hors du volume `media` de la pile.
import tempfile  # noqa: E402

MEDIA_ROOT = Path(tempfile.gettempdir()) / "gmao-test-media"  # noqa: F405
