# HEMIS API bo'yicha eslatmalar

HEMIS Universitet tizimining rasmiy ochiq hujjati yo'q; quyidagilar boshqa universitetlarning ochiq
integratsiyalari asosida yig'ilgan. Haqiqiy kalit olingach, javob maydonlarini tekshirib chiqing.
Barcha moslashtirish `app/hemis/client.py` faylida bitta joyda.

## Umumiy

* Manzil: `https://<univer-hemis>/rest/v1/...` (masalan `https://hemis.tstu.uz`)
* Avtorizatsiya: `Authorization: Bearer <API_TOKEN>`
* Sahifalash: `?page=1&limit=200`
* Javob:

```json
{"success": true, "error": null,
 "data": {"items": [ ... ], "pagination": {"totalCount": 1234, "pageSize": 200, "pageCount": 7, "page": 1}}}
```

## Ishlatiladigan endpointlar

| Endpoint | Nima uchun | Filtrlar |
|---|---|---|
| `GET /rest/v1/data/student-list` | Talabalar, guruh, fakultet (`department`) | `_student_status=11` |
| `GET /rest/v1/data/employee-list` | Xodimlar / o'qituvchilar | `type=all` |
| `GET /rest/v1/data/attendance-list` | Davomat (har dars bo'yicha) | `_education_year`, `_group`, `_student`, `_subject` |
| `GET /rest/v1/data/student-grade-list` | Baholar | `_education_year`, `_student` |
| `GET /rest/v1/data/schedule-list` | Dars jadvali | `lesson_date_from`, `lesson_date_to` (unix vaqt) |
| `GET /rest/v1/data/employee-list?type=tutor` | Kuratorlar va guruhlari (`tutorGroups`) - **tekshirilmagan** | `HEMIS_TUTOR_ENDPOINT` |
| `GET /rest/v1/data/contract-list` | Kontrakt to'lovlari - **tekshirilmagan** | `HEMIS_CONTRACT_ENDPOINT` |

Oxirgi ikkitasi universitet HEMIS versiyasiga qarab boshqacha bo'lishi mumkin. Topilmasa (404/403)
sinxronlash to'xtamaydi, faqat shu ma'lumot bo'sh qoladi. Kuratorlarni admin panelida qo'lda ham biriktirish mumkin.

### Davomat yozuvi (attendance-list item)

```json
{
  "student": {"id": 123, "name": "..."},
  "subject": {"id": 4581, "name": "Differensial tenglamalar"},
  "semester": {"code": "14", "current": true, "education_year": {"code": "2022", "current": true}},
  "trainingType": {"code": "11", "name": "Ma'ruza"},
  "lessonPair": {"name": "1", "start_time": "08:30", "end_time": "09:50"},
  "employee": {"id": 211, "name": "JUMAYEV J. N."},
  "absent_on": 0,
  "absent_off": 2,
  "lesson_date": 1680480000
}
```

* `absent_off`: **sababsiz** qoldirilgan soat (74 soat qoidasi shu bo'yicha hisoblanadi)
* `absent_on`: **sababli** qoldirilgan soat (`COUNT_EXCUSED_ABSENCES=true` bo'lsa qo'shiladi)

## Talaba kabineti (login/parol)

* `POST https://<talaba-kabineti>/rest/v1/auth/login` `{"login": "...", "password": "..."}` → `data.token`
* `GET  https://<talaba-kabineti>/rest/v1/account/me` (Bearer token) → talaba profili

## oAuth (HEMIS / OneID orqali kirish)

HEMIS'da *Tizim → oAuth klientlar* bo'limida klient yaratiladi (OAuth2 Authorization Code).

* Xodim: `https://<univer-hemis>/oauth/authorize`, `/oauth/access-token`, `/oauth/api/user`
* Talaba: `https://<talaba-kabineti>/oauth/authorize`, `/oauth/access-token`, `/oauth/api/user`

Manba: [homidjonov/hemis-oauth](https://github.com/homidjonov/hemis-oauth)
