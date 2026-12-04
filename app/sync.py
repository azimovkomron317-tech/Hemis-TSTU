"""HEMIS -> portal bazasi sinxronlash.

Faqat O'QISH: HEMIS'ga hech narsa yozilmaydi.
Har SYNC_INTERVAL_MINUTES daqiqada avtomatik ishga tushadi (app/scheduler.py),
yoki qo'lda: `python -m app.cli sync` yoki admin sahifasidagi tugma.
"""
from __future__ import annotations

import json
import logging
import threading
from datetime import date, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.hemis import get_source
from app.hemis.base import HemisSource
from app.models import (
    Attendance, Contract, Employee, Faculty, Grade, Group, Kafedra, Room, ScheduleItem, Student, Subject, SyncLog,
    TutorGroup,
)

log = logging.getLogger(__name__)
_lock = threading.Lock()


class _Cache:
    """Fakultet/guruh/fan nomlarini yig'ib, oxirida bir marta yozadi."""

    def __init__(self):
        self.faculties: dict[int, str] = {}
        self.groups: dict[int, tuple[str, int | None]] = {}
        self.subjects: dict[int, str] = {}

    def flush(self, db: Session):
        for fid, name in self.faculties.items():
            db.merge(Faculty(id=fid, name=name or f"Fakultet #{fid}"))
        db.flush()
        for gid, (name, fid) in self.groups.items():
            db.merge(Group(id=gid, name=name or f"Guruh #{gid}", faculty_id=fid if fid in self.faculties else None))
        for sid, name in self.subjects.items():
            db.merge(Subject(id=sid, name=name or f"Fan #{sid}"))
        db.flush()


def _known(db: Session, model) -> set[int]:
    return set(db.scalars(select(model.id)))


def run_sync(db: Session, source: HemisSource | None = None, settings: Settings | None = None,
             send_alerts: bool = True) -> SyncLog:
    settings = settings or get_settings()
    if not _lock.acquire(blocking=False):
        raise RuntimeError("Sinxronlash allaqachon ishlayapti")
    entry = SyncLog(started_at=datetime.now(), source="")
    try:
        source = source or get_source(settings)
        entry.source = source.name
        stats = _do_sync(db, source)
        if send_alerts:
            from app.alerts import process_alerts

            stats["alerts"] = process_alerts(db, settings)
        entry.ok = True
        entry.stats = json.dumps(stats, ensure_ascii=False)
    except Exception as e:  # noqa: BLE001
        db.rollback()
        log.exception("Sinxronlashda xato")
        entry.error = f"{type(e).__name__}: {e}"[:3900]
    finally:
        entry.finished_at = datetime.now()
        db.add(entry)
        db.commit()
        _lock.release()
    return entry


def _do_sync(db: Session, src: HemisSource) -> dict:
    stats: dict[str, int] = {}
    cache = _Cache()

    # 1) Talabalar (+ fakultet va guruhlar)
    students = list(src.students())
    for s in students:
        if s.faculty_id:
            cache.faculties[s.faculty_id] = s.faculty_name
        if s.group_id:
            cache.groups[s.group_id] = (s.group_name, s.faculty_id)
    employees = list(src.employees())
    for e in employees:
        if e.faculty_id and e.faculty_id not in cache.faculties:
            cache.faculties[e.faculty_id] = e.faculty_name
    cache.flush(db)
    for s in students:
        db.merge(Student(
            id=s.id, student_id_number=s.student_id_number, full_name=s.full_name, group_id=s.group_id,
            faculty_id=s.faculty_id, level=s.level, specialty=s.specialty, status=s.status, phone=s.phone,
            avg_gpa=s.avg_gpa, birth_date=s.birth_date, gender=s.gender, citizenship=s.citizenship,
            province=s.province, district=s.district, address=s.address, accommodation=s.accommodation,
            social_category=s.social_category, email=s.email, education_form=s.education_form,
            payment_form=s.payment_form,
        ))
    kafedras = {e.kafedra_id: (e.kafedra_name, e.faculty_id) for e in employees if e.kafedra_id}
    for kid, (kname, kfac) in kafedras.items():
        db.merge(Kafedra(id=kid, name=kname or f"Kafedra #{kid}", faculty_id=kfac))
    db.flush()
    for e in employees:
        db.merge(Employee(
            id=e.id, full_name=e.full_name, short_name=e.short_name, employee_id_number=e.employee_id_number,
            faculty_id=e.faculty_id if e.faculty_id in cache.faculties else None, position=e.position,
            kafedra_id=e.kafedra_id,
        ))
    db.flush()
    stats["students"], stats["employees"] = len(students), len(employees)
    student_ids = {s.id for s in students} | _known(db, Student)

    # 2) Davomat: joriy o'quv yili to'liq almashtiriladi (HEMIS'da o'chirilgan/tuzatilgan yozuvlar ham yangilanadi)
    att = [a for a in src.attendance() if a.student_id in student_ids]
    for a in att:
        if a.subject_id:
            cache.subjects.setdefault(a.subject_id, a.subject_name)
    years = {a.education_year for a in att}
    grades = [g for g in src.grades() if g.student_id in student_ids]
    for g in grades:
        if g.subject_id:
            cache.subjects.setdefault(g.subject_id, g.subject_name)
    today = date.today()
    sched = list(src.schedule(today - timedelta(days=7), today + timedelta(days=21)))
    for s in sched:
        if s.subject_id:
            cache.subjects.setdefault(s.subject_id, s.subject_name)
    cache.flush(db)

    if att:
        db.execute(delete(Attendance).where(Attendance.education_year.in_(years)))
        seen = set()
        rows = []
        for a in att:
            key = (a.student_id, a.subject_id, a.lesson_date, a.lesson_pair)
            if key in seen:
                continue
            seen.add(key)
            rows.append(dict(
                hemis_id=a.hemis_id, student_id=a.student_id, subject_id=a.subject_id, employee_id=a.employee_id,
                group_id=a.group_id, lesson_date=a.lesson_date, lesson_pair=a.lesson_pair,
                training_type=a.training_type, absent_on=a.absent_on, absent_off=a.absent_off,
                semester_code=a.semester_code, semester_current=a.semester_current,
                education_year=a.education_year, education_year_current=a.education_year_current,
            ))
        for i in range(0, len(rows), 2000):
            db.execute(Attendance.__table__.insert(), rows[i:i + 2000])
    stats["attendance"] = len(att)

    # 3) Baholar
    if grades:
        db.execute(delete(Grade))
        seen = set()
        rows = []
        for g in grades:
            key = (g.student_id, g.subject_id, g.exam_type, g.semester_code)
            if key in seen:
                continue
            seen.add(key)
            rows.append(dict(student_id=g.student_id, subject_id=g.subject_id, exam_type=g.exam_type,
                             grade=g.grade, max_grade=g.max_grade, is_final=g.is_final,
                             semester_code=g.semester_code, semester_name=g.semester_name))
        for i in range(0, len(rows), 2000):
            db.execute(Grade.__table__.insert(), rows[i:i + 2000])
    stats["grades"] = len(grades)

    # 4) Dars jadvali (o'tgan hafta + keyingi 3 hafta)
    db.execute(delete(ScheduleItem).where(ScheduleItem.lesson_date >= today - timedelta(days=7),
                                          ScheduleItem.lesson_date <= today + timedelta(days=21)))
    seen_ids = set()
    for s in sched:
        if s.id in seen_ids:
            continue
        seen_ids.add(s.id)
        db.add(ScheduleItem(
            id=s.id, group_id=s.group_id, subject_id=s.subject_id, employee_id=s.employee_id,
            employee_name=s.employee_name, lesson_date=s.lesson_date, lesson_pair=s.lesson_pair,
            start_time=s.start_time, end_time=s.end_time, auditorium=s.auditorium, training_type=s.training_type,
        ))
    stats["schedule"] = len(seen_ids)

    # 5) Kuratorlar (HEMIS'dan kelganlari yangilanadi, admin qo'lda qo'shganlari saqlanadi)
    tutors = list(src.tutor_groups())
    if tutors:
        emp_ids = _known(db, Employee)
        grp_ids = _known(db, Group)
        db.execute(delete(TutorGroup).where(TutorGroup.source == "hemis"))
        db.flush()
        manual = {(t.employee_id, t.group_id) for t in db.scalars(select(TutorGroup))}
        pairs = {(t.employee_id, t.group_id) for t in tutors if t.employee_id in emp_ids and t.group_id in grp_ids}
        for e, g in pairs - manual:
            db.add(TutorGroup(employee_id=e, group_id=g, source="hemis"))
    stats["tutor_groups"] = len(tutors)

    # 6) Kontraktlar
    contracts = [c for c in src.contracts() if c.student_id in student_ids]
    if contracts:
        db.execute(delete(Contract))
        seen = set()
        for c in contracts:
            if (c.student_id, c.education_year) in seen:
                continue
            seen.add((c.student_id, c.education_year))
            db.add(Contract(student_id=c.student_id, education_year=c.education_year, amount=c.amount,
                            paid=c.paid, debt=c.debt, contract_number=c.contract_number))
    stats["contracts"] = len(contracts)

    # 7) Xonalar (HEMIS auditoriyalar ro'yxati + dars jadvalida uchraganlar)
    rooms = {r.name: r for r in src.rooms()}
    for s in sched:
        if s.auditorium and s.auditorium not in rooms:
            from app.hemis.base import RoomRec

            rooms[s.auditorium] = RoomRec(name=s.auditorium, building=s.auditorium.split("-")[0] + "-bino" if "-" in s.auditorium else "")
    for r in rooms.values():
        db.merge(Room(name=r.name, building=r.building, capacity=r.capacity, type=r.type))
    stats["rooms"] = len(rooms)
    db.commit()
    log.info("Sinxronlash tugadi: %s", stats)
    return stats
