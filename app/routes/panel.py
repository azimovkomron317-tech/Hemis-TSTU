"""Dekanat dashboardi (/dean/panel): bir qarashda butun fakultet holati.

Dizayn: to'q fon, orqasida rasm, ustida yarim shaffof kartochkalar.
Orqa fon rasmini almashtirish: app/static/panel-bg.jpg faylini qo'ying
(masalan, universitet binosi fotosurati). Fayl bo'lmasa, gradient ishlatiladi.
"""
from __future__ import annotations

import math
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app import services as sv
from app.arizalar import BY_CODE, OPEN, STATUS
from app.config import get_settings
from app.db import get_db
from app.models import Announcement, Contract, Exam, Faculty, Group, Student, SyncLog, Ticket, User
from app.security import require_roles
from app.web import render

router = APIRouter()
deanish = require_roles("dean", "admin")
BG = Path(__file__).resolve().parent.parent / "static" / "panel-bg.jpg"


def _ring(parts: list[tuple[str, float, str]], r: float = 52, width: float = 12):
    """Aylana diagramma segmentlari (SVG stroke-dasharray) uchun hisob."""
    total = sum(v for _, v, _ in parts) or 1
    circ = 2 * math.pi * r
    gap = 3 if sum(1 for _, v, _ in parts if v) > 1 else 0
    out, offset = [], 0.0
    for label, v, color in parts:
        length = circ * v / total
        out.append({"label": label, "value": v, "pct": v / total * 100, "color": color,
                    "dash": f"{max(length - gap, 0):.2f} {circ:.2f}", "offset": f"{-offset:.2f}"})
        offset += length
    return {"r": r, "w": width, "segments": out, "total": total}


def _spark(values: list[float], w: int = 220, h: int = 48):
    """Kichik chiziqli grafik (sparkline) uchun SVG nuqtalari."""
    if not values:
        return {"line": "", "area": "", "w": w, "h": h}
    mx = max(values) or 1
    step = w / max(len(values) - 1, 1)
    pts = [(i * step, h - 4 - (v / mx) * (h - 10)) for i, v in enumerate(values)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    return {"line": line, "area": f"0,{h} {line} {w},{h}", "w": w, "h": h, "last": pts[-1]}


@router.get("/dean/panel")
def dean_panel(request: Request, faculty: int | None = None, user: User = Depends(deanish),
               db: Session = Depends(get_db)):
    s = get_settings()
    fac = user.faculty_id if (user.role == "dean" and user.faculty_id) else faculty
    th = s.thresholds
    crit = th[-1]
    rows = sv.students_with_hours(db, s, faculty_id=fac)
    n = len(rows)

    # Davomat holati bo'yicha taqsimot
    lo = th[0]
    mid = th[-2] if len(th) > 1 else crit
    buckets = [
        ("Me'yorda", sum(1 for r in rows if r.counted < lo), "#0aac23"),
        (f"{lo}–{mid} soat", sum(1 for r in rows if lo <= r.counted < mid), "#fbb315") if mid > lo else None,
        (f"{mid}–{crit} soat", sum(1 for r in rows if mid <= r.counted < crit), "#f18a59"),
        (f"{crit}+ soat", sum(1 for r in rows if r.counted >= crit), "#dc3c3d"),
    ]
    ring = _ring([b for b in buckets if b])
    critical = buckets[-1][1]

    # Haftalik qoldirilgan soatlar (12 hafta)
    weekly = sv.weekly_absence(db, s, faculty_id=fac)
    wvals = [h for _, h in weekly]
    this_week = wvals[-1] if wvals else 0
    prev_week = wvals[-2] if len(wvals) > 1 else 0
    wmax = max(wvals + [1])
    bars = [{"label": d.strftime("%d.%m"), "h": h, "pct": h / wmax * 100} for d, h in weekly]

    # O'zlashtirish
    subjects, kafedras, groups_m = sv.mastery(db, s, faculty_id=fac)
    total_cnt = sum(k.count for k in groups_m) or 0
    avg_pct = sum(g.avg_pct * g.count for g in groups_m) / total_cnt if total_cnt else None
    pass_rate = sum(g.pass_rate * g.count for g in groups_m) / total_cnt if total_cnt else None

    # Kontrakt qarzdorligi (har talabaning oxirgi o'quv yili)
    cq = select(Contract.student_id, Contract.debt, Contract.education_year).join(Student, Student.id == Contract.student_id)
    if fac:
        cq = cq.where(Student.faculty_id == fac)
    latest: dict[int, tuple[str, float]] = {}
    for sid, debt, year in db.execute(cq):
        if sid not in latest or year > latest[sid][0]:
            latest[sid] = (year, debt or 0)
    debtors = sum(1 for _, d in latest.values() if d > 0)
    debt_sum = sum(d for _, d in latest.values() if d > 0)

    # Guruhlar: eng ko'p xavf ostidagilar
    grating = sv.rating(db, s, by="group", faculty_id=fac)
    risky = sorted(grating, key=lambda r: (-r.critical, -r.avg_hours))[:5]
    rmax = max([r.avg_hours for r in risky] + [1])

    # Arizalar
    tq = sv.ticket_scope(db, user)
    open_q = tq.where(Ticket.status.in_(OPEN))
    open_count = db.scalar(select(func.count()).select_from(open_q.subquery())) or 0
    tickets = db.scalars(open_q.order_by(Ticket.created_at.desc()).limit(5)).all()

    # E'lonlar va imtihonlar
    aq = select(Announcement).order_by(Announcement.created_at.desc()).limit(3)
    if fac:
        aq = aq.where(or_(Announcement.scope_faculty_id.is_(None), Announcement.scope_faculty_id == fac))
    eq = select(Exam).join(Group, Group.id == Exam.group_id).where(Exam.date >= date.today()).order_by(Exam.date, Exam.start_time).limit(5)
    if fac:
        eq = eq.where(Group.faculty_id == fac)

    faculties = db.scalars(select(Faculty).order_by(Faculty.name)).all()
    fac_obj = db.get(Faculty, fac) if fac else None
    return render(
        request, "dean/panel.html", user=user,
        n=n, critical=critical, ring=ring, spark=_spark(wvals), this_week=this_week, prev_week=prev_week,
        bars=bars, avg_pct=avg_pct, pass_rate=pass_rate, kafedras=kafedras[:5], debtors=debtors, debt_sum=debt_sum,
        risky=risky, rmax=rmax, top_students=[r for r in rows if r.counted >= crit][:6], open_count=open_count,
        tickets=tickets, ticket_types={k: t.title for k, t in BY_CODE.items()}, ticket_status=STATUS,
        announcements=db.scalars(aq).all(), exams=db.scalars(eq).all(),
        faculties=faculties if not (user.role == "dean" and user.faculty_id) else [],
        fac=fac, fac_name=fac_obj.name if fac_obj else "Barcha fakultetlar", has_bg=BG.exists(),
        today=date.today(), last_sync=db.scalar(select(SyncLog).where(SyncLog.ok.is_(True)).order_by(SyncLog.id.desc())),
    )
