import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")
load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "9163475186"))
ADMIN_NAME = os.getenv("ADMIN_NAME", "Bosh admin")
ORDER_GROUP_ID = os.getenv("ORDER_GROUP_ID", "").strip()
WEBAPP_URL = os.getenv("WEBAPP_URL", "https://localhost:8000").strip()
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "").strip()
BOT_API_PROXY = os.getenv("BOT_API_PROXY", "").strip()
_configured_db_path = Path(os.getenv("DB_NAME") or os.getenv("DB_PATH") or "shop.db").expanduser()
if not _configured_db_path.is_absolute():
    _configured_db_path = BASE_DIR / _configured_db_path
DB_NAME = str(_configured_db_path.resolve())
