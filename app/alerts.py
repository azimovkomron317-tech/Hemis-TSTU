"""Davomat bo'yicha ogohlantirishlar.

Har sinxronlashdan keyin ishlaydi:
  * Talaba yangi chegaradan o'tgan bo'lsa (masalan 50, 64, 74 soat) -> talabaga Telegram xabar
    (har bir chegara uchun davrda faqat bir marta).
  * Ota-ona ulangan bo'lsa, PARENT_ALERT_THRESHOLDS (64, 74) da ota-onaga ham xabar.
  * Kritik chegaradan (74) yangi o'tganlar -> dekanat Telegram chatiga ro'yxat.
"""
from __future__ import annotations

import html
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import telegram
from app.config import Settings
from app.models import AlertLog, ParentContact, User
from app.services import period_key, students_with_hours

log = logging.getLogger(__name__)


def student_text(name: str, hours: float, threshold: int, settings: Settings) -> str:
    crit = settings.critical_threshold
    if threshold >= crit:
        head = "🔴 <b>Diqqat! Dars qoldirish chegarasidan oshdingiz</b>"
        tail = "Iltimos, zudlik bilan dekanatga murojaat qiling."
    else:
        head = "🟡 <b>Davomat bo'yicha ogohlantirish</b>"
        tail = f"Chegara: {crit} soat. Qolgan: {max(crit - hours, 0):g} soat."
    return (f"{head}\n\n{html.escape(name)}, joriy davrda sababsiz qoldirgan darslaringiz: "
            f"<b>{hours:g} soat</b> ({threshold} soatdan oshdi).\n{tail}\n\n{settings.base_url}")


def parent_text(name: str, group: str, hours: float, threshold: int, settings: Settings) -> str:
    crit = settings.critical_threshold
    if threshold >= crit:
        head = "🔴 <b>Hurmatli ota-ona!</b>"
        tail = (f"Farzandingiz dars qoldirish chegarasidan ({crit} soat) oshdi. "
                "Bu o'qishdan chetlashtirishga olib kelishi mumkin. Iltimos, dekanat bilan bog'laning.")
    else:
        head = "🟡 <b>Hurmatli ota-ona!</b>"
        tail = f"Chegara {crit} soat. Iltimos, farzandingiz bilan gaplashing."
    return (f"{head}\n\n{html.escape(settings.university_name)}\n"
            f"Talaba: <b>{html.escape(name)}</b> ({html.escape(group)})\n"
            f"Joriy davrda sababsiz qoldirilgan darslar: <b>{hours:g} soat</b>.\n{tail}")


def process_alerts(db: Session, settings: Settings) -> dict:
    pkey = period_key(db, settings)
    sent_before = {(a.student_id, a.threshold) for a in db.scalars(select(AlertLog).where(AlertLog.period_key == pkey))}
    chats = {u.student_id: u.telegram_chat_id for u in db.scalars(
        select(User).where(User.student_id.is_not(None), User.telegram_chat_id.is_not(None)))}

    parents: dict[int, list[str]] = {}
    for pc in db.scalars(select(ParentContact)):
        parents.setdefault(pc.student_id, []).append(pc.chat_id)
    parent_th = set(settings.parent_thresholds)
    parent_sent = 0

    new_alerts = 0
    delivered = 0
    new_critical = []
    for sh in students_with_hours(db, settings, min_hours=settings.thresholds[0]):
        passed = [t for t in settings.thresholds if sh.counted >= t]
        fresh = [t for t in passed if (sh.student.id, t) not in sent_before]
        if not fresh:
            continue
        top = max(fresh)
        ok = telegram.send_message(settings, chats.get(sh.student.id, ""), student_text(sh.student.full_name, sh.counted, top, settings))
        delivered += int(ok)
        fresh_parent = [t for t in fresh if t in parent_th]
        if fresh_parent and parents.get(sh.student.id):
            g = sh.student.group.name if sh.student.group else ""
            txt = parent_text(sh.student.full_name, g, sh.counted, max(fresh_parent), settings)
            for chat in parents[sh.student.id]:
                parent_sent += int(telegram.send_message(settings, chat, txt))
        for t in fresh:  # bir nechta chegara birdan o'tilgan bo'lsa, bitta xabar yetadi
            db.add(AlertLog(student_id=sh.student.id, threshold=t, period_key=pkey, hours=sh.counted, delivered=ok))
            new_alerts += 1
        if settings.critical_threshold in fresh:
            new_critical.append(sh)
    db.commit()

    if new_critical and settings.telegram_deanat_chat_id:
        lines = [f"🔴 <b>{settings.critical_threshold}+ soat dars qoldirgan talabalar (yangi: {len(new_critical)})</b>\n"]
        for i, sh in enumerate(new_critical[:50], 1):
            g = sh.student.group.name if sh.student.group else "-"
            lines.append(f"{i}. {html.escape(sh.student.full_name)} ({g}) - {sh.counted:g} soat")
        if len(new_critical) > 50:
            lines.append(f"... va yana {len(new_critical) - 50} ta. To'liq ro'yxat saytda.")
        lines.append(f"\n{settings.base_url}/dean")
        telegram.send_message(settings, settings.telegram_deanat_chat_id, "\n".join(lines))

    return {"new": new_alerts, "delivered": delivered, "parents": parent_sent, "new_critical": len(new_critical)}
