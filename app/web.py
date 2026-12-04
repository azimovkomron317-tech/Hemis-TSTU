"""Shablonlar (Jinja2) va umumiy yordamchilar."""
from datetime import date
from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates

from app.config import get_settings
from app.security import csrf_token
from app.services import level_class

templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
WEEKDAYS = ["Dushanba", "Seshanba", "Chorshanba", "Payshanba", "Juma", "Shanba", "Yakshanba"]


def _fmt_date(d: date | None) -> str:
    return d.strftime("%d.%m.%Y") if d else ""


def _hours(v) -> str:
    v = float(v or 0)
    return f"{v:g}"


templates.env.filters["d"] = _fmt_date
templates.env.filters["h"] = _hours
templates.env.globals["weekday"] = lambda d: WEEKDAYS[d.weekday()]


def render(request: Request, name: str, user=None, status_code: int = 200, **ctx):
    s = get_settings()
    ctx.update(
        user=user, settings=s, csrf=csrf_token(request),
        lvl=lambda h: level_class(h, s), crit=s.critical_threshold, thresholds=s.thresholds,
    )
    return templates.TemplateResponse(request, name, ctx, status_code=status_code)
