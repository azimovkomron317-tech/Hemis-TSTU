"""Kirish usullari: HEMIS oAuth (xodim/talaba), talaba login-paroli, mahalliy admin, demo."""
from __future__ import annotations

import hmac
import secrets
from datetime import datetime
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_db
from app.hemis import get_source
from app.hemis.base import HemisError
from app.models import Employee, Student, User
from app.security import after_login, current_user_optional, home_for, login_user, verify_csrf
from app.services import find_employee, tutor_group_ids
from app.web import render

router = APIRouter()


def _upsert_user(db: Session, login: str, **fields) -> User:
    user = db.scalar(select(User).where(User.login == login))
    if not user:
        user = User(login=login, is_active=True, **fields)
        db.add(user)
    else:
        for k, v in fields.items():
            if k == "role" and user.role in ("dean", "admin") and v in ("teacher", "tutor"):
                continue  # admin tomonidan berilgan yuqori rol saqlanadi
            if v is not None:
                setattr(user, k, v)
    if not user.is_active:
        raise HTTPException(403, "Akkaunt bloklangan")
    user.last_login_at = datetime.now()
    db.commit()
    return user


def _employee_user(db: Session, settings: Settings, login: str, full_name: str, employee: Employee | None) -> User:
    dean = settings.dean_map
    fields = dict(full_name=full_name or (employee.full_name if employee else login),
                  employee_id=employee.id if employee else None)
    if login in dean:
        fields.update(role="dean", faculty_id=dean[login])
    elif employee and tutor_group_ids(db, employee.id):
        fields["role"] = "tutor"
    else:
        fields["role"] = "teacher"
    return _upsert_user(db, f"e:{login}", **fields)


def _student_user(db: Session, student: Student) -> User:
    return _upsert_user(db, f"s:{student.student_id_number}", full_name=student.full_name,
                        role="student", student_id=student.id)


@router.get("/login")
def login_page(request: Request, user=Depends(current_user_optional), error: str = ""):
    if user:
        return RedirectResponse(home_for(user), 303)
    return render(request, "login.html", error=error)


@router.post("/login/student", dependencies=[Depends(verify_csrf)])
def login_student(request: Request, login: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    s = get_settings()
    if not s.allow_student_password_login:
        raise HTTPException(404)
    try:
        profile = get_source(s).student_login(login.strip(), password)
    except HemisError as e:
        return render(request, "login.html", error=str(e), status_code=401)
    student = None
    if profile.hemis_id:
        student = db.get(Student, profile.hemis_id)
    if not student and profile.student_id_number:
        student = db.scalar(select(Student).where(Student.student_id_number == profile.student_id_number))
    if not student:
        return render(request, "login.html", status_code=404,
                      error="Siz HEMIS'da topildingiz, lekin portal bazasida hali yo'qsiz. Sinxronlashdan keyin qayta urining.")
    user = _student_user(db, student)
    login_user(request, user)
    return RedirectResponse(after_login(request, user), 303)


@router.post("/login/admin", dependencies=[Depends(verify_csrf)])
def login_admin(request: Request, login: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    s = get_settings()
    ok = bool(s.admin_password) and hmac.compare_digest(login, s.admin_login) and hmac.compare_digest(password, s.admin_password)
    if not ok:
        return render(request, "login.html", error="Admin login yoki parol noto'g'ri", status_code=401)
    login_user(request, _upsert_user(db, f"a:{login}", full_name="Administrator", role="admin"))
    return RedirectResponse("/dean/panel", 303)


# ---------- HEMIS oAuth ----------

def _oauth_base(kind: str, s: Settings) -> str:
    if kind == "employee":
        return s.hemis_employee_url.rstrip("/")
    if kind == "student":
        return s.hemis_student_url.rstrip("/")
    raise HTTPException(404)


def _redirect_uri(kind: str, s: Settings) -> str:
    return f"{s.base_url.rstrip('/')}/auth/hemis/{kind}/callback"


@router.get("/auth/hemis/{kind}/start")
def oauth_start(kind: str, request: Request):
    s = get_settings()
    if not s.oauth_enabled:
        raise HTTPException(404, "HEMIS oAuth sozlanmagan")
    state = secrets.token_urlsafe(24)
    request.session["oauth_state"] = state
    q = urlencode({"client_id": s.hemis_oauth_client_id, "redirect_uri": _redirect_uri(kind, s),
                   "response_type": "code", "state": state})
    return RedirectResponse(f"{_oauth_base(kind, s)}/oauth/authorize?{q}", 302)


@router.get("/auth/hemis/{kind}/callback")
def oauth_callback(kind: str, request: Request, code: str = "", state: str = "", db: Session = Depends(get_db)):
    s = get_settings()
    base = _oauth_base(kind, s)
    expected = request.session.pop("oauth_state", None)
    if not code or not expected or not secrets.compare_digest(state, expected):
        return RedirectResponse("/login?error=Kirish+bekor+qilindi+yoki+eskirgan", 303)
    try:
        tok = httpx.post(f"{base}/oauth/access-token", data={
            "grant_type": "authorization_code", "client_id": s.hemis_oauth_client_id,
            "client_secret": s.hemis_oauth_client_secret, "redirect_uri": _redirect_uri(kind, s), "code": code,
        }, timeout=20, verify=s.hemis_verify_ssl).json()
        access = tok["access_token"]
        info = httpx.get(f"{base}/oauth/api/user", params={
            "fields": "id,uuid,type,name,login,firstname,surname,patronymic,employee_id_number,student_id_number,email",
        }, headers={"Authorization": f"Bearer {access}"}, timeout=20, verify=s.hemis_verify_ssl).json()
    except (httpx.HTTPError, KeyError, ValueError):
        return RedirectResponse("/login?error=HEMIS+bilan+aloqa+xatosi", 303)

    info = info.get("data", info) if isinstance(info, dict) else {}
    login = str(info.get("login") or info.get("employee_id_number") or info.get("student_id_number") or info.get("id"))
    name = info.get("name") or " ".join(filter(None, [info.get("surname"), info.get("firstname"), info.get("patronymic")]))
    if kind == "student":
        sid_number = str(info.get("student_id_number") or info.get("login") or "")
        student = db.scalar(select(Student).where(Student.student_id_number == sid_number))
        if not student:
            return RedirectResponse("/login?error=Talaba+portal+bazasida+topilmadi", 303)
        user = _student_user(db, student)
    else:
        emp = find_employee(db, login=login, employee_id_number=str(info.get("employee_id_number") or ""), name=name)
        user = _employee_user(db, s, login, name, emp)
    login_user(request, user)
    return RedirectResponse(after_login(request, user), 303)


# ---------- Demo (faqat HEMIS_MODE=mock) ----------

@router.get("/login/demo/{role}")
def demo_login(role: str, request: Request, db: Session = Depends(get_db)):
    s = get_settings()
    if s.hemis_mode != "mock":
        raise HTTPException(404)
    if role == "student":
        from app.services import students_with_hours

        top = students_with_hours(db, s, limit=1)
        if not top:
            raise HTTPException(503, "Avval sinxronlash kerak")
        user = _student_user(db, top[0].student)
    elif role == "teacher":
        emp = db.scalar(select(Employee).order_by(Employee.id))
        if not emp:
            raise HTTPException(503, "Avval sinxronlash kerak")
        user = _upsert_user(db, f"e:{emp.employee_id_number}", full_name=emp.full_name, role="teacher", employee_id=emp.id)
    elif role == "tutor":
        from app.models import TutorGroup

        tg = db.scalar(select(TutorGroup).order_by(TutorGroup.id))
        if not tg:
            raise HTTPException(503, "Avval sinxronlash kerak")
        emp = db.get(Employee, tg.employee_id)
        user = _employee_user(db, s, emp.employee_id_number, emp.full_name, emp)
    elif role == "dean":
        user = _upsert_user(db, "e:demo-dekan", full_name="Demo Dekanat", role="dean", faculty_id=None)
    else:
        raise HTTPException(404)
    login_user(request, user)
    return RedirectResponse(after_login(request, user), 303)


@router.post("/logout", dependencies=[Depends(verify_csrf)])
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", 303)
