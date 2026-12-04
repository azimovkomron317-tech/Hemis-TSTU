"""Telegram bot: xabar yuborish va foydalanuvchini bog'lash.

Bog'lash jarayoni:
  1. Foydalanuvchi saytda "Telegramni ulash" tugmasini bosadi.
  2. Sayt t.me/<bot>?start=<token> havolasini ochadi.
  3. Bot /start <token> ni webhook orqali oladi va chat_id ni foydalanuvchiga yozadi.
"""
from __future__ import annotations

import logging

import httpx

from app.config import Settings

log = logging.getLogger(__name__)


def enabled(settings: Settings) -> bool:
    return bool(settings.telegram_bot_token)


def send_message(settings: Settings, chat_id: str, text: str) -> bool:
    if not enabled(settings) or not chat_id:
        return False
    try:
        r = httpx.post(
            f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage",
            json={"chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True},
            timeout=15,
        )
        if r.status_code != 200:
            log.warning("Telegram xato %s: %s", r.status_code, r.text[:200])
        return r.status_code == 200
    except httpx.HTTPError as e:
        log.warning("Telegram bilan aloqa yo'q: %s", e)
        return False


def set_webhook(settings: Settings) -> dict:
    url = f"{settings.base_url.rstrip('/')}/telegram/webhook"
    r = httpx.post(
        f"https://api.telegram.org/bot{settings.telegram_bot_token}/setWebhook",
        json={"url": url, "secret_token": settings.telegram_webhook_secret or None,
              "allowed_updates": ["message"]},
        timeout=15,
    )
    return r.json()


def link_url(settings: Settings, token: str) -> str:
    return f"https://t.me/{settings.telegram_bot_username}?start={token}"
