"""Haqiqiy HEMIS REST API mijozi (faqat o'qish).

HEMIS javoblari odatda quyidagi ko'rinishda bo'ladi:

    {"success": true, "error": null,
     "data": {"items": [...], "pagination": {"page": 1, "pageCount": 7, ...}}}

Ishlatilgan endpointlar (batafsil: docs/HEMIS_API.md):
    GET  /rest/v1/data/student-list
    GET  /rest/v1/data/employee-list
    GET  /rest/v1/data/attendance-list
    GET  /rest/v1/data/student-grade-list
    GET  /rest/v1/data/schedule-list
    POST {talaba kabineti}/rest/v1/auth/login     (talaba login/paroli bilan kirish)
    GET  {talaba kabineti}/rest/v1/account/me
"""
from __future__ import annotations

import logging
import time
from datetime import date, datetime, time as dtime
from typing import Any, Iterator
from zoneinfo import ZoneInfo

import httpx

from app.config import Settings
from app.hemis.base import (
    AttendanceRec, ContractRec, EmployeeRec, GradeRec, HemisError, RoomRec, ScheduleRec, StudentProfile,
    StudentRec, TutorGroupRec,
)

log = logging.getLogger(__name__)


def _g(d: Any, *path, default=None):
    """Ichma-ich lug'atdan xavfsiz qiymat olish: _g(item, "group", "id")."""
    for key in path:
        if not isinstance(d, dict):
            return default
        d = d.get(key)
        if d is None:
            return default
    return d


def _int(v) -> int | None:
    try:
        return int(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _float(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


class HemisApiSource:
    name = "api"

    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None):
        self.s = settings
        self.tz = ZoneInfo(settings.timezone)
        if not settings.hemis_api_token:
            raise HemisError("HEMIS_API_TOKEN berilmagan. .env faylni tekshiring yoki HEMIS_MODE=mock qiling.")
        self.http = httpx.Client(
            base_url=settings.hemis_employee_url.rstrip("/"),
            headers={"Authorization": f"Bearer {settings.hemis_api_token}", "Accept": "application/json"},
            timeout=settings.hemis_timeout,
            verify=settings.hemis_verify_ssl,
            transport=transport,
        )
        self._student_http = httpx.Client(
            base_url=settings.hemis_student_url.rstrip("/"),
            headers={"Accept": "application/json"},
            timeout=30,
            verify=settings.hemis_verify_ssl,
            transport=transport,
        )

    # ---------- yordamchi ----------
    def _date(self, ts) -> date | None:
        if ts in (None, ""):
            return None
        if isinstance(ts, (int, float)) or str(ts).isdigit():
            return datetime.fromtimestamp(int(ts), self.tz).date()
        try:
            return date.fromisoformat(str(ts)[:10])
        except ValueError:
            return None

    def _ts(self, d: date, end=False) -> int:
        return int(datetime.combine(d, dtime.max if end else dtime.min, self.tz).timestamp())

    def education_year(self) -> str:
        if self.s.hemis_education_year:
            return self.s.hemis_education_year
        today = date.today()
        return str(today.year if today.month >= 8 else today.year - 1)

    def _get(self, path: str, params: dict) -> dict:
        for attempt in range(4):
            try:
                r = self.http.get(path, params=params)
                if r.status_code in (429, 502, 503, 504):
                    raise httpx.HTTPStatusError("vaqtinchalik xato", request=r.request, response=r)
                r.raise_for_status()
                body = r.json()
                if body.get("success") is False:
                    raise HemisError(f"{path}: {body.get('error')}")
                return body.get("data") or {}
            except (httpx.TransportError, httpx.HTTPStatusError) as e:
                if attempt == 3 or (isinstance(e, httpx.HTTPStatusError) and e.response.status_code < 429):
                    raise HemisError(f"{path}: {e}") from e
                time.sleep(2 ** attempt)
        raise HemisError(path)  # pragma: no cover

    def _paged(self, path: str, params: dict | None = None) -> Iterator[dict]:
        page = 1
        while True:
            data = self._get(path, {**(params or {}), "page": page, "limit": self.s.hemis_page_size})
            items = data.get("items") if isinstance(data, dict) else data
            yield from items or []
            page_count = _g(data, "pagination", "pageCount", default=1) if isinstance(data, dict) else 1
            if not items or page >= int(page_count or 1):
                break
            page += 1

    # ---------- ma'lumotlar ----------
    def students(self) -> Iterator[StudentRec]:
        params = {}
        if self.s.hemis_student_status:
            params["_student_status"] = self.s.hemis_student_status
        for it in self._paged("/rest/v1/data/student-list", params):
            yield StudentRec(
                id=int(it["id"]),
                student_id_number=str(it.get("student_id_number") or ""),
                full_name=it.get("full_name") or it.get("short_name") or "",
                group_id=_int(_g(it, "group", "id")),
                group_name=_g(it, "group", "name", default=""),
                faculty_id=_int(_g(it, "department", "id")),
                faculty_name=_g(it, "department", "name", default=""),
                level=_g(it, "level", "name", default=""),
                specialty=_g(it, "specialty", "name", default=""),
                status=_g(it, "studentStatus", "name", default=""),
                phone=str(it.get("phone") or ""),
                avg_gpa=_float(it.get("avg_gpa")) if it.get("avg_gpa") not in (None, "") else None,
                birth_date=self._date(it.get("birth_date")),
                gender=_g(it, "gender", "name", default=""),
                citizenship=_g(it, "citizenship", "name", default=""),
                province=_g(it, "province", "name", default=""),
                district=_g(it, "district", "name", default=""),
                address=str(it.get("address") or ""),
                accommodation=_g(it, "accommodation", "name", default=""),
                social_category=_g(it, "socialCategory", "name", default=""),
                email=str(it.get("email") or ""),
                education_form=_g(it, "educationForm", "name", default=""),
                payment_form=_g(it, "paymentForm", "name", default=""),
            )

    def employees(self) -> Iterator[EmployeeRec]:
        for it in self._paged("/rest/v1/data/employee-list", {"type": "all"}):
            yield EmployeeRec(
                id=int(it["id"]),
                full_name=it.get("full_name") or "",
                short_name=it.get("short_name") or "",
                employee_id_number=str(it.get("employee_id_number") or ""),
                faculty_id=_int(_g(it, "department", "id")),
                faculty_name=_g(it, "department", "name", default=""),
                position=_g(it, "staffPosition", "name", default=""),
                # O'qituvchining "department"i odatda kafedra bo'ladi (structureType = kafedra)
                kafedra_id=_int(_g(it, "department", "id")) if "kafedra" in str(_g(it, "department", "structureType", "name", default="")).lower() or _g(it, "department", "structureType", "code", default="") == "12" else None,
                kafedra_name=_g(it, "department", "name", default=""),
            )

    def attendance(self) -> Iterator[AttendanceRec]:
        for it in self._paged("/rest/v1/data/attendance-list", {"_education_year": self.education_year()}):
            sid = _int(_g(it, "student", "id")) or _int(it.get("_student"))
            d = self._date(it.get("lesson_date"))
            if not sid or not d:
                continue
            yield AttendanceRec(
                hemis_id=_int(it.get("id")),
                student_id=sid,
                lesson_date=d,
                absent_on=_float(it.get("absent_on")),
                absent_off=_float(it.get("absent_off")),
                subject_id=_int(_g(it, "subject", "id")),
                subject_name=_g(it, "subject", "name", default=""),
                employee_id=_int(_g(it, "employee", "id")),
                group_id=_int(_g(it, "group", "id")),
                lesson_pair=str(_g(it, "lessonPair", "name", default="")),
                training_type=_g(it, "trainingType", "name", default=""),
                semester_code=str(_g(it, "semester", "code", default="")),
                semester_current=bool(_g(it, "semester", "current", default=False)),
                education_year=str(_g(it, "semester", "education_year", "code", default="") or _g(it, "educationYear", "code", default="")),
                education_year_current=bool(_g(it, "semester", "education_year", "current", default=False)),
            )

    def grades(self) -> Iterator[GradeRec]:
        for it in self._paged("/rest/v1/data/student-grade-list", {"_education_year": self.education_year()}):
            sid = _int(_g(it, "student", "id")) or _int(it.get("_student"))
            if not sid:
                continue
            exam = _g(it, "examType", "name", default="") or _g(it, "finalExamType", "name", default="")
            exam_code = str(_g(it, "examType", "code", default=""))
            yield GradeRec(
                student_id=sid,
                subject_id=_int(_g(it, "subject", "id")),
                subject_name=_g(it, "subject", "name", default=""),
                exam_type=exam,
                grade=_float(it.get("grade")),
                max_grade=_float(it.get("max_ball") or it.get("max_grade") or 100) or 100,
                # HEMIS'da yakuniy nazorat odatda examType.code = "13"
                is_final=exam_code == "13" or "yakuniy" in exam.lower(),
                semester_code=str(_g(it, "semester", "code", default="")),
                semester_name=_g(it, "semester", "name", default=""),
            )

    def schedule(self, date_from: date, date_to: date) -> Iterator[ScheduleRec]:
        params = {"lesson_date_from": self._ts(date_from), "lesson_date_to": self._ts(date_to, end=True)}
        for it in self._paged("/rest/v1/data/schedule-list", params):
            d = self._date(it.get("lesson_date"))
            if not d or not it.get("id"):
                continue
            yield ScheduleRec(
                id=int(it["id"]),
                lesson_date=d,
                group_id=_int(_g(it, "group", "id")),
                subject_id=_int(_g(it, "subject", "id")),
                subject_name=_g(it, "subject", "name", default=""),
                employee_id=_int(_g(it, "employee", "id")),
                employee_name=_g(it, "employee", "name", default=""),
                lesson_pair=str(_g(it, "lessonPair", "name", default="")),
                start_time=_g(it, "lessonPair", "start_time", default=""),
                end_time=_g(it, "lessonPair", "end_time", default=""),
                auditorium=_g(it, "auditorium", "name", default=""),
                training_type=_g(it, "trainingType", "name", default=""),
            )

    def _optional(self, endpoint: str) -> Iterator[dict]:
        """Ixtiyoriy endpoint: universitet HEMIS'ida bo'lmasa (404/403) jim o'tkazib yuboriladi."""
        if not endpoint:
            return
        path, _, query = endpoint.partition("?")
        params = dict(p.split("=", 1) for p in query.split("&") if "=" in p)
        try:
            yield from self._paged(path, params)
        except HemisError as e:
            log.warning("Ixtiyoriy endpoint %s o'tkazib yuborildi: %s", endpoint, e)

    def tutor_groups(self) -> Iterator[TutorGroupRec]:
        """Kuratorlar. Javob ikki ko'rinishda bo'lishi mumkin:
        xodim + uning guruhlari (tutorGroups/groups), yoki guruh + uning tyutori (tutor)."""
        for it in self._optional(self.s.hemis_tutor_endpoint):
            groups = it.get("tutorGroups") or it.get("groups")
            if isinstance(groups, list) and it.get("id"):
                for g in groups:
                    if _int(_g(g, "id")):
                        yield TutorGroupRec(employee_id=int(it["id"]), group_id=int(g["id"]), group_name=g.get("name", ""))
            elif _int(_g(it, "tutor", "id")) and it.get("id"):
                yield TutorGroupRec(employee_id=int(it["tutor"]["id"]), group_id=int(it["id"]), group_name=it.get("name", ""))

    def contracts(self) -> Iterator[ContractRec]:
        for it in self._optional(self.s.hemis_contract_endpoint):
            sid = _int(_g(it, "student", "id")) or _int(it.get("_student")) or _int(it.get("student_id"))
            if not sid:
                continue
            amount = _float(it.get("contract_sum") or it.get("amount") or it.get("summa"))
            paid = _float(it.get("paid_sum") or it.get("paid") or it.get("payment_sum"))
            debt = it.get("debt") if it.get("debt") is not None else it.get("debit")
            yield ContractRec(
                student_id=sid,
                education_year=str(_g(it, "educationYear", "code", default="") or _g(it, "education_year", "code", default="")
                                   or it.get("education_year") or self.education_year()),
                amount=amount, paid=paid, debt=_float(debt) if debt is not None else max(amount - paid, 0),
                contract_number=str(it.get("number") or it.get("contract_number") or ""),
            )

    def rooms(self) -> Iterator[RoomRec]:
        for it in self._optional(self.s.hemis_auditorium_endpoint):
            name = it.get("name") or it.get("code")
            if not name:
                continue
            yield RoomRec(name=str(name), building=_g(it, "building", "name", default="") or "",
                          capacity=_int(it.get("volume") or it.get("capacity")),
                          type=_g(it, "auditoriumType", "name", default="") or "")

    # ---------- talaba kirishi ----------
    def student_login(self, login: str, password: str) -> StudentProfile:
        try:
            r = self._student_http.post("/rest/v1/auth/login", json={"login": login, "password": password})
            body = r.json()
        except (httpx.HTTPError, ValueError) as e:
            raise HemisError("HEMIS bilan aloqa yo'q") from e
        token = _g(body, "data", "token")
        if not body.get("success") or not token:
            raise HemisError("Login yoki parol noto'g'ri")
        me = self._student_http.get("/rest/v1/account/me", headers={"Authorization": f"Bearer {token}"}).json()
        d = me.get("data") or {}
        return StudentProfile(
            login=login,
            full_name=d.get("full_name") or d.get("short_name") or login,
            student_id_number=str(d.get("student_id_number") or login),
            hemis_id=_int(d.get("id")),
            extra=d,
        )
