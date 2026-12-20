import os

BOT_TOKEN = os.getenv("BOT_TOKEN", "SIZNING_BOT_TOKENINGIZ")
ADMIN_ID = int(os.getenv("ADMIN_ID", "8745716049"))
WEBAPP_URL = os.getenv("WEBAPP_URL", "https://localhost:8000")
DB_NAME = os.getenv("DB_NAME", "shop.db")
SHEETS_WEBHOOK_URL = os.getenv(
    "SHEETS_WEBHOOK_URL",
    "https://script.google.com/macros/s/AKfycbx4P7wHQ-EKtXhSxuvAlcstTppQmXowplALUWP9GCAjy-ctK_AdUZ1Ij0YHOAphrypPXg/exec",
)
