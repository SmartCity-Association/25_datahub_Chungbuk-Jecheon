import os
import secrets
from pathlib import Path
from urllib.parse import urlsplit

from sqlalchemy.engine import URL

DATA_DIR = Path(os.getenv("DATA_DIR", str(Path(os.getenv("UPLOAD_DIR")).parent) if os.getenv("UPLOAD_DIR") else str(Path(__file__).resolve().parents[1] / "data"))).resolve()
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", str(DATA_DIR / "uploads"))).resolve()
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
DATABASE_URL = os.getenv("DATABASE_URL") or URL.create(
    "postgresql+psycopg",
    username=os.getenv("ETL_DB_USER", "etl_writer"),
    password=os.environ["ETL_DB_PASSWORD"],
    host=os.getenv("DB_HOST", "db"),
    port=int(os.getenv("DB_PORT", "5432")),
    database=os.getenv("POSTGRES_DB", "smartcity"),
)
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.environ["ADMIN_PASSWORD"]
if not 1 <= len(ADMIN_USERNAME) <= 100:
    raise ValueError("ADMIN_USERNAME must be between 1 and 100 characters.")
if not 1 <= len(ADMIN_PASSWORD) <= 1000:
    raise ValueError("ADMIN_PASSWORD must be between 1 and 1000 characters.")
SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    secret_file = DATA_DIR / ".session-secret"
    if not secret_file.exists():
        try:
            with secret_file.open("x", encoding="utf-8") as f:
                f.write(secrets.token_urlsafe(48))
            secret_file.chmod(0o600)
        except FileExistsError:
            pass
    SECRET_KEY = secret_file.read_text(encoding="utf-8").strip()
TOKEN_MAX_AGE = int(os.getenv("TOKEN_MAX_AGE", "28800"))
MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_BYTES", str(10 * 1024**3)))
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")
ROOT_PATH = os.getenv("ROOT_PATH", urlsplit(PUBLIC_BASE_URL).path).rstrip("/")
if ROOT_PATH and (not ROOT_PATH.startswith("/") or ROOT_PATH.startswith("//") or any(char in ROOT_PATH for char in "?#\\\r\n") or any(segment in {".", ".."} for segment in ROOT_PATH.split("/"))):
    raise ValueError("ROOT_PATH must be an absolute URL path such as /file-etl.")
COOKIE_PATH = os.getenv("COOKIE_PATH", ROOT_PATH or "/")
if not COOKIE_PATH.startswith("/") or any(char in COOKIE_PATH for char in ";\r\n"):
    raise ValueError("COOKIE_PATH must be an absolute URL path.")
COOKIE_NAME = os.getenv("COOKIE_NAME", "etl_session")
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "true" if urlsplit(PUBLIC_BASE_URL).scheme == "https" else "false").lower() == "true"
BATCH_SIZE = int(os.getenv("ETL_BATCH_SIZE", "1000"))
