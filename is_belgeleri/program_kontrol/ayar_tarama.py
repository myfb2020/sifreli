from fabrika.settings import *
from pathlib import Path
import os
MEDIA_ROOT = Path("/tmp/claude-0/s/390887117506/scratchpad/tarama/medya")
DATABASES["default"]["NAME"] = "/tmp/claude-0/s/390887117506/scratchpad/tarama/" + os.environ.get("TARAMA_DB", "db.sqlite3")
ALLOWED_HOSTS = ["*"]
DEBUG = False
SECURE_SSL_REDIRECT = False
