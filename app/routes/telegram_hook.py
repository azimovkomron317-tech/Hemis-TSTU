"""Telegram webhook: /start <token> orqali foydalanuvchini bog'lash."""
import secrets

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import telegram
from app.config import get_settings
from app.db import get_db
from app.models import User

router = APIRouter()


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
    if text.startswith("/start"):
        token = text.split(maxsplit=1)[1] if " " in text else ""
        user = db.scalar(select(User).where(User.telegram_link_token == token)) if token else None
        if user:
            user.telegram_chat_id = chat_id
            user.telegram_link_token = None
            db.commit()
            telegram.send_message(s, chat_id, f"✅ {user.full_name}, Telegram muvaffaqiyatli ulandi. "
                                              "Davomat bo'yicha ogohlantirishlar shu yerga keladi.")
        else:
            telegram.send_message(s, chat_id, f"Salom! Ulanish uchun saytga kiring va \"Telegramni ulash\" tugmasini bosing:\n{s.base_url}")
    elif text == "/stop":
        for u in db.scalars(select(User).where(User.telegram_chat_id == chat_id)):
            u.telegram_chat_id = None
        db.commit()
        telegram.send_message(s, chat_id, "Ogohlantirishlar o'chirildi.")
    return {"ok": True}
