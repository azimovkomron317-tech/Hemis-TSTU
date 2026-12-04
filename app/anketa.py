"""Talaba anketasi: maydonlar ro'yxati va yordamchi funksiyalar.

Yangi maydon qo'shish uchun FIELDS ro'yxatiga bitta qator qo'shing - forma, ko'rinish,
Excel eksport va o'zgarishlar tarixi avtomatik ishlaydi.

Turlar: text, phone, textarea, int, bool, choice
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Student, StudentInfo, StudentInfoChange, User


@dataclass(frozen=True)
class Field:
    name: str
    label: str
    section: str
    type: str = "text"
    choices: tuple[str, ...] = ()
    key: bool = False  # to'ldirilganlik foizida hisobga olinadi


RESIDENCE = ("Talabalar turar joyi (TTJ)", "Ijara", "O'z uyi", "Qarindoshinikida", "Boshqa")
FAMILY = ("To'liq oila", "Chala yetim (otasi yo'q)", "Chala yetim (onasi yo'q)", "To'liq yetim",
          "Ota-onasi ajrashgan", "Boshqa")
MARITAL = ("Turmush qurmagan", "Turmush qurgan", "Ajrashgan")

FIELDS: list[Field] = [
    # Yashash joyi
    Field("residence_type", "Hozir qayerda yashaydi", "Yashash joyi", "choice", RESIDENCE, key=True),
    Field("current_address", "Hozirgi manzil", "Yashash joyi", key=True),
    Field("dorm_room", "TTJ bino va xona raqami", "Yashash joyi"),
    Field("landlord_name", "Uy egasi (ijara bo'lsa)", "Yashash joyi"),
    Field("landlord_phone", "Uy egasi telefoni", "Yashash joyi", "phone"),
    Field("roommates", "Birga yashaydiganlar", "Yashash joyi"),
    # Oila
    Field("family_status", "Oilaviy kelib chiqishi", "Oila", "choice", FAMILY, key=True),
    Field("family_members", "Oila a'zolari soni", "Oila", "int"),
    Field("siblings", "Aka-uka, opa-singillar soni", "Oila", "int"),
    Field("father_name", "Otasining F.I.Sh.", "Oila", key=True),
    Field("father_phone", "Otasining telefoni", "Oila", "phone", key=True),
    Field("father_work", "Otasining ish joyi", "Oila"),
    Field("mother_name", "Onasining F.I.Sh.", "Oila", key=True),
    Field("mother_phone", "Onasining telefoni", "Oila", "phone", key=True),
    Field("mother_work", "Onasining ish joyi", "Oila"),
    Field("marital_status", "Oilaviy holati", "Oila", "choice", MARITAL),
    Field("children", "Farzandlari soni", "Oila", "int"),
    # Ijtimoiy holat
    Field("disability", "Nogironligi bor", "Ijtimoiy holat", "bool"),
    Field("disability_group", "Nogironlik guruhi", "Ijtimoiy holat"),
    Field("low_income", "Kam ta'minlangan oila (ijtimoiy reestr)", "Ijtimoiy holat", "bool"),
    Field("youth_registry", "\"Yoshlar daftari\"da", "Ijtimoiy holat", "bool"),
    Field("women_registry", "\"Ayollar daftari\"da", "Ijtimoiy holat", "bool"),
    Field("works", "Ishlaydi", "Ijtimoiy holat", "bool"),
    Field("work_place", "Ish joyi", "Ijtimoiy holat"),
    # Aloqa
    Field("phone", "Talabaning telefoni", "Aloqa", "phone", key=True),
    Field("phone2", "Qo'shimcha telefon", "Aloqa", "phone"),
    Field("telegram", "Telegram username", "Aloqa"),
    # Boshqa
    Field("health", "Sog'lig'i haqida (surunkali kasallik va h.k.)", "Boshqa", "textarea"),
    Field("interests", "Qiziqishlari, to'garak, sport", "Boshqa", "textarea"),
    Field("achievements", "Yutuqlari", "Boshqa", "textarea"),
    Field("notes", "Kurator izohi", "Boshqa", "textarea"),
]
BY_NAME = {f.name: f for f in FIELDS}
SECTIONS = list(dict.fromkeys(f.section for f in FIELDS))


def get_info(db: Session, student_id: int) -> dict:
    info = db.get(StudentInfo, student_id)
    return dict(info.data or {}) if info else {}


def completeness(data: dict) -> int:
    fam = data.get("family_status") or ""
    skip = set()
    if "otasi yo'q" in fam or "To'liq yetim" in fam:
        skip |= {"father_name", "father_phone"}
    if "onasi yo'q" in fam or "To'liq yetim" in fam:
        skip |= {"mother_name", "mother_phone"}
    keys = [f for f in FIELDS if f.key and f.name not in skip]
    filled = sum(1 for f in keys if data.get(f.name) not in (None, "", False))
    return round(filled / len(keys) * 100)


def display(field: Field, value) -> str:
    if field.type == "bool":
        return "Ha" if value else "Yo'q"
    return "" if value is None else str(value)


def parse_form(form) -> dict:
    """Formadan kelgan qiymatlarni tozalab, turlariga keltiradi."""
    out: dict = {}
    for f in FIELDS:
        raw = form.get(f.name)
        if f.type == "bool":
            out[f.name] = bool(raw)
            continue
        val = (str(raw).strip() if raw is not None else "")[:2000 if f.type == "textarea" else 300]
        if f.type == "int":
            out[f.name] = int(val) if val.isdigit() else None
        elif f.type == "choice":
            out[f.name] = val if val in f.choices else ""
        else:
            out[f.name] = val
    return out


def save_info(db: Session, student: Student, user: User, new: dict) -> int:
    """Saqlaydi va o'zgargan maydonlarni tarixga yozadi. O'zgarganlar sonini qaytaradi."""
    info = db.get(StudentInfo, student.id)
    if not info:
        info = StudentInfo(student_id=student.id, data={})
        db.add(info)
    old = dict(info.data or {})
    changed = 0
    for f in FIELDS:
        before, after = old.get(f.name), new.get(f.name)
        if (before in (None, "", False)) and (after in (None, "", False)):
            continue
        if before != after:
            db.add(StudentInfoChange(student_id=student.id, user_id=user.id, field=f.name,
                                     old=display(f, before), new=display(f, after)))
            changed += 1
    if changed:
        info.data = {**old, **new}
        info.updated_by = user.id
        info.updated_at = datetime.now()
    db.commit()
    return changed


def history(db: Session, student_id: int, limit: int = 50):
    return db.scalars(select(StudentInfoChange).where(StudentInfoChange.student_id == student_id)
                      .order_by(StudentInfoChange.id.desc()).limit(limit)).all()


def all_infos(db: Session, student_ids: list[int]) -> dict[int, dict]:
    if not student_ids:
        return {}
    rows = db.scalars(select(StudentInfo).where(StudentInfo.student_id.in_(student_ids)))
    return {r.student_id: dict(r.data or {}) for r in rows}
