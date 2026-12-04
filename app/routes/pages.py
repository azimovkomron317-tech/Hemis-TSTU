"""Asosiy sahifalar: talaba, o'qituvchi, dekanat, admin."""
from __future__ import annotations

import csv
import io
import json
import secrets
import threading
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse, StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import telegram
from app.config import get_settings
from app.db import SessionLocal, get_db
from app.models import (
    ROLES, AlertLog, Employee, Faculty, Group, ParentContact, ParentInvite, Student, SyncLog, TutorGroup, User,
)
from app.security import current_user, current_user_optional, home_for, require_roles, verify_csrf
from app import services as sv
from app.web import render

router = APIRouter()
staff = require_roles("teacher", "tutor", "dean", "admin")
deanish = require_roles("dean", "admin")
admin_only = require_roles("admin")


def _last_sync(db: Session) -> SyncLog | None:
    return db.scalar(select(SyncLog).where(SyncLog.ok.is_(True)).order_by(SyncLog.id.desc()))


@router.get("/")
def index(user=Depends(current_user_optional)):
    return RedirectResponse(home_for(user) if user else "/login", 303)


# ---------------- Talaba / talaba kartasi ----------------

def _student_anns(db: Session, user: User, student: Student):
    from datetime import datetime as _dt

    from app.routes.extra import announcements_for

    week_ago = _dt.now() - timedelta(days=7)
    return [a for a in announcements_for(db, user, limit=3) if a.created_at and a.created_at >= week_ago]


def _student_page(request: Request, db: Session, user: User, student: Student, own: bool, week: int = 0):
    s = get_settings()
    hours = sv.hours_for_student(db, s, student.id)
    start, end = sv.week_bounds(date.today() + timedelta(weeks=week))
    grades = sv.grades_for(db, student.id)
    by_subject: dict[str, list] = {}
    for g in grades:
        by_subject.setdefault(g.subject.name if g.subject else "-", []).append(g)
    return render(
        request, "student/dashboard.html", user=user, student=student, own=own, hours=hours,
        by_subject=sv.hours_by_subject(db, s, student.id), absences=sv.absences(db, s, student.id),
        grades=by_subject, debts=sv.debts_for(db, s, student.id), week=week, week_start=start, week_end=end,
        schedule=sv.schedule_for_group(db, student.group_id, start, end) if student.group_id else [],
        contract=sv.contract_for(db, student.id),
        can_info=sv.can_view_info(db, user, student), can_edit_info=sv.can_edit_info(db, user, student),
        anns=_student_anns(db, user, student) if own else [],
        parents=db.scalars(select(ParentContact).where(ParentContact.student_id == student.id)).all(),
        parent_link=request.session.pop("parent_link", None) if request.session.get("parent_link_sid") == student.id else None,
        last_sync=_last_sync(db),
        telegram_on=telegram.enabled(s) and bool(s.telegram_bot_username),
    )


@router.get("/me")
def my_page(request: Request, week: int = 0, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.role != "student" or not user.student_id:
        return RedirectResponse(home_for(user), 303)
    return _student_page(request, db, user, db.get(Student, user.student_id), own=True, week=week)


@router.get("/student/{student_id}")
def student_card(student_id: int, request: Request, week: int = 0, user: User = Depends(current_user),
                 db: Session = Depends(get_db)):
    st = db.get(Student, student_id)
    if not st or not sv.can_view_student(db, user, st):
        raise HTTPException(404, "Talaba topilmadi yoki ruxsat yo'q")
    return _student_page(request, db, user, st, own=user.student_id == st.id, week=week)


@router.post("/me/telegram", dependencies=[Depends(verify_csrf)])
def telegram_link(user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = get_settings()
    if not telegram.enabled(s) or not s.telegram_bot_username:
        raise HTTPException(404, "Telegram bot sozlanmagan")
    u = db.get(User, user.id)
    u.telegram_link_token = secrets.token_urlsafe(16)
    db.commit()
    return RedirectResponse(telegram.link_url(s, u.telegram_link_token), 303)


@router.post("/student/{student_id}/parent-link", dependencies=[Depends(verify_csrf)])
def parent_link(student_id: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Ota-onani Telegram orqali ulash uchun bir martalik havola yaratadi."""
    s = get_settings()
    st = db.get(Student, student_id)
    if not st or not sv.can_view_student(db, user, st) or user.role == "teacher":
        raise HTTPException(404)
    if not telegram.enabled(s) or not s.telegram_bot_username:
        raise HTTPException(404, "Telegram bot sozlanmagan")
    tok = secrets.token_urlsafe(12)
    db.add(ParentInvite(token=tok, student_id=st.id))
    db.commit()
    request.session["parent_link"] = telegram.link_url(s, f"p_{tok}")
    request.session["parent_link_sid"] = st.id
    return RedirectResponse("/me" if user.student_id == st.id else f"/student/{st.id}", 303)


@router.post("/student/{student_id}/parents/{pid}/delete", dependencies=[Depends(verify_csrf)])
def parent_remove(student_id: int, pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    st = db.get(Student, student_id)
    pc = db.get(ParentContact, pid)
    if not st or not pc or pc.student_id != st.id or not sv.can_view_student(db, user, st) or user.role == "teacher":
        raise HTTPException(404)
    db.delete(pc)
    db.commit()
    return RedirectResponse("/me" if user.student_id == st.id else f"/student/{st.id}", 303)


# ---------------- O'qituvchi ----------------

@router.get("/teacher")
def teacher_home(request: Request, week: int = 0, user: User = Depends(staff), db: Session = Depends(get_db)):
    if user.role not in ("teacher", "tutor"):
        return RedirectResponse(home_for(user), 303)
    s = get_settings()
    if not user.employee_id:
        return render(request, "teacher/home.html", user=user, tutor_groups=[], groups=[], schedule=[], stats={},
                      unlinked=True, gnames={}, week=week, week_start=None, week_end=None, last_sync=_last_sync(db))
    tutor_ids = sv.tutor_group_ids(db, user.employee_id)
    teach_ids = sv.teacher_group_ids(db, user.employee_id)
    all_groups = sv.groups_by_ids(db, sorted(set(tutor_ids) | set(teach_ids)))
    stats = {}
    for g in all_groups:
        rows = sv.students_with_hours(db, s, group_id=g.id)
        stats[g.id] = {
            "count": len(rows),
            "critical": sum(1 for r in rows if r.counted >= s.critical_threshold),
            "warn": sum(1 for r in rows if s.thresholds[0] <= r.counted < s.critical_threshold),
        }
    start, end = sv.week_bounds(date.today() + timedelta(weeks=week))
    gnames = {g.id: g.name for g in all_groups}
    return render(request, "teacher/home.html", user=user, unlinked=False, gnames=gnames, stats=stats,
                  tutor_groups=[g for g in all_groups if g.id in tutor_ids],
                  groups=[g for g in all_groups if g.id in teach_ids],
                  schedule=sv.schedule_for_teacher(db, user.employee_id, start, end),
                  week=week, week_start=start, week_end=end, last_sync=_last_sync(db))


@router.get("/group/{group_id}")
def group_page(group_id: int, request: Request, user: User = Depends(staff), db: Session = Depends(get_db)):
    g = db.get(Group, group_id)
    if not g or not sv.can_view_group(db, user, g):
        raise HTTPException(404, "Guruh topilmadi yoki ruxsat yo'q")
    rows = sv.students_with_hours(db, get_settings(), group_id=g.id)
    return render(request, "teacher/group.html", user=user, group=g, rows=rows, last_sync=_last_sync(db))


# ---------------- Dekanat ----------------

def _dean_rows(db: Session, user: User, faculty: int | None, group: int | None, min_hours: float | None, q: str):
    s = get_settings()
    fac = user.faculty_id if (user.role == "dean" and user.faculty_id) else faculty
    return sv.students_with_hours(db, s, faculty_id=fac, group_id=group, min_hours=min_hours, search=q)


@router.get("/dean")
def dean_home(request: Request, faculty: int | None = None, group: int | None = None, min_hours: str = "",
              q: str = "", user: User = Depends(deanish), db: Session = Depends(get_db)):
    s = get_settings()
    mh = float(min_hours) if min_hours.strip() else float(s.critical_threshold)
    if min_hours.strip() == "0":
        mh = None
    rows = _dean_rows(db, user, faculty, group, mh, q)
    all_rows = _dean_rows(db, user, faculty, group, None, "")
    th = s.thresholds
    summary = {
        "total": len(all_rows),
        "critical": sum(1 for r in all_rows if r.counted >= th[-1]),
        "warn": sum(1 for r in all_rows if len(th) > 1 and th[-2] <= r.counted < th[-1]),
        "notice": sum(1 for r in all_rows if th[0] <= r.counted < (th[-2] if len(th) > 1 else th[-1])),
    }
    fac_q = select(Faculty).order_by(Faculty.name)
    grp_q = select(Group).order_by(Group.name)
    if user.role == "dean" and user.faculty_id:
        fac_q = fac_q.where(Faculty.id == user.faculty_id)
        grp_q = grp_q.where(Group.faculty_id == user.faculty_id)
    elif faculty:
        grp_q = grp_q.where(Group.faculty_id == faculty)
    return render(
        request, "dean/home.html", user=user, rows=rows[:1000], total_rows=len(rows), summary=summary,
        faculties=db.scalars(fac_q).all(), groups=db.scalars(grp_q).all(),
        f={"faculty": faculty, "group": group, "min_hours": "0" if mh is None else f"{mh:g}", "q": q},
        last_sync=_last_sync(db),
    )


@router.get("/dean/export.csv")
def dean_export(faculty: int | None = None, group: int | None = None, min_hours: str = "", q: str = "",
                user: User = Depends(deanish), db: Session = Depends(get_db)):
    s = get_settings()
    mh = float(min_hours) if min_hours.strip() and min_hours.strip() != "0" else (None if min_hours.strip() == "0" else float(s.critical_threshold))
    rows = _dean_rows(db, user, faculty, group, mh, q)
    buf = io.StringIO()
    buf.write("﻿")  # Excel uchun UTF-8 BOM
    w = csv.writer(buf, delimiter=";")
    w.writerow(["#", "F.I.Sh.", "Talaba ID", "Guruh", "Fakultet", "Kurs", "Sababsiz (soat)", "Sababli (soat)", "Hisoblangan (soat)"])
    for i, r in enumerate(rows, 1):
        st = r.student
        w.writerow([i, st.full_name, st.student_id_number, st.group.name if st.group else "",
                    st.faculty.name if st.faculty else "", st.level, f"{r.unexcused:g}", f"{r.excused:g}", f"{r.counted:g}"])
    buf.seek(0)
    name = f"davomat_{date.today():%Y%m%d}.csv"
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{name}"'})


def _scope_fac(user: User, faculty: int | None) -> int | None:
    return user.faculty_id if (user.role == "dean" and user.faculty_id) else faculty


@router.get("/dean/stats")
def dean_stats(request: Request, faculty: int | None = None, group: int | None = None,
               user: User = Depends(deanish), db: Session = Depends(get_db)):
    s = get_settings()
    fac = _scope_fac(user, faculty)
    if group:
        g = db.get(Group, group)
        if not g or not sv.can_view_group(db, user, g):
            raise HTTPException(404)
    weekly = sv.weekly_absence(db, s, faculty_id=fac, group_id=group)
    subjects = sv.top_subjects(db, s, faculty_id=fac, group_id=group)
    fac_q = select(Faculty).order_by(Faculty.name)
    grp_q = select(Group).order_by(Group.name)
    if user.role == "dean" and user.faculty_id:
        fac_q = fac_q.where(Faculty.id == user.faculty_id)
    if fac:
        grp_q = grp_q.where(Group.faculty_id == fac)
    return render(request, "dean/stats.html", user=user, weekly=weekly, subjects=subjects,
                  wmax=max([h for _, h in weekly] + [1]), smax=max([float(h) for _, h in subjects] + [1]),
                  faculties=db.scalars(fac_q).all(), groups=db.scalars(grp_q).all(),
                  f={"faculty": faculty, "group": group}, last_sync=_last_sync(db))


@router.get("/dean/rating")
def dean_rating(request: Request, by: str = "group", faculty: int | None = None,
                user: User = Depends(deanish), db: Session = Depends(get_db)):
    s = get_settings()
    by = "faculty" if by == "faculty" else "group"
    rows = sv.rating(db, s, by=by, faculty_id=_scope_fac(user, faculty))
    fac_q = select(Faculty).order_by(Faculty.name)
    if user.role == "dean" and user.faculty_id:
        fac_q = fac_q.where(Faculty.id == user.faculty_id)
    return render(request, "dean/rating.html", user=user, rows=rows, by=by, faculties=db.scalars(fac_q).all(),
                  f={"faculty": faculty}, by_gpa=sorted(rows, key=lambda r: -(r.avg_gpa or 0)),
                  last_sync=_last_sync(db))


@router.get("/dean/ozlashtirish")
def dean_mastery(request: Request, faculty: int | None = None, group: int | None = None, all: int = 0,
                 user: User = Depends(deanish), db: Session = Depends(get_db)):
    s = get_settings()
    fac = _scope_fac(user, faculty)
    subjects, kafedras, groups_rows = sv.mastery(db, s, faculty_id=fac, group_id=group)
    fac_q = select(Faculty).order_by(Faculty.name)
    if user.role == "dean" and user.faculty_id:
        fac_q = fac_q.where(Faculty.id == user.faculty_id)
    grp_q = select(Group).order_by(Group.name)
    if fac:
        grp_q = grp_q.where(Group.faculty_id == fac)
    return render(request, "dean/mastery.html", user=user, subjects=subjects, kafedras=kafedras if all else kafedras[:10],
                  total_kafedras=len(kafedras), groups_rows=groups_rows, faculties=db.scalars(fac_q).all(),
                  groups=db.scalars(grp_q).all(), f={"faculty": faculty, "group": group, "all": all},
                  last_sync=_last_sync(db))


# ---------------- Admin ----------------

@router.get("/admin")
def admin_home(request: Request, q: str = "", user: User = Depends(admin_only), db: Session = Depends(get_db)):
    uq = select(User).order_by(User.role, User.full_name)
    if q:
        uq = uq.where(User.full_name.ilike(f"%{q}%") | User.login.ilike(f"%{q}%"))
    logs = db.scalars(select(SyncLog).order_by(SyncLog.id.desc()).limit(15)).all()
    counts = {
        "students": db.scalar(select(func.count(Student.id))),
        "employees": db.scalar(select(func.count(Employee.id))),
        "groups": db.scalar(select(func.count(Group.id))),
        "alerts": db.scalar(select(func.count(AlertLog.id))),
    }
    for l in logs:
        l.stats_dict = json.loads(l.stats) if l.stats else {}
    tutors = db.execute(select(TutorGroup, Employee).join(Employee, Employee.id == TutorGroup.employee_id)
                        .order_by(Employee.full_name)).all()
    return render(request, "admin/home.html", user=user, users=db.scalars(uq.limit(300)).all(), logs=logs,
                  tutors=tutors, all_groups=db.scalars(select(Group).order_by(Group.name)).all(),
                  counts=counts, roles=ROLES, faculties=db.scalars(select(Faculty).order_by(Faculty.name)).all(),
                  q=q, last_sync=_last_sync(db))


@router.post("/admin/users/{uid}", dependencies=[Depends(verify_csrf)])
def admin_update_user(uid: int, role: str = Form(...), faculty_id: str = Form(""), employee_id: str = Form(""),
                      is_active: str = Form(""), user: User = Depends(admin_only), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u or role not in ROLES:
        raise HTTPException(400)
    if u.id == user.id and role != "admin":
        raise HTTPException(400, "O'zingizdan admin huquqini olib bo'lmaydi")
    u.role = role
    u.faculty_id = int(faculty_id) if faculty_id.strip() else None
    if employee_id.strip():
        if not db.get(Employee, int(employee_id)):
            raise HTTPException(400, "Bunday HEMIS xodim ID topilmadi")
        u.employee_id = int(employee_id)
    u.is_active = bool(is_active) or u.id == user.id
    db.commit()
    return RedirectResponse("/admin", 303)


def _sync_bg():
    from app.sync import run_sync

    with SessionLocal() as db:
        try:
            run_sync(db)
        except RuntimeError:
            pass


@router.post("/admin/sync", dependencies=[Depends(verify_csrf)])
def admin_sync(user: User = Depends(admin_only)):
    threading.Thread(target=_sync_bg, daemon=True).start()
    return RedirectResponse("/admin?synced=1", 303)


@router.post("/admin/tutors", dependencies=[Depends(verify_csrf)])
def admin_add_tutor(employee_id: int = Form(...), group_id: int = Form(...), user: User = Depends(admin_only),
                    db: Session = Depends(get_db)):
    if not db.get(Employee, employee_id) or not db.get(Group, group_id):
        raise HTTPException(400, "Xodim yoki guruh topilmadi")
    if not db.scalar(select(TutorGroup).where(TutorGroup.employee_id == employee_id, TutorGroup.group_id == group_id)):
        db.add(TutorGroup(employee_id=employee_id, group_id=group_id, source="manual"))
        for u in db.scalars(select(User).where(User.employee_id == employee_id, User.role == "teacher")):
            u.role = "tutor"
        db.commit()
    return RedirectResponse("/admin", 303)


@router.post("/admin/tutors/{tid}/delete", dependencies=[Depends(verify_csrf)])
def admin_del_tutor(tid: int, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    t = db.get(TutorGroup, tid)
    if t:
        db.delete(t)
        db.commit()
    return RedirectResponse("/admin", 303)


@router.post("/admin/weekly-report", dependencies=[Depends(verify_csrf)])
def admin_weekly(user: User = Depends(admin_only), db: Session = Depends(get_db)):
    from app.reports import send_weekly

    n = send_weekly(db, get_settings(), force=True)
    return RedirectResponse(f"/admin?weekly={n}", 303)
