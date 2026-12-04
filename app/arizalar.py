"""Ariza turlari va murojaat qabul qiluvchilari.

Yangi ariza turi qo'shish uchun TYPES ro'yxatiga bitta yozuv qo'shing:
  fields  - talaba to'ldiradigan maydonlar (name, label, type)
  text    - rasmiy ariza matni shabloni ({maydon} lar o'rniga qiymat qo'yiladi)
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class AField:
    name: str
    label: str
    type: str = "text"  # text | textarea | date | number
    required: bool = True


@dataclass(frozen=True)
class AType:
    code: str
    title: str
    hint: str
    text: str
    fields: tuple[AField, ...] = field(default_factory=tuple)
    needs_file: bool = False


TYPES: list[AType] = [
    AType("malumotnoma", "Ma'lumotnoma olish",
          "O'qish joyidan ma'lumotnoma (harbiy komissariat, ish joyi, bank va h.k. uchun)",
          "Menga {purpose} uchun universitetda o'qishim haqida ma'lumotnoma berishingizni so'rayman.",
          (AField("purpose", "Qayerga taqdim etiladi"),)),
    AType("sababli", "Darsni sababli deb hisoblash",
          "Kasallik yoki boshqa uzrli sabab bilan qoldirilgan darslar uchun. Hujjatni ilova qiling.",
          "{date_from} dan {date_to} gacha {reason} sababli darslarga qatnasha olmadim. Ushbu kunlarda qoldirilgan "
          "darslarimni sababli deb hisoblashingizni so'rayman. Tasdiqlovchi hujjat ilova qilinadi.",
          (AField("date_from", "Qaysi sanadan", "date"), AField("date_to", "Qaysi sanagacha", "date"),
           AField("reason", "Sabab (masalan: kasallik)")), needs_file=True),
    AType("tushuntirish", "Tushuntirish xati",
          "Dars qoldirish yoki boshqa holat bo'yicha tushuntirish",
          "{explanation}",
          (AField("explanation", "Tushuntirish matni", "textarea"),)),
    AType("akademik_tatil", "Akademik ta'til",
          "Sog'lig'i, oilaviy sharoit yoki harbiy xizmat sababli",
          "{reason} sababli menga {date_from} dan boshlab akademik ta'til berishingizni so'rayman.",
          (AField("reason", "Sabab"), AField("date_from", "Qaysi sanadan", "date")), needs_file=True),
    AType("qayta_topshirish", "Qayta topshirish (qarzdorlik)",
          "Akademik qarzdorlikni topshirishga ruxsat",
          "{subject} fanidan akademik qarzdorligimni qayta topshirishimga ruxsat berishingizni so'rayman.",
          (AField("subject", "Fan nomi"),)),
    AType("ttj", "Talabalar turar joyidan joy",
          "TTJdan joy ajratish to'g'risida",
          "Doimiy yashash joyim {home} bo'lgani sababli menga talabalar turar joyidan joy ajratishingizni so'rayman. {extra}",
          (AField("home", "Doimiy yashash joyingiz (viloyat, tuman)"),
           AField("extra", "Qo'shimcha (ijtimoiy holat va h.k.)", "textarea", required=False))),
    AType("kochirish", "O'qishni ko'chirish / guruh almashtirish",
          "Boshqa guruh, ta'lim shakli yoki OTMga ko'chirish",
          "Meni {target} ga ko'chirishingizni so'rayman. Sababi: {reason}.",
          (AField("target", "Qayerga (guruh, ta'lim shakli yoki OTM)"), AField("reason", "Sabab"))),
    AType("boshqa", "Boshqa ariza", "Yuqoridagilarga to'g'ri kelmasa",
          "{body}", (AField("body", "Ariza matni", "textarea"),)),
]
BY_CODE = {t.code: t for t in TYPES}

RECIPIENTS = {
    "dekanat": "Dekanat",
    "kurator": "Kurator (tyutor)",
    "texnik": "Texnik yordam (sayt, HEMIS login)",
}

STATUS = {
    "new": ("Yangi", "notice"),
    "in_review": ("Ko'rib chiqilmoqda", "notice"),
    "approved": ("Tasdiqlandi", "ok"),
    "rejected": ("Rad etildi", "danger"),
    "answered": ("Javob berildi", "ok"),
    "closed": ("Yopilgan", "ok"),
}
OPEN = ("new", "in_review")


def render_text(t: AType, values: dict) -> str:
    class _D(dict):
        def __missing__(self, k):
            return ""

    vals = {k: (v or "").strip() for k, v in values.items()}
    for f in t.fields:
        if f.type == "date" and len(vals.get(f.name, "")) == 10 and vals[f.name][4] == "-":
            y, m, d = vals[f.name].split("-")
            vals[f.name] = f"{d}.{m}.{y}"
    return t.text.format_map(_D(vals)).strip()
