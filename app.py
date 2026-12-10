import json
from datetime import datetime, timedelta
from functools import wraps

from flask import Flask, g, jsonify, request
from flask_cors import CORS
from flask_jwt_extended import JWTManager, create_access_token, get_jwt_identity, jwt_required
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from config import Config
from models import (ROLES, Administrator, Appointment, Notification, Report, Service,
                    Staff, Student, TimeSlot, User, db)

app = Flask(__name__)
app.config.from_object(Config)
CORS(app)
db.init_app(app)
jwt = JWTManager(app)


# =========================================================== access control
# Access matrix (FR-03). The role is read from the DATABASE on every request, so
# disabling a user or changing a role takes effect immediately, even if the
# person still holds an old login token.
#
#   function                      student   staff   admin
#   browse available slots           x        x
#   book appointment                 x
#   view appointments             own      assigned
#   reschedule / cancel           own      assigned
#   mark completed / no-show                  x
#   publish / edit / remove slots            own
#   manage users, services                            x
#   statistics and reports                            x
#   own notifications                x        x        x
def auth(*roles):
    def deco(fn):
        @wraps(fn)
        @jwt_required()
        def inner(*args, **kwargs):
            user = db.session.get(User, int(get_jwt_identity()))
            if not user or user.status != "active":
                return jsonify(error="Account not found or disabled"), 401
            if roles and user.role not in roles:
                return jsonify(error=f"Forbidden: the {user.role} role cannot do this"), 403
            g.user = user
            return fn(*args, **kwargs)
        return inner
    return deco


def err(message, code=400):
    return jsonify(error=message), code


def notify(user_id, appointment_id, event_type, message):
    """In-app notification (FR-11)."""
    db.session.add(Notification(user_id=user_id, appointment_id=appointment_id,
                                event_type=event_type, message=message, channel="in-app"))


def parse_dt(value):
    return datetime.fromisoformat(value)


def _level(value):
    if value in (None, ""):
        return None
    level = int(value)
    if not 1 <= level <= 8:
        raise ValueError("academic_level must be between 1 and 8")
    return level


def _make_profile(user, d):
    """Create the role-specific row (students / staff / administrators)."""
    if user.role == "student":
        return Student(user_id=user.user_id, department=d.get("department", ""),
                       academic_level=_level(d.get("academic_level")))
    if user.role == "staff":
        return Staff(user_id=user.user_id, staff_title=d.get("staff_title", ""),
                     office_location=d.get("office_location", ""),
                     specialization=d.get("specialization", ""))
    return Administrator(user_id=user.user_id,
                         admin_level=d.get("admin_level", "standard"))


def create_user_with_profile(d, allowed_roles):
    """User row + role profile row are saved together or not at all."""
    name, email, pw = d.get("name"), (d.get("email") or "").lower(), d.get("password")
    role = d.get("role", "student")
    if not (name and email and pw):
        return None, ("name, email and password are required", 400)
    if len(pw) < 6:
        return None, ("Password must be at least 6 characters", 400)
    if role not in allowed_roles:
        role = "student"
    try:
        u = User(name=name, email=email, role=role,
                 university_id=(d.get("university_id") or None))
        u.set_password(pw)
        db.session.add(u)
        db.session.flush()
        db.session.add(_make_profile(u, d))
        db.session.commit()
    except ValueError as e:
        db.session.rollback()
        return None, (str(e), 400)
    except IntegrityError:
        db.session.rollback()
        return None, ("Email or university ID is already registered", 409)
    return u, None


# ------------------------------------------------------------------- auth
@app.post("/api/auth/register")
def register():
    # Public registration can only create students or staff, never admins.
    u, e = create_user_with_profile(request.get_json(force=True), ("student", "staff"))
    return err(*e) if e else (jsonify(u.to_dict()), 201)


@app.post("/api/auth/login")
def login():
    d = request.get_json(force=True)
    u = User.query.filter_by(email=(d.get("email") or "").lower()).first()
    if not u or not u.check_password(d.get("password") or ""):
        return err("Invalid email or password", 401)
    if u.status != "active":
        return err("Account is disabled", 403)
    token = create_access_token(identity=str(u.user_id), additional_claims={"role": u.role})
    return jsonify(token=token, user=u.to_dict())


@app.get("/api/auth/me")
@auth()
def me():
    return jsonify(g.user.to_dict())


# --------------------------------------------------------------- services
@app.get("/api/services")
@auth()
def list_services():
    q = Service.query
    if g.user.role != "admin":
        q = q.filter_by(active=True)
    return jsonify([s.to_dict() for s in q.order_by(Service.name).all()])


@app.post("/api/services")
@auth("admin")
def create_service():
    d = request.get_json(force=True)
    if not d.get("name"):
        return err("name is required")
    try:
        s = Service(name=d["name"], category=d.get("category") or "General",
                    description=d.get("description", ""),
                    duration=int(d.get("duration", 30)), active=bool(d.get("active", True)))
        db.session.add(s)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return err("A service with this name exists, or the duration is not valid", 409)
    return jsonify(s.to_dict()), 201


@app.put("/api/services/<int:sid>")
@auth("admin")
def update_service(sid):
    s = db.get_or_404(Service, sid)
    d = request.get_json(force=True)
    try:
        for f in ("name", "category", "description"):
            if f in d:
                setattr(s, f, d[f])
        if "duration" in d:
            s.duration = int(d["duration"])
        if "active" in d:
            s.active = bool(d["active"])
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return err("A service with this name exists, or the duration is not valid", 409)
    return jsonify(s.to_dict())


@app.delete("/api/services/<int:sid>")
@auth("admin")
def delete_service(sid):
    s = db.get_or_404(Service, sid)
    if TimeSlot.query.filter_by(service_id=sid).first():
        s.active = False  # keep history, just deactivate
        db.session.commit()
        return jsonify(message="Service has slots, so it was deactivated instead")
    db.session.delete(s)
    db.session.commit()
    return jsonify(message="Service deleted")


# ------------------------------------------------------------------ slots
@app.get("/api/slots")
@auth("student", "staff")
def browse_slots():
    """Students browse available slots (FR-05). Staff can add ?mine=1 for their own."""
    q = TimeSlot.query.filter(TimeSlot.start_at >= datetime.now())
    if g.user.role == "staff" and request.args.get("mine"):
        q = q.filter_by(staff_id=g.user.user_id)
    else:
        q = q.filter_by(status="available")
    if request.args.get("service_id"):
        q = q.filter_by(service_id=int(request.args["service_id"]))
    if request.args.get("staff_id"):
        q = q.filter_by(staff_id=int(request.args["staff_id"]))
    if request.args.get("date"):
        day = datetime.fromisoformat(request.args["date"])
        q = q.filter(TimeSlot.start_at >= day, TimeSlot.start_at < day + timedelta(days=1))
    return jsonify([s.to_dict() for s in q.order_by(TimeSlot.start_at).all()])


@app.get("/api/staff")
@auth("student", "staff")
def list_staff():
    """Public staff details only (no email or account status)."""
    rows = (db.session.query(User, Staff).join(Staff, Staff.user_id == User.user_id)
            .filter(User.status == "active").order_by(User.name).all())
    return jsonify([{"user_id": u.user_id, "name": u.name, "staff_title": s.staff_title,
                     "specialization": s.specialization, "office_location": s.office_location}
                    for u, s in rows])


@app.post("/api/slots")
@auth("staff")
def create_slot():
    """Staff publish availability (FR-04)."""
    d = request.get_json(force=True)
    try:
        start, end = parse_dt(d["start_at"]), parse_dt(d["end_at"])
        service_id = int(d["service_id"])
    except (KeyError, ValueError):
        return err("service_id, start_at and end_at (ISO format) are required")
    if end <= start:
        return err("end_at must be after start_at")
    if start < datetime.now():
        return err("Cannot create a slot in the past")
    service = db.session.get(Service, service_id)
    if not service or not service.active:
        return err("Service not found or inactive", 404)
    me_id = g.user.user_id
    overlap = TimeSlot.query.filter(TimeSlot.staff_id == me_id, TimeSlot.start_at < end,
                                    TimeSlot.end_at > start).first()
    if overlap:
        return err("This overlaps one of your existing slots", 409)
    slot = TimeSlot(staff_id=me_id, service_id=service_id, start_at=start, end_at=end,
                    location=d.get("location") or g.user.profile().office_location or "")
    try:
        db.session.add(slot)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return err("You already have a slot starting at this time", 409)
    return jsonify(slot.to_dict()), 201


@app.put("/api/slots/<int:slot_id>")
@auth("staff")
def edit_slot(slot_id):
    slot = db.get_or_404(TimeSlot, slot_id)
    if slot.staff_id != g.user.user_id:
        return err("You can only edit your own slots", 403)
    if slot.status == "booked":
        return err("Booked slots cannot be edited; cancel the appointment first", 409)
    d = request.get_json(force=True)
    try:
        if "start_at" in d:
            slot.start_at = parse_dt(d["start_at"])
        if "end_at" in d:
            slot.end_at = parse_dt(d["end_at"])
        if "service_id" in d:
            slot.service_id = int(d["service_id"])
        if "location" in d:
            slot.location = d["location"]
        if slot.end_at <= slot.start_at:
            raise ValueError("end_at must be after start_at")
        db.session.commit()
    except ValueError as e:
        db.session.rollback()
        return err(str(e))
    except IntegrityError:
        db.session.rollback()
        return err("Invalid service, or you already have a slot at this time", 409)
    return jsonify(slot.to_dict())


@app.delete("/api/slots/<int:slot_id>")
@auth("staff")
def delete_slot(slot_id):
    slot = db.get_or_404(TimeSlot, slot_id)
    if slot.staff_id != g.user.user_id:
        return err("You can only remove your own slots", 403)
    if slot.status == "booked":
        return err("Slot is booked; cancel the appointment first", 409)
    db.session.delete(slot)
    db.session.commit()
    return jsonify(message="Slot removed")


# ----------------------------------------------------------- appointments
@app.post("/api/appointments")
@auth("student")
def book():
    """Book a slot (FR-06) and prevent double booking (FR-07, NFR-04).

    Two layers protect the slot:
      1. the UPDATE below only succeeds if the slot is still 'available';
      2. the UNIQUE constraint on appointments.active_slot_id makes the database
         itself reject a second confirmed appointment for the same slot.
    Appointment + slot update + notifications are one transaction.
    """
    d = request.get_json(force=True)
    try:
        slot_id = int(d["slot_id"])
    except (KeyError, ValueError):
        return err("slot_id is required")
    slot = db.session.get(TimeSlot, slot_id)
    if not slot:
        return err("Slot not found", 404)
    if slot.start_at < datetime.now():
        return err("This slot is in the past")
    taken = "Sorry, this slot has already been booked. Please choose another."
    try:
        claimed = TimeSlot.query.filter_by(slot_id=slot_id, status="available") \
            .update({"status": "booked"})
        if claimed == 0:
            db.session.rollback()
            return err(taken, 409)
        appt = Appointment(student_id=g.user.user_id, staff_id=slot.staff_id,
                           slot_id=slot_id, notes=d.get("notes", ""))
        db.session.add(appt)
        db.session.flush()
        when = slot.start_at.strftime("%Y-%m-%d %H:%M")
        notify(g.user.user_id, appt.appointment_id, "confirmed",
               f"Your appointment on {when} is confirmed.")
        notify(slot.staff_id, appt.appointment_id, "confirmed",
               f"New appointment booked for {when}.")
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return err(taken, 409)
    return jsonify(appt.to_dict()), 201


@app.get("/api/appointments")
@auth("student", "staff")
def my_appointments():
    """Students see their own; staff see the ones assigned to them (FR-08)."""
    col = Appointment.student_id if g.user.role == "student" else Appointment.staff_id
    q = Appointment.query.filter(col == g.user.user_id)
    return jsonify([a.to_dict() for a in q.order_by(Appointment.created_at.desc()).all()])


def _owns(appt):
    return g.user.user_id in (appt.student_id, appt.staff_id)


@app.put("/api/appointments/<int:aid>/reschedule")
@auth("student", "staff")
def reschedule(aid):
    """Reschedule (FR-09). If the new slot is taken, nothing changes."""
    appt = db.get_or_404(Appointment, aid)
    if not _owns(appt):
        return err("You cannot modify this appointment", 403)
    if appt.status != "confirmed":
        return err(f"Cannot reschedule a {appt.status} appointment", 409)
    try:
        new_slot_id = int(request.get_json(force=True).get("slot_id", 0))
    except (TypeError, ValueError):
        return err("slot_id is required")
    if new_slot_id == appt.slot_id:
        return err("Please choose a different slot")
    new_slot = db.session.get(TimeSlot, new_slot_id)
    if not new_slot or new_slot.start_at < datetime.now():
        return err("New slot not found or in the past", 404)
    try:
        claimed = TimeSlot.query.filter_by(slot_id=new_slot_id, status="available") \
            .update({"status": "booked"})
        if claimed == 0:
            db.session.rollback()
            return err("The new slot is not available; your original appointment is unchanged", 409)
        old_slot = db.session.get(TimeSlot, appt.slot_id)
        old_slot.status = "available"
        appt.slot_id = new_slot_id
        appt.staff_id = new_slot.staff_id
        when = new_slot.start_at.strftime("%Y-%m-%d %H:%M")
        notify(appt.student_id, appt.appointment_id, "rescheduled",
               f"Your appointment was rescheduled to {when}.")
        notify(appt.staff_id, appt.appointment_id, "rescheduled",
               f"An appointment was rescheduled to {when}.")
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return err("The new slot is not available; your original appointment is unchanged", 409)
    return jsonify(appt.to_dict())


@app.put("/api/appointments/<int:aid>/cancel")
@auth("student", "staff")
def cancel(aid):
    """Cancel (FR-10): the slot goes back to available."""
    appt = db.get_or_404(Appointment, aid)
    if not _owns(appt):
        return err("You cannot cancel this appointment", 403)
    if appt.status != "confirmed":
        return err(f"Appointment is already {appt.status}", 409)
    reason = (request.get_json(silent=True) or {}).get("reason")
    appt.status = "cancelled"
    appt.cancel_reason = reason[:300] if reason else None
    appt.slot.status = "available"
    when = appt.slot.start_at.strftime("%Y-%m-%d %H:%M")
    notify(appt.student_id, appt.appointment_id, "cancelled",
           f"Your appointment on {when} was cancelled.")
    notify(appt.staff_id, appt.appointment_id, "cancelled",
           f"The appointment on {when} was cancelled.")
    db.session.commit()
    return jsonify(appt.to_dict())


@app.put("/api/appointments/<int:aid>/status")
@auth("staff")
def mark_status(aid):
    """Staff mark an appointment completed or no_show (feeds the no-show rate)."""
    appt = db.get_or_404(Appointment, aid)
    if appt.staff_id != g.user.user_id:
        return err("Not your appointment", 403)
    status = request.get_json(force=True).get("status")
    if status not in ("completed", "no_show"):
        return err("status must be completed or no_show")
    if appt.status != "confirmed":
        return err(f"Appointment is already {appt.status}", 409)
    appt.status = status
    db.session.commit()
    return jsonify(appt.to_dict())


# ---------------------------------------------------------- notifications
@app.get("/api/notifications")
@auth()
def my_notifications():
    items = Notification.query.filter_by(user_id=g.user.user_id) \
        .order_by(Notification.sent_at.desc()).all()
    return jsonify([n.to_dict() for n in items])


@app.put("/api/notifications/read-all")
@auth()
def mark_all_read():
    Notification.query.filter_by(user_id=g.user.user_id, read_status=False) \
        .update({"read_status": True})
    db.session.commit()
    return jsonify(message="All marked as read")


@app.put("/api/notifications/<int:nid>/read")
@auth()
def mark_read(nid):
    n = db.get_or_404(Notification, nid)
    if n.user_id != g.user.user_id:
        return err("Forbidden", 403)
    n.read_status = True
    db.session.commit()
    return jsonify(n.to_dict())


# ------------------------------------------------------------ admin: users
def _has_history(u):
    if u.role == "student":
        return Appointment.query.filter_by(student_id=u.user_id).first() is not None
    if u.role == "staff":
        return TimeSlot.query.filter_by(staff_id=u.user_id).first() is not None
    return Report.query.filter_by(generated_by=u.user_id).first() is not None


def _admin_loss_error(u):
    """Admins cannot lock themselves out or remove the last active admin."""
    if u.role != "admin":
        return None
    if u.user_id == g.user.user_id:
        return "You cannot disable or demote your own admin account"
    if User.query.filter_by(role="admin", status="active").count() <= 1:
        return "You cannot remove the last active administrator"
    return None


@app.get("/api/admin/users")
@auth("admin")
def admin_users():
    return jsonify([u.to_dict() for u in User.query.order_by(User.user_id).all()])


@app.post("/api/admin/users")
@auth("admin")
def admin_create_user():
    d = request.get_json(force=True)
    if d.get("role") not in ROLES:
        return err("role must be student, staff or admin")
    u, e = create_user_with_profile(d, ROLES)
    return err(*e) if e else (jsonify(u.to_dict()), 201)


@app.put("/api/admin/users/<int:uid>")
@auth("admin")
def admin_update_user(uid):
    u = db.get_or_404(User, uid)
    d = request.get_json(force=True)
    new_role, new_status = d.get("role", u.role), d.get("status", u.status)
    if new_role not in ROLES or new_status not in ("active", "disabled"):
        return err("Invalid role or status")
    try:
        if u.role == "admin" and (new_role != "admin" or new_status != "active"):
            msg = _admin_loss_error(u)
            if msg:
                return err(msg)
        if new_role != u.role:
            if _has_history(u):
                return err("This user has booking history, so the role cannot change. "
                           "Disable the account instead.", 409)
            db.session.delete(u.profile())
            db.session.flush()
            u.role = new_role
            db.session.flush()
            db.session.add(_make_profile(u, d))
        else:
            p = u.profile()
            for f in ("department", "staff_title", "office_location", "specialization",
                      "admin_level"):
                if f in d and hasattr(p, f):
                    setattr(p, f, d[f])
            if "academic_level" in d and u.role == "student":
                p.academic_level = _level(d["academic_level"])
        if "name" in d:
            u.name = d["name"]
        if "university_id" in d:
            u.university_id = d["university_id"] or None
        u.status = new_status
        if d.get("password"):
            u.set_password(d["password"])
        db.session.commit()
    except ValueError as e:
        db.session.rollback()
        return err(str(e))
    except IntegrityError:
        db.session.rollback()
        return err("University ID already used, or a value is not valid", 409)
    return jsonify(u.to_dict())


@app.delete("/api/admin/users/<int:uid>")
@auth("admin")
def admin_delete_user(uid):
    u = db.get_or_404(User, uid)
    msg = _admin_loss_error(u)
    if msg:
        return err(msg)
    u.status = "disabled"  # soft delete keeps appointment history intact
    db.session.commit()
    return jsonify(message="User disabled")


# --------------------------------------------------- admin: stats + reports
PERIODS = {"all_time": None, "last_7_days": 7, "last_30_days": 30, "last_90_days": 90}


def compute_usage(since=None):
    """Usage statistics (FR-14): busiest times and no-show rate."""
    q = Appointment.query.join(TimeSlot, TimeSlot.slot_id == Appointment.slot_id)
    if since:
        q = q.filter(TimeSlot.start_at >= since)
    appts = q.all()
    by_status = {}
    hours, days = {}, {}
    names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    for a in appts:
        by_status[a.status] = by_status.get(a.status, 0) + 1
        if a.status != "cancelled":
            h, dn = a.slot.start_at.hour, names[a.slot.start_at.weekday()]
            hours[h] = hours.get(h, 0) + 1
            days[dn] = days.get(dn, 0) + 1
    seen = by_status.get("completed", 0) + by_status.get("no_show", 0)
    no_show = round(100 * by_status.get("no_show", 0) / seen, 1) if seen else 0.0
    return {
        "total_appointments": len(appts), "by_status": by_status, "no_show_rate": no_show,
        "busiest_hours": sorted(({"hour": f"{h:02d}:00", "count": c} for h, c in hours.items()),
                                key=lambda x: -x["count"]),
        "busiest_days": sorted(({"day": k, "count": c} for k, c in days.items()),
                               key=lambda x: -x["count"]),
    }


@app.get("/api/admin/stats")
@auth("admin")
def admin_stats():
    data = compute_usage()
    data.update(total_users=User.query.count(), total_services=Service.query.count(),
                open_slots=TimeSlot.query.filter_by(status="available").count())
    return jsonify(data)


@app.get("/api/admin/reports")
@auth("admin")
def list_reports():
    items = Report.query.order_by(Report.generated_at.desc()).all()
    return jsonify([r.to_dict(with_content=False) for r in items])


@app.get("/api/admin/reports/<int:rid>")
@auth("admin")
def get_report(rid):
    return jsonify(db.get_or_404(Report, rid).to_dict())


@app.post("/api/admin/reports")
@auth("admin")
def generate_report():
    d = request.get_json(force=True)
    period, rtype = d.get("period", "all_time"), d.get("report_type", "usage_summary")
    if period not in PERIODS or rtype not in ("usage_summary", "busiest_times", "no_show_rate"):
        return err("Invalid period or report_type")
    days = PERIODS[period]
    data = compute_usage(datetime.now() - timedelta(days=days) if days else None)
    if rtype == "busiest_times":
        data = {k: data[k] for k in ("busiest_hours", "busiest_days")}
    elif rtype == "no_show_rate":
        data = {k: data[k] for k in ("no_show_rate", "by_status")}
    report = Report(generated_by=g.user.user_id, period=period, report_type=rtype,
                    content=json.dumps(data))
    g.user.profile().last_audit_at = datetime.utcnow()
    db.session.add(report)
    db.session.commit()
    return jsonify(report.to_dict()), 201


# -------------------------------------------------------------------- run
def seed():
    """Demo data on first run so the system can be shown immediately."""
    if User.query.first():
        return
    people = [
        ("System Admin", "admin@campus.edu", "admin", "admin123", None,
         {"admin_level": "super"}),
        ("Dr. Sara Ahmed", "sara@campus.edu", "staff", "staff123", "S-1001",
         {"staff_title": "Academic Advisor", "office_location": "Building A, Room 204",
          "specialization": "Computer Science advising"}),
        ("Eng. Omar Hassan", "omar@campus.edu", "staff", "staff123", "S-1002",
         {"staff_title": "Teaching Assistant", "office_location": "Lab 3",
          "specialization": "Programming and lab support"}),
        ("Fares Essam", "fares@campus.edu", "student", "student123", "20230001",
         {"department": "Computer Science", "academic_level": 3}),
    ]
    users = {}
    for name, email, role, pw, uni, extra in people:
        u = User(name=name, email=email, role=role, university_id=uni)
        u.set_password(pw)
        db.session.add(u)
        db.session.flush()
        db.session.add(_make_profile(u, extra))
        users[email] = u
    svc = [Service(name="Academic Advising", category="Advising", duration=30,
                   description="Course planning and academic guidance"),
           Service(name="Tutoring", category="Tutoring", duration=45,
                   description="One-to-one help with course material"),
           Service(name="Lab Session", category="Lab", duration=60,
                   description="Lab equipment and practical support")]
    db.session.add_all(svc)
    db.session.commit()
    sara, omar = users["sara@campus.edu"], users["omar@campus.edu"]
    base_day = datetime.now().replace(hour=9, minute=0, second=0, microsecond=0) + timedelta(days=1)
    for d in range(5):
        for i, (staff, service, room) in enumerate([(sara, svc[0], "Building A, Room 204"),
                                                    (omar, svc[1], "Tutoring Center"),
                                                    (omar, svc[2], "Lab 3")]):
            start = base_day + timedelta(days=d, hours=i * 2)
            db.session.add(TimeSlot(staff_id=staff.user_id, service_id=svc[i].service_id,
                                    start_at=start, end_at=start + timedelta(minutes=service.duration),
                                    location=room))
    db.session.commit()


def _refuse_old_database():
    insp = inspect(db.engine)
    if insp.has_table("users") and "university_id" not in [c["name"] for c in insp.get_columns("users")]:
        raise SystemExit("\nOLD DATABASE FOUND. Stop the server, delete the file backend/campus.db "
                         "and run python app.py again (a new database will be created).\n")


with app.app_context():
    _refuse_old_database()
    db.create_all()
    seed()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)