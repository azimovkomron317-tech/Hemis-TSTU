"""Imtihonlar, e'lonlar, QR-davomat va o'qituvchini baholash so'rovnomasi."""
from __future__ import annotations

import hashlib
import hmac
import html
import io
import math
import secrets
import time
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import services as sv
from app import telegram
from app.config import get_settings
from app.db import get_db
from app.models import (
    Announcement, Employee, Exam, Faculty, Grade, Group, QrCheckin, QrSession, Student, Subject, Survey, SurveyDone,
    SurveyResponse, User,
)
from app.security import current_user, require_roles, verify_csrf
from app.web import render

router = APIRouter()
deanish = require_roles("dean", "admin")
teacherish = require_roles("teacher", "tutor")


def _send_to_students(students: list[Student], db: Session, text: str) -> int:
    s = get_settings()
    ids = [st.id for st in students]
    if not ids or not telegram.enabled(s):
        return 0
    n = 0
    for u in db.scalars(select(User).where(User.student_id.in_(ids), User.telegram_chat_id.is_not(None))):
        n += int(telegram.send_message(s, u.telegram_chat_id, text))
    return n


def _dean_groups(db: Session, user: User):
    q = select(Group).order_by(Group.name)
    if user.role == "dean" and user.faculty_id:
        q = q.where(Group.faculty_id == user.faculty_id)
    return db.scalars(q).all()


# =====================================================================
# Imtihonlar
# =====================================================================

def _visible_group_ids(db: Session, user: User) -> list[int] | None:
    """None = hammasi."""
    if user.role == "admin" or (user.role == "dean" and not user.faculty_id):
        return None
    if user.role == "dean":
        return [g.id for g in _dean_groups(db, user)]
    if user.role in ("teacher", "tutor"):
        return sorted(sv.staff_group_ids(db, user))
    if user.role == "student" and user.student_id:
        st = db.get(Student, user.student_id)
        return [st.group_id] if st and st.group_id else []
    return []


@router.get("/imtihonlar")
def exams_page(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    gids = _visible_group_ids(db, user)
    q = select(Exam).order_by(Exam.date, Exam.start_time)
    if gids is not None:
        q = q.where(Exam.group_id.in_(gids or [-1]))
    exams = db.scalars(q).all()
    results = {}
    if user.role == "student" and user.student_id:
        finals = {g.subject_id: g for g in db.scalars(select(Grade).where(Grade.student_id == user.student_id,
                                                                          Grade.is_final.is_(True)))}
        results = {e.id: finals.get(e.subject_id) for e in exams if e.results_published}
    can_edit = user.role in ("dean", "admin")
    return render(request, "extra/exams.html", user=user, exams=exams, results=results, can_edit=can_edit,
                  today=date.today(), groups=_dean_groups(db, user) if can_edit else [],
                  subjects=db.scalars(select(Subject).order_by(Subject.name)).all() if can_edit else [])


@router.post("/imtihonlar", dependencies=[Depends(verify_csrf)])
def exam_create(group_id: int = Form(...), subject_id: int = Form(...), exam_type: str = Form("Yakuniy nazorat"),
                day: str = Form(...), start_time: str = Form(""), room: str = Form(""), examiner: str = Form(""),
                user: User = Depends(deanish), db: Session = Depends(get_db)):
    g = db.get(Group, group_id)
    if not g or g not in _dean_groups(db, user) or not db.get(Subject, subject_id):
        raise HTTPException(400, "Guruh yoki fan noto'g'ri")
    try:
        d = date.fromisoformat(day)
    except ValueError:
        raise HTTPException(400, "Sana noto'g'ri")
    e = Exam(group_id=g.id, subject_id=subject_id, exam_type=exam_type[:100], date=d, start_time=start_time[:10],
             room=room[:100], examiner=examiner[:255], created_by=user.id)
    db.add(e)
    db.commit()
    students = db.scalars(select(Student).where(Student.group_id == g.id)).all()
    _send_to_students(students, db, f"📅 <b>Imtihon</b>: {html.escape(e.subject.name)} ({html.escape(e.exam_type)})\n"
                                    f"{d:%d.%m.%Y} {html.escape(e.start_time)}, xona {html.escape(e.room or '-')}")
    return RedirectResponse("/imtihonlar", 303)


@router.post("/imtihonlar/{eid}/natija", dependencies=[Depends(verify_csrf)])
def exam_publish(eid: int, user: User = Depends(deanish), db: Session = Depends(get_db)):
    e = db.get(Exam, eid)
    if not e or e.group not in _dean_groups(db, user):
        raise HTTPException(404)
    e.results_published = True
    db.commit()
    s = get_settings()
    for st in db.scalars(select(Student).where(Student.group_id == e.group_id)):
        g = db.scalar(select(Grade).where(Grade.student_id == st.id, Grade.subject_id == e.subject_id, Grade.is_final.is_(True)))
        u = db.scalar(select(User).where(User.student_id == st.id, User.telegram_chat_id.is_not(None)))
        if u and g:
            telegram.send_message(s, u.telegram_chat_id, f"📊 <b>{html.escape(e.subject.name)}</b> natijasi e'lon qilindi: "
                                                         f"<b>{g.grade:g}/{g.max_grade:g}</b>")
    return RedirectResponse("/imtihonlar", 303)


@router.post("/imtihonlar/{eid}/ochirish", dependencies=[Depends(verify_csrf)])
def exam_delete(eid: int, user: User = Depends(deanish), db: Session = Depends(get_db)):
    e = db.get(Exam, eid)
    if e and e.group in _dean_groups(db, user):
        db.delete(e)
        db.commit()
    return RedirectResponse("/imtihonlar", 303)


# =====================================================================
# E'lonlar
# =====================================================================

def announcement_matches(a: Announcement, st: Student) -> bool:
    if a.scope_faculty_id and st.faculty_id != a.scope_faculty_id:
        return False
    if a.target == "faculty":
        return str(st.faculty_id) == a.target_value
    if a.target == "level":
        return st.level == a.target_value
    if a.target == "group":
        return str(st.group_id) == a.target_value
    return True


def announcements_for(db: Session, user: User, limit: int = 50) -> list[Announcement]:
    rows = db.scalars(select(Announcement).order_by(Announcement.id.desc()).limit(500)).all()
    if user.role == "student":
        st = db.get(Student, user.student_id) if user.student_id else None
        return [a for a in rows if st and announcement_matches(a, st)][:limit]
    if user.role == "dean" and user.faculty_id:
        return [a for a in rows if a.scope_faculty_id in (None, user.faculty_id)][:limit]
    if user.role in ("teacher", "tutor"):
        gids = {str(g) for g in sv.staff_group_ids(db, user)}
        return [a for a in rows if a.target in ("all", "faculty", "level") or a.target_value in gids][:limit]
    return rows[:limit]


@router.get("/elonlar")
def ann_page(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    can_post = user.role in ("dean", "admin", "tutor")
    groups = []
    if user.role == "tutor" and user.employee_id:
        groups = sv.groups_by_ids(db, sv.tutor_group_ids(db, user.employee_id))
    elif user.role in ("dean", "admin"):
        groups = _dean_groups(db, user)
    fac_q = select(Faculty).order_by(Faculty.name)
    if user.role == "dean" and user.faculty_id:
        fac_q = fac_q.where(Faculty.id == user.faculty_id)
    levels = sorted({lv for lv in db.scalars(select(Student.level).distinct()) if lv})
    return render(request, "extra/announcements.html", user=user, items=announcements_for(db, user), can_post=can_post,
                  groups=groups, faculties=db.scalars(fac_q).all() if user.role != "tutor" else [], levels=levels)


@router.post("/elonlar", dependencies=[Depends(verify_csrf)])
def ann_create(title: str = Form(...), body: str = Form(""), target: str = Form("all"), target_value: str = Form(""),
               user: User = Depends(require_roles("dean", "admin", "tutor")), db: Session = Depends(get_db)):
    title, body = title.strip()[:250], body.strip()[:5000]
    if not title:
        raise HTTPException(400, "Sarlavha kerak")
    scope = user.faculty_id if user.role == "dean" else None
    label = "Barcha talabalar"
    if user.role == "tutor":
        allowed = {str(g) for g in sv.tutor_group_ids(db, user.employee_id or -1)}
        if target != "group" or target_value not in allowed:
            raise HTTPException(403, "Kurator faqat o'z guruhiga e'lon yoza oladi")
    if target == "faculty":
        f = db.get(Faculty, int(target_value or 0))
        if not f or (scope and f.id != scope):
            raise HTTPException(400, "Fakultet noto'g'ri")
        label = f.name
    elif target == "level":
        label = target_value
    elif target == "group":
        g = db.get(Group, int(target_value or 0))
        if not g or (scope and g.faculty_id != scope):
            raise HTTPException(400, "Guruh noto'g'ri")
        label = f"{g.name} guruhi"
    elif target != "all":
        raise HTTPException(400)
    if scope and target in ("all", "level"):
        f = db.get(Faculty, scope)
        label = f"{label} ({f.name if f else ''})"
    a = Announcement(title=title, body=body, target=target, target_value=target_value, target_label=label,
                     author_id=user.id, scope_faculty_id=scope)
    db.add(a)
    db.flush()
    students = [st for st in db.scalars(select(Student)) if announcement_matches(a, st)]
    a.sent_count = _send_to_students(students, db, f"📢 <b>{html.escape(title)}</b>\n\n{html.escape(body)}")
    db.commit()
    return RedirectResponse("/elonlar", 303)


# =====================================================================
# QR-davomat
# =====================================================================

def _window(now: float | None = None) -> int:
    return int((now or time.time()) // get_settings().qr_rotate_seconds)


def qr_token(session: QrSession, window: int) -> str:
    return hmac.new(session.secret.encode(), str(window).encode(), hashlib.sha256).hexdigest()[:12]


def _token_ok(session: QrSession, token: str) -> bool:
    w = _window()
    # skanerlash va tasdiqlash orasidagi kechikish uchun 2 ta oldingi oyna ham qabul qilinadi
    return any(hmac.compare_digest(token, qr_token(session, w - i)) for i in range(3))


def _distance_m(lat1, lon1, lat2, lon2) -> float:
    r = 6371000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _qr_svg(url: str) -> str:
    import qrcode
    import qrcode.image.svg

    img = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, box_size=12, border=2)
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue().decode()


def _own_session(db: Session, user: User, sid: int) -> QrSession:
    q = db.get(QrSession, sid)
    if not q or not (q.teacher_id == user.id or user.role in ("dean", "admin")):
        raise HTTPException(404)
    return q


@router.get("/qr")
def qr_home(request: Request, user: User = Depends(teacherish), db: Session = Depends(get_db)):
    gids = sorted(sv.staff_group_ids(db, user))
    today = sv.schedule_for_teacher(db, user.employee_id, date.today(), date.today()) if user.employee_id else []
    sessions = db.scalars(select(QrSession).where(QrSession.teacher_id == user.id).order_by(QrSession.id.desc()).limit(20)).all()
    counts = {q.id: len(db.scalars(select(QrCheckin.id).where(QrCheckin.session_id == q.id)).all()) for q in sessions}
    return render(request, "extra/qr_home.html", user=user, groups=sv.groups_by_ids(db, gids), today=today,
                  sessions=sessions, counts=counts, now=datetime.now())


@router.post("/qr", dependencies=[Depends(verify_csrf)])
async def qr_start(request: Request, user: User = Depends(teacherish), db: Session = Depends(get_db)):
    form = await request.form()
    allowed = sv.staff_group_ids(db, user)
    gids = [int(g) for g in form.getlist("group_ids") if str(g).isdigit() and int(g) in allowed]
    if not gids:
        raise HTTPException(400, "Kamida bitta guruh tanlang")
    now = datetime.now()
    q = QrSession(teacher_id=user.id, group_ids=gids, subject=str(form.get("subject", ""))[:250],
                  secret=secrets.token_hex(16), created_at=now,
                  expires_at=now + timedelta(minutes=get_settings().qr_session_minutes))
    db.add(q)
    db.commit()
    return RedirectResponse(f"/qr/{q.id}", 303)


def _checkin_rows(db: Session, q: QrSession):
    return db.scalars(select(QrCheckin).where(QrCheckin.session_id == q.id).order_by(QrCheckin.id)).all()


@router.get("/qr/{sid}")
def qr_show(sid: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = _own_session(db, user, sid)
    groups = sv.groups_by_ids(db, q.group_ids)
    expected = db.scalars(select(Student).where(Student.group_id.in_(q.group_ids)).order_by(Student.full_name)).all()
    rows = _checkin_rows(db, q)
    came = {r.student_id for r in rows}
    active = q.expires_at > datetime.now()
    svg = _qr_svg(f"{get_settings().base_url.rstrip('/')}/q/{q.id}?t={qr_token(q, _window())}") if active else ""
    return render(request, "extra/qr_show.html", user=user, q=q, groups=groups, rows=rows,
                  missing=[s for s in expected if s.id not in came], expected=len(expected), active=active, svg=svg)


@router.get("/qr/{sid}/kod")
def qr_code(sid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = _own_session(db, user, sid)
    active = q.expires_at > datetime.now()
    rows = _checkin_rows(db, q)
    data = {"active": active, "count": len(rows), "left": max(int((q.expires_at - datetime.now()).total_seconds()), 0),
            "names": [r.student.full_name for r in rows][-200:]}
    if active:
        url = f"{get_settings().base_url.rstrip('/')}/q/{q.id}?t={qr_token(q, _window())}"
        data["svg"] = _qr_svg(url)
    return JSONResponse(data)


@router.post("/qr/{sid}/yopish", dependencies=[Depends(verify_csrf)])
def qr_close(sid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = _own_session(db, user, sid)
    q.expires_at = min(q.expires_at, datetime.now())
    db.commit()
    return RedirectResponse(f"/qr/{q.id}", 303)


DEVICE_COOKIE = "hp_dev"


@router.get("/q/{sid}")
def qr_scan_page(sid: int, request: Request, t: str = "", user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = get_settings()
    q = db.get(QrSession, sid)
    resp = render(request, "extra/qr_scan.html", user=user, q=q, t=t,
                  need_geo=s.campus_lat is not None and s.campus_lon is not None,
                  error=None if q else "Sessiya topilmadi")
    if not request.cookies.get(DEVICE_COOKIE):
        resp.set_cookie(DEVICE_COOKIE, secrets.token_hex(16), max_age=3 * 365 * 24 * 3600, httponly=True,
                        samesite="lax", secure=s.base_url.startswith("https"))
    return resp


@router.post("/q/{sid}", dependencies=[Depends(verify_csrf)])
def qr_checkin(sid: int, request: Request, t: str = Form(""), lat: str = Form(""), lon: str = Form(""),
               user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = get_settings()

    def fail(msg: str, code: int = 400):
        return render(request, "extra/qr_scan.html", user=user, q=q, t="", need_geo=False, error=msg, status_code=code)

    q = db.get(QrSession, sid)
    if not q:
        return fail("Sessiya topilmadi", 404)
    if user.role != "student" or not user.student_id:
        return fail("Davomatni faqat talaba belgilaydi", 403)
    st = db.get(Student, user.student_id)
    if q.expires_at <= datetime.now():
        return fail("Davomat yopilgan")
    if not _token_ok(q, t):
        return fail("QR-kod eskirgan. O'qituvchi ekranidagi kodni qaytadan skanerlang.")
    if st.group_id not in q.group_ids:
        return fail("Bu dars sizning guruhingiz uchun emas", 403)
    device = request.cookies.get(DEVICE_COOKIE, "")
    if not device:
        return fail("Qurilma aniqlanmadi. Sahifani qayta oching (cookie yoqilgan bo'lsin).")
    u = db.get(User, user.id)
    if u.device_id and u.device_id != device:
        return fail("Akkauntingiz boshqa telefonga bog'langan. Telefon almashgan bo'lsa, dekanatga murojaat qiling.", 403)
    ip = request.client.host if request.client else ""
    prefixes = [p.strip() for p in s.qr_allowed_ip_prefixes.split(",") if p.strip()]
    if prefixes and not any(ip.startswith(p) for p in prefixes):
        return fail("Universitet Wi-Fi tarmog'iga ulaning va qayta urining.", 403)
    dist = None
    if s.campus_lat is not None and s.campus_lon is not None:
        try:
            dist = _distance_m(float(lat), float(lon), s.campus_lat, s.campus_lon)
        except ValueError:
            return fail("Joylashuvga ruxsat bering (telefonda GPS yoqilgan bo'lsin).")
        if dist > s.campus_radius_m:
            return fail(f"Siz universitet hududida emassiz (~{dist:.0f} m).", 403)
    if not u.device_id:
        u.device_id = device
    db.add(QrCheckin(session_id=q.id, student_id=st.id, device_id=device, ip=ip, distance_m=dist, at=datetime.now()))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        already = db.scalar(select(QrCheckin).where(QrCheckin.session_id == q.id, QrCheckin.student_id == st.id))
        if already:
            return render(request, "extra/qr_scan.html", user=user, q=q, t="", need_geo=False, error=None, done=True)
        return fail("Bu telefondan bu darsga boshqa talaba belgilangan. Har kim o'z telefonidan belgilaydi.", 403)
    return render(request, "extra/qr_scan.html", user=user, q=q, t="", need_geo=False, error=None, done=True)


@router.post("/student/{student_id}/qurilma", dependencies=[Depends(verify_csrf)])
def reset_device(student_id: int, user: User = Depends(deanish), db: Session = Depends(get_db)):
    st = db.get(Student, student_id)
    if not st or not sv.can_view_student(db, user, st):
        raise HTTPException(404)
    for u in db.scalars(select(User).where(User.student_id == st.id)):
        u.device_id = None
    db.commit()
    return RedirectResponse(f"/student/{st.id}", 303)


# =====================================================================
# O'qituvchini baholash (anonim so'rovnoma)
# =====================================================================

QUESTIONS = [
    ("q1", "Darsni tushunarli tushuntiradi"),
    ("q2", "Darsga o'z vaqtida keladi va vaqtni to'g'ri ishlatadi"),
    ("q3", "Talabalarga hurmat bilan munosabatda bo'ladi"),
    ("q4", "Baholash adolatli va shaffof"),
    ("q5", "Savollarga javob berishga, yordamlashishga tayyor"),
]


def _survey_scope(db: Session, user: User):
    q = select(Survey).order_by(Survey.id.desc())
    if user.role == "dean" and user.faculty_id:
        q = q.where((Survey.faculty_id.is_(None)) | (Survey.faculty_id == user.faculty_id))
    return q


def _teachers_of_group(db: Session, group_id: int) -> list[Employee]:
    from app.models import Attendance, ScheduleItem

    ids = set(db.scalars(select(ScheduleItem.employee_id).where(ScheduleItem.group_id == group_id).distinct()))
    ids |= set(db.scalars(select(Attendance.employee_id).where(Attendance.group_id == group_id).distinct()))
    return db.scalars(select(Employee).where(Employee.id.in_([i for i in ids if i] or [-1])).order_by(Employee.full_name)).all()


@router.get("/sorovnoma")
def survey_home(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.role == "student":
        st = db.get(Student, user.student_id)
        surveys = [sv_ for sv_ in db.scalars(select(Survey).where(Survey.is_open.is_(True)).order_by(Survey.id.desc()))
                   if sv_.faculty_id in (None, st.faculty_id)]
        teachers = _teachers_of_group(db, st.group_id) if st.group_id else []
        done = {(d.survey_id, d.employee_id) for d in db.scalars(select(SurveyDone).where(SurveyDone.student_id == st.id))}
        return render(request, "extra/survey_student.html", user=user, surveys=surveys, teachers=teachers, done=done)
    if user.role in ("dean", "admin"):
        surveys = db.scalars(_survey_scope(db, user)).all()
        today = date.today()
        sem = "kuzgi" if today.month >= 8 else "bahorgi"
        default_title = f"O'qituvchini baholash · {today.year if today.month >= 8 else today.year - 1}-yil {sem} semestr"
        return render(request, "extra/survey_admin.html", user=user, surveys=surveys, default_title=default_title)
    if user.role in ("teacher", "tutor") and user.employee_id:
        surveys = db.scalars(select(Survey).where(Survey.is_open.is_(False)).order_by(Survey.id.desc())).all()
        results = {s_.id: _survey_results(db, s_, employee_id=user.employee_id) for s_ in surveys}
        return render(request, "extra/survey_teacher.html", user=user, surveys=surveys, results=results, QUESTIONS=QUESTIONS)
    raise HTTPException(403)


@router.post("/sorovnoma", dependencies=[Depends(verify_csrf)])
def survey_create(title: str = Form(...), user: User = Depends(deanish), db: Session = Depends(get_db)):
    db.add(Survey(title=title.strip()[:250] or "O'qituvchini baholash", is_open=True,
                  faculty_id=user.faculty_id if user.role == "dean" else None, created_by=user.id))
    db.commit()
    return RedirectResponse("/sorovnoma", 303)


@router.post("/sorovnoma/{sid}/holat", dependencies=[Depends(verify_csrf)])
def survey_toggle(sid: int, user: User = Depends(deanish), db: Session = Depends(get_db)):
    s_ = db.scalar(_survey_scope(db, user).where(Survey.id == sid))
    if not s_:
        raise HTTPException(404)
    s_.is_open = not s_.is_open
    db.commit()
    return RedirectResponse("/sorovnoma", 303)


def _check_can_rate(db: Session, user: User, sid: int, eid: int) -> tuple[Survey, Student, Employee]:
    if user.role != "student":
        raise HTTPException(403)
    st = db.get(Student, user.student_id)
    s_ = db.get(Survey, sid)
    emp = db.get(Employee, eid)
    if not s_ or not s_.is_open or s_.faculty_id not in (None, st.faculty_id) or not emp:
        raise HTTPException(404)
    if emp not in _teachers_of_group(db, st.group_id):
        raise HTTPException(403, "Bu o'qituvchi sizning guruhingizga dars bermaydi")
    return s_, st, emp


@router.get("/sorovnoma/{sid}/baho/{eid}")
def survey_form(sid: int, eid: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s_, st, emp = _check_can_rate(db, user, sid, eid)
    done = db.scalar(select(SurveyDone).where(SurveyDone.survey_id == sid, SurveyDone.student_id == st.id, SurveyDone.employee_id == eid))
    return render(request, "extra/survey_form.html", user=user, s_=s_, emp=emp, QUESTIONS=QUESTIONS, done=done)


@router.post("/sorovnoma/{sid}/baho/{eid}", dependencies=[Depends(verify_csrf)])
async def survey_submit(sid: int, eid: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s_, st, emp = _check_can_rate(db, user, sid, eid)
    form = await request.form()
    answers = {}
    for k, _ in QUESTIONS:
        v = str(form.get(k, ""))
        if v not in {"1", "2", "3", "4", "5"}:
            raise HTTPException(400, "Barcha savollarga javob bering")
        answers[k] = int(v)
    db.add(SurveyDone(survey_id=sid, student_id=st.id, employee_id=eid))
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(400, "Siz bu o'qituvchini allaqachon baholagansiz")
    db.add(SurveyResponse(survey_id=sid, employee_id=eid, answers=answers, comment=str(form.get("comment", "")).strip()[:2000]))
    db.commit()
    return RedirectResponse("/sorovnoma", 303)


def _survey_results(db: Session, s_: Survey, employee_id: int | None = None):
    q = select(SurveyResponse).where(SurveyResponse.survey_id == s_.id)
    if employee_id:
        q = q.where(SurveyResponse.employee_id == employee_id)
    by: dict[int, list[SurveyResponse]] = {}
    for r in db.scalars(q):
        by.setdefault(r.employee_id, []).append(r)
    mn = get_settings().survey_min_responses
    out = []
    for eid, rs in by.items():
        emp = db.get(Employee, eid)
        hidden = len(rs) < mn
        avgs = {k: sum(r.answers.get(k, 0) for r in rs) / len(rs) for k, _ in QUESTIONS}
        out.append({"emp": emp, "n": len(rs), "hidden": hidden, "avgs": {} if hidden else avgs,
                    "total": None if hidden else sum(avgs.values()) / len(avgs),
                    "comments": [] if hidden else [r.comment for r in rs if r.comment]})
    return sorted(out, key=lambda x: (x["hidden"], -(x["total"] or 0)))


@router.get("/sorovnoma/{sid}/natija")
def survey_results(sid: int, request: Request, user: User = Depends(deanish), db: Session = Depends(get_db)):
    s_ = db.scalar(_survey_scope(db, user).where(Survey.id == sid))
    if not s_:
        raise HTTPException(404)
    return render(request, "extra/survey_results.html", user=user, s_=s_, results=_survey_results(db, s_),
                  QUESTIONS=QUESTIONS)
