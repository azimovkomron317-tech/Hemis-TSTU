"""Talaba anketasi: kim ko'radi, kim tahrirlaydi, tarix va eksport."""
import re

from sqlalchemy import select

from app.models import Student, StudentInfoChange, TutorGroup, User


def _csrf(html: str) -> str:
    return re.search(r'name="csrf" value="([^"]+)"', html).group(1)


def _tutor(client, db):
    client.get("/login/demo/tutor")
    u = db.scalar(select(User).where(User.role == "tutor", User.login.like("e:%")).order_by(User.last_login_at.desc()))
    own = {t.group_id for t in db.scalars(select(TutorGroup).where(TutorGroup.employee_id == u.employee_id))}
    return u, own


def test_tutor_edits_own_student_with_history(client, db):
    u, own = _tutor(client, db)
    st = db.scalar(select(Student).where(Student.group_id.in_(own)))
    page = client.get(f"/student/{st.id}/anketa")
    assert page.status_code == 200 and "Kurator anketasi" in page.text and "HEMIS ma'lumotlari" in page.text
    r = client.post(f"/student/{st.id}/anketa", data={
        "csrf": _csrf(page.text), "residence_type": "Ijara", "current_address": "Chilonzor 5",
        "family_status": "Chala yetim (otasi yo'q)", "mother_name": "Karimova Dilnoza", "mother_phone": "+998901234567",
        "siblings": "3", "low_income": "1", "father_name": "", "phone": "+998911112233",
    }, follow_redirects=False)
    assert r.status_code == 303 and "saved=" in r.headers["location"]
    page = client.get(f"/student/{st.id}/anketa").text
    assert "Chilonzor 5" in page and "zgarishlar tarixi" in page
    changes = db.scalars(select(StudentInfoChange).where(StudentInfoChange.student_id == st.id)).all()
    assert {c.field for c in changes} >= {"residence_type", "mother_name", "low_income"}
    assert all(c.user_id == u.id for c in changes)
    # filtr va eksport
    lst = client.get("/anketa?residence=Ijara")
    assert lst.status_code == 200 and st.full_name in lst.text
    csv = client.get("/anketa/export.csv?flag=low_income").text
    assert st.full_name in csv and "Chala yetim" in csv


def test_tutor_cannot_touch_other_groups(client, db):
    _, own = _tutor(client, db)
    other = db.scalar(select(Student).where(Student.group_id.not_in(own)))
    assert client.get(f"/student/{other.id}/anketa").status_code == 404
    page = client.get("/anketa")
    csrf = _csrf(page.text)
    assert client.post(f"/student/{other.id}/anketa", data={"csrf": csrf, "residence_type": "Ijara"}).status_code == 404
    assert other.full_name not in page.text


def test_teacher_cannot_see_anketa(client, db):
    client.get("/login/demo/teacher")
    assert client.get("/anketa").status_code == 403
    st = db.scalar(select(Student))
    assert client.get(f"/student/{st.id}/anketa").status_code == 404


def test_student_sees_own_readonly(client, db):
    st = db.scalar(select(Student).order_by(Student.id.desc()))
    tok = _csrf(client.get("/login").text)
    client.post("/login/student", data={"login": st.student_id_number, "password": "demo", "csrf": tok})
    page = client.get(f"/student/{st.id}/anketa")
    assert page.status_code == 200 and "<form method=\"post\" class=\"anketa\">" not in page.text
    assert client.post(f"/student/{st.id}/anketa", data={"csrf": _csrf(page.text)}).status_code == 404


def test_dean_sees_all(client, db):
    client.get("/login/demo/dean")
    page = client.get("/anketa")
    assert page.status_code == 200 and "108 ta talaba" in page.text


def test_completeness_skips_missing_parent():
    from app.anketa import completeness

    base = {"residence_type": "Ijara", "current_address": "x", "phone": "1", "mother_name": "a", "mother_phone": "1"}
    assert completeness({**base, "family_status": "Chala yetim (otasi yo'q)"}) == 100
    assert completeness({**base, "family_status": "To'liq oila"}) < 100
