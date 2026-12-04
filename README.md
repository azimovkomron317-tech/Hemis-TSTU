# HEMIS Portal

Universitet **HEMIS** tizimi bilan sinxron ishlaydigan, cheklangan kirishli veb-sayt.

HEMIS'da ko'p muhim ma'lumot (masalan, **74 soatdan ortiq dars qoldirgan talabalar**) faqat dekan
profilida ko'rinadi. Talaba va o'qituvchilar u yerga kira olmaydi. Bu portal o'sha ma'lumotlarni
HEMIS'dan avtomatik olib keladi va har kimga **faqat o'ziga tegishli qismini** ko'rsatadi.

## Imkoniyatlar

| Rol | Nimani ko'radi |
|---|---|
| **Talaba** | O'z qoldirgan soatlari (sababli/sababsiz, fanlar bo'yicha), chegaragacha qancha qolgani, baholar, qarzdorliklar, haftalik dars jadvali |
| **Kurator (tyutor)** | Faqat o'ziga biriktirilgan guruhlar (va dars beradigan guruhlari), haftalik hisobot Telegram'da |
| **Kurator: anketa** | O'z guruhidagi talabalarning to'liq anketasini to'ldiradi va tahrirlaydi: yashash joyi (TTJ/ijara/o'z uyi, manzil, uy egasi), oilaviy kelib chiqishi (to'liq oila, chala yetim, yetim...), ota-ona ma'lumotlari, ijtimoiy holat (nogironlik, kam ta'minlangan, yoshlar/ayollar daftari), aloqa, sog'lig'i, qiziqishlari. Har o'zgarish tarixga yoziladi |
| **O'qituvchi** | Faqat o'zi dars beradigan guruhlar, ulardagi talabalarning davomati, o'z dars jadvali |
| **Dekanat** | Barcha (yoki faqat o'z fakulteti) talabalar, 74+ / 64–74 / 50–64 soat ro'yxatlari, filtr, qidiruv, Excel (CSV) eksport, grafiklar, reyting |
| **Admin** | Foydalanuvchi rollari, kuratorlarni biriktirish, sinxronlash tarixi, qo'lda yangilash |
| **Ota-ona** | Saytga kirmaydi: Telegram orqali 64 va 74 soatda xabar oladi, botda `/soat` bilan tekshiradi |

* **Sinxronlash:** HEMIS API'dan har 20 daqiqada (sozlanadi) ma'lumot olinadi. **HEMIS'ga hech narsa yozilmaydi**, faqat o'qiladi.
* **Ogohlantirishlar:** talaba 50, 64 va 74 soatdan oshganda Telegram'ga xabar oladi (har chegara uchun bir marta). Ota-ona ulangan bo'lsa, 64 va 74 soatda unga ham xabar boradi. 74+ ga yangi tushganlar ro'yxati dekanat Telegram guruhiga yuboriladi.
* **Haftalik hisobot:** har dushanba 09:00 da dekanat guruhiga, dekanlarga (o'z fakulteti) va kuratorlarga (o'z guruhlari): o'tgan haftada eng ko'p dars qoldirganlar va yangi 74+ talabalar.
* **Grafiklar va reyting:** haftalik davomat dinamikasi, eng ko'p qoldirilgan fanlar, guruh/fakultetlar reytingi (davomat va GPA).
* **Kontrakt:** talaba sahifasida to'lov holati va qarzdorlik (HEMIS'da bo'lsa).
* **Yangi bo'limlar:** imtihonlar, e'lonlar, QR-davomat, o'qituvchini baholash, kafedralar reytingi (pastda batafsil).
* **Telegram bot:** `/soat` (qoldirilgan soatlar), `/jadval` (bugun va ertangi darslar), `/stop`.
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
* HEMIS'da kurator (tyutor) sifatida guruh biriktirilgan xodim avtomatik *kurator* bo'ladi. Admin panelida kuratorni qo'lda ham biriktirish mumkin.
* `DEAN_LOGINS` ro'yxatidagi xodimlar *dekanat* bo'ladi. `login:12` deb yozilsa, faqat 12-ID li fakultetni ko'radi.
* Admin panelida istalgan foydalanuvchining rolini o'zgartirish, bloklash yoki HEMIS xodim ID siga bog'lash mumkin.

## Telegram ogohlantirishlar

1. [@BotFather](https://t.me/BotFather) da bot yarating, token va username'ni `.env` ga yozing.
2. Dekanat uchun Telegram guruh oching, botni qo'shing va guruh chat ID sini `TELEGRAM_DEANAT_CHAT_ID` ga yozing.
3. Sayt internetda (HTTPS) ishlayotganda webhookni o'rnating: `python -m app.cli set-webhook`
4. Talaba o'z sahifasida **Telegramni ulash** tugmasini bosadi va botda *Start* ni bosadi. Shu bilan tayyor.
5. **Ota-onani ulash:** talaba (yoki kurator/dekanat talaba kartasida) *Ota-ona uchun havola yaratish* ni bosadi va havolani ota-onaga yuboradi. Ota-ona havolani ochib *Start* ni bossa, ulanadi. Havola bir marta ishlaydi.
6. Kurator va dekanlar ham o'z sahifalarida Telegram ulasa, haftalik hisobotni shaxsan oladi.

Sozlamalar: `ABSENCE_THRESHOLDS=50,64,74` (talabaga), `PARENT_ALERT_THRESHOLDS=64,74` (ota-onaga),
`WEEKLY_REPORT_WEEKDAY=0` (0 = dushanba, -1 = o'chiq), `WEEKLY_REPORT_HOUR=9`.
Admin panelida *Haftalik hisobotni hozir yuborish* tugmasi bilan sinab ko'rish mumkin.

Bot buyruqlari: `/soat`, `/jadval`, `/stop`, `/yordam`.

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
  alerts.py          Ogohlantirishlar (talaba, ota-ona, dekanat)
  reports.py         Haftalik hisobot
  services.py        Hisob-kitob va ruxsat qoidalari
  security.py        Sessiya, CSRF, rollar
  routes/            Sahifalar (auth, talaba, o'qituvchi, dekanat, admin, telegram)
  templates/         HTML shablonlar
tests/               Testlar (pytest)
docs/HEMIS_API.md    HEMIS API bo'yicha eslatmalar
```

## Dizayn va dekanat paneli

Butun sayt bitta uslubda: orqa fonda rasm (tepadan ko'rilgan qorli o'rmon), ustida yarim shaffof "shisha" panellar.

* **Yon menyu (chapda):** rolga qarab bo'limlar, qidiruv (`/` tugmasi), "Tahlil" ichida Grafiklar, Reyting, O'zlashtirish.
  Arizalar va 74+ soat qoldirganlar soni menyu yonida ko'rinadi. Menyuni faqat belgilar holatiga yig'ish mumkin (eslab qolinadi). Telefonda menyu tugma orqali ochiladi.
* **Akkaunt kartochkasi (pastda):** ism, rol, **shaffoflik foizi** (15–90%, har foydalanuvchi o'zi tanlaydi) va chiqish.
* **Dekanat paneli** (`/dean/panel`, dekanat va admin kirganda birinchi ochiladi): jami talabalar, 74+ soat qoldirganlar,
  shu hafta qoldirilgan soatlar, o'rtacha o'zlashtirish, davomat holati diagrammasi, haftalik grafik, xavf ostidagi guruhlar,
  kafedralar top-5, ochiq arizalar, e'lonlar, yaqin imtihonlar, kontrakt qarzdorligi.

**Orqa fon rasmini almashtirish:** `app/static/bg.jpg` faylini qo'ying (masalan, universitet binosi surati) — avtomatik o'sha ishlatiladi.
Standart rasm: `app/static/bg-forest.svg`. Ranglar va shaffoflik: `app/static/style.css` boshidagi o'zgaruvchilar.
Menyu tarkibi: `app/nav.py`.

## Onlayn arizalar va murojaatlar

Talaba dekanatga kelmasdan *Arizalar* sahifasidan:

* **Ariza** yozadi: tayyor shablonlar (ma'lumotnoma, darsni sababli deb hisoblash, tushuntirish xati, akademik ta'til,
  qayta topshirish, TTJdan joy, ko'chirish, boshqa). Talaba F.I.Sh., guruh va fakultet HEMIS'dan avtomatik qo'yiladi.
  Hujjat (PDF/JPG/PNG/Word, 5 MB gacha) ilova qilinadi. Ariza rasmiy ko'rinishda chop etiladi.
* **Murojaat** yozadi: dekanat, kuratorga yoki texnik yordamga savol, taklif, shikoyat.
* Javob va holat (yangi, ko'rib chiqilmoqda, tasdiqlandi, rad etildi) saytda ko'rinadi va Telegram'ga keladi.

Kim ko'rib chiqadi: arizalar va dekanatga murojaatlar - dekanat (o'z fakulteti), kuratorga murojaatlar - kurator
(o'z guruhi), texnik yordam - admin. Yangi ariza haqida ular Telegram'da xabar oladi.
Yangi ariza turi qo'shish: `app/arizalar.py` dagi `TYPES` ro'yxati. Fayllar `UPLOAD_DIR` papkasida saqlanadi (zaxiralang).

## Xonalar bandligi

*Xonalar* sahifasi (hamma uchun): tanlangan kun bo'yicha har bir auditoriya qaysi parada band (guruh, fan) yoki bo'sh.
Para tanlansa, shu paradagi bo'sh xonalar ro'yxati chiqadi. Ma'lumot HEMIS dars jadvali va auditoriyalar ro'yxatidan
(`HEMIS_AUDITORIUM_ENDPOINT`) olinadi.

## Imtihonlar, e'lonlar, QR-davomat, so'rovnoma

* **Imtihonlar:** dekanat imtihon qo'shadi (guruh, fan, sana, vaqt, xona, imtihon oluvchi) - guruhga Telegram xabar boradi.
  *Natijani e'lon qilish* bosilganda talaba o'z yakuniy bahosini saytda va Telegram'da ko'radi.
* **E'lonlar:** dekanat (butun universitet/fakultet/kurs/guruh), kurator (faqat o'z guruhi) e'lon yozadi -
  saytda va Telegram'da chiqadi. Talaba sahifasida oxirgi haftadagi e'lonlar ko'rinadi.
* **QR-davomat** (o'qituvchi uchun yordamchi ro'yxat, rasmiy davomat HEMIS'da qoladi):
  * QR-kod har `QR_ROTATE_SECONDS` (15) soniyada yangilanadi - rasmga olib yuborilgan kod tez eskiradi;
  * akkaunt birinchi belgilashda telefonga bog'lanadi, boshqa telefondan belgilab bo'lmaydi
    (telefon almashsa, dekanat talaba kartasida *Telefonni ajratish* tugmasini bosadi);
  * bitta telefondan bitta darsga faqat bitta talaba belgilanadi;
  * ixtiyoriy: `CAMPUS_LAT`/`CAMPUS_LON`/`CAMPUS_RADIUS_M` (joylashuv) va `QR_ALLOWED_IP_PREFIXES` (universitet Wi-Fi);
  * o'qituvchi ekranida belgilaganlar soni va ro'yxati, sessiya yopilgach belgilamaganlar ro'yxati.
  * Cheklov: talaba telefoni va parolini o'rtog'iga bersa, texnik himoya yetmaydi - o'qituvchi xonadagi sonni solishtiradi.
* **O'qituvchini baholash:** dekanat so'rovnoma ochadi, talaba o'z guruhiga dars beradigan o'qituvchilarni 5 ta savol
  bo'yicha baholaydi. Javob **anonim** (talaba ID si javob bilan saqlanmaydi), natija kamida `SURVEY_MIN_RESPONSES` (3)
  javob bo'lsa ko'rsatiladi. O'qituvchi yopilgan so'rovnoma bo'yicha o'z natijasini ko'radi.
* **Fanlarni o'zlashtirish va kafedralar reytingi:** yakuniy nazorat natijalari bo'yicha fanlar, guruhlar va kafedralar
  kesimida o'rtacha ball va o'zlashtirish foizi; kafedralar top-10. Kafedra fanni o'sha guruhga o'qitgan o'qituvchining
  kafedrasi bo'yicha aniqlanadi (HEMIS xodimlar ro'yxatidagi `department`).

## Talaba anketasi

* HEMIS'dagi shaxsiy ma'lumotlar (tug'ilgan sana, manzil, turar joy, ijtimoiy toifa...) avtomatik ko'rsatiladi, ular faqat o'qiladi.
* Kurator to'ldiradigan qo'shimcha maydonlar portal bazasida saqlanadi (**HEMIS'ga yozilmaydi**).
* Kim ko'radi va tahrirlaydi: kurator faqat o'z guruhini, dekanat o'z fakultetini, admin hammasini. Talaba o'z anketasini faqat ko'radi. Oddiy o'qituvchi ko'rmaydi.
* *Anketalar* sahifasida filtr (TTJ, ijara, yetim, nogironlik, to'ldirilmaganlar...) va Excel (CSV) eksport bor.
* Yangi maydon qo'shish: `app/anketa.py` dagi `FIELDS` ro'yxatiga bitta qator qo'shing. Baza o'zgartirish shart emas.

## Xavfsizlik

* HEMIS'ga faqat o'qish so'rovlari yuboriladi. API token faqat serverda saqlanadi.
* Talabaning HEMIS paroli saqlanmaydi: faqat HEMIS'da tekshiriladi.
* Har sahifada rol va doira tekshiriladi (talaba boshqa talabani, o'qituvchi begona guruhni ko'ra olmaydi). Bu `tests/test_access.py` da tekshirilgan.
* Barcha formalarda CSRF himoyasi, sessiya cookie'si imzolangan (`SECRET_KEY`).
* `.env` faylni hech qachon GitHub'ga yuklamang.
* Anketada shaxsga doir ma'lumotlar bor. "Shaxsga doir ma'lumotlar to'g'risida"gi qonunga ko'ra O'zbekiston fuqarolarining
  shaxsiy ma'lumotlari O'zbekiston hududidagi serverlarda saqlanishi kerak: saytni universitet serveriga yoki mahalliy
  hostingga joylang va bazani muntazam zaxiralang.

## Keyingi qadamlar (taklif)

* Haqiqiy API kaliti olingach, `docs/HEMIS_API.md` dagi maydon nomlarini universitet HEMIS versiyasi bilan solishtirish
  (ayniqsa kuratorlar va kontrakt endpointlari: `HEMIS_TUTOR_ENDPOINT`, `HEMIS_CONTRACT_ENDPOINT`).
* Telefonga o'rnatiladigan ko'rinish (PWA).
