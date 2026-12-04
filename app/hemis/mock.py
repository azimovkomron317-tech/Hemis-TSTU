"""Sinov (mock) HEMIS manbasi.

HEMIS API kaliti hali yo'q paytda sayt to'liq ishlashi uchun soxta, lekin
haqiqatga o'xshash ma'lumotlar yaratadi. Ma'lumotlar har safar bir xil
chiqadi (random seed qat'iy), shuning uchun testlar barqaror.

Demo kirish: istalgan talaba ID raqami (masalan 3002611000) va parol "demo".
"""
import random
from datetime import date, timedelta
from typing import Iterator

from app.hemis.base import (
    AttendanceRec, ContractRec, EmployeeRec, GradeRec, HemisError, RoomRec, ScheduleRec, StudentProfile,
    StudentRec, TutorGroupRec,
)

FIRST = ["Aziz", "Bekzod", "Dilnoza", "Jasur", "Kamola", "Laylo", "Madina", "Nodir", "Otabek", "Sardor",
         "Shahzod", "Umida", "Zarina", "Javohir", "Malika", "Rustam", "Feruza", "Islom", "Gulnora", "Timur"]
LAST = ["Karimov", "Rahimov", "Toshmatov", "Yusupov", "Ergashev", "Abdullayev", "Qodirov", "Sobirov",
        "Mirzayev", "Xolmatov", "Nazarov", "Saidov", "Usmonov", "Aliyev", "Haydarov"]
FACULTIES = [(1, "Kompyuter injiniringi fakulteti"), (2, "Energetika fakulteti")]
GROUPS = [(101, "KI-21-22", 1), (102, "KI-22-22", 1), (103, "DI-31-21", 1),
          (201, "EN-11-23", 2), (202, "EN-12-23", 2), (203, "EL-41-21", 2)]
SUBJECTS = [(11, "Oliy matematika"), (12, "Dasturlash asoslari"), (13, "Fizika"), (14, "Xorijiy til"),
            (15, "Ma'lumotlar bazasi"), (16, "Elektrotexnika"), (17, "Falsafa"), (18, "Kompyuter tarmoqlari")]
REGIONS = [("Toshkent shahri", ["Chilonzor", "Yunusobod", "Mirzo Ulug'bek", "Sergeli"]),
           ("Samarqand viloyati", ["Samarqand sh.", "Urgut", "Kattaqo'rg'on"]),
           ("Farg'ona viloyati", ["Farg'ona sh.", "Qo'qon", "Marg'ilon"]),
           ("Qashqadaryo viloyati", ["Qarshi sh.", "Shahrisabz", "Kitob"]),
           ("Xorazm viloyati", ["Urganch sh.", "Xiva", "Gurlan"])]
STREETS = ["Navoiy", "Amir Temur", "Bobur", "Mustaqillik", "Bunyodkor", "Istiqlol", "Do'stlik"]
# Kuratorlar: (xodim_id, ism, fakultet), har biriga guruhlar biriktiriladi
TUTORS = [(601, "Abdurahmonova Saida Komilovna", 1, [101, 102]), (602, "Yo'ldoshev Anvar Shuhratovich", 1, [103]),
          (603, "Karimova Nilufar Baxromovna", 2, [201, 202, 203])]
TEACHERS = [(501, "Jumayev Jamshid Nurmatovich", 1), (502, "Matanova Mohira Chorievna", 1),
            (503, "Sultonov Akmal Botirovich", 1), (504, "Rasulova Nigora Akramovna", 1),
            (509, "Nurmatov Bobur Alisherovich", 1), (510, "G'aniyeva Shoira Tolibovna", 1),
            (505, "Hamidov Sherzod Olimovich", 2), (506, "Qosimova Dildora Raxmatovna", 2),
            (507, "Eshonqulov Baxtiyor Ismoilovich", 2), (508, "Tursunova Zulfiya Anvarovna", 2),
            (511, "Ismoilov Farrux Odilovich", 2), (512, "Mamatqulova Gulchehra Rustamovna", 2)]
# Har o'qituvchi bitta kafedrada
KAFEDRAS = {501: (31, "Oliy matematika kafedrasi"), 502: (32, "Dasturiy injiniring kafedrasi"),
            503: (33, "Fizika kafedrasi"), 504: (34, "Xorijiy tillar kafedrasi"),
            509: (35, "Axborot texnologiyalari kafedrasi"), 510: (36, "Ijtimoiy fanlar kafedrasi"),
            505: (37, "Elektrotexnika kafedrasi"), 506: (38, "Energetika kafedrasi"),
            507: (39, "Kompyuter tarmoqlari kafedrasi"), 508: (40, "Ma'lumotlar bazasi kafedrasi"),
            511: (41, "Avtomatika kafedrasi"), 512: (42, "Iqtisodiyot kafedrasi")}
PAIRS = [("1", "08:30", "09:50"), ("2", "10:00", "11:20"), ("3", "11:30", "12:50"), ("4", "13:30", "14:50")]
TYPES = ["Ma'ruza", "Amaliy", "Laboratoriya", "Seminar"]


def _semester_start(today: date) -> date:
    return date(today.year, 9, 2) if today.month >= 8 else date(today.year, 1, 20)


class MockHemisSource:
    name = "mock"

    def __init__(self, today: date | None = None, seed: int = 42):
        self.today = today or date.today()
        self.seed = seed
        self._students = self._make_students()
        # har guruhga 5 ta fan va har fanga o'qituvchi
        rnd = random.Random(seed + 1)
        self.group_subjects: dict[int, list[tuple[int, str, int]]] = {}
        for gid, _, fac in GROUPS:
            teachers = [t for t in TEACHERS if t[2] == fac]
            subs = rnd.sample(SUBJECTS, 5)
            self.group_subjects[gid] = [(sid, sname, rnd.choice(teachers)[0]) for sid, sname in subs]

    def _make_students(self) -> list[StudentRec]:
        rnd = random.Random(self.seed)
        out = []
        n = 0
        for gid, gname, fac in GROUPS:
            for _ in range(18):
                n += 1
                fac_name = dict(FACULTIES)[fac]
                out.append(StudentRec(
                    id=1000 + n,
                    student_id_number=f"30026110{n:02d}" if n < 100 else f"3002611{n}",
                    full_name=f"{rnd.choice(LAST)} {rnd.choice(FIRST)}",
                    group_id=gid, group_name=gname, faculty_id=fac, faculty_name=fac_name,
                    level=f"{rnd.randint(1, 4)}-kurs", specialty="Kompyuter injiniringi" if fac == 1 else "Energetika",
                    status="O'qimoqda", phone=f"+99890{rnd.randint(1000000, 9999999)}",
                    avg_gpa=round(rnd.uniform(2.6, 4.9), 2),
                    birth_date=date(rnd.randint(2003, 2007), rnd.randint(1, 12), rnd.randint(1, 28)),
                    gender=rnd.choice(["Erkak", "Ayol"]), citizenship="O'zbekiston Respublikasi fuqarosi",
                    province=(reg := rnd.choice(REGIONS))[0], district=rnd.choice(reg[1]),
                    address=f"{rnd.choice(STREETS)} ko'chasi, {rnd.randint(1, 120)}-uy",
                    accommodation=rnd.choice(["Talabalar turar joyida", "Ijarada", "O'z uyida", "Qarindoshlarinikida"]),
                    social_category=rnd.choice(["Boshqa"] * 8 + ["Nogironligi bor", "Chin yetim"]),
                    email=f"talaba{n}@example.uz", education_form="Kunduzgi",
                    payment_form="Davlat granti" if rnd.random() < 0.3 else "To'lov-kontrakt",
                ))
        return out

    # ---- ma'lumotlar ----
    def students(self) -> Iterator[StudentRec]:
        yield from self._students

    def employees(self) -> Iterator[EmployeeRec]:
        for tid, name, fac, _ in TUTORS:
            parts = name.split()
            yield EmployeeRec(id=tid, full_name=name, short_name=f"{parts[0]} {parts[1][0]}. {parts[2][0]}.",
                              employee_id_number=f"EMP{tid}", faculty_id=fac,
                              faculty_name=dict(FACULTIES)[fac], position="Tyutor")
        for tid, name, fac in TEACHERS:
            parts = name.split()
            kid, kname = KAFEDRAS[tid]
            yield EmployeeRec(id=tid, full_name=name, short_name=f"{parts[0]} {parts[1][0]}. {parts[2][0]}.",
                              employee_id_number=f"EMP{tid}", faculty_id=fac,
                              faculty_name=dict(FACULTIES)[fac], position="Dotsent",
                              kafedra_id=kid, kafedra_name=kname)

    def tutor_groups(self) -> Iterator[TutorGroupRec]:
        names = {g[0]: g[1] for g in GROUPS}
        for tid, _, _, gids in TUTORS:
            for gid in gids:
                yield TutorGroupRec(employee_id=tid, group_id=gid, group_name=names[gid])

    def contracts(self) -> Iterator[ContractRec]:
        rnd = random.Random(self.seed + 4)
        start = _semester_start(self.today)
        year = str(start.year if start.month == 9 else start.year - 1)
        for s in self._students:
            if rnd.random() < 0.3:
                continue  # grant asosida o'qiydi
            amount = rnd.choice([12_100_000, 13_640_000, 15_850_000])
            paid = amount if rnd.random() < 0.55 else round(amount * rnd.choice([0, 0.25, 0.5, 0.75]))
            yield ContractRec(student_id=s.id, education_year=year, amount=amount, paid=paid,
                              debt=amount - paid, contract_number=f"K-{s.student_id_number[-4:]}/{year}")

    def rooms(self) -> Iterator[RoomRec]:
        for b in (1, 2, 3):
            for n in range(100, 118):
                kind = "Laboratoriya" if n % 5 == 0 else ("Ma'ruza zali" if n % 4 == 0 else "Amaliy xona")
                yield RoomRec(name=f"{b}-{n}", building=f"{b}-bino", capacity=60 if kind == "Ma'ruza zali" else 30, type=kind)

    def _lessons(self, start: date, end: date):
        """Har guruh uchun ish kunlari bo'yicha darslar (kuniga 2 para)."""
        d = start
        while d <= end:
            if d.weekday() < 5:
                for gid, _, _ in GROUPS:
                    subs = self.group_subjects[gid]
                    for k in range(2):
                        sid, sname, tid = subs[(d.toordinal() + k) % len(subs)]
                        pair = PAIRS[k + (d.weekday() % 2)]
                        yield gid, d, sid, sname, tid, pair, TYPES[(d.day + k) % len(TYPES)]
            d += timedelta(days=1)

    def attendance(self) -> Iterator[AttendanceRec]:
        start = _semester_start(self.today)
        end = self.today - timedelta(days=1)
        rnd = random.Random(self.seed + 2)
        # Har talabaning "dars qoldirish ehtimoli". Bir nechtasi ataylab juda yuqori.
        prob = {}
        for i, s in enumerate(self._students):
            prob[s.id] = 0.40 if i % 17 == 0 else 0.28 if i % 11 == 0 else 0.21 if i % 7 == 0 else rnd.uniform(0.0, 0.08)
        by_group: dict[int, list[StudentRec]] = {}
        for s in self._students:
            by_group.setdefault(s.group_id, []).append(s)
        sem_code = "13" if start.month == 9 else "14"
        year = str(start.year if start.month == 9 else start.year - 1)
        for gid, d, sid, sname, tid, pair, ttype in self._lessons(start, end):
            for s in by_group[gid]:
                if rnd.random() < prob[s.id]:
                    excused = rnd.random() < 0.2
                    yield AttendanceRec(
                        student_id=s.id, lesson_date=d, subject_id=sid, subject_name=sname, employee_id=tid,
                        group_id=gid, lesson_pair=pair[0], training_type=ttype,
                        absent_on=2.0 if excused else 0.0, absent_off=0.0 if excused else 2.0,
                        semester_code=sem_code, semester_current=True,
                        education_year=year, education_year_current=True,
                    )

    def grades(self) -> Iterator[GradeRec]:
        rnd = random.Random(self.seed + 3)
        for s in self._students:
            for sid, sname, tid in self.group_subjects[s.group_id]:
                lo = 0.30 + (tid % 7) * 0.05  # kafedralar o'rtasida farq bo'lishi uchun
                for exam, mx, final in (("Joriy nazorat", 30, False), ("Oraliq nazorat", 20, False), ("Yakuniy nazorat", 100, True)):
                    base = rnd.uniform(lo, 1.0)
                    yield GradeRec(student_id=s.id, subject_id=sid, subject_name=sname, exam_type=exam,
                                   grade=round(base * mx, 1), max_grade=mx, is_final=final,
                                   semester_code="13", semester_name="Joriy semestr")

    def schedule(self, date_from: date, date_to: date) -> Iterator[ScheduleRec]:
        names = {t[0]: t[1] for t in TEACHERS}
        for gid, d, sid, sname, tid, pair, ttype in self._lessons(date_from, date_to):
            yield ScheduleRec(
                id=int(f"{gid}{d.toordinal()}{pair[0]}"), lesson_date=d, group_id=gid, subject_id=sid,
                subject_name=sname, employee_id=tid, employee_name=names[tid], lesson_pair=pair[0],
                start_time=pair[1], end_time=pair[2], auditorium=f"{gid % 10}-{100 + d.weekday() * 3 + int(pair[0])}",
                training_type=ttype,
            )

    def student_login(self, login: str, password: str) -> StudentProfile:
        for s in self._students:
            if s.student_id_number == login and password == "demo":
                return StudentProfile(login=login, full_name=s.full_name, student_id_number=s.student_id_number,
                                      hemis_id=s.id)
        raise HemisError("Login yoki parol noto'g'ri (demo rejimda parol: demo)")
