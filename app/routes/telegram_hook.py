"""Telegram webhook.

Buyruqlar:
  /start <token>    talaba (yoki xodim) akkauntini ulash
  /start p_<token>  ota-onani talabaga ulash
  /soat             qoldirilgan soatlar (talaba yoki ota-ona uchun)
  /jadval           bugungi va ertangi darslar (talaba)
  /stop             ogohlantirishlarni o'chirish
  /yordam           yordam
"""
import html
import secrets
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import services as sv
from app import telegram
from app.config import Settings, get_settings
from app.db import get_db
from app.models import ParentContact, ParentInvite, Student, User

router = APIRouter()

HELP = ("Buyruqlar:\n/soat - qoldirilgan dars soatlari\n/jadval - bugungi va ertangi darslar\n"
        "/stop - ogohlantirishlarni o'chirish\n/yordam - yordam")


def hours_text(db: Session, s: Settings, st: Student) -> str:
    h = sv.hours_for_student(db, s, st.id)
    crit = s.critical_threshold
    status = "🔴 chegaradan oshgan" if h.counted >= crit else ("🟡 ogohlantirish" if h.counted >= s.thresholds[0] else "🟢 yaxshi")
    lines = [f"<b>{html.escape(st.full_name)}</b> ({st.group.name if st.group else '-'})",
             f"Qoldirilgan: <b>{h.counted:g} / {crit} soat</b> - {status}",
             f"Sababsiz: {h.unexcused:g} · Sababli: {h.excused:g}"]
    if h.counted < crit:
        lines.append(f"Chegaragacha {crit - h.counted:g} soat qoldi.")
    subj = sv.hours_by_subject(db, s, st.id)[:5]
    if subj:
        lines.append("\nFanlar bo'yicha (sababsiz):")
        lines += [f"• {html.escape(n or '-')}: {float(off or 0):g}" for n, off, _ in subj]
    return "\n".join(lines)


def schedule_text(db: Session, st: Student) -> str:
    if not st.group_id:
        return "Guruh topilmadi."
    today = date.today()
    out = []
    for d, title in ((today, "Bugun"), (today + timedelta(days=1), "Ertaga")):
        items = sv.schedule_for_group(db, st.group_id, d, d)
        out.append(f"<b>{title}, {d:%d.%m}</b>")
        out += [f"{i.start_time}-{i.end_time} {html.escape(i.subject.name if i.subject else '')} ({i.auditorium})"
                for i in items] or ["Dars yo'q"]
        out.append("")
    return "\n".join(out).strip()


@router.post("/telegram/webhook")
async def webhook(request: Request, db: Session = Depends(get_db),
                  x_telegram_bot_api_secret_token: str = Header(default="")):
    s = get_settings()
    if not telegram.enabled(s):
        raise HTTPException(404)
    if s.telegram_webhook_secret and not secrets.compare_digest(x_telegram_bot_api_secret_token, s.telegram_webhook_secret):
        raise HTTPException(403)
    upd = await request.json()
    msg = upd.get("message") or {}
    text = (msg.get("text") or "").strip()
    chat_id = str((msg.get("chat") or {}).get("id") or "")
    if not chat_id:
        return {"ok": True}
    sender = " ".join(filter(None, [(msg.get("from") or {}).get("first_name"), (msg.get("from") or {}).get("last_name")]))
    reply = lambda t: telegram.send_message(s, chat_id, t)  # noqa: E731
    cmd = text.split(maxsplit=1)[0].split("@")[0].lower() if text else ""

    if cmd == "/start":
        token = text.split(maxsplit=1)[1] if " " in text else ""
        if token.startswith("p_"):
            inv = db.get(ParentInvite, token[2:])
            if inv:
                if not db.scalar(select(ParentContact).where(ParentContact.student_id == inv.student_id,
                                                             ParentContact.chat_id == chat_id)):
                    db.add(ParentContact(student_id=inv.student_id, chat_id=chat_id, name=sender))
                db.delete(inv)
                db.commit()
                st = db.get(Student, inv.student_id)
                reply(f"✅ Ulandingiz. {html.escape(st.full_name)} bo'yicha davomat ogohlantirishlari shu yerga keladi.\n\n"
                      + hours_text(db, s, st) + "\n\n/soat - istalgan payt tekshirish")
            else:
                reply("Havola eskirgan yoki ishlatilgan. Farzandingizdan yangi havola so'rang.")
            return {"ok": True}
        user = db.scalar(select(User).where(User.telegram_link_token == token)) if token else None
        if user:
            user.telegram_chat_id = chat_id
            user.telegram_link_token = None
            db.commit()
            reply(f"✅ {html.escape(user.full_name)}, Telegram muvaffaqiyatli ulandi. "
                  f"Ogohlantirishlar shu yerga keladi.\n\n{HELP}")
        else:
            reply(f"Salom! Ulanish uchun saytga kiring va \"Telegramni ulash\" tugmasini bosing:\n{s.base_url}")
        return {"ok": True}

    students = [u.student for u in db.scalars(select(User).where(User.telegram_chat_id == chat_id)) if u.student]
    students += [p.student for p in db.scalars(select(ParentContact).where(ParentContact.chat_id == chat_id))]
    if cmd == "/soat":
        reply("\n\n".join(hours_text(db, s, st) for st in students) if students
              else f"Avval akkauntni ulang: {s.base_url}")
    elif cmd == "/jadval":
        reply("\n\n".join(schedule_text(db, st) for st in students) if students
              else f"Avval akkauntni ulang: {s.base_url}")
    elif cmd == "/stop":
        for u in db.scalars(select(User).where(User.telegram_chat_id == chat_id)):
            u.telegram_chat_id = None
        for p in db.scalars(select(ParentContact).where(ParentContact.chat_id == chat_id)):
            db.delete(p)
        db.commit()
        reply("Ogohlantirishlar o'chirildi. Qayta ulash uchun saytga kiring.")
    else:
        reply(HELP)
    return {"ok": True}
