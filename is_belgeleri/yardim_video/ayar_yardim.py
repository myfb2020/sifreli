"""Yardım videosu çekimi için ayrı veritabanı + ayrı medya (gerçek / geliştirme verisine dokunmaz).
Kullanım: YARDIM_KLASORU=/bir/klasor PYTHONPATH=is_belgeleri/yardim_video python manage.py … --settings ayar_yardim"""
import os
from pathlib import Path
from fabrika.settings import *  # noqa
_K = Path(os.environ["YARDIM_KLASORU"])
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": _K / "db.sqlite3"}}
MEDIA_ROOT = _K / "medya"
