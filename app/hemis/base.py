"""HEMIS manbasi uchun umumiy interfeys va normallashtirilgan yozuvlar.

Sinxronlash kodi faqat shu yozuvlar bilan ishlaydi, shuning uchun mock va
haqiqiy API bir-birining o'rnini bemalol bosadi.
"""
from dataclasses import dataclass, field
from datetime import date
from typing import Iterator, Protocol


@dataclass
class StudentRec:
    id: int
    student_id_number: str
    full_name: str
    group_id: int | None = None
    group_name: str = ""
    faculty_id: int | None = None
    faculty_name: str = ""
    level: str = ""
    specialty: str = ""
    status: str = ""
    phone: str = ""
    avg_gpa: float | None = None
    birth_date: date | None = None
    gender: str = ""
    citizenship: str = ""
    province: str = ""
    district: str = ""
    address: str = ""
    accommodation: str = ""
    social_category: str = ""
    email: str = ""
    education_form: str = ""
    payment_form: str = ""


@dataclass
class EmployeeRec:
    id: int
    full_name: str
    employee_id_number: str = ""
    short_name: str = ""
    faculty_id: int | None = None
    faculty_name: str = ""
    position: str = ""
    kafedra_id: int | None = None
    kafedra_name: str = ""


@dataclass
class AttendanceRec:
    student_id: int
    lesson_date: date
    absent_on: float
    absent_off: float
    hemis_id: int | None = None
    subject_id: int | None = None
    subject_name: str = ""
    employee_id: int | None = None
    group_id: int | None = None
    lesson_pair: str = ""
    training_type: str = ""
    semester_code: str = ""
    semester_current: bool = False
    education_year: str = ""
    education_year_current: bool = False


@dataclass
class GradeRec:
    student_id: int
    subject_id: int | None
    subject_name: str
    exam_type: str
    grade: float
    max_grade: float = 100
    is_final: bool = False
    semester_code: str = ""
    semester_name: str = ""


@dataclass
class ScheduleRec:
    id: int
    lesson_date: date
    group_id: int | None = None
    subject_id: int | None = None
    subject_name: str = ""
    employee_id: int | None = None
    employee_name: str = ""
    lesson_pair: str = ""
    start_time: str = ""
    end_time: str = ""
    auditorium: str = ""
    training_type: str = ""


@dataclass
class TutorGroupRec:
    employee_id: int
    group_id: int
    group_name: str = ""


@dataclass
class ContractRec:
    student_id: int
    education_year: str
    amount: float
    paid: float
    debt: float
    contract_number: str = ""


@dataclass
class RoomRec:
    name: str
    building: str = ""
    capacity: int | None = None
    type: str = ""


@dataclass
class StudentProfile:
    """Talaba login qilganda HEMIS qaytargan profil."""

    login: str
    full_name: str
    student_id_number: str = ""
    hemis_id: int | None = None
    extra: dict = field(default_factory=dict)


class HemisError(Exception):
    pass


class HemisSource(Protocol):
    name: str

    def students(self) -> Iterator[StudentRec]: ...
    def employees(self) -> Iterator[EmployeeRec]: ...
    def attendance(self) -> Iterator[AttendanceRec]: ...
    def grades(self) -> Iterator[GradeRec]: ...
    def schedule(self, date_from: date, date_to: date) -> Iterator[ScheduleRec]: ...
    def tutor_groups(self) -> Iterator[TutorGroupRec]: ...
    def contracts(self) -> Iterator[ContractRec]: ...
    def rooms(self) -> Iterator[RoomRec]: ...
    def student_login(self, login: str, password: str) -> StudentProfile: ...
