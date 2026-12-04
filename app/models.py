"""Ma'lumotlar bazasi jadvallari.

HEMIS'dan keladigan jadvallar `hemis_id` (HEMIS'dagi ID) bilan saqlanadi.
Portalning o'z jadvallari: User, AlertLog, SyncLog.
"""
from datetime import date, datetime

from sqlalchemy import (
    JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class Faculty(Base):
    __tablename__ = "faculties"
    id: Mapped[int] = mapped_column(primary_key=True)  # HEMIS department.id
    name: Mapped[str] = mapped_column(String(255))


class Group(Base):
    __tablename__ = "groups"
    id: Mapped[int] = mapped_column(primary_key=True)  # HEMIS group.id
    name: Mapped[str] = mapped_column(String(100))
    faculty_id: Mapped[int | None] = mapped_column(ForeignKey("faculties.id"), nullable=True)
    faculty: Mapped[Faculty | None] = relationship()


class Student(Base):
    __tablename__ = "students"
    id: Mapped[int] = mapped_column(primary_key=True)  # HEMIS student.id
    student_id_number: Mapped[str] = mapped_column(String(50), index=True)
    full_name: Mapped[str] = mapped_column(String(255))
    group_id: Mapped[int | None] = mapped_column(ForeignKey("groups.id"), nullable=True, index=True)
    faculty_id: Mapped[int | None] = mapped_column(ForeignKey("faculties.id"), nullable=True, index=True)
    level: Mapped[str] = mapped_column(String(50), default="")
    specialty: Mapped[str] = mapped_column(String(255), default="")
    status: Mapped[str] = mapped_column(String(100), default="")
    phone: Mapped[str] = mapped_column(String(50), default="")
    avg_gpa: Mapped[float | None] = mapped_column(Float, nullable=True)
    # HEMIS'dagi shaxsiy ma'lumotlar (faqat o'qiladi)
    birth_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    gender: Mapped[str] = mapped_column(String(20), default="")
    citizenship: Mapped[str] = mapped_column(String(100), default="")
    province: Mapped[str] = mapped_column(String(100), default="")
    district: Mapped[str] = mapped_column(String(100), default="")
    address: Mapped[str] = mapped_column(String(500), default="")
    accommodation: Mapped[str] = mapped_column(String(100), default="")
    social_category: Mapped[str] = mapped_column(String(100), default="")
    email: Mapped[str] = mapped_column(String(255), default="")
    education_form: Mapped[str] = mapped_column(String(100), default="")
    payment_form: Mapped[str] = mapped_column(String(100), default="")
    group: Mapped[Group | None] = relationship()
    faculty: Mapped[Faculty | None] = relationship()


class Employee(Base):
    __tablename__ = "employees"
    id: Mapped[int] = mapped_column(primary_key=True)  # HEMIS employee.id
    employee_id_number: Mapped[str] = mapped_column(String(50), default="", index=True)
    full_name: Mapped[str] = mapped_column(String(255))
    short_name: Mapped[str] = mapped_column(String(255), default="")
    faculty_id: Mapped[int | None] = mapped_column(ForeignKey("faculties.id"), nullable=True)
    position: Mapped[str] = mapped_column(String(255), default="")


class Subject(Base):
    __tablename__ = "subjects"
    id: Mapped[int] = mapped_column(primary_key=True)  # HEMIS subject.id
    name: Mapped[str] = mapped_column(String(255))


class Attendance(Base):
    """Bitta dars bo'yicha bitta talabaning qoldirgan soatlari."""

    __tablename__ = "attendance"
    __table_args__ = (UniqueConstraint("student_id", "subject_id", "lesson_date", "lesson_pair", name="uq_att"),)
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    hemis_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    subject_id: Mapped[int | None] = mapped_column(ForeignKey("subjects.id"), nullable=True)
    employee_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    group_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    lesson_date: Mapped[date] = mapped_column(Date, index=True)
    lesson_pair: Mapped[str] = mapped_column(String(20), default="")
    training_type: Mapped[str] = mapped_column(String(100), default="")
    absent_on: Mapped[float] = mapped_column(Float, default=0)   # sababli soat
    absent_off: Mapped[float] = mapped_column(Float, default=0)  # sababsiz soat
    semester_code: Mapped[str] = mapped_column(String(20), default="", index=True)
    semester_current: Mapped[bool] = mapped_column(Boolean, default=False)
    education_year: Mapped[str] = mapped_column(String(20), default="", index=True)
    education_year_current: Mapped[bool] = mapped_column(Boolean, default=False)
    subject: Mapped[Subject | None] = relationship()


class Grade(Base):
    __tablename__ = "grades"
    __table_args__ = (UniqueConstraint("student_id", "subject_id", "exam_type", "semester_code", name="uq_grade"),)
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    subject_id: Mapped[int | None] = mapped_column(ForeignKey("subjects.id"), nullable=True)
    exam_type: Mapped[str] = mapped_column(String(100), default="")
    grade: Mapped[float] = mapped_column(Float, default=0)
    max_grade: Mapped[float] = mapped_column(Float, default=100)
    is_final: Mapped[bool] = mapped_column(Boolean, default=False)
    semester_code: Mapped[str] = mapped_column(String(20), default="")
    semester_name: Mapped[str] = mapped_column(String(50), default="")
    subject: Mapped[Subject | None] = relationship()


class ScheduleItem(Base):
    __tablename__ = "schedule"
    id: Mapped[int] = mapped_column(primary_key=True)  # HEMIS schedule.id
    group_id: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)
    subject_id: Mapped[int | None] = mapped_column(ForeignKey("subjects.id"), nullable=True)
    employee_id: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)
    employee_name: Mapped[str] = mapped_column(String(255), default="")
    lesson_date: Mapped[date] = mapped_column(Date, index=True)
    lesson_pair: Mapped[str] = mapped_column(String(20), default="")
    start_time: Mapped[str] = mapped_column(String(10), default="")
    end_time: Mapped[str] = mapped_column(String(10), default="")
    auditorium: Mapped[str] = mapped_column(String(100), default="")
    training_type: Mapped[str] = mapped_column(String(100), default="")
    subject: Mapped[Subject | None] = relationship()


class TutorGroup(Base):
    """Kurator (tyutor) va unga biriktirilgan guruh. source: hemis | manual"""

    __tablename__ = "tutor_groups"
    __table_args__ = (UniqueConstraint("employee_id", "group_id", name="uq_tutor_group"),)
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id"), index=True)
    source: Mapped[str] = mapped_column(String(10), default="hemis")
    group: Mapped[Group] = relationship()


class Contract(Base):
    """Kontrakt to'lovi holati (HEMIS'da bo'lsa)."""

    __tablename__ = "contracts"
    __table_args__ = (UniqueConstraint("student_id", "education_year", name="uq_contract"),)
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    education_year: Mapped[str] = mapped_column(String(20), default="")
    amount: Mapped[float] = mapped_column(Float, default=0)
    paid: Mapped[float] = mapped_column(Float, default=0)
    debt: Mapped[float] = mapped_column(Float, default=0)
    contract_number: Mapped[str] = mapped_column(String(100), default="")


class ParentContact(Base):
    """Talabaning ota-onasi (Telegram orqali ulangan)."""

    __tablename__ = "parent_contacts"
    __table_args__ = (UniqueConstraint("student_id", "chat_id", name="uq_parent"),)
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    chat_id: Mapped[str] = mapped_column(String(50), index=True)
    name: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    student: Mapped[Student] = relationship()


class ParentInvite(Base):
    """Ota-onani ulash uchun bir martalik havola tokeni."""

    __tablename__ = "parent_invites"
    token: Mapped[str] = mapped_column(String(64), primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class ReportLog(Base):
    """Haftalik hisobot yuborilganini belgilash (takror yubormaslik uchun)."""

    __tablename__ = "report_log"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    week_key: Mapped[str] = mapped_column(String(20), unique=True)
    sent_to: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class StudentInfo(Base):
    """Kurator to'ldiradigan talaba anketasi (portalda saqlanadi, HEMIS'ga yozilmaydi).

    Maydonlar ro'yxati app/anketa.py da. JSON'da saqlanadi, shuning uchun yangi maydon
    qo'shish uchun baza migratsiyasi kerak emas.
    """

    __tablename__ = "student_info"
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), primary_key=True)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    student: Mapped[Student] = relationship()


class StudentInfoChange(Base):
    """Anketa o'zgarishlari tarixi."""

    __tablename__ = "student_info_changes"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    field: Mapped[str] = mapped_column(String(50))
    old: Mapped[str] = mapped_column(Text, default="")
    new: Mapped[str] = mapped_column(Text, default="")
    at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    user: Mapped["User | None"] = relationship()


class Ticket(Base):
    """Ariza yoki murojaat.

    kind: ariza | murojaat
    recipient: dekanat | kurator | texnik
    status: new | in_review | approved | rejected | answered | closed
    """

    __tablename__ = "tickets"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(20), index=True)
    type: Mapped[str] = mapped_column(String(50), default="")
    recipient: Mapped[str] = mapped_column(String(20), default="dekanat", index=True)
    subject: Mapped[str] = mapped_column(String(255), default="")
    fields: Mapped[dict] = mapped_column(JSON, default=dict)
    body: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="new", index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    handled_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    resolution: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    student: Mapped[Student] = relationship()
    handler: Mapped["User | None"] = relationship(foreign_keys=[handled_by])
    messages: Mapped[list["TicketMessage"]] = relationship(order_by="TicketMessage.id", back_populates="ticket")


class TicketMessage(Base):
    __tablename__ = "ticket_messages"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    text: Mapped[str] = mapped_column(Text, default="")
    file_name: Mapped[str] = mapped_column(String(255), default="")
    file_path: Mapped[str] = mapped_column(String(255), default="")
    at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    ticket: Mapped[Ticket] = relationship(back_populates="messages")
    user: Mapped["User"] = relationship()


class Room(Base):
    """Auditoriya (HEMIS auditorium-list yoki dars jadvalidan)."""

    __tablename__ = "rooms"
    name: Mapped[str] = mapped_column(String(100), primary_key=True)
    building: Mapped[str] = mapped_column(String(100), default="")
    capacity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    type: Mapped[str] = mapped_column(String(100), default="")


ROLES = ("student", "tutor", "teacher", "dean", "admin")


class User(Base):
    """Portal foydalanuvchisi. Birinchi kirishda avtomatik yaratiladi."""

    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    login: Mapped[str] = mapped_column(String(100), unique=True)
    full_name: Mapped[str] = mapped_column(String(255), default="")
    role: Mapped[str] = mapped_column(String(20), default="student")
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), nullable=True)
    employee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"), nullable=True)
    # Dekan uchun: faqat shu fakultet. None = hamma fakultet.
    faculty_id: Mapped[int | None] = mapped_column(ForeignKey("faculties.id"), nullable=True)
    telegram_chat_id: Mapped[str | None] = mapped_column(String(50), nullable=True)
    telegram_link_token: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    student: Mapped[Student | None] = relationship()
    employee: Mapped[Employee | None] = relationship()


class AlertLog(Base):
    """Qaysi talabaga qaysi chegara bo'yicha xabar yuborilgani (takror yubormaslik uchun)."""

    __tablename__ = "alert_log"
    __table_args__ = (UniqueConstraint("student_id", "threshold", "period_key", name="uq_alert"),)
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    threshold: Mapped[int] = mapped_column(Integer)
    period_key: Mapped[str] = mapped_column(String(40))
    hours: Mapped[float] = mapped_column(Float)
    delivered: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class SyncLog(Base):
    __tablename__ = "sync_log"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    started_at: Mapped[datetime] = mapped_column(DateTime)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ok: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str] = mapped_column(String(20), default="")
    stats: Mapped[str] = mapped_column(String(2000), default="")
    error: Mapped[str] = mapped_column(String(4000), default="")
