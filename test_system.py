"""Automatic checks for roles/permissions and database integrity.

Run:  python test_system.py
It uses a temporary database, so your real campus.db is never touched.
"""
import os
import sys
import tempfile
import threading

os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(tempfile.mkdtemp(), "test.db")

from sqlalchemy.exc import IntegrityError  # noqa: E402

from app import app, db  # noqa: E402
from models import (Administrator, Appointment, Notification, Report, Service, Staff,  # noqa: E402
                    Student, TimeSlot, User)

client = app.test_client()
results = []


def check(name, condition, detail=""):
    results.append((name, bool(condition)))
    print(("PASS  " if condition else "FAIL  ") + name + (f"   [{detail}]" if not condition and detail else ""))


def call(token, method, path, body=None):
    headers = {"Authorization": "Bearer " + token} if token else {}
    r = client.open(path, method=method, json=body if body is not None else {}, headers=headers)
    data = r.get_json(silent=True)
    return r.status_code, ({} if data is None else data)


def login(email, pw):
    return client.post("/api/auth/login", json={"email": email, "password": pw}).get_json()["token"]


T = {"student": login("fares@campus.edu", "student123"),
     "staff": login("sara@campus.edu", "staff123"),
     "admin": login("admin@campus.edu", "admin123")}

print("\n=== 1. Role gates: who may call which endpoint ===")
ALL = {"student", "staff", "admin"}
GATES = [
    ("GET", "/api/services", ALL), ("POST", "/api/services", {"admin"}),
    ("PUT", "/api/services/999999", {"admin"}), ("DELETE", "/api/services/999999", {"admin"}),
    ("GET", "/api/slots", {"student", "staff"}), ("GET", "/api/staff", {"student", "staff"}),
    ("POST", "/api/slots", {"staff"}), ("PUT", "/api/slots/999999", {"staff"}),
    ("DELETE", "/api/slots/999999", {"staff"}),
    ("POST", "/api/appointments", {"student"}), ("GET", "/api/appointments", {"student", "staff"}),
    ("PUT", "/api/appointments/999999/reschedule", {"student", "staff"}),
    ("PUT", "/api/appointments/999999/cancel", {"student", "staff"}),
    ("PUT", "/api/appointments/999999/status", {"staff"}),
    ("GET", "/api/notifications", ALL), ("PUT", "/api/notifications/read-all", ALL),
    ("GET", "/api/admin/users", {"admin"}), ("POST", "/api/admin/users", {"admin"}),
    ("PUT", "/api/admin/users/999999", {"admin"}), ("DELETE", "/api/admin/users/999999", {"admin"}),
    ("GET", "/api/admin/stats", {"admin"}), ("GET", "/api/admin/reports", {"admin"}),
    ("POST", "/api/admin/reports", {"admin"}), ("GET", "/api/admin/reports/999999", {"admin"}),
]
for method, path, allowed in GATES:
    code, _ = call(None, method, path)
    check(f"no login   -> {method:6} {path} is refused (401)", code == 401, code)
    for role in ("student", "staff", "admin"):
        code, _ = call(T[role], method, path)
        if role in allowed:
            check(f"{role:8} -> {method:6} {path} is allowed", code not in (401, 403), code)
        else:
            check(f"{role:8} -> {method:6} {path} is forbidden (403)", code == 403, code)

print("\n=== 2. Ownership rules ===")
code, other = call(None, "POST", "/api/auth/register",
                   {"name": "Second Student", "email": "s2@campus.edu", "password": "secret1",
                    "university_id": "20230002", "department": "IT", "academic_level": 2})
check("registration works and creates the student profile", code == 201 and other.get("department") == "IT", other)
T["student2"] = login("s2@campus.edu", "secret1")
code, user = call(None, "POST", "/api/auth/register",
                  {"name": "Sneaky", "email": "sneaky@campus.edu", "password": "secret1", "role": "admin"})
check("public registration can never create an admin", code == 201 and user["role"] == "student", user)
code, _ = call(None, "POST", "/api/auth/register",
               {"name": "Dup", "email": "fares@campus.edu", "password": "secret1"})
check("duplicate email is rejected (409)", code == 409, code)

slots = call(T["student"], "GET", "/api/slots")[1]
check("student sees only available slots", slots and all(s["status"] == "available" for s in slots))
s1, s2, s3 = slots[0], slots[1], slots[2]
code, appt = call(T["student"], "POST", "/api/appointments", {"slot_id": s1["slot_id"], "notes": "help"})
check("student books a slot (201)", code == 201 and appt["status"] == "confirmed", appt)
aid = appt["appointment_id"]
code, _ = call(T["student2"], "POST", "/api/appointments", {"slot_id": s1["slot_id"]})
check("a second student cannot book the same slot (409)", code == 409, code)
code, mine2 = call(T["student2"], "GET", "/api/appointments")
check("student 2 cannot see student 1's appointment", code == 200 and mine2 == [], mine2)
check("student 2 cannot cancel it (403)", call(T["student2"], "PUT", f"/api/appointments/{aid}/cancel")[0] == 403)
check("student 2 cannot reschedule it (403)",
      call(T["student2"], "PUT", f"/api/appointments/{aid}/reschedule", {"slot_id": s2["slot_id"]})[0] == 403)
omar = login("omar@campus.edu", "staff123")
check("another staff member cannot mark it completed (403)",
      call(omar, "PUT", f"/api/appointments/{aid}/status", {"status": "completed"})[0] == 403)
check("another staff member does not see it", call(omar, "GET", "/api/appointments")[1] == [])
check("the assigned staff member sees it", len(call(T["staff"], "GET", "/api/appointments")[1]) == 1)
sara_slot = call(T["staff"], "GET", "/api/slots?mine=1")[1][0]
check("another staff member cannot edit Sara's slot (403)",
      call(omar, "PUT", f"/api/slots/{sara_slot['slot_id']}", {"location": "x"})[0] == 403)
check("another staff member cannot delete Sara's slot (403)",
      call(omar, "DELETE", f"/api/slots/{sara_slot['slot_id']}")[0] == 403)
check("a booked slot cannot be deleted (409)", call(T["staff"], "DELETE", f"/api/slots/{s1['slot_id']}")[0] == 409)
code, staff_list = call(T["student"], "GET", "/api/staff")
check("student staff list hides email and status", code == 200 and all("email" not in x for x in staff_list))
notes = call(T["student"], "GET", "/api/notifications")[1]
check("student got a 'confirmed' notification", any(n["event_type"] == "confirmed" for n in notes))
nid = call(T["staff"], "GET", "/api/notifications")[1][0]["notification_id"]
check("a user cannot mark someone else's notification read (403)",
      call(T["student"], "PUT", f"/api/notifications/{nid}/read")[0] == 403)

print("\n=== 3. Booking life-cycle ===")
code, r = call(T["student"], "PUT", f"/api/appointments/{aid}/reschedule", {"slot_id": s2["slot_id"]})
check("reschedule to a free slot works", code == 200 and r["slot_id"] == s2["slot_id"], r)
with app.app_context():
    check("old slot is released, new slot is booked",
          db.session.get(TimeSlot, s1["slot_id"]).status == "available"
          and db.session.get(TimeSlot, s2["slot_id"]).status == "booked")
call(T["student2"], "POST", "/api/appointments", {"slot_id": s3["slot_id"]})
code, _ = call(T["student"], "PUT", f"/api/appointments/{aid}/reschedule", {"slot_id": s3["slot_id"]})
check("reschedule to a taken slot is refused (409)", code == 409, code)
with app.app_context():
    check("...and the original appointment is unchanged",
          db.session.get(Appointment, aid).slot_id == s2["slot_id"])
code, r = call(T["student"], "PUT", f"/api/appointments/{aid}/cancel", {"reason": "exam clash"})
check("cancel works and stores the reason", code == 200 and r["cancel_reason"] == "exam clash", r)
with app.app_context():
    check("cancel releases the slot", db.session.get(TimeSlot, s2["slot_id"]).status == "available")
check("cancelling twice is refused (409)", call(T["student"], "PUT", f"/api/appointments/{aid}/cancel")[0] == 409)
types = {n["event_type"] for n in call(T["student"], "GET", "/api/notifications")[1]}
check("notifications exist for confirmed, rescheduled and cancelled", {"confirmed", "rescheduled", "cancelled"} <= types, types)
code, again = call(T["student"], "POST", "/api/appointments", {"slot_id": s2["slot_id"]})
check("a cancelled slot can be booked again", code == 201, again)
aid2 = again["appointment_id"]
check("the assigned staff member can mark it as no-show",
      call(omar, "PUT", f"/api/appointments/{aid2}/status", {"status": "no_show"})[0] == 200)
code, stats = call(T["admin"], "GET", "/api/admin/stats")
check("admin statistics show the no-show rate", code == 200 and stats["no_show_rate"] == 100.0, stats)
code, rep = call(T["admin"], "POST", "/api/admin/reports", {"report_type": "no_show_rate", "period": "all_time"})
check("admin can generate and store a report", code == 201 and rep["content"]["no_show_rate"] == 100.0, rep)
check("stored reports can be listed", len(call(T["admin"], "GET", "/api/admin/reports")[1]) >= 1)

print("\n=== 4. Concurrency: two students book the same slot at the same moment ===")
free = call(T["student"], "GET", "/api/slots")[1][0]["slot_id"]
codes, barrier = [], threading.Barrier(2)


def race(tok):
    c = app.test_client()
    barrier.wait()
    codes.append(c.post("/api/appointments", json={"slot_id": free},
                        headers={"Authorization": "Bearer " + tok}).status_code)


ts = [threading.Thread(target=race, args=(T[k],)) for k in ("student", "student2")]
[t.start() for t in ts]
[t.join() for t in ts]
check("exactly one of two simultaneous bookings wins", sorted(codes) == [201, 409], codes)

print("\n=== 5. Account administration ===")
code, new = call(T["admin"], "POST", "/api/admin/users",
                 {"name": "New TA", "email": "ta@campus.edu", "password": "secret1", "role": "staff",
                  "staff_title": "TA"})
check("admin creates a staff account with its profile", code == 201 and new["staff_title"] == "TA", new)
uid = new["user_id"]
code, r = call(T["admin"], "PUT", f"/api/admin/users/{uid}", {"role": "student", "department": "CS"})
check("role can change while the user has no history", code == 200 and r["role"] == "student", r)
with app.app_context():
    check("...and the profile moved from 'staff' to 'students'",
          db.session.get(Staff, uid) is None and db.session.get(Student, uid) is not None)
fares_id = call(T["student"], "GET", "/api/auth/me")[1]["user_id"]
code, _ = call(T["admin"], "PUT", f"/api/admin/users/{fares_id}", {"role": "staff"})
check("role cannot change when the user has bookings (409)", code == 409, code)
admin_id = call(T["admin"], "GET", "/api/auth/me")[1]["user_id"]
check("admin cannot disable own account", call(T["admin"], "DELETE", f"/api/admin/users/{admin_id}")[0] == 400)
check("admin cannot demote own account", call(T["admin"], "PUT", f"/api/admin/users/{admin_id}", {"role": "staff"})[0] == 400)
tok = login("s2@campus.edu", "secret1")
s2_id = call(tok, "GET", "/api/auth/me")[1]["user_id"]
check("admin disables a student", call(T["admin"], "DELETE", f"/api/admin/users/{s2_id}")[0] == 200)
check("the disabled user's old token stops working at once (401)", call(tok, "GET", "/api/appointments")[0] == 401)
check("the disabled user cannot log in (403)",
      client.post("/api/auth/login", json={"email": "s2@campus.edu", "password": "secret1"}).status_code == 403)

print("\n=== 6. Database rules (work even if the API were bypassed) ===")


def db_rejects(name, build):
    with app.app_context():
        try:
            build()
            db.session.commit()
            check(name, False, "the database accepted it")
        except IntegrityError:
            check(name, True)
        finally:
            db.session.rollback()


with app.app_context():
    fares = User.query.filter_by(email="fares@campus.edu").first().user_id
    sara = User.query.filter_by(email="sara@campus.edu").first().user_id
    omar_id = User.query.filter_by(email="omar@campus.edu").first().user_id
    admin_uid = User.query.filter_by(email="admin@campus.edu").first().user_id
    confirmed = Appointment.query.filter_by(status="confirmed").first()
    cslot, cstaff = confirmed.slot_id, confirmed.staff_id
    svc = Service.query.first().service_id
    from datetime import datetime, timedelta
    t0 = datetime.now() + timedelta(days=30)

db_rejects("2nd confirmed appointment on the same slot is refused",
           lambda: db.session.add(Appointment(student_id=fares, staff_id=cstaff, slot_id=cslot)))
db_rejects("appointment whose 'student' is a staff member is refused",
           lambda: db.session.add(Appointment(student_id=sara, staff_id=cstaff, slot_id=cslot, status="cancelled")))
db_rejects("appointment staff different from the slot owner is refused",
           lambda: db.session.add(Appointment(student_id=fares, staff_id=(omar_id if cstaff == sara else sara),
                                              slot_id=cslot, status="cancelled")))
db_rejects("appointment for a slot that does not exist is refused",
           lambda: db.session.add(Appointment(student_id=fares, staff_id=sara, slot_id=999999)))
db_rejects("appointment with an invalid status is refused",
           lambda: db.session.add(Appointment(student_id=fares, staff_id=cstaff, slot_id=cslot, status="maybe")))
db_rejects("a slot owned by a student (not staff) is refused",
           lambda: db.session.add(TimeSlot(staff_id=fares, service_id=svc, start_at=t0, end_at=t0 + timedelta(hours=1))))
db_rejects("a slot owned by an admin is refused",
           lambda: db.session.add(TimeSlot(staff_id=admin_uid, service_id=svc, start_at=t0, end_at=t0 + timedelta(hours=1))))
db_rejects("a slot that ends before it starts is refused",
           lambda: db.session.add(TimeSlot(staff_id=sara, service_id=svc, start_at=t0, end_at=t0 - timedelta(hours=1))))
db_rejects("a student profile attached to a staff user is refused",
           lambda: db.session.add(Student(user_id=sara)))
db_rejects("a user with an invalid role is refused",
           lambda: db.session.add(User(name="x", email="x@x.com", password_hash="h", role="boss")))
db_rejects("a duplicate email is refused",
           lambda: db.session.add(User(name="x", email="fares@campus.edu", password_hash="h", role="student")))
db_rejects("a service with a zero duration is refused",
           lambda: db.session.add(Service(name="Zero", duration=0)))
db_rejects("a report by a non-admin is refused",
           lambda: db.session.add(Report(generated_by=fares, period="all_time", report_type="usage_summary", content="{}")))
db_rejects("a notification for a user that does not exist is refused",
           lambda: db.session.add(Notification(user_id=999999, message="x")))

passed = sum(ok for _, ok in results)
print(f"\n{passed} of {len(results)} checks passed")
sys.exit(0 if passed == len(results) else 1)