# korea-cosmetic-app

## Kategoriya ikonkalari

Kategoriya nomi yozilganda unga mos nozik chiziqli ikonka mahalliy qoidalardan avtomatik tanlanadi.
Gemini yoki boshqa tashqi API kerak emas.

Kategoriya yaratish uchun Mini App ichidagi **Admin → Kategoriyalar** bo‘limiga nomini
kiriting va **Kategoriya qo‘shish** tugmasini bosing. Tanlangan ikonka katalogda
saqlanib, do‘kon sahifasida ham ko‘rsatiladi. Tanish bo‘lmagan nomlar uchun yaltirash
ikonkasidan foydalaniladi.

## Ma’lumotlar bazasi

Web API va Telegram bot mahsulotlar, zaxira hamda buyurtmalar uchun bitta SQLite
bazasidan foydalanadi. Standart fayl loyiha papkasidagi `shop.db`; boshqa joy belgilash
uchun `DB_NAME` muhit o‘zgaruvchisiga mutlaq yo‘l yoki loyiha papkasiga nisbiy yo‘l bering.
Eski deploy sozlamalari uchun `DB_PATH` ham `DB_NAME` o‘rnida qabul qilinadi. Mahsulot
ro‘yxati va buyurtma narxlari/zaxirasi bevosita shu bazadan olinadi; Google Sheets
sinxronizatsiyasi ishlatilmaydi.

Admin panelni `localhost` yoki `127.0.0.1` orqali, shuningdek Codespaces porti orqali
ochganda Telegram ID yoki parol talab qilinmaydi. Codespaces portining ko‘rinishini
**Private** holatida saqlang. Boshqa hostlardan admin API’lariga kirish uchun
`ADMIN_ACCESS_TOKEN` shart. Serverga deploy qilishdan oldin kamida 32 belgili tasodifiy
token o‘rnating va serverni qayta ishga tushiring. Admin panel tokenni so‘raydi; u
brauzer xotirasida faqat sahifa ochiq turganda saqlanadi. Token barcha admin amallarini,
jumladan adminlar ro‘yxatini boshqarishni ham ruxsatlaydi.

Admin paneldagi bannerda ko‘pi bilan 4 ta mahsulot avtomatik almashuvchi karusel sifatida
ko‘rsatiladi. Omborda bor yangi mahsulot saqlanganda u bannerga qo‘shilib, joy to‘la bo‘lsa
eng eski banner mahsulotining o‘rnini egallaydi. Bosh sahifadagi mahsulotlar har 30 soniyada
yangilanadi, shuning uchun ochiq turgan ilovada ham yangi banner ko‘rinadi. Bo‘sh joylar
ombordagi mavjud mahsulotlar bilan to‘ldiriladi; omborda 4 tadan kam mahsulot bo‘lsa, borlari ko‘rsatiladi.
Admin paneldagi mahsulotlar ro‘yxatidan **Tahrirlash** tugmasi orqali ma’lumotlarni o‘zgartirib saqlash mumkin.
Mahsulot qo‘shish yoki tahrirlashda bir nechta rasm tanlash mumkin: birinchi rasm mahsulot kartasida, qolganlari tavsif oynasidagi galereyada ko‘rsatiladi.
Mahsulot qo‘shishda narx va boshlang‘ich zaxira admin panelga kiritiladi. Ro‘yxatdagi
`-1` va `+1` tugmalari zaxirani SQLite bazasida darhol o‘zgartiradi; 0 dan pastga tushirish
mumkin emas. Zaxirasi 3 tadan kam mahsulotlar ro‘yxat boshida ko‘rsatiladi.
**Admin → Ombor → Tez sotuv** orqali bir nechta mahsulotni bitta chekda sotish mumkin.
Sotuvdan oldin barcha qoldiqlar tekshiriladi; yetarli bo‘lmasa hech bir mahsulot
ayirilmaydi. Muvaffaqiyatli sotuv qoldiqlarni va ombor tarixini yangilaydi.

Mahsulotni saqlash botga xabar yubormaydi. Saqlashdan keyin alohida **Botga xabar yuborish**
tugmasi chiqadi; kerak bo‘lganda bosib, tasdiqlagandan keyin mahsulot tafsilotlarini faol bot
foydalanuvchilariga yuborish mumkin. Foydalanuvchi /start bilan ro‘yxatga olinadi va /stop
bilan xabarlardan chiqishi mumkin. Oldin /start qilganlar tarixan saqlanmagan; ular botga
yana /start yuborgandan keyin xabar oluvchilar ro‘yxatiga qo‘shiladi.

Tokenni maxfiy saqlang, repozitoriyga qo‘shmang va ommaviy serverda faqat HTTPS orqali
foydalaning. Linux/macOS terminalida token yaratib muhitga o‘rnatish:
`export ADMIN_ACCESS_TOKEN="$(openssl rand -hex 32)"`.

Buyurtma holati o‘zgarganda mijozga Telegram xabari yuborish uchun loyiha papkasidagi
`.env` fayliga `BOT_TOKEN=...` qo‘shing. `.env` repozitoriyga qo‘shilmaydi va token
har bir xabar yuborishdan oldin qayta o‘qiladi, shuning uchun keyin token qo‘shilganda
serverni qayta ishga tushirish shart emas. Token bo‘sh yoki yaroqsiz bo‘lsa, buyurtma
amali davom etadi va sabab server terminaliga yoziladi. Xabar olishi uchun mijoz
Telegram botda `/start` bosgan bo‘lishi va buyurtmani Telegram Mini App orqali yuborishi
kerak; token yo‘q paytda oldin yaratilgan buyurtmalarga mijoz Telegram ID biriktirilmaydi.

## PythonAnywhere (Webhook + WSGI)

Bot polling ishlatmaydi: Telegram update’lari `/telegram/webhook` manziliga yuboriladi.
FastAPI ASGI ilovasini odatiy PythonAnywhere WSGI Web App ichida ishlatish uchun
`wsgi.py` `a2wsgi` adapteridan foydalanadi. PythonAnywhere Web tabidagi virtualenv
`requirements.txt` bilan yaratilgan muhitga qarasin. WSGI konfiguratsiya faylida loyihaning
papkasini `sys.path` ga qo‘shib, `from wsgi import application` deb import qiling.

Loyiha papkasida `.env` yarating (secret qiymatlarni repozitoriyga commit qilmang).
Misollardagi `<...>` qiymatlarni o‘zingiznikiga almashtiring:

```dotenv
BOT_TOKEN=<Telegram bot token>
WEBAPP_URL=https://<username>.pythonanywhere.com
WEBHOOK_SECRET=<tasodifiy 32+ belgili qiymat>
BOT_API_PROXY=http://proxy.server:3128
DB_NAME=/home/<username>/shop.db
ADMIN_ACCESS_TOKEN=<tasodifiy 32+ belgili qiymat>
```

PythonAnywhere bepul tarifida SQLite faylini `/tmp` emas, `/home/<username>/shop.db`
kabi uy papkasida saqlang va mavjud `shop.db` faylini PythonAnywhere Files sahifasi orqali
shu manzilga yuklang. `BOT_API_PROXY` aiogram’ning HTTP mijozini PythonAnywhere bepul
tarifidagi outbound proxy orqali Telegram API’ga ulaydi.

PythonAnywhere Bash konsolida loyihani o‘rnating:

```bash
cd ~/korea-cosmetic-app
mkvirtualenv --python=python3.11 korea-cosmetic-app
pip install -r requirements.txt
```

Web tabida manual WSGI konfiguratsiyasini tanlang, virtualenv sifatida
`/home/<username>/.virtualenvs/korea-cosmetic-app` ni belgilang va quyidagi kodni
PythonAnywhere yaratgan WSGI konfiguratsiya fayliga qo‘ying (username va loyiha papkasini
o‘zingiznikiga moslang):

```python
import sys

project_home = "/home/<username>/korea-cosmetic-app"
if project_home not in sys.path:
    sys.path.insert(0, project_home)

from wsgi import application
```

Web tabida **Reload** tugmasini bosing va
`https://<username>.pythonanywhere.com/` saytini ochib tekshiring. Agar avval polling
jarayoni ishlagan bo‘lsa, uni to‘xtating. Webhook'ni Telegram API'ning `setWebhook`
metodi orqali ulang; quyidagi buyruq `.env` dagi `BOT_TOKEN` va
`WEBHOOK_SECRET` ni shell muhitiga vaqtincha yuklaydi:

```bash
set -a && . ./.env && set +a
curl -sS -X POST "https://api.telegram.org/bot${BOT_TOKEN}/setWebhook" \
  --data-urlencode "url=${WEBAPP_URL}/telegram/webhook" \
  --data-urlencode "secret_token=${WEBHOOK_SECRET}"
```

PythonAnywhere bepul Web App polling yoki alohida background process talab qilmaydi,
ammo bepul tarifning CPU va bir oylik amal qilish cheklovlari saqlanadi. FastAPI'ning
PythonAnywhere'dagi rasmiy ASGI usuli experimental; yuqoridagi WSGI adapter odatiy
WSGI Web App uchun variant hisoblanadi.