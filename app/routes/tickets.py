"""Onlayn arizalar va murojaatlar, xonalar bandligi."""
from __future__ import annotations

import html
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import arizalar as az
from app import services as sv
from app import telegram
from app.config import get_settings
from app.db import get_db
from app.models import Group, Room, Student, Ticket, TicketMessage, User
from app.security import current_user, verify_csrf
from app.web import render

router = APIRouter()
ALLOWED_EXT = {".pdf", ".jpg", ".jpeg", ".png", ".doc", ".docx"}


def _student_of(db: Session, user: User) -> Student:
    if user.role != "student" or not user.student_id:
        raise HTTPException(403, "Ariza va murojaatni faqat talaba yubora oladi")
    return db.get(Student, user.student_id)


async def _save_upload(upload) -> tuple[str, str]:
    if upload is None or not getattr(upload, "filename", ""):
        return "", ""
    s = get_settings()
    ext = Path(upload.filename).suffix.lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(400, "Faqat PDF, JPG, PNG yoki Word fayl yuklash mumkin")
    data = await upload.read(s.upload_max_mb * 1024 * 1024 + 1)
    if len(data) > s.upload_max_mb * 1024 * 1024:
        raise HTTPException(400, f"Fayl hajmi {s.upload_max_mb} MB dan oshmasin")
    folder = Path(s.upload_dir)
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}{ext}"
    (folder / name).write_bytes(data)
    return Path(upload.filename).name[:200], name


def _notify(text: str, users: list[User]):
    s = get_settings()
    for u in users:
        if u.telegram_chat_id:
            telegram.send_message(s, u.telegram_chat_id, text)


def _notify_student(db: Session, t: Ticket, text: str):
    u = db.scalar(select(User).where(User.student_id == t.student_id, User.telegram_chat_id.is_not(None)))
    if u:
        _notify(text, [u])


def _link(t: Ticket) -> str:
    return f"{get_settings().base_url}/arizalar/{t.id}"


# ---------------- ro'yxat ----------------

@router.get("/arizalar")
def tickets_list(request: Request, status: str = "open", kind: str = "", group: int | None = None,
                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.role == "teacher":
        raise HTTPException(403)
    q = sv.ticket_scope(db, user)
    if status == "open":
        q = q.where(Ticket.status.in_(az.OPEN))
    elif status in az.STATUS:
        q = q.where(Ticket.status == status)
    if kind in ("ariza", "murojaat"):
        q = q.where(Ticket.kind == kind)
    if group:
        q = q.where(Ticket.student_id.in_(select(Student.id).where(Student.group_id == group)))
    tickets = db.scalars(q.order_by(Ticket.id.desc()).limit(500)).all()
    open_count = db.scalar(select(func.count()).select_from(sv.ticket_scope(db, user).where(Ticket.status.in_(az.OPEN)).subquery()))
    return render(request, "tickets/list.html", user=user, tickets=tickets, types=az.TYPES, by_code=az.BY_CODE,
                  STATUS=az.STATUS, RECIPIENTS=az.RECIPIENTS, open_count=open_count,
                  f={"status": status, "kind": kind, "group": group})


# ---------------- yangi ariza ----------------

@router.get("/arizalar/yangi")
def ariza_form(request: Request, type: str = "", user: User = Depends(current_user), db: Session = Depends(get_db)):
    st = _student_of(db, user)
    t = az.BY_CODE.get(type)
    return render(request, "tickets/new_ariza.html", user=user, student=st, types=az.TYPES, t=t)


@router.post("/arizalar/yangi", dependencies=[Depends(verify_csrf)])
async def ariza_create(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    st = _student_of(db, user)
    form = await request.form()
    t = az.BY_CODE.get(str(form.get("type", "")))
    if not t:
        raise HTTPException(400, "Ariza turi tanlanmagan")
    values = {f.name: str(form.get(f.name, "")).strip()[:3000] for f in t.fields}
    missing = [f.label for f in t.fields if f.required and not values[f.name]]
    if missing:
        raise HTTPException(400, "To'ldirilmagan: " + ", ".join(missing))
    fname, fpath = await _save_upload(form.get("file"))
    if t.needs_file and not fpath:
        raise HTTPException(400, "Bu ariza uchun tasdiqlovchi hujjat ilova qilish kerak")
    ticket = Ticket(kind="ariza", type=t.code, recipient="dekanat", subject=t.title, fields=values,
                    body=az.render_text(t, values), student_id=st.id, author_id=user.id, status="new")
    db.add(ticket)
    db.flush()
    if fpath:
        db.add(TicketMessage(ticket_id=ticket.id, user_id=user.id, text="Ilova qilingan hujjat", file_name=fname, file_path=fpath))
    db.commit()
    _notify(f"📝 <b>Yangi ariza #{ticket.id}</b>: {html.escape(t.title)}\n{html.escape(st.full_name)} "
            f"({st.group.name if st.group else '-'})\n{_link(ticket)}", sv.ticket_handlers(db, ticket))
    return RedirectResponse(f"/arizalar/{ticket.id}", 303)


# ---------------- yangi murojaat ----------------

@router.get("/murojaat/yangi")
def murojaat_form(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    st = _student_of(db, user)
    return render(request, "tickets/new_murojaat.html", user=user, student=st, RECIPIENTS=az.RECIPIENTS)


@router.post("/murojaat/yangi", dependencies=[Depends(verify_csrf)])
async def murojaat_create(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    st = _student_of(db, user)
    form = await request.form()
    recipient = str(form.get("recipient", ""))
    subject = str(form.get("subject", "")).strip()[:250]
    text = str(form.get("text", "")).strip()[:5000]
    if recipient not in az.RECIPIENTS or not subject or not text:
        raise HTTPException(400, "Kimga, mavzu va matnni to'ldiring")
    fname, fpath = await _save_upload(form.get("file"))
    ticket = Ticket(kind="murojaat", recipient=recipient, subject=subject, body=text, student_id=st.id,
                    author_id=user.id, status="new")
    db.add(ticket)
    db.flush()
    if fpath:
        db.add(TicketMessage(ticket_id=ticket.id, user_id=user.id, text="", file_name=fname, file_path=fpath))
    db.commit()
    _notify(f"✉️ <b>Yangi murojaat #{ticket.id}</b> ({az.RECIPIENTS[recipient]}): {html.escape(subject)}\n"
            f"{html.escape(st.full_name)} ({st.group.name if st.group else '-'})\n{_link(ticket)}",
            sv.ticket_handlers(db, ticket))
    return RedirectResponse(f"/arizalar/{ticket.id}", 303)


# ---------------- ko'rish, javob, holat ----------------

def _ticket(db: Session, user: User, tid: int) -> Ticket:
    t = db.get(Ticket, tid)
    if not t or not sv.can_view_ticket(db, user, t):
        raise HTTPException(404, "Topilmadi")
    return t


@router.get("/arizalar/{tid}")
def ticket_page(tid: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    t = _ticket(db, user, tid)
    return render(request, "tickets/detail.html", user=user, t=t, STATUS=az.STATUS, RECIPIENTS=az.RECIPIENTS,
                  atype=az.BY_CODE.get(t.type), can_handle=sv.can_handle_ticket(db, user, t), OPEN=az.OPEN)


@router.post("/arizalar/{tid}/javob", dependencies=[Depends(verify_csrf)])
async def ticket_reply(tid: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    t = _ticket(db, user, tid)
    form = await request.form()
    text = str(form.get("text", "")).strip()[:5000]
    fname, fpath = await _save_upload(form.get("file"))
    if not text and not fpath:
        return RedirectResponse(f"/arizalar/{t.id}", 303)
    db.add(TicketMessage(ticket_id=t.id, user_id=user.id, text=text, file_name=fname, file_path=fpath))
    t.updated_at = datetime.now()
    if user.role == "student":
        if t.status in ("answered", "closed"):
            t.status = "in_review"
        db.commit()
        _notify(f"💬 Ariza/murojaat #{t.id} ga talaba javob yozdi.\n{_link(t)}", sv.ticket_handlers(db, t))
    else:
        if t.kind == "murojaat" and t.status in az.OPEN:
            t.status = "answered"
        elif t.status == "new":
            t.status = "in_review"
        t.handled_by = user.id
        db.commit()
        _notify_student(db, t, f"💬 <b>#{t.id} {html.escape(t.subject)}</b> ga javob keldi:\n\n{html.escape(text[:500])}\n\n{_link(t)}")
    return RedirectResponse(f"/arizalar/{t.id}", 303)


@router.post("/arizalar/{tid}/holat", dependencies=[Depends(verify_csrf)])
async def ticket_status(tid: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    t = _ticket(db, user, tid)
    if not sv.can_handle_ticket(db, user, t):
        raise HTTPException(403)
    form = await request.form()
    status = str(form.get("status", ""))
    if status not in az.STATUS:
        raise HTTPException(400)
    t.status = status
    t.resolution = str(form.get("resolution", "")).strip()[:3000] or t.resolution
    t.handled_by = user.id
    t.updated_at = datetime.now()
    db.commit()
    label = az.STATUS[status][0]
    _notify_student(db, t, f"📌 <b>#{t.id} {html.escape(t.subject)}</b>: {label}"
                           + (f"\n{html.escape(t.resolution)}" if t.resolution else "") + f"\n{_link(t)}")
    return RedirectResponse(f"/arizalar/{t.id}", 303)


@router.get("/arizalar/{tid}/chop")
def ticket_print(tid: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    t = _ticket(db, user, tid)
    if t.kind != "ariza":
        raise HTTPException(404)
    return render(request, "tickets/print.html", user=user, t=t, STATUS=az.STATUS)


@router.get("/fayl/{mid}")
def ticket_file(mid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    m = db.get(TicketMessage, mid)
    if not m or not m.file_path:
        raise HTTPException(404)
    _ticket(db, user, m.ticket_id)
    path = Path(get_settings().upload_dir) / Path(m.file_path).name
    if not path.exists():
        raise HTTPException(404, "Fayl topilmadi")
    return FileResponse(path, filename=m.file_name or path.name)


# ---------------- xonalar bandligi ----------------

@router.get("/xonalar")
def rooms_page(request: Request, kun: str = "", bino: str = "", para: str = "", user: User = Depends(current_user),
               db: Session = Depends(get_db)):
    try:
        day = date.fromisoformat(kun) if kun else date.today()
    except ValueError:
        day = date.today()
    rooms, pairs, busy = sv.room_grid(db, day, bino)
    buildings = [b for b in db.scalars(select(Room.building).distinct().order_by(Room.building)) if b]
    free = [r for r in rooms if para and para not in busy.get(r.name, {})] if para else []
    gnames = {g.id: g.name for g in db.scalars(select(Group))}
    return render(request, "rooms.html", user=user, day=day, rooms=rooms, pairs=pairs, busy=busy, buildings=buildings,
                  f={"bino": bino, "para": para}, free=free, gnames=gnames,
                  prev=day - timedelta(days=1), next=day + timedelta(days=1))
