"""Yardım sayfasını sunucudaki gibi (DEBUG kapalı, WhiteNoise, parça parça video) denemek için."""
import os
os.environ["DJANGO_DEBUG"] = "0"; os.environ.setdefault("DJANGO_SECRET_KEY", "deneme-" * 10); os.environ.setdefault("DJANGO_ALLOWED_HOSTS", "127.0.0.1")
from ayar_yardim import *  # noqa
SECURE_SSL_REDIRECT = SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = False
STATIC_ROOT = Path(os.environ["YARDIM_KLASORU"]) / "statik"
