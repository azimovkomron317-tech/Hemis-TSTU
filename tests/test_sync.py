from datetime import date

from sqlalchemy import func, select

from app.config import get_settings
from app.hemis.mock import MockHemisSource
from app.models import AlertLog, Attendance, Student
from app.services import level_for, students_with_hours
from app.sync import run_sync


def test_sync_loads_data(db):
    assert db.scalar(select(func.count(Student.id))) == 108
    assert db.scalar(select(func.count(Attendance.id))) > 1000


def test_resync_is_idempotent(db):
    before = db.scalar(select(func.count(Attendance.id)))
    alerts_before = db.scalar(select(func.count(AlertLog.id)))
    assert run_sync(db).ok
    assert db.scalar(select(func.count(Attendance.id))) == before
    # bir chegara uchun ikkinchi marta xabar yozilmaydi
    assert db.scalar(select(func.count(AlertLog.id))) == alerts_before


def test_critical_students_exist_and_alerts_logged(db):
    s = get_settings()
    crit = students_with_hours(db, s, min_hours=s.critical_threshold)
    assert crit, "mock ma'lumotda 74+ talaba bo'lishi kerak"
    ids = {a.student_id for a in db.scalars(select(AlertLog).where(AlertLog.threshold == s.critical_threshold))}
    assert {r.student.id for r in crit} <= ids


def test_level_for():
    s = get_settings()
    assert level_for(0, s) == 0
    assert level_for(50, s) == 1
    assert level_for(80, s) == 3


def test_mock_is_deterministic():
    a = sum(x.absent_off for x in MockHemisSource(today=date(2026, 12, 1)).attendance())
    b = sum(x.absent_off for x in MockHemisSource(today=date(2026, 12, 1)).attendance())
    assert a == b > 0
