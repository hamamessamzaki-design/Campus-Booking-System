import { useEffect, useState } from "react";
import { api } from "./api";
import { fmt, Msg, Badge } from "./ui";

// Shared by students and staff: view, reschedule, cancel (FR-08, FR-09, FR-10)
// Staff can also mark an appointment completed / no-show (feeds the no-show rate).
export default function Appointments({ role }) {
  const [items, setItems] = useState([]);
  const [slots, setSlots] = useState([]);
  const [resched, setResched] = useState(null);
  const [newSlot, setNewSlot] = useState("");
  const [msg, setMsg] = useState(null);

  const load = async () => {
    try {
      setItems(await api("/appointments"));
    } catch (e) {
      setMsg({ type: "error", text: e.message });
    }
  };
  useEffect(() => { load(); }, []);

  const run = async (fn, okText) => {
    try {
      await fn();
      setMsg({ type: "ok", text: okText });
      setResched(null);
    } catch (e) {
      setMsg({ type: "error", text: e.message });
    }
    load();
  };

  const openResched = async (a) => {
    setResched(a.appointment_id);
    setNewSlot("");
    const all = await api("/slots");
    setSlots(all.filter((s) => s.status === "available"));
  };

  return (
    <div>
      <h2>{role === "staff" ? "Appointments assigned to me" : "My appointments"}</h2>
      <Msg msg={msg} />
      {items.length === 0 && <p className="empty">No appointments yet.</p>}
      <table>
        <thead>
          <tr>
            <th>Service</th>
            <th>{role === "staff" ? "Student" : "Staff"}</th>
            <th>When</th>
            <th>Status</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          {items.map((a) => (
            <tr key={a.appointment_id}>
              <td>{a.service_name}</td>
              <td>{role === "staff" ? `${a.student_name}${a.student_university_id ? " (" + a.student_university_id + ")" : ""}` : a.staff_name}</td>
              <td>{fmt(a.start_at)}{a.location && <div className="hint">{a.location}</div>}</td>
              <td><Badge status={a.status} />{a.cancel_reason && <div className="hint">Reason: {a.cancel_reason}</div>}</td>
              <td>
                {a.status === "confirmed" && (
                  <>
                    <button className="small" onClick={() => openResched(a)}>Reschedule</button>{" "}
                    <button className="small danger" onClick={() => {
                      const reason = window.prompt("Reason for cancelling (optional):");
                      if (reason !== null)
                        run(() => api(`/appointments/${a.appointment_id}/cancel`, "PUT", { reason }), "Appointment cancelled.");
                    }}>Cancel</button>{" "}
                    {role === "staff" && (
                      <>
                        <button className="small" onClick={() => run(() => api(`/appointments/${a.appointment_id}/status`, "PUT", { status: "completed" }), "Marked as completed.")}>Completed</button>{" "}
                        <button className="small secondary" onClick={() => run(() => api(`/appointments/${a.appointment_id}/status`, "PUT", { status: "no_show" }), "Marked as no-show.")}>No-show</button>
                      </>
                    )}
                  </>
                )}
                {resched === a.appointment_id && (
                  <div className="resched">
                    <select value={newSlot} onChange={(e) => setNewSlot(e.target.value)}>
                      <option value="">Choose a new slot…</option>
                      {slots.map((s) => (
                        <option key={s.slot_id} value={s.slot_id}>
                          {fmt(s.start_at)} – {s.service_name} ({s.staff_name})
                        </option>
                      ))}
                    </select>
                    <button className="small" disabled={!newSlot}
                      onClick={() => run(() => api(`/appointments/${a.appointment_id}/reschedule`, "PUT", { slot_id: Number(newSlot) }), "Appointment rescheduled.")}>
                      Confirm
                    </button>
                    <button className="small secondary" onClick={() => setResched(null)}>Close</button>
                  </div>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}