from datetime import timedelta
from pathlib import Path

import decouple

# Same env-file rule as production.py and staging.py, pointed at .env.development:
# read the file when present, otherwise OS environment only (RepositoryEmpty) --
# never decouple's default search path. Must run before `from .base import *` so
# base.py's config() reads the right source.
#
# The absent-file branch is not hypothetical: §10 keeps every .env out of git
# ("not even examples"), so CI has no .env.development and supplies SECRET_KEY and
# the DB_* values as process environment instead. Without the guard this module
# raised FileNotFoundError on import and took the whole policy-engine job with it.
_env_file = Path(__file__).resolve().parents[3] / ".env.development"
if _env_file.exists():
    decouple.config = decouple.Config(decouple.RepositoryEnv(str(_env_file)))
else:
    decouple.config = decouple.Config(decouple.RepositoryEmpty())
config = decouple.config

from .base import *  # noqa: F401, F403, E402

DEBUG = True

# Dev-only: allow the known frontend origins explicitly (local frontends run on
# ports 3000 and 3001) so browser requests work from the LAN IP used in local
# development as well as localhost.
CORS_ALLOW_ALL_ORIGINS = False
CORS_ALLOWED_ORIGINS = decouple.config(
    "CORS_ALLOWED_ORIGINS",
    default=(
        "http://localhost:3000,http://127.0.0.1:3000,http://localhost:3001,http://127.0.0.1:3001,"
        "http://192.168.110.58:3000"
    ),
    cast=decouple.Csv(),
)
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = decouple.config(
    "CSRF_TRUSTED_ORIGINS",
    default=(
        "http://localhost:3000,http://127.0.0.1:3000,http://localhost:3001,http://127.0.0.1:3001,"
        "http://192.168.110.58:3000"
    ),
    cast=decouple.Csv(),
)

# In development, JWT tokens are returned in the response body (not HttpOnly cookie).
# Cookie-based auth for production is configured in the auth app when introduced.
SIMPLE_JWT = {
    **SIMPLE_JWT,  # noqa: F405
    "ACCESS_TOKEN_LIFETIME": timedelta(hours=24),
}

LOGGING["root"]["level"] = "DEBUG"  # noqa: F405
