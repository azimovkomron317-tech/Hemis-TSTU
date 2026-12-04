# HEMIS Portal

Universitet **HEMIS** tizimi bilan sinxron ishlaydigan, cheklangan kirishli veb-sayt.

HEMIS'da ko'p muhim ma'lumot (masalan, **74 soatdan ortiq dars qoldirgan talabalar**) faqat dekan
profilida ko'rinadi. Talaba va o'qituvchilar u yerga kira olmaydi. Bu portal o'sha ma'lumotlarni
HEMIS'dan avtomatik olib keladi va har kimga **faqat o'ziga tegishli qismini** ko'rsatadi.

## Imkoniyatlar

| Rol | Nimani ko'radi |
|---|---|
| **Talaba** | O'z qoldirgan soatlari (sababli/sababsiz, fanlar bo'yicha), chegaragacha qancha qolgani, baholar, qarzdorliklar, haftalik dars jadvali |
| **O'qituvchi** | Faqat o'zi dars beradigan guruhlar, ulardagi talabalarning davomati, o'z dars jadvali |
| **Dekanat** | Barcha (yoki faqat o'z fakulteti) talabalar, 74+ / 64–74 / 50–64 soat ro'yxatlari, filtr, qidiruv, Excel (CSV) eksport |
| **Admin** | Foydalanuvchi rollari, sinxronlash tarixi, qo'lda yangilash |

* **Sinxronlash:** HEMIS API'dan har 20 daqiqada (sozlanadi) ma'lumot olinadi. **HEMIS'ga hech narsa yozilmaydi**, faqat o'qiladi.
* **Ogohlantirishlar:** talaba 50, 64 va 74 soatdan oshganda Telegram'ga xabar oladi (har chegara uchun bir marta). 74+ ga yangi tushganlar ro'yxati dekanat Telegram guruhiga yuboriladi.
* **Kirish:** HEMIS oAuth (xodim va talaba; HEMIS sahifasida OneID ham bor) yoki talabaning HEMIS login/paroli. Alohida parol yaratilmaydi.
* **Demo rejim:** HEMIS API kaliti bo'lmasa ham sayt sinov ma'lumotlari bilan to'liq ishlaydi.

## Tez ishga tushirish (demo)

Python 3.11+ kerak.

```bash
git clone https://github.com/azimovkomron317-tech/Hemis-TSTU.git
cd Hemis-TSTU
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env               # Windows: copy .env.example .env
uvicorn app.main:app --reload
```

Brauzerda <http://localhost:8000> ni oching. Kirish sahifasidagi **Demo kirish** tugmalari bilan
Talaba / O'qituvchi / Dekanat rollarini sinab ko'ring. Demo talaba sifatida login/parol bilan ham
kirish mumkin: login `3002611001`, parol `demo`.

Testlar: `pytest -q`

## Haqiqiy HEMIS'ga ulash

Universitet IT bo'limidan (HEMIS administratoridan) quyidagilarni oling:

1. **API token.** HEMIS boshqaruv paneli → *Tizim → API tokenlar*. Token `data/*` endpointlarini
   o'qish huquqiga ega bo'lishi kerak (talabalar, xodimlar, davomat, baholar, dars jadvali).
2. **oAuth klient** (ixtiyoriy, lekin tavsiya etiladi). *Tizim → oAuth klientlar* sahifasida yangi
   klient yarating. Redirect URL lar:
   * `https://SAYT-MANZILI/auth/hemis/employee/callback`
   * `https://SAYT-MANZILI/auth/hemis/student/callback`

So'ng `.env` faylda:

```env
HEMIS_MODE=api
HEMIS_EMPLOYEE_URL=https://hemis.tstu.uz      # universitetning HEMIS manzili
HEMIS_STUDENT_URL=https://student.tstu.uz     # talaba kabineti manzili
HEMIS_API_TOKEN=...
HEMIS_OAUTH_CLIENT_ID=...
HEMIS_OAUTH_CLIENT_SECRET=...
BASE_URL=https://portal.tstu.uz
SECRET_KEY=...uzun-tasodifiy-qator...
DEAN_LOGINS=dekan_login1,dekan_login2:12
ADMIN_PASSWORD=...
```

Tekshirish: `python -m app.cli sync` buyrug'i HEMIS'dan ma'lumot olib, natijani chiqaradi.
Xatolik bo'lsa, admin panelidagi *Sinxronlash tarixi* jadvalida ham ko'rinadi.

> Manzillar universitetga qarab farq qiladi. To'g'ri manzilni HEMIS administratoridan so'rang.
> API haqida batafsil: [docs/HEMIS_API.md](docs/HEMIS_API.md).

### Rollar qanday beriladi

* HEMIS'dan **talaba** bo'lib kirgan har kim avtomatik *talaba* bo'ladi va faqat o'zini ko'radi.
* HEMIS'dan **xodim** bo'lib kirgan har kim avtomatik *o'qituvchi* bo'ladi va faqat o'zi dars beradigan guruhlarni ko'radi.
* `DEAN_LOGINS` ro'yxatidagi xodimlar *dekanat* bo'ladi. `login:12` deb yozilsa, faqat 12-ID li fakultetni ko'radi.
* Admin panelida istalgan foydalanuvchining rolini o'zgartirish, bloklash yoki HEMIS xodim ID siga bog'lash mumkin.

## Telegram ogohlantirishlar

1. [@BotFather](https://t.me/BotFather) da bot yarating, token va username'ni `.env` ga yozing.
2. Dekanat uchun Telegram guruh oching, botni qo'shing va guruh chat ID sini `TELEGRAM_DEANAT_CHAT_ID` ga yozing.
3. Sayt internetda (HTTPS) ishlayotganda webhookni o'rnating: `python -m app.cli set-webhook`
4. Talaba o'z sahifasida **Telegramni ulash** tugmasini bosadi va botda *Start* ni bosadi. Shu bilan tayyor.

Chegaralar `ABSENCE_THRESHOLDS=50,64,74` bilan o'zgartiriladi.

## Serverga joylash (Docker)

```bash
cp .env.example .env     # va qiymatlarni to'ldiring
docker compose up -d --build
```

Bu PostgreSQL va saytni ko'taradi (port 8000). Oldiga Nginx yoki Caddy qo'yib HTTPS ulang.
Saytni **bitta worker** bilan ishga tushiring (fon sinxronlash bir marta ishlashi uchun).

Docker'siz: `uvicorn app.main:app --host 0.0.0.0 --port 8000` ni systemd xizmati qilib qo'ying.

## Loyiha tuzilishi

```
app/
  main.py            FastAPI ilova, sessiya, xatolar
  config.py          Barcha sozlamalar (.env)
  models.py          Ma'lumotlar bazasi jadvallari
  hemis/
    client.py        Haqiqiy HEMIS REST API mijozi (faqat o'qish)
    mock.py          Demo ma'lumotlar manbasi
    base.py          Umumiy interfeys
  sync.py            HEMIS -> baza sinxronlash
  scheduler.py       Davriy sinxronlash
  alerts.py          Ogohlantirishlar (Telegram)
  services.py        Hisob-kitob va ruxsat qoidalari
  security.py        Sessiya, CSRF, rollar
  routes/            Sahifalar (auth, talaba, o'qituvchi, dekanat, admin, telegram)
  templates/         HTML shablonlar
tests/               Testlar (pytest)
docs/HEMIS_API.md    HEMIS API bo'yicha eslatmalar
```

## Xavfsizlik

* HEMIS'ga faqat o'qish so'rovlari yuboriladi. API token faqat serverda saqlanadi.
* Talabaning HEMIS paroli saqlanmaydi: faqat HEMIS'da tekshiriladi.
* Har sahifada rol va doira tekshiriladi (talaba boshqa talabani, o'qituvchi begona guruhni ko'ra olmaydi). Bu `tests/test_access.py` da tekshirilgan.
* Barcha formalarda CSRF himoyasi, sessiya cookie'si imzolangan (`SECRET_KEY`).
* `.env` faylni hech qachon GitHub'ga yuklamang.

## Keyingi qadamlar (taklif)

* Haqiqiy API kaliti olingach, `docs/HEMIS_API.md` dagi maydon nomlarini universitet HEMIS versiyasi bilan solishtirish.
* Ota-onalarga ham Telegram orqali xabar yuborish.
* Kontrakt to'lovi qarzdorligi (HEMIS'da bo'lsa) qo'shish.
