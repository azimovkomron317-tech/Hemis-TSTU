"""Barcha sozlamalar .env fayldan (yoki muhit o'zgaruvchilaridan) o'qiladi.

To'liq ro'yxat va izohlar uchun `.env.example` ga qarang.
"""
from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- Umumiy ---
    app_name: str = "HEMIS Portal"
    university_name: str = "Universitet"
    secret_key: str = "change-me"
    base_url: str = "http://localhost:8000"
    database_url: str = "sqlite:///./data/portal.db"
    timezone: str = "Asia/Tashkent"

    # --- HEMIS ---
    # mock  -> sinov ma'lumotlari (API kalitisiz ishlaydi)
    # api   -> haqiqiy HEMIS REST API
    hemis_mode: Literal["mock", "api"] = "mock"
    # Xodimlar (univer) va talabalar kabineti manzillari, masalan:
    #   https://hemis.tstu.uz   va   https://student.tstu.uz
    hemis_employee_url: str = "https://univer.hemis.uz"
    hemis_student_url: str = "https://student.hemis.uz"
    # HEMIS boshqaruv panelida yaratilgan API token (Bearer). Faqat o'qish uchun ishlatiladi.
    hemis_api_token: str = ""
    hemis_page_size: int = 200
    hemis_timeout: float = 60.0
    hemis_verify_ssl: bool = True
    # Joriy o'quv yili kodi (masalan 2026). Bo'sh bo'lsa sanadan hisoblanadi (sentyabrdan yangi yil).
    hemis_education_year: str = ""
    # Faqat shu holatdagi talabalar olinadi (HEMIS: 11 = "O'qimoqda"). Bo'sh = hammasi.
    hemis_student_status: str = "11"
    # Kuratorlar ro'yxati va kontrakt endpointlari (universitet HEMIS versiyasiga qarab farq qilishi mumkin).
    # Bo'sh qoldirilsa, o'sha ma'lumot olinmaydi.
    hemis_tutor_endpoint: str = "/rest/v1/data/employee-list?type=tutor"
    hemis_contract_endpoint: str = "/rest/v1/data/contract-list"
    hemis_auditorium_endpoint: str = "/rest/v1/data/auditorium-list"
    # Arizaga ilova qilinadigan fayl hajmi (MB) va saqlash joyi
    upload_max_mb: int = 5
    upload_dir: str = "./data/uploads"

    # HEMIS oAuth (Tizim -> oAuth klientlar). Bo'sh bo'lsa, oAuth tugmasi ko'rinmaydi.
    hemis_oauth_client_id: str = ""
    hemis_oauth_client_secret: str = ""

    # Talaba login/parol orqali kirish (student kabineti /rest/v1/auth/login)
    allow_student_password_login: bool = True

    # --- Sinxronlash ---
    sync_interval_minutes: int = 20
    sync_on_startup: bool = True

    # --- Davomat qoidalari ---
    # Ogohlantirish chegaralari (soat), vergul bilan. Oxirgisi "kritik" (dekanat ro'yxati).
    absence_thresholds: str = "50,64,74"
    # Sababli soatlar ham hisobga olinsinmi? (odatda faqat sababsiz)
    count_excused_absences: bool = False
    # semester -> joriy semestr, education_year -> joriy o'quv yili
    absence_period: Literal["semester", "education_year"] = "semester"
    # Ota-onaga xabar yuboriladigan chegaralar (soat)
    parent_alert_thresholds: str = "64,74"
    # Haftalik hisobot: kun (0=dushanba) va soat. -1 = o'chiq
    weekly_report_weekday: int = 0
    weekly_report_hour: int = 9
    weekly_report_top: int = 20
    # Qarzdorlik: shu bahodan past yakuniy baho qarz hisoblanadi
    pass_grade: float = 60.0

    # --- QR-davomat ---
    qr_session_minutes: int = 15        # sessiya necha daqiqa ochiq turadi
    qr_rotate_seconds: int = 15         # QR-kod necha soniyada yangilanadi
    # Universitet joylashuvi (bo'sh = tekshirilmaydi) va ruxsat radiusi
    campus_lat: float | None = None
    campus_lon: float | None = None
    campus_radius_m: int = 500
    # Faqat shu IP boshlanishlaridan (universitet Wi-Fi) ruxsat, vergul bilan. Bo'sh = tekshirilmaydi
    qr_allowed_ip_prefixes: str = ""
    # So'rovnoma natijasi kamida shuncha javob bo'lsa ko'rsatiladi (anonimlik uchun)
    survey_min_responses: int = 3

    # --- Telegram ---
    telegram_bot_token: str = ""
    telegram_bot_username: str = ""
    # Dekanatga umumiy ro'yxat yuboriladigan chat (guruh) ID
    telegram_deanat_chat_id: str = ""
    telegram_webhook_secret: str = ""

    # --- Rollar ---
    # Dekanat xodimlarining HEMIS loginlari (vergul bilan). Ixtiyoriy: "login:fakultet_id"
    dean_logins: str = ""
    # Mahalliy administrator (HEMIS ishlamay qolsa ham kirish uchun)
    admin_login: str = "admin"
    admin_password: str = Field(default="", description="Bo'sh bo'lsa admin kirishi o'chiq")

    @field_validator("campus_lat", "campus_lon", mode="before")
    @classmethod
    def _empty_none(cls, v):
        return None if v in ("", None) else v

    @property
    def thresholds(self) -> list[int]:
        return sorted(int(x) for x in self.absence_thresholds.split(",") if x.strip())

    @property
    def parent_thresholds(self) -> list[int]:
        return sorted(int(x) for x in self.parent_alert_thresholds.split(",") if x.strip())

    @property
    def critical_threshold(self) -> int:
        return self.thresholds[-1]

    @property
    def dean_map(self) -> dict[str, int | None]:
        """{login: faculty_id yoki None (hamma fakultet)}"""
        out: dict[str, int | None] = {}
        for raw in self.dean_logins.split(","):
            raw = raw.strip()
            if not raw:
                continue
            login, _, fac = raw.partition(":")
            out[login.strip()] = int(fac) if fac.strip() else None
        return out

    @property
    def oauth_enabled(self) -> bool:
        return bool(self.hemis_oauth_client_id and self.hemis_oauth_client_secret)


@lru_cache
def get_settings() -> Settings:
    return Settings()
