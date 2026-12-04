"""Kurator, ota-ona, Telegram bot, haftalik hisobot, grafik va reyting."""
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app import telegram
from app.config import get_settings
from app.models import Contract, ParentContact, Student, TutorGroup, User
from app.reports import build_text, last_week
from tests.conftest import csrf_of


@pytest.fixture
def tg(monkeypatch):
    """Telegramni yoqib, yuborilgan xabarlarni ro'yxatga yig'adi."""
    s = get_settings()
    monkeypatch.setattr(s, "telegram_bot_token", "x")
    monkeypatch.setattr(s, "telegram_bot_username", "test_bot")
    sent = []
    monkeypatch.setattr(telegram, "send_message", lambda _s, chat, text: sent.append((chat, text)) or True)
    return sent


def test_tutor_role_and_scope(client, db):
    client.get("/login/demo/tutor")
    user = db.scalar(select(User).where(User.role == "tutor"))
    assert user is not None
    own = {t.group_id for t in db.scalars(select(TutorGroup).where(TutorGroup.employee_id == user.employee_id))}
    page = client.get("/teacher")
    assert "Kuratorlik guruhlarim" in page.text
    for gid in own:
        assert client.get(f"/group/{gid}").status_code == 200
    other = db.scalar(select(Student).where(Student.group_id.not_in(own)))
    assert client.get(f"/student/{other.id}").status_code == 404
    assert client.get("/dean").status_code == 403


def test_contract_on_student_page(client, db):
    c = db.scalar(select(Contract).where(Contract.debt > 0))
    st = db.get(Student, c.student_id)
    tok = csrf_of(client)
    client.post("/login/student", data={"login": st.student_id_number, "password": "demo", "csrf": tok})
    assert "Qarzdorlik bor" in client.get("/me").text


def test_parent_link_and_bot(client, db, tg):
    st = db.scalar(select(Student).order_by(Student.id))
    tok = csrf_of(client)
    client.post("/login/student", data={"login": st.student_id_number, "password": "demo", "csrf": tok})
    page = client.get("/me")
    csrf = page.text.split('name="csrf" value="')[1].split('"')[0]
    r = client.post(f"/student/{st.id}/parent-link", data={"csrf": csrf}, follow_redirects=False)
    assert r.status_code == 303, r.text[:300]
    page = client.get("/me").text
    link = page.split("https://t.me/test_bot?start=")[1].split("<")[0]
    assert link.startswith("p_")
    r = client.post("/telegram/webhook", json={"message": {"text": f"/start {link}", "chat": {"id": 777},
                                                          "from": {"first_name": "Ona"}}})
    assert r.status_code == 200
    assert db.scalar(select(ParentContact).where(ParentContact.chat_id == "777", ParentContact.student_id == st.id))
    tg.clear()
    client.post("/telegram/webhook", json={"message": {"text": "/soat", "chat": {"id": 777}}})
    assert tg and st.full_name in tg[0][1] and "soat" in tg[0][1]
    # havola bir martalik
    tg.clear()
    client.post("/telegram/webhook", json={"message": {"text": f"/start {link}", "chat": {"id": 778}}})
    assert "eskirgan" in tg[0][1]


def test_parent_alert_sent(db, tg):
    from app.alerts import process_alerts
    from app.models import AlertLog

    s = get_settings()
    from app.services import students_with_hours

    crit = students_with_hours(db, s, min_hours=s.critical_threshold)[0].student
    db.add(ParentContact(student_id=crit.id, chat_id="555"))
    db.query(AlertLog).filter(AlertLog.student_id == crit.id).delete()
    db.commit()
    res = process_alerts(db, s)
    assert res["parents"] >= 1
    assert any(chat == "555" and "ota-ona" in text for chat, text in tg)


def test_weekly_report_text(db):
    s = get_settings()
    start, end = last_week(date.today())
    txt = build_text(db, s, start, end)
    assert txt and "Haftalik davomat hisoboti" in txt


def test_stats_and_rating_pages(client):
    client.get("/login/demo/dean")
    st = client.get("/dean/stats")
    assert st.status_code == 200 and "colbar" in st.text
    rt = client.get("/dean/rating?by=faculty")
    assert rt.status_code == 200 and "fakulteti" in rt.text
    client.get("/login/demo/teacher")
    assert client.get("/dean/rating").status_code == 403


def test_weekly_absence_buckets(db):
    from app.services import weekly_absence

    rows = weekly_absence(db, get_settings(), weeks=4)
    assert len(rows) == 4 and all(isinstance(d, date) for d, _ in rows)
    assert rows[-1][0] <= date.today() < rows[-1][0] + timedelta(days=7)
