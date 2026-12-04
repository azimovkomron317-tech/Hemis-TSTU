from sqlalchemy import select

from app.models import Student
from tests.conftest import csrf_of


def login_student(client, number, password="demo"):
    tok = csrf_of(client)
    return client.post("/login/student", data={"login": number, "password": password, "csrf": tok}, follow_redirects=False)


def test_anonymous_redirected(client):
    r = client.get("/dean", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"


def test_student_sees_only_self(client, db):
    a, b = db.scalars(select(Student).order_by(Student.id).limit(2)).all()
    r = login_student(client, a.student_id_number)
    assert r.status_code == 303 and r.headers["location"] == "/me"
    me = client.get("/me")
    assert me.status_code == 200 and a.full_name in me.text
    assert client.get(f"/student/{a.id}").status_code == 200
    assert client.get(f"/student/{b.id}").status_code == 404
    assert client.get("/dean").status_code == 403
    assert client.get("/admin").status_code == 403
    assert client.get(f"/group/{a.group_id}").status_code == 403


def test_wrong_password(client, db):
    a = db.scalar(select(Student).limit(1))
    assert login_student(client, a.student_id_number, "xato").status_code == 401


def test_teacher_sees_own_groups_only(client):
    client.get("/login/demo/teacher")
    page = client.get("/teacher")
    assert page.status_code == 200 and "/group/" in page.text
    assert client.get("/dean").status_code == 403
    # mock: 501-o'qituvchi faqat 1-fakultetda dars beradi -> 2-fakultet guruhi yopiq
    assert client.get("/group/203").status_code == 404


def test_dean_sees_list_and_export(client):
    client.get("/login/demo/dean")
    page = client.get("/dean")
    assert page.status_code == 200 and "74+" in page.text
    csv = client.get("/dean/export.csv")
    assert csv.status_code == 200 and "F.I.Sh." in csv.text


def test_post_without_csrf_rejected(client):
    client.get("/login/demo/dean")
    assert client.post("/logout", data={}).status_code == 400


def test_admin_login_and_panel(client):
    tok = csrf_of(client)
    r = client.post("/login/admin", data={"login": "admin", "password": "adminpass", "csrf": tok}, follow_redirects=False)
    assert r.status_code == 303
    assert client.get("/admin").status_code == 200
