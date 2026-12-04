"""Onlayn ariza, murojaat va xonalar bandligi."""
import re
from datetime import date

from sqlalchemy import select

from app.models import Student, Ticket, TutorGroup


def _csrf(html: str) -> str:
    return re.search(r'name="csrf" value="([^"]+)"', html).group(1)


def _login_student(client, st):
    client.post("/login/student", data={"login": st.student_id_number, "password": "demo", "csrf": _csrf(client.get("/login").text)})


def test_student_submits_ariza_and_dean_approves(client, db):
    st = db.scalar(select(Student).order_by(Student.id).offset(5))
    _login_student(client, st)
    page = client.get("/arizalar")
    assert page.status_code == 200 and "lumotnoma olish" in page.text
    form = client.get("/arizalar/yangi?type=sababli").text
    # hujjatsiz yuborib bo'lmaydi
    r = client.post("/arizalar/yangi", data={"csrf": _csrf(form), "type": "sababli", "date_from": "2026-11-10",
                                             "date_to": "2026-11-12", "reason": "kasallik"})
    assert r.status_code == 400
    r = client.post("/arizalar/yangi", data={"csrf": _csrf(form), "type": "sababli", "date_from": "2026-11-10",
                                             "date_to": "2026-11-12", "reason": "kasallik"},
                    files={"file": ("spravka.pdf", b"%PDF-1.4 test", "application/pdf")}, follow_redirects=False)
    assert r.status_code == 303
    tid = int(r.headers["location"].rsplit("/", 1)[1])
    t = db.get(Ticket, tid)
    assert t.kind == "ariza" and "kasallik" in t.body and t.status == "new"
    assert "ARIZA" in client.get(f"/arizalar/{tid}/chop").text
    file_link = re.search(r'href="/fayl/(\d+)"', client.get(f"/arizalar/{tid}").text).group(1)
    assert client.get(f"/fayl/{file_link}").content == b"%PDF-1.4 test"
    # boshqa talaba ko'ra olmaydi
    other = db.scalar(select(Student).order_by(Student.id).offset(6))
    client.cookies.clear()
    _login_student(client, other)
    assert client.get(f"/arizalar/{tid}").status_code == 404
    assert client.get(f"/fayl/{file_link}").status_code == 404
    # dekanat tasdiqlaydi
    client.cookies.clear()
    client.get("/login/demo/dean")
    inbox = client.get("/arizalar").text
    assert f"/arizalar/{tid}" in inbox
    page = client.get(f"/arizalar/{tid}").text
    r = client.post(f"/arizalar/{tid}/holat", data={"csrf": _csrf(page), "status": "approved", "resolution": "Tasdiqlandi"})
    assert r.status_code == 200
    db.refresh(t)
    assert t.status == "approved" and t.resolution == "Tasdiqlandi"


def test_bad_file_type_rejected(client, db):
    st = db.scalar(select(Student).order_by(Student.id).offset(7))
    _login_student(client, st)
    form = client.get("/arizalar/yangi?type=malumotnoma").text
    r = client.post("/arizalar/yangi", data={"csrf": _csrf(form), "type": "malumotnoma", "purpose": "bank"},
                    files={"file": ("virus.exe", b"MZ", "application/octet-stream")})
    assert r.status_code == 400


def test_murojaat_to_kurator_routed_to_tutor_only(client, db):
    tg = db.scalar(select(TutorGroup).order_by(TutorGroup.id))
    st = db.scalar(select(Student).where(Student.group_id == tg.group_id))
    _login_student(client, st)
    form = client.get("/murojaat/yangi").text
    r = client.post("/murojaat/yangi", data={"csrf": _csrf(form), "recipient": "kurator", "subject": "Stipendiya",
                                            "text": "Stipendiya qachon tushadi?"}, follow_redirects=False)
    tid = int(r.headers["location"].rsplit("/", 1)[1])
    # dekanat ko'rmaydi (kuratorga yozilgan)
    client.cookies.clear()
    client.get("/login/demo/dean")
    assert client.get(f"/arizalar/{tid}").status_code == 404
    # kurator ko'radi va javob beradi (demo kurator = birinchi biriktirilgan kurator)
    client.cookies.clear()
    client.get("/login/demo/tutor")
    page = client.get(f"/arizalar/{tid}")
    assert page.status_code == 200
    client.post(f"/arizalar/{tid}/javob", data={"csrf": _csrf(page.text), "text": "Har oyning 25-sanasida"})
    t = db.get(Ticket, tid)
    db.refresh(t)
    assert t.status == "answered"


def test_teacher_has_no_tickets(client):
    client.get("/login/demo/teacher")
    assert client.get("/arizalar").status_code == 403


def test_rooms_page(client, db):
    client.get("/login/demo/teacher")
    from app.models import ScheduleItem

    it = db.scalar(select(ScheduleItem).where(ScheduleItem.auditorium != "").order_by(ScheduleItem.lesson_date.desc()))
    page = client.get(f"/xonalar?kun={it.lesson_date.isoformat()}&para={it.lesson_pair}")
    assert page.status_code == 200
    assert it.auditorium in page.text
    free = re.search(r"bo'sh xonalar: (\d+) ta", page.text.replace("&#39;", "'"))
    assert free and int(free.group(1)) > 0
    assert client.get(f"/xonalar?kun={date.today().isoformat()}").status_code == 200
