"""Database layer for the Campus Appointment Booking System.

Entities follow SRS section 6 and the UML class diagram:
User (supertype) -> Student / Staff / Administrator (subtypes),
Service, TimeSlot, Appointment, Notification, Report.
"""
import json
from datetime import datetime

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import (CheckConstraint, Computed, ForeignKeyConstraint, Index,
                        UniqueConstraint, event)
from sqlalchemy.engine import Engine
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()

ROLES = ("student", "staff", "admin")


@event.listens_for(Engine, "connect")
def _sqlite_foreign_keys(dbapi_connection, _record):
    """SQLite ignores FOREIGN KEY rules unless this is switched on per connection."""
    if dbapi_connection.__class__.__module__.startswith("sqlite3"):
        cur = dbapi_connection.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()


# ------------------------------------------------------------------ users
class User(db.Model):
    """Supertype: every account (student, staff or admin) is one row here."""
    __tablename__ = "users"
    user_id = db.Column(db.Integer, primary_key=True)
    university_id = db.Column(db.String(20), unique=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(160), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="active")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    __table_args__ = (
        CheckConstraint("role IN ('student','staff','admin')", name="ck_users_role"),
        CheckConstraint("status IN ('active','disabled')", name="ck_users_status"),
        # lets the subtype tables point at (user_id, role) so a row can only
        # exist in the table that matches the user's role
        UniqueConstraint("user_id", "role", name="uq_users_id_role"),
    )

    def set_password(self, pw):
        self.password_hash = generate_password_hash(pw)

    def check_password(self, pw):
        return check_password_hash(self.password_hash, pw)

    def profile(self):
        model = {"student": Student, "staff": Staff, "admin": Administrator}[self.role]
        return db.session.get(model, self.user_id)

    def to_dict(self, with_profile=True):
        d = {"user_id": self.user_id, "university_id": self.university_id,
             "name": self.name, "email": self.email, "role": self.role,
             "status": self.status}
        if with_profile:
            p = self.profile()
            if p:
                d.update(p.to_dict())
        return d


class Student(db.Model):
    __tablename__ = "students"
    user_id = db.Column(db.Integer, primary_key=True)
    role = db.Column(db.String(20), nullable=False, default="student")
    department = db.Column(db.String(80), default="")
    academic_level = db.Column(db.Integer)

    __table_args__ = (
        CheckConstraint("role = 'student'", name="ck_students_role"),
        CheckConstraint("academic_level IS NULL OR academic_level BETWEEN 1 AND 8",
                        name="ck_students_level"),
        ForeignKeyConstraint(["user_id", "role"], ["users.user_id", "users.role"],
                             name="fk_students_user"),
    )

    def to_dict(self):
        return {"department": self.department, "academic_level": self.academic_level}


class Staff(db.Model):
    __tablename__ = "staff"
    user_id = db.Column(db.Integer, primary_key=True)
    role = db.Column(db.String(20), nullable=False, default="staff")
    staff_title = db.Column(db.String(80), default="")
    office_location = db.Column(db.String(100), default="")
    specialization = db.Column(db.String(120), default="")

    __table_args__ = (
        CheckConstraint("role = 'staff'", name="ck_staff_role"),
        ForeignKeyConstraint(["user_id", "role"], ["users.user_id", "users.role"],
                             name="fk_staff_user"),
    )

    def to_dict(self):
        return {"staff_title": self.staff_title, "office_location": self.office_location,
                "specialization": self.specialization}


class Administrator(db.Model):
    __tablename__ = "administrators"
    user_id = db.Column(db.Integer, primary_key=True)
    role = db.Column(db.String(20), nullable=False, default="admin")
    admin_level = db.Column(db.String(20), nullable=False, default="standard")
    last_audit_at = db.Column(db.DateTime)

    __table_args__ = (
        CheckConstraint("role = 'admin'", name="ck_admins_role"),
        CheckConstraint("admin_level IN ('standard','super')", name="ck_admins_level"),
        ForeignKeyConstraint(["user_id", "role"], ["users.user_id", "users.role"],
                             name="fk_admins_user"),
    )

    def to_dict(self):
        return {"admin_level": self.admin_level,
                "last_audit_at": self.last_audit_at.isoformat() if self.last_audit_at else None}


# --------------------------------------------------------------- services
class Service(db.Model):
    __tablename__ = "services"
    service_id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False, unique=True)
    category = db.Column(db.String(60), nullable=False, default="General")
    description = db.Column(db.String(400), default="")
    duration = db.Column(db.Integer, nullable=False, default=30)  # minutes
    active = db.Column(db.Boolean, nullable=False, default=True)

    __table_args__ = (CheckConstraint("duration > 0", name="ck_services_duration"),)

    def to_dict(self):
        return {"service_id": self.service_id, "name": self.name, "category": self.category,
                "description": self.description, "duration": self.duration,
                "active": self.active}


# -------------------------------------------------------------- time slots
class TimeSlot(db.Model):
    __tablename__ = "time_slots"
    slot_id = db.Column(db.Integer, primary_key=True)
    staff_id = db.Column(db.Integer, db.ForeignKey("staff.user_id"), nullable=False)
    service_id = db.Column(db.Integer, db.ForeignKey("services.service_id"), nullable=False)
    start_at = db.Column(db.DateTime, nullable=False)
    end_at = db.Column(db.DateTime, nullable=False)
    location = db.Column(db.String(100), default="")
    status = db.Column(db.String(20), nullable=False, default="available")

    __table_args__ = (
        CheckConstraint("status IN ('available','booked')", name="ck_slots_status"),
        CheckConstraint("end_at > start_at", name="ck_slots_time"),
        UniqueConstraint("slot_id", "staff_id", name="uq_slot_staff"),
        UniqueConstraint("staff_id", "start_at", name="uq_staff_start"),
        Index("ix_slots_status_start", "status", "start_at"),
    )

    staff = db.relationship("User", primaryjoin="foreign(TimeSlot.staff_id) == User.user_id",
                            viewonly=True)
    service = db.relationship("Service")

    def to_dict(self):
        return {"slot_id": self.slot_id, "staff_id": self.staff_id,
                "staff_name": self.staff.name if self.staff else None,
                "service_id": self.service_id,
                "service_name": self.service.name if self.service else None,
                "start_at": self.start_at.isoformat(), "end_at": self.end_at.isoformat(),
                "location": self.location, "status": self.status}


# ------------------------------------------------------------ appointments
class Appointment(db.Model):
    __tablename__ = "appointments"
    appointment_id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("students.user_id"), nullable=False)
    staff_id = db.Column(db.Integer, nullable=False)
    slot_id = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="confirmed")
    notes = db.Column(db.String(400), default="")
    cancel_reason = db.Column(db.String(300))
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow,
                           onupdate=datetime.utcnow)
    # Holds the slot id only while the appointment is 'confirmed', otherwise NULL.
    # Its UNIQUE constraint means the DATABASE itself refuses a second confirmed
    # appointment on the same slot (SRS section 6 integrity rule, NFR-04).
    active_slot_id = db.Column(
        db.Integer, Computed("CASE WHEN status = 'confirmed' THEN slot_id END", persisted=True))

    __table_args__ = (
        CheckConstraint("status IN ('confirmed','cancelled','completed','no_show')",
                        name="ck_appt_status"),
        UniqueConstraint("active_slot_id", name="uq_one_confirmed_per_slot"),
        # the appointment's staff must be the owner of the slot it reserves
        ForeignKeyConstraint(["slot_id", "staff_id"],
                             ["time_slots.slot_id", "time_slots.staff_id"],
                             name="fk_appt_slot_staff"),
        Index("ix_appt_student", "student_id"),
        Index("ix_appt_staff", "staff_id"),
    )

    student = db.relationship("User", primaryjoin="foreign(Appointment.student_id) == User.user_id",
                              viewonly=True)
    staff = db.relationship("User", primaryjoin="foreign(Appointment.staff_id) == User.user_id",
                            viewonly=True)
    slot = db.relationship("TimeSlot", primaryjoin="foreign(Appointment.slot_id) == TimeSlot.slot_id",
                           viewonly=True)

    def to_dict(self):
        s = self.slot
        return {"appointment_id": self.appointment_id,
                "student_id": self.student_id,
                "student_name": self.student.name if self.student else None,
                "student_university_id": self.student.university_id if self.student else None,
                "staff_id": self.staff_id,
                "staff_name": self.staff.name if self.staff else None,
                "slot_id": self.slot_id,
                "service_name": s.service.name if s and s.service else None,
                "location": s.location if s else None,
                "start_at": s.start_at.isoformat() if s else None,
                "end_at": s.end_at.isoformat() if s else None,
                "status": self.status, "notes": self.notes,
                "cancel_reason": self.cancel_reason,
                "created_at": self.created_at.isoformat(),
                "updated_at": self.updated_at.isoformat()}


# ----------------------------------------------------------- notifications
class Notification(db.Model):
    __tablename__ = "notifications"
    notification_id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.user_id"), nullable=False)
    appointment_id = db.Column(db.Integer, db.ForeignKey("appointments.appointment_id"))
    event_type = db.Column(db.String(20), nullable=False, default="info")
    message = db.Column(db.String(400), nullable=False)
    channel = db.Column(db.String(20), nullable=False, default="in-app")
    sent_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    read_status = db.Column(db.Boolean, nullable=False, default=False)

    __table_args__ = (
        CheckConstraint("event_type IN ('confirmed','rescheduled','cancelled','info')",
                        name="ck_notif_event"),
        Index("ix_notif_user_read", "user_id", "read_status"),
    )

    def to_dict(self):
        return {"notification_id": self.notification_id, "user_id": self.user_id,
                "appointment_id": self.appointment_id, "event_type": self.event_type,
                "message": self.message, "channel": self.channel,
                "sent_at": self.sent_at.isoformat(), "read_status": self.read_status}


# ----------------------------------------------------------------- reports
class Report(db.Model):
    __tablename__ = "reports"
    report_id = db.Column(db.Integer, primary_key=True)
    generated_by = db.Column(db.Integer, db.ForeignKey("administrators.user_id"), nullable=False)
    generated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    period = db.Column(db.String(40), nullable=False)
    report_type = db.Column(db.String(30), nullable=False)
    content = db.Column(db.Text, nullable=False)  # JSON snapshot of the numbers

    __table_args__ = (
        CheckConstraint("report_type IN ('usage_summary','busiest_times','no_show_rate')",
                        name="ck_reports_type"),
    )

    def to_dict(self, with_content=True):
        d = {"report_id": self.report_id, "generated_by": self.generated_by,
             "generated_at": self.generated_at.isoformat(), "period": self.period,
             "report_type": self.report_type}
        if with_content:
            d["content"] = json.loads(self.content)
        return d