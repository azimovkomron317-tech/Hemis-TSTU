"""Haqiqiy HEMIS mijozini soxta HTTP javoblar bilan tekshirish."""
import httpx

from app.config import Settings
from app.hemis.client import HemisApiSource


def handler(request: httpx.Request) -> httpx.Response:
    if "/data/" in request.url.path:
        assert request.headers["authorization"] == "Bearer T"
    page = int(request.url.params.get("page", 1))
    if request.url.path == "/rest/v1/data/student-list":
        items = [{"id": page, "full_name": f"Talaba {page}", "student_id_number": f"30{page}",
                  "group": {"id": 7, "name": "G-1"}, "department": {"id": 3, "name": "F"}}]
        return httpx.Response(200, json={"success": True, "data": {"items": items, "pagination": {"pageCount": 2}}})
    if request.url.path == "/rest/v1/data/attendance-list":
        items = [{"id": 99, "student": {"id": 1}, "subject": {"id": 5, "name": "Fizika"}, "absent_on": 0, "absent_off": 2,
                  "lesson_date": 1764720000, "lessonPair": {"name": "1"},
                  "semester": {"code": "13", "current": True, "education_year": {"code": "2026", "current": True}}}]
        return httpx.Response(200, json={"success": True, "data": {"items": items, "pagination": {"pageCount": 1}}})
    if request.url.path == "/rest/v1/auth/login":
        return httpx.Response(200, json={"success": True, "data": {"token": "abc"}})
    if request.url.path == "/rest/v1/account/me":
        return httpx.Response(200, json={"success": True, "data": {"id": 1, "full_name": "Talaba 1", "student_id_number": "301"}})
    if request.url.path == "/rest/v1/data/employee-list" and request.url.params.get("type") == "tutor":
        items = [{"id": 9, "full_name": "Kurator", "tutorGroups": [{"id": 7, "name": "G-1"}, {"id": 8, "name": "G-2"}]}]
        return httpx.Response(200, json={"success": True, "data": {"items": items, "pagination": {"pageCount": 1}}})
    return httpx.Response(404)


def make():
    s = Settings(hemis_mode="api", hemis_api_token="T", hemis_employee_url="https://h.test", hemis_student_url="https://s.test")
    return HemisApiSource(s, transport=httpx.MockTransport(handler))


def test_pagination_and_mapping():
    students = list(make().students())
    assert [s.id for s in students] == [1, 2]
    assert students[0].group_name == "G-1" and students[0].faculty_id == 3


def test_attendance_mapping():
    (a,) = list(make().attendance())
    assert a.student_id == 1 and a.absent_off == 2 and a.semester_current and a.education_year == "2026"


def test_student_login():
    p = make().student_login("301", "x")
    assert p.hemis_id == 1 and p.full_name == "Talaba 1"


def test_tutor_groups_mapping():
    assert [(t.employee_id, t.group_id) for t in make().tutor_groups()] == [(9, 7), (9, 8)]


def test_missing_optional_endpoint_is_skipped():
    assert list(make().contracts()) == []
