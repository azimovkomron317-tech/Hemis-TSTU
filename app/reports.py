"""Haftalik hisobot (har dushanba, sozlanadi).

Kimga boradi:
  * dekanat Telegram guruhi (TELEGRAM_DEANAT_CHAT_ID) - butun universitet
  * Telegram ulagan dekan foydalanuvchilar - o'z fakulteti
  * Telegram ulagan kuratorlar - o'z guruhlari
Mazmuni: o'tgan haftada eng ko'p dars qoldirganlar va o'tgan hafta yangi 74+ ga tushganlar.
"""
from __future__ import annotations

import html
import logging
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import telegram
from app.config import Settings
from app.models import AlertLog, ReportLog, Student, User
from app.services import tutor_group_ids, week_absence_by_student, week_bounds

log = logging.getLogger(__name__)


def last_week(today: date) -> tuple[date, date]:
    return week_bounds(today - timedelta(days=7))


def build_text(db: Session, settings: Settings, start: date, end: date, *, group_ids: list[int] | None = None,
               faculty_id: int | None = None, title: str = "") -> str | None:
    top = week_absence_by_student(db, settings, start, end, group_ids=group_ids, faculty_id=faculty_id,
                                  limit=settings.weekly_report_top)
    crit_q = (select(Student).join(AlertLog, AlertLog.student_id == Student.id)
              .where(AlertLog.threshold == settings.critical_threshold,
                     AlertLog.created_at >= datetime.combine(start, datetime.min.time()),
                     AlertLog.created_at < datetime.combine(end + timedelta(days=1), datetime.min.time())))
    if group_ids is not None:
        crit_q = crit_q.where(Student.group_id.in_(group_ids or [-1]))
    if faculty_id:
        crit_q = crit_q.where(Student.faculty_id == faculty_id)
    crit = db.scalars(crit_q).all()
    if not top and not crit:
        return None

    def g(s: Student) -> str:
        return s.group.name if s.group else "-"

    lines = [f"📊 <b>Haftalik davomat hisoboti</b>{(' · ' + html.escape(title)) if title else ''}",
             f"{start:%d.%m} – {end:%d.%m.%Y}", ""]
    if crit:
        lines.append(f"🔴 <b>Yangi {settings.critical_threshold}+ soat ({len(crit)} ta):</b>")
        lines += [f"• {html.escape(s.full_name)} ({g(s)})" for s in crit[:30]]
        lines.append("")
    if top:
        lines.append("<b>Haftada eng ko'p dars qoldirganlar:</b>")
        lines += [f"{i}. {html.escape(s.full_name)} ({g(s)}) - {h:g} soat" for i, (s, h) in enumerate(top, 1)]
    lines.append(f"\n{settings.base_url}/dean")
    return "\n".join(lines)


def send_weekly(db: Session, settings: Settings, today: date | None = None, force: bool = False) -> int:
    today = today or date.today()
    start, end = last_week(today)
    key = f"{start.isocalendar()[0]}-W{start.isocalendar()[1]:02d}"
    if not force and db.scalar(select(ReportLog).where(ReportLog.week_key == key)):
        return 0
    sent = 0
    if settings.telegram_deanat_chat_id:
        txt = build_text(db, settings, start, end)
        if txt and telegram.send_message(settings, settings.telegram_deanat_chat_id, txt):
            sent += 1
    for u in db.scalars(select(User).where(User.telegram_chat_id.is_not(None), User.is_active.is_(True),
                                           User.role.in_(["dean", "tutor"]))):
        if u.role == "dean":
            txt = build_text(db, settings, start, end, faculty_id=u.faculty_id)
        else:
            if not u.employee_id:
                continue
            txt = build_text(db, settings, start, end, group_ids=tutor_group_ids(db, u.employee_id), title="kurator")
        if txt and telegram.send_message(settings, u.telegram_chat_id, txt):
            sent += 1
    existing = db.scalar(select(ReportLog).where(ReportLog.week_key == key))
    if existing:
        existing.sent_to = sent
    else:
        db.add(ReportLog(week_key=key, sent_to=sent))
    db.commit()
    log.info("Haftalik hisobot %s: %s ta qabul qiluvchi", key, sent)
    return sent
