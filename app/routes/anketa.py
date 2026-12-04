"""Talaba anketasi: ko'rish, tahrirlash (kurator/dekanat/admin), ro'yxat va Excel eksport."""
from __future__ import annotations

import csv
import io
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import anketa as ak
from app import services as sv
from app.db import get_db
from app.models import Group, Student, StudentInfo, User
from app.security import current_user, require_roles, verify_csrf
from app.web import render

router = APIRouter()
info_staff = require_roles("tutor", "dean", "admin")
FLAGS = [("disability", "Nogironligi bor"), ("low_income", "Kam ta'minlangan"), ("youth_registry", "Yoshlar daftari"),
         ("women_registry", "Ayollar daftari"), ("works", "Ishlaydi")]


def _student_or_404(db: Session, user: User, student_id: int, edit: bool = False) -> Student:
    st = db.get(Student, student_id)
    allowed = st and (sv.can_edit_info(db, user, st) if edit else sv.can_view_info(db, user, st))
    if not allowed:
        raise HTTPException(404, "Talaba topilmadi yoki ruxsat yo'q")
    return st


@router.get("/student/{student_id}/anketa")
def anketa_page(student_id: int, request: Request, saved: int | None = None, user: User = Depends(current_user),
                db: Session = Depends(get_db)):
    st = _student_or_404(db, user, student_id)
    data = ak.get_info(db, st.id)
    info = db.get(StudentInfo, st.id)
    editor = db.get(User, info.updated_by) if info and info.updated_by else None
    return render(request, "anketa/student.html", user=user, student=st, data=data, fields=ak.FIELDS,
                  sections=ak.SECTIONS, can_edit=sv.can_edit_info(db, user, st), info=info, editor=editor,
                  pct=ak.completeness(data), history=ak.history(db, st.id), labels={f.name: f.label for f in ak.FIELDS},
                  display=ak.display, saved=saved)


@router.post("/student/{student_id}/anketa", dependencies=[Depends(verify_csrf)])
async def anketa_save(student_id: int, request: Request, user: User = Depends(current_user),
                      db: Session = Depends(get_db)):
    st = _student_or_404(db, user, student_id, edit=True)
    form = await request.form()
    n = ak.save_info(db, st, user, ak.parse_form(form))
    return RedirectResponse(f"/student/{st.id}/anketa?saved={n}", 303)


def _filtered(db: Session, user: User, group: int | None, residence: str, family: str, flag: str, q: str,
              incomplete: bool):
    students = sv.info_scope_students(db, user)
    infos = ak.all_infos(db, [s.id for s in students])
    rows = []
    for s in students:
        d = infos.get(s.id, {})
        if group and s.group_id != group:
            continue
        if residence and d.get("residence_type") != residence:
            continue
        if family and d.get("family_status") != family:
            continue
        if flag and not d.get(flag):
            continue
        if q and q.lower() not in s.full_name.lower() and q not in s.student_id_number:
            continue
        pct = ak.completeness(d)
        if incomplete and pct >= 100:
            continue
        rows.append((s, d, pct))
    return students, rows


@router.get("/anketa")
def anketa_list(request: Request, group: int | None = None, residence: str = "", family: str = "", flag: str = "",
                q: str = "", incomplete: int = 0, user: User = Depends(info_staff), db: Session = Depends(get_db)):
    students, rows = _filtered(db, user, group, residence, family, flag, q, bool(incomplete))
    gids = sorted({s.group_id for s in students if s.group_id})
    groups = db.scalars(select(Group).where(Group.id.in_(gids or [-1])).order_by(Group.name)).all()
    filled = sum(1 for _, d, p in rows if p >= 100)
    return render(request, "anketa/list.html", user=user, rows=rows, groups=groups, flags=FLAGS,
                  residences=ak.RESIDENCE, families=ak.FAMILY, filled=filled,
                  f={"group": group, "residence": residence, "family": family, "flag": flag, "q": q,
                     "incomplete": incomplete})


@router.get("/anketa/export.csv")
def anketa_export(group: int | None = None, residence: str = "", family: str = "", flag: str = "", q: str = "",
                  incomplete: int = 0, user: User = Depends(info_staff), db: Session = Depends(get_db)):
    _, rows = _filtered(db, user, group, residence, family, flag, q, bool(incomplete))
    buf = io.StringIO()
    buf.write("﻿")
    w = csv.writer(buf, delimiter=";")
    hemis_cols = [("F.I.Sh.", "full_name"), ("Talaba ID", "student_id_number"), ("Tug'ilgan sana", "birth_date"),
                  ("Jinsi", "gender"), ("Viloyat", "province"), ("Tuman", "district"), ("Doimiy manzil", "address"),
                  ("Turar joy (HEMIS)", "accommodation"), ("Ijtimoiy toifa (HEMIS)", "social_category"),
                  ("To'lov shakli", "payment_form")]
    w.writerow(["#", "Guruh"] + [h for h, _ in hemis_cols] + [f.label for f in ak.FIELDS] + ["To'ldirilgan %"])
    for i, (s, d, pct) in enumerate(rows, 1):
        hem = [getattr(s, a) for _, a in hemis_cols]
        hem = [v.strftime("%d.%m.%Y") if isinstance(v, date) else (v or "") for v in hem]
        w.writerow([i, s.group.name if s.group else ""] + hem + [ak.display(f, d.get(f.name)) for f in ak.FIELDS] + [pct])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="anketalar_{date.today():%Y%m%d}.csv"'})
