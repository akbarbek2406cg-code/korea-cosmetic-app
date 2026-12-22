import os
from pathlib import Path

BOT_TOKEN = os.getenv("BOT_TOKEN", "SIZNING_BOT_TOKENINGIZ")
ADMIN_ID = int(os.getenv("ADMIN_ID", "8745716049"))
ADMIN_NAME = os.getenv("ADMIN_NAME", "Bosh admin")
ORDER_GROUP_ID = os.getenv("ORDER_GROUP_ID", "").strip()
WEBAPP_URL = os.getenv("WEBAPP_URL", "https://localhost:8000")
_configured_db_path = Path(os.getenv("DB_NAME") or os.getenv("DB_PATH") or "shop.db").expanduser()
if not _configured_db_path.is_absolute():
    _configured_db_path = Path(__file__).resolve().parent / _configured_db_path
DB_NAME = str(_configured_db_path.resolve())
