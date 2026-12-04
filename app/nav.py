"""Yon menyu (sidebar): rolga qarab bo'limlar, belgilar (ikonka) va hisoblagichlar."""
from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import func, select

ROLE_NAMES = {"student": "Talaba", "teacher": "O'qituvchi", "tutor": "Kurator", "dean": "Dekanat", "admin": "Administrator"}


@dataclass
class Item:
    href: str
    label: str
    icon: str
    badge: int | str | None = None
    children: list["Item"] = field(default_factory=list)


@dataclass
class Section:
    title: str
    items: list[Item]


def _counts(user) -> dict:
    """Menyu yonidagi raqamlar: ochiq arizalar, 74+ soat qoldirganlar."""
    from app import services as sv
    from app.arizalar import OPEN
    from app.config import get_settings
    from app.db import SessionLocal
    from app.models import Ticket

    out: dict = {}
    try:
        with SessionLocal() as db:
            if user.role in ("dean", "admin", "tutor"):
                q = sv.ticket_scope(db, user).where(Ticket.status.in_(OPEN))
                out["tickets"] = db.scalar(select(func.count()).select_from(q.subquery())) or 0
            if user.role in ("dean", "admin"):
                s = get_settings()
                fac = user.faculty_id if user.role == "dean" else None
                out["critical"] = len(sv.students_with_hours(db, s, faculty_id=fac, min_hours=float(s.critical_threshold)))
    except Exception:  # menyu hech qachon sahifani buzmasligi kerak
        pass
    return out


def build_nav(user) -> list[Section]:
    if not user:
        return []
    r = user.role
    c = _counts(user)
    main: list[Item] = []
    if r in ("dean", "admin"):
        main.append(Item("/dean/panel", "Umumiy ko'rinish", "grid"))
        main.append(Item("/dean", "Talabalar", "users", c.get("critical") or None))
    if r == "student":
        main.append(Item("/me", "Mening sahifam", "user"))
    if r in ("teacher", "tutor"):
        main.append(Item("/teacher", "Guruhlarim", "users"))
    if r in ("tutor", "dean", "admin"):
        main.append(Item("/anketa", "Anketalar", "id"))

    sections = [Section("Asosiy", main)]
    if r in ("dean", "admin"):
        main.append(Item("/dean/stats", "Tahlil", "chart", children=[
            Item("/dean/stats", "Grafiklar", "chart"),
            Item("/dean/rating", "Reyting", "trophy"),
            Item("/dean/ozlashtirish", "O'zlashtirish", "layers"),
        ]))

    svc: list[Item] = []
    if r != "teacher":
        svc.append(Item("/arizalar", "Arizalar", "file", c.get("tickets") or None))
    svc.append(Item("/elonlar", "E'lonlar", "megaphone"))
    svc.append(Item("/imtihonlar", "Imtihonlar", "calendar"))
    if r in ("teacher", "tutor"):
        svc.append(Item("/qr", "QR-davomat", "qr"))
    svc.append(Item("/sorovnoma", "So'rovnoma" if r in ("student", "dean", "admin") else "Baholarim", "star"))
    svc.append(Item("/xonalar", "Xonalar", "door"))
    sections.append(Section("Xizmatlar", svc))
    if r == "admin":
        sections.append(Section("Tizim", [Item("/admin", "Boshqaruv", "settings")]))
    return sections


ICONS = {
    "grid": '<rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="2"/><rect x="3" y="14" width="7" height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx="2"/>',
    "users": '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.8-3.6 3.4-5.5 6.5-5.5s5.7 1.9 6.5 5.5"/><path d="M16 4.6a3.5 3.5 0 0 1 0 6.8M18 14.8c1.9.7 3.1 2.4 3.5 5.2"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21c1-4.2 4-6.5 8-6.5s7 2.3 8 6.5"/>',
    "id": '<rect x="3" y="4" width="18" height="16" rx="3"/><circle cx="9" cy="11" r="2.5"/><path d="M5.5 17c.6-1.8 1.9-2.8 3.5-2.8s2.9 1 3.5 2.8M15 10h3M15 14h3"/>',
    "chart": '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
    "trophy": '<path d="M8 4h8v5a4 4 0 0 1-8 0V4z"/><path d="M8 6H4.5a3 3 0 0 0 3.5 4M16 6h3.5a3 3 0 0 1-3.5 4M12 13v4M8 20h8"/>',
    "layers": '<path d="M12 3 2.5 8 12 13l9.5-5L12 3z"/><path d="m2.5 12.5 9.5 5 9.5-5M2.5 17l9.5 5 9.5-5"/>',
    "file": '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8l-5-5z"/><path d="M14 3v5h5M9 13h6M9 17h4"/>',
    "megaphone": '<path d="M3 11v3a1 1 0 0 0 1 1h2l5 4V6L6 10H4a1 1 0 0 0-1 1z"/><path d="M15 9a4 4 0 0 1 0 6M18 6a8 8 0 0 1 0 12"/>',
    "calendar": '<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M3 10h18M8 3v4M16 3v4"/>',
    "qr": '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><path d="M14 14h3v3h-3zM20 14v.01M17 20h4v-3M14 20v.01"/>',
    "star": '<path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9L12 3z"/>',
    "door": '<path d="M4 21h16M6 21V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v17"/><circle cx="14.5" cy="12" r=".9"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
    "logout": '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9"/>',
    "panel": '<rect x="3" y="3" width="18" height="18" rx="3"/><path d="M9 3v18"/>',
    "chevron": '<path d="m9 6 6 6-6 6"/>',
    "drop": '<path d="M12 3s6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 6-11 6-11z"/>',
    "menu": '<path d="M4 6h16M4 12h16M4 18h16"/>',
}


def icon(name: str, size: int = 18) -> str:
    from markupsafe import Markup

    return Markup(f'<svg class="ic" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
                  f'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ICONS.get(name, "")}</svg>')
