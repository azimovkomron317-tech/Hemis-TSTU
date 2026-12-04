"""Imtihonlar, e'lonlar, QR-davomat, so'rovnoma va kafedralar reytingi."""
import re
from datetime import date, timedelta

from sqlalchemy import select

from app.config import get_settings
from app.models import Grade, QrCheckin, QrSession, Student, SurveyDone, SurveyResponse, TutorGroup, User
from app.routes.extra import _window, qr_token


def _csrf(html: str) -> str:
    return re.search(r'name="csrf" value="([^"]+)"', html).group(1)


def _login_student(client, st):
    client.post("/login/student", data={"login": st.student_id_number, "password": "demo", "csrf": _csrf(client.get("/login").text)})


def test_kafedra_rating(client, db):
    from app import services as sv

    _, kaf, _ = sv.mastery(db, get_settings())
    assert len(kaf) >= 10
    assert kaf[0].avg_pct >= kaf[-1].avg_pct
    client.get("/login/demo/dean")
    page = client.get("/dean/ozlashtirish")
    assert page.status_code == 200 and "Kafedralar reytingi" in page.text and "(top 10)" in page.text
    assert page.text.count("kafedrasi</td>") == 10
    assert client.get("/dean/ozlashtirish?all=1").text.count("kafedrasi</td>") == len(kaf)


def test_exam_flow(client, db):
    g = db.scalar(select(Grade).where(Grade.is_final.is_(True)))
    st = db.get(Student, g.student_id)
    client.get("/login/demo/dean")
    page = client.get("/imtihonlar").text
    client.post("/imtihonlar", data={"csrf": _csrf(page), "group_id": st.group_id, "subject_id": g.subject_id,
                                     "exam_type": "Yakuniy nazorat", "day": (date.today() + timedelta(days=5)).isoformat(),
                                     "start_time": "09:00", "room": "2-108", "examiner": "Jumayev J."})
    page = client.get("/imtihonlar").text
    eid = re.search(r'/imtihonlar/(\d+)/natija', page).group(1)
    client.cookies.clear()
    _login_student(client, st)
    p = client.get("/imtihonlar").text
    assert "2-108" in p and "lon qilinmagan" in p
    client.cookies.clear()
    client.get("/login/demo/dean")
    client.post(f"/imtihonlar/{eid}/natija", data={"csrf": _csrf(client.get("/imtihonlar").text)})
    client.cookies.clear()
    _login_student(client, st)
    assert f"{g.grade:g} / {g.max_grade:g}" in client.get("/imtihonlar").text


def test_announcement_targeting(client, db):
    a_st = db.scalar(select(Student).where(Student.group_id == 101))
    b_st = db.scalar(select(Student).where(Student.group_id == 201))
    client.get("/login/demo/dean")
    page = client.get("/elonlar").text
    client.post("/elonlar", data={"csrf": _csrf(page), "title": "KI-21-22 uchun majlis", "body": "Juma 14:00",
                                  "target": "group", "target_value": "101"})
    client.cookies.clear()
    _login_student(client, a_st)
    assert "KI-21-22 uchun majlis" in client.get("/elonlar").text
    assert "KI-21-22 uchun majlis" in client.get("/me").text
    client.cookies.clear()
    _login_student(client, b_st)
    assert "KI-21-22 uchun majlis" not in client.get("/elonlar").text


def test_tutor_announces_only_own_group(client, db):
    client.get("/login/demo/tutor")
    page = client.get("/elonlar").text
    r = client.post("/elonlar", data={"csrf": _csrf(page), "title": "x", "target": "all"})
    assert r.status_code == 403


def _make_session(db, teacher: User, gid: int) -> QrSession:
    from datetime import datetime

    q = QrSession(teacher_id=teacher.id, group_ids=[gid], subject="Test", secret="s" * 32,
                  created_at=datetime.now(), expires_at=datetime.now() + timedelta(minutes=10))
    db.add(q)
    db.commit()
    return q


def test_qr_checkin_rules(client, db):
    from fastapi.testclient import TestClient

    from app.main import app

    client.get("/login/demo/teacher")
    teacher = db.scalar(select(User).where(User.role == "teacher").order_by(User.last_login_at.desc()))
    gid = 101
    q = _make_session(db, teacher, gid)
    s1, s2 = db.scalars(select(Student).where(Student.group_id == gid).order_by(Student.id).limit(2)).all()
    outsider = db.scalar(select(Student).where(Student.group_id == 201))
    tok = qr_token(q, _window())

    # 1) talaba o'z telefonidan belgilaydi
    c1 = TestClient(app)
    _login_student(c1, s1)
    page = c1.get(f"/q/{q.id}?t={tok}")
    r = c1.post(f"/q/{q.id}", data={"csrf": _csrf(page.text), "t": tok})
    assert "Belgilandingiz" in r.text
    # 2) o'sha telefondan o'rtog'ini belgilab bo'lmaydi
    c1.cookies.delete("hp_session")
    _login_student(c1, s2)
    page = c1.get(f"/q/{q.id}?t={tok}")
    r = c1.post(f"/q/{q.id}", data={"csrf": _csrf(page.text), "t": tok})
    assert r.status_code == 403 and "boshqa talaba" in r.text
    # 3) s1 akkaunti boshqa telefondan kira olmaydi (telefon bog'langan)
    c2 = TestClient(app)
    _login_student(c2, s1)
    page = c2.get(f"/q/{q.id}?t={tok}")
    r = c2.post(f"/q/{q.id}", data={"csrf": _csrf(page.text), "t": tok})
    assert r.status_code == 403 and "boshqa telefonga" in r.text
    q2 = _make_session(db, teacher, gid)
    tok2 = qr_token(q2, _window())
    page = c2.get(f"/q/{q2.id}?t={tok2}")
    r = c2.post(f"/q/{q2.id}", data={"csrf": _csrf(page.text), "t": tok2})
    assert r.status_code == 403 and "boshqa telefonga" in r.text
    # 4) eskirgan kod va begona guruh
    c3 = TestClient(app)
    _login_student(c3, outsider)
    page = c3.get(f"/q/{q.id}?t={tok}")
    assert c3.post(f"/q/{q.id}", data={"csrf": _csrf(page.text), "t": tok}).status_code == 403
    c4 = TestClient(app)
    s3 = db.scalars(select(Student).where(Student.group_id == gid).order_by(Student.id).offset(2).limit(1)).one()
    _login_student(c4, s3)
    page = c4.get(f"/q/{q.id}?t=old")
    assert "eskirgan" in c4.post(f"/q/{q.id}", data={"csrf": _csrf(page.text), "t": qr_token(q, _window() - 10)}).text
    assert len(db.scalars(select(QrCheckin).where(QrCheckin.session_id == q.id)).all()) == 1
    # o'qituvchi ekrani
    assert client.get(f"/qr/{q.id}/kod").json()["count"] == 1


def test_qr_geofence(client, db, monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app

    s = get_settings()
    monkeypatch.setattr(s, "campus_lat", 41.3385)
    monkeypatch.setattr(s, "campus_lon", 69.3346)
    client.get("/login/demo/teacher")
    teacher = db.scalar(select(User).where(User.role == "teacher").order_by(User.last_login_at.desc()))
    q = _make_session(db, teacher, 102)
    st = db.scalars(select(Student).where(Student.group_id == 102).order_by(Student.id.desc()).limit(1)).one()
    c = TestClient(app)
    _login_student(c, st)
    tok = qr_token(q, _window())
    page = c.get(f"/q/{q.id}?t={tok}")
    r = c.post(f"/q/{q.id}", data={"csrf": _csrf(page.text), "t": tok, "lat": "39.65", "lon": "66.96"})  # Samarqand
    assert r.status_code == 403 and "hududida emassiz" in r.text
    r = c.post(f"/q/{q.id}", data={"csrf": _csrf(page.text), "t": tok, "lat": "41.3388", "lon": "69.3350"})
    assert "Belgilandingiz" in r.text


def test_survey_anonymous(client, db):
    client.get("/login/demo/dean")
    page = client.get("/sorovnoma").text
    client.post("/sorovnoma", data={"csrf": _csrf(page), "title": "Test so'rovnoma"})
    sid = int(re.search(r'/sorovnoma/(\d+)/natija', client.get("/sorovnoma").text).group(1))
    students = db.scalars(select(Student).where(Student.group_id == 103).limit(3)).all()
    eid = None
    for st in students:
        client.cookies.clear()
        _login_student(client, st)
        p = client.get("/sorovnoma").text
        eid = eid or int(re.search(rf'/sorovnoma/{sid}/baho/(\d+)', p).group(1))
        f = client.get(f"/sorovnoma/{sid}/baho/{eid}").text
        client.post(f"/sorovnoma/{sid}/baho/{eid}", data={"csrf": _csrf(f), **{f"q{i}": "5" for i in range(1, 6)},
                                                          "comment": "Zo'r"})
        # takroriy baholash mumkin emas
        assert client.post(f"/sorovnoma/{sid}/baho/{eid}", data={"csrf": _csrf(f), **{f"q{i}": "1" for i in range(1, 6)}}).status_code == 400
    rows = db.scalars(select(SurveyResponse).where(SurveyResponse.survey_id == sid)).all()
    assert len(rows) == 3 and not hasattr(rows[0], "student_id")
    assert len(db.scalars(select(SurveyDone).where(SurveyDone.survey_id == sid)).all()) == 3
    client.cookies.clear()
    client.get("/login/demo/dean")
    res = client.get(f"/sorovnoma/{sid}/natija").text
    assert "5.00" in res


def test_dean_panel(client, db):
    r = client.get("/login/demo/dean", follow_redirects=False)
    assert r.headers["location"] == "/dean/panel"
    page = client.get("/dean/panel")
    assert page.status_code == 200
    assert "Fakultet holati" in page.text and "Davomat holati" in page.text


def test_dean_panel_forbidden_for_student(client, db):
    client.get("/login/demo/student")
    assert client.get("/dean/panel").status_code == 403
