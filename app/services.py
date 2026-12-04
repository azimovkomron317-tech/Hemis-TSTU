"""Hisob-kitoblar: qoldirilgan soatlar, qarzdorliklar, ruxsat doirasi."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import (
    Attendance, Contract, Employee, Faculty, Grade, Group, ScheduleItem, Student, Subject, TutorGroup, User,
)


def hours_expr(settings: Settings):
    if settings.count_excused_absences:
        return Attendance.absent_off + Attendance.absent_on
    return Attendance.absent_off


def period_filter(settings: Settings):
    if settings.absence_period == "education_year":
        return Attendance.education_year_current.is_(True)
    return Attendance.semester_current.is_(True)


def period_key(db: Session, settings: Settings) -> str:
    """Ogohlantirishlar qaysi davr uchun yuborilganini ajratish kaliti (masalan 'semester:2026-13')."""
    row = db.execute(
        select(Attendance.education_year, Attendance.semester_code).where(period_filter(settings)).limit(1)
    ).first()
    if not row:
        return f"{settings.absence_period}:-"
    if settings.absence_period == "education_year":
        return f"year:{row[0]}"
    return f"semester:{row[0]}-{row[1]}"


def level_for(hours: float, settings: Settings) -> int:
    """0 = normal, 1.. = nechanchi chegaradan o'tgan."""
    lvl = 0
    for i, t in enumerate(settings.thresholds, start=1):
        if hours >= t:
            lvl = i
    return lvl


def level_class(hours: float, settings: Settings) -> str:
    th = settings.thresholds
    if hours >= th[-1]:
        return "danger"
    if len(th) > 1 and hours >= th[-2]:
        return "warn"
    if hours >= th[0]:
        return "notice"
    return "ok"


@dataclass
class StudentHours:
    student: Student
    unexcused: float
    excused: float
    counted: float


def student_hours_query(settings: Settings):
    """Har talaba uchun (student_id, sababsiz, sababli, hisoblanadigan) jamlanma subquery."""
    return (
        select(
            Attendance.student_id.label("student_id"),
            func.coalesce(func.sum(Attendance.absent_off), 0).label("unexcused"),
            func.coalesce(func.sum(Attendance.absent_on), 0).label("excused"),
            func.coalesce(func.sum(hours_expr(settings)), 0).label("counted"),
        )
        .where(period_filter(settings))
        .group_by(Attendance.student_id)
        .subquery()
    )


def students_with_hours(
    db: Session, settings: Settings, *, faculty_id: int | None = None, group_ids: list[int] | None = None,
    group_id: int | None = None, min_hours: float | None = None, search: str = "", limit: int | None = None,
) -> list[StudentHours]:
    sq = student_hours_query(settings)
    counted = func.coalesce(sq.c.counted, 0)
    q = (
        select(Student, func.coalesce(sq.c.unexcused, 0), func.coalesce(sq.c.excused, 0), counted)
        .outerjoin(sq, sq.c.student_id == Student.id)
    )
    if faculty_id:
        q = q.where(Student.faculty_id == faculty_id)
    if group_ids is not None:
        q = q.where(Student.group_id.in_(group_ids or [-1]))
    if group_id:
        q = q.where(Student.group_id == group_id)
    if min_hours is not None:
        q = q.where(counted >= min_hours)
    if search:
        like = f"%{search.strip()}%"
        q = q.where((Student.full_name.ilike(like)) | (Student.student_id_number.ilike(like)))
    q = q.order_by(counted.desc(), Student.full_name)
    if limit:
        q = q.limit(limit)
    return [StudentHours(s, float(u), float(e), float(c)) for s, u, e, c in db.execute(q)]


def hours_for_student(db: Session, settings: Settings, student_id: int) -> StudentHours | None:
    s = db.get(Student, student_id)
    if not s:
        return None
    row = db.execute(
        select(
            func.coalesce(func.sum(Attendance.absent_off), 0),
            func.coalesce(func.sum(Attendance.absent_on), 0),
            func.coalesce(func.sum(hours_expr(settings)), 0),
        ).where(Attendance.student_id == student_id, period_filter(settings))
    ).one()
    return StudentHours(s, float(row[0]), float(row[1]), float(row[2]))


def hours_by_subject(db: Session, settings: Settings, student_id: int):
    return db.execute(
        select(Subject.name, func.sum(Attendance.absent_off), func.sum(Attendance.absent_on))
        .join(Subject, Subject.id == Attendance.subject_id, isouter=True)
        .where(Attendance.student_id == student_id, period_filter(settings))
        .group_by(Subject.name)
        .order_by(func.sum(Attendance.absent_off).desc())
    ).all()


def absences(db: Session, settings: Settings, student_id: int, limit: int = 200):
    return db.scalars(
        select(Attendance).where(Attendance.student_id == student_id, period_filter(settings))
        .order_by(Attendance.lesson_date.desc()).limit(limit)
    ).all()


def grades_for(db: Session, student_id: int):
    return db.scalars(select(Grade).where(Grade.student_id == student_id).order_by(Grade.subject_id, Grade.exam_type)).all()


def debts_for(db: Session, settings: Settings, student_id: int):
    """Qarzdorlik: yakuniy nazorat bahosi o'tish bahosidan past bo'lgan fanlar (100 ballik shkalaga keltirilgan)."""
    out = []
    for g in db.scalars(select(Grade).where(Grade.student_id == student_id, Grade.is_final.is_(True))):
        pct = g.grade / g.max_grade * 100 if g.max_grade else g.grade
        if pct < settings.pass_grade:
            out.append(g)
    return out


def week_bounds(day: date) -> tuple[date, date]:
    start = day - timedelta(days=day.weekday())
    return start, start + timedelta(days=6)


def schedule_for_group(db: Session, group_id: int, start: date, end: date):
    return db.scalars(
        select(ScheduleItem).where(ScheduleItem.group_id == group_id, ScheduleItem.lesson_date.between(start, end))
        .order_by(ScheduleItem.lesson_date, ScheduleItem.start_time)
    ).all()


def schedule_for_teacher(db: Session, employee_id: int, start: date, end: date):
    return db.scalars(
        select(ScheduleItem).where(ScheduleItem.employee_id == employee_id, ScheduleItem.lesson_date.between(start, end))
        .order_by(ScheduleItem.lesson_date, ScheduleItem.start_time)
    ).all()


def teacher_group_ids(db: Session, employee_id: int) -> list[int]:
    """O'qituvchi dars beradigan guruhlar (dars jadvali va davomat bo'yicha)."""
    a = set(db.scalars(select(ScheduleItem.group_id).where(ScheduleItem.employee_id == employee_id).distinct()))
    b = set(db.scalars(select(Attendance.group_id).where(Attendance.employee_id == employee_id).distinct()))
    return sorted(g for g in a | b if g)


def tutor_group_ids(db: Session, employee_id: int) -> list[int]:
    return sorted(db.scalars(select(TutorGroup.group_id).where(TutorGroup.employee_id == employee_id)))


def staff_group_ids(db: Session, user: User) -> set[int]:
    """O'qituvchi/kurator ko'ra oladigan guruhlar: dars beradigan + kurator bo'lgan guruhlar."""
    if not user.employee_id:
        return set()
    return set(teacher_group_ids(db, user.employee_id)) | set(tutor_group_ids(db, user.employee_id))


def groups_by_ids(db: Session, ids: list[int]):
    return db.scalars(select(Group).where(Group.id.in_(ids or [-1])).order_by(Group.name)).all()


# ---------- ruxsatlar ----------

def can_view_student(db: Session, user: User, student: Student) -> bool:
    if user.role == "admin":
        return True
    if user.role == "dean":
        return user.faculty_id is None or student.faculty_id == user.faculty_id
    if user.role in ("teacher", "tutor"):
        return student.group_id in staff_group_ids(db, user)
    if user.role == "student":
        return user.student_id == student.id
    return False


def can_view_group(db: Session, user: User, group: Group) -> bool:
    if user.role == "admin":
        return True
    if user.role == "dean":
        return user.faculty_id is None or group.faculty_id == user.faculty_id
    if user.role in ("teacher", "tutor"):
        return group.id in staff_group_ids(db, user)
    return False


def find_employee(db: Session, *, login: str = "", employee_id_number: str = "", name: str = "",
                  hemis_id: int | None = None) -> Employee | None:
    if employee_id_number:
        e = db.scalar(select(Employee).where(Employee.employee_id_number == employee_id_number))
        if e:
            return e
    if login:
        e = db.scalar(select(Employee).where(Employee.employee_id_number == login))
        if e:
            return e
    if name:
        e = db.scalar(select(Employee).where(func.lower(Employee.full_name) == name.lower()))
        if e:
            return e
    if hemis_id:
        return db.get(Employee, hemis_id)
    return None




# ---------- anketa ruxsatlari ----------

def can_edit_info(db: Session, user: User, student: Student) -> bool:
    """Anketani tahrirlash: admin, dekanat (o'z doirasi) va kurator (faqat o'z guruhlari)."""
    if user.role in ("admin", "dean"):
        return can_view_student(db, user, student)
    if user.role == "tutor" and user.employee_id:
        return student.group_id in tutor_group_ids(db, user.employee_id)
    return False


def can_view_info(db: Session, user: User, student: Student) -> bool:
    """Anketani ko'rish: tahrirlay oladiganlar + talabaning o'zi. Oddiy o'qituvchi ko'rmaydi."""
    return can_edit_info(db, user, student) or (user.role == "student" and user.student_id == student.id)


def info_scope_students(db: Session, user: User) -> list[Student]:
    """Anketalar ro'yxatida ko'rinadigan talabalar."""
    q = select(Student).order_by(Student.full_name)
    if user.role == "dean" and user.faculty_id:
        q = q.where(Student.faculty_id == user.faculty_id)
    elif user.role == "tutor":
        q = q.where(Student.group_id.in_(tutor_group_ids(db, user.employee_id) if user.employee_id else [-1]))
    elif user.role != "admin" and user.role != "dean":
        return []
    return list(db.scalars(q))


# ---------- kontrakt ----------

def contract_for(db: Session, student_id: int) -> Contract | None:
    return db.scalar(select(Contract).where(Contract.student_id == student_id).order_by(Contract.education_year.desc()))


# ---------- statistika ----------

def weekly_absence(db: Session, settings: Settings, *, faculty_id: int | None = None, group_id: int | None = None,
                   weeks: int = 12, today: date | None = None) -> list[tuple[date, float]]:
    """Oxirgi N hafta bo'yicha jami qoldirilgan soatlar: [(hafta_boshi, soat), ...]"""
    today = today or date.today()
    first, _ = week_bounds(today - timedelta(weeks=weeks - 1))
    q = select(Attendance.lesson_date, func.sum(hours_expr(settings))).where(Attendance.lesson_date >= first)
    if faculty_id or group_id:
        q = q.join(Student, Student.id == Attendance.student_id)
        if faculty_id:
            q = q.where(Student.faculty_id == faculty_id)
        if group_id:
            q = q.where(Student.group_id == group_id)
    buckets: dict[date, float] = {first + timedelta(weeks=i): 0.0 for i in range(weeks)}
    for d, h in db.execute(q.group_by(Attendance.lesson_date)):
        wk, _ = week_bounds(d)
        if wk in buckets:
            buckets[wk] += float(h or 0)
    return sorted(buckets.items())


def top_subjects(db: Session, settings: Settings, *, faculty_id: int | None = None, group_id: int | None = None,
                 limit: int = 10):
    q = (select(Subject.name, func.sum(hours_expr(settings)).label("h"))
         .join(Subject, Subject.id == Attendance.subject_id).where(period_filter(settings)))
    if faculty_id or group_id:
        q = q.join(Student, Student.id == Attendance.student_id)
        if faculty_id:
            q = q.where(Student.faculty_id == faculty_id)
        if group_id:
            q = q.where(Student.group_id == group_id)
    return db.execute(q.group_by(Subject.name).order_by(func.sum(hours_expr(settings)).desc()).limit(limit)).all()


@dataclass
class RatingRow:
    id: int
    name: str
    students: int
    avg_hours: float
    critical: int
    avg_gpa: float | None


def rating(db: Session, settings: Settings, by: str = "group", faculty_id: int | None = None) -> list[RatingRow]:
    """Guruh yoki fakultetlar reytingi: o'rtacha qoldirilgan soat (kam = yaxshi) va o'rtacha GPA."""
    rows = students_with_hours(db, settings, faculty_id=faculty_id)
    agg: dict[int, dict] = {}
    for r in rows:
        key = r.student.group_id if by == "group" else r.student.faculty_id
        if not key:
            continue
        a = agg.setdefault(key, {"n": 0, "h": 0.0, "c": 0, "g": [], })
        a["n"] += 1
        a["h"] += r.counted
        a["c"] += int(r.counted >= settings.critical_threshold)
        if r.student.avg_gpa is not None:
            a["g"].append(r.student.avg_gpa)
    model = Group if by == "group" else Faculty
    names = {o.id: o.name for o in db.scalars(select(model).where(model.id.in_(list(agg) or [-1])))}
    out = [RatingRow(k, names.get(k, str(k)), a["n"], a["h"] / a["n"], a["c"],
                     round(sum(a["g"]) / len(a["g"]), 2) if a["g"] else None) for k, a in agg.items()]
    return sorted(out, key=lambda r: (r.avg_hours, -(r.avg_gpa or 0)))


def week_absence_by_student(db: Session, settings: Settings, start: date, end: date,
                            group_ids: list[int] | None = None, faculty_id: int | None = None, limit: int = 20):
    """Berilgan hafta ichida eng ko'p dars qoldirganlar."""
    h = func.sum(hours_expr(settings))
    q = (select(Student, h).join(Attendance, Attendance.student_id == Student.id)
         .where(Attendance.lesson_date.between(start, end)))
    if group_ids is not None:
        q = q.where(Student.group_id.in_(group_ids or [-1]))
    if faculty_id:
        q = q.where(Student.faculty_id == faculty_id)
    return [(s, float(x)) for s, x in db.execute(q.group_by(Student.id).having(h > 0).order_by(h.desc()).limit(limit))]


# ---------- arizalar va murojaatlar ----------

def ticket_scope(db: Session, user: User):
    """Foydalanuvchi ko'ra oladigan arizalar uchun so'rov."""
    from app.models import Ticket

    q = select(Ticket)
    if user.role == "student":
        return q.where(Ticket.student_id == (user.student_id or -1))
    if user.role == "admin":
        return q
    if user.role == "dean":
        q = q.where(Ticket.recipient == "dekanat")
        if user.faculty_id:
            q = q.join(Student, Student.id == Ticket.student_id).where(Student.faculty_id == user.faculty_id)
        return q
    if user.role == "tutor" and user.employee_id:
        return (q.join(Student, Student.id == Ticket.student_id)
                .where(Ticket.recipient == "kurator", Student.group_id.in_(tutor_group_ids(db, user.employee_id) or [-1])))
    return q.where(Ticket.id == -1)


def can_view_ticket(db: Session, user: User, ticket) -> bool:
    from app.models import Ticket

    return db.scalar(ticket_scope(db, user).where(Ticket.id == ticket.id)) is not None


def can_handle_ticket(db: Session, user: User, ticket) -> bool:
    return user.role != "student" and can_view_ticket(db, user, ticket)


def ticket_handlers(db: Session, ticket) -> list[User]:
    """Yangi ariza/murojaat haqida xabar olishi kerak bo'lgan xodimlar."""
    st = ticket.student
    users = db.scalars(select(User).where(User.is_active.is_(True), User.role.in_(["dean", "tutor", "admin"]))).all()
    out = []
    for u in users:
        if ticket.recipient == "texnik" and u.role == "admin":
            out.append(u)
        elif ticket.recipient == "dekanat" and u.role == "dean" and (u.faculty_id is None or u.faculty_id == st.faculty_id):
            out.append(u)
        elif (ticket.recipient == "kurator" and u.role == "tutor" and u.employee_id
              and st.group_id in tutor_group_ids(db, u.employee_id)):
            out.append(u)
    return out


# ---------- xonalar ----------

def room_grid(db: Session, day: date, building: str = ""):
    """{xona: {para: ScheduleItem}} va paralar ro'yxati."""
    from app.models import Room

    rq = select(Room).order_by(Room.building, Room.name)
    if building:
        rq = rq.where(Room.building == building)
    rooms = db.scalars(rq).all()
    items = db.scalars(select(ScheduleItem).where(ScheduleItem.lesson_date == day)).all()
    pairs: dict[str, tuple[str, str]] = {}
    for p, a, b in db.execute(select(ScheduleItem.lesson_pair, ScheduleItem.start_time, ScheduleItem.end_time).distinct()):
        if p:
            pairs.setdefault(p, (a, b))
    busy: dict[str, dict[str, ScheduleItem]] = {}
    for it in items:
        if it.auditorium:
            busy.setdefault(it.auditorium, {})[it.lesson_pair] = it
    pair_list = sorted(pairs.items(), key=lambda p: (len(p[0]), p[0]))
    return rooms, pair_list, busy


# ---------- fanlarni o'zlashtirish va kafedralar ----------

@dataclass
class MasteryRow:
    key: int | str
    name: str
    count: int          # baholar soni (talaba x fan)
    avg_pct: float      # o'rtacha yakuniy ball, %
    pass_rate: float    # o'tganlar ulushi, %
    extra: str = ""


def _teacher_map(db: Session) -> dict[tuple[int, int], int]:
    """(guruh, fan) -> shu fanni shu guruhga o'qitgan o'qituvchi (eng ko'p dars bo'yicha)."""
    from collections import Counter

    cnt: Counter = Counter()
    for g, sub, e in db.execute(select(ScheduleItem.group_id, ScheduleItem.subject_id, ScheduleItem.employee_id)):
        if g and sub and e:
            cnt[(g, sub, e)] += 1
    for g, sub, e in db.execute(select(Attendance.group_id, Attendance.subject_id, Attendance.employee_id).distinct()):
        if g and sub and e:
            cnt[(g, sub, e)] += 1
    best: dict[tuple[int, int], tuple[int, int]] = {}
    for (g, sub, e), n in cnt.items():
        if n > best.get((g, sub), (0, 0))[1]:
            best[(g, sub)] = (e, n)
    return {k: v[0] for k, v in best.items()}


def mastery(db: Session, settings: Settings, *, faculty_id: int | None = None, group_id: int | None = None):
    """Yakuniy nazorat natijalari bo'yicha fanlar, kafedralar va guruhlar kesimida o'zlashtirish."""
    from app.models import Kafedra

    q = (select(Grade.grade, Grade.max_grade, Grade.subject_id, Student.group_id)
         .join(Student, Student.id == Grade.student_id).where(Grade.is_final.is_(True)))
    if faculty_id:
        q = q.where(Student.faculty_id == faculty_id)
    if group_id:
        q = q.where(Student.group_id == group_id)
    tmap = _teacher_map(db)
    emp_kaf = dict(db.execute(select(Employee.id, Employee.kafedra_id)).all())
    kaf_names = dict(db.execute(select(Kafedra.id, Kafedra.name)).all())
    sub_names = dict(db.execute(select(Subject.id, Subject.name)).all())
    grp_names = dict(db.execute(select(Group.id, Group.name)).all())
    agg: dict[str, dict] = {"subject": {}, "kafedra": {}, "group": {}}

    def add(kind, key, pct):
        a = agg[kind].setdefault(key, [0, 0.0, 0])
        a[0] += 1
        a[1] += pct
        a[2] += int(pct >= settings.pass_grade)

    for grade, mx, sub, grp in db.execute(q):
        pct = grade / mx * 100 if mx else grade
        if sub:
            add("subject", sub, pct)
            kid = emp_kaf.get(tmap.get((grp, sub)))
            if kid:
                add("kafedra", kid, pct)
        if grp:
            add("group", grp, pct)

    def rows(kind, names):
        out = [MasteryRow(k, names.get(k, str(k)), a[0], a[1] / a[0], a[2] / a[0] * 100) for k, a in agg[kind].items()]
        return sorted(out, key=lambda r: (-r.avg_pct, -r.pass_rate))

    return rows("subject", sub_names), rows("kafedra", kaf_names), rows("group", grp_names)
