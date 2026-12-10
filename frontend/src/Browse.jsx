import { useEffect, useState } from "react";
import { api } from "./api";
import { fmt, Msg } from "./ui";

// Students browse available slots and book one (FR-05, FR-06, FR-07)
export default function Browse() {
  const [slots, setSlots] = useState([]);
  const [services, setServices] = useState([]);
  const [staff, setStaff] = useState([]);
  const [filter, setFilter] = useState({ service_id: "", staff_id: "", date: "" });
  const [notes, setNotes] = useState({});
  const [msg, setMsg] = useState(null);

  const load = async () => {
    const q = Object.entries(filter).filter(([, v]) => v).map(([k, v]) => `${k}=${v}`).join("&");
    try {
      setSlots(await api("/slots" + (q ? "?" + q : "")));
    } catch (e) {
      setMsg({ type: "error", text: e.message });
    }
  };

  useEffect(() => {
    api("/services").then(setServices);
    api("/staff").then(setStaff);
  }, []);
  useEffect(() => { load(); }, [filter]);

  const book = async (slot) => {
    try {
      await api("/appointments", "POST", { slot_id: slot.slot_id, notes: notes[slot.slot_id] || "" });
      setMsg({ type: "ok", text: "Appointment confirmed! Check My Appointments." });
    } catch (e) {
      setMsg({ type: "error", text: e.message });
    }
    load();
  };

  const f = (k) => (e) => setFilter({ ...filter, [k]: e.target.value });

  return (
    <div>
      <h2>Available slots</h2>
      <Msg msg={msg} />
      <div className="filters">
        <select value={filter.service_id} onChange={f("service_id")}>
          <option value="">All services</option>
          {services.map((s) => <option key={s.service_id} value={s.service_id}>{s.name}</option>)}
        </select>
        <select value={filter.staff_id} onChange={f("staff_id")}>
          <option value="">All staff</option>
          {staff.map((s) => <option key={s.user_id} value={s.user_id}>{s.name}{s.staff_title ? ` (${s.staff_title})` : ""}</option>)}
        </select>
        <input type="date" value={filter.date} onChange={f("date")} />
        <button className="secondary" onClick={() => setFilter({ service_id: "", staff_id: "", date: "" })}>Clear</button>
      </div>
      {slots.length === 0 && <p className="empty">No available slots match your filters.</p>}
      <div className="grid">
        {slots.map((s) => (
          <div className="card" key={s.slot_id}>
            <h3>{s.service_name}</h3>
            <p>{s.staff_name}</p>
            {s.location && <p>Location: {s.location}</p>}
            <p>{fmt(s.start_at)} – {new Date(s.end_at).toLocaleTimeString([], { timeStyle: "short" })}</p>
            <input placeholder="Notes (optional)" value={notes[s.slot_id] || ""}
              onChange={(e) => setNotes({ ...notes, [s.slot_id]: e.target.value })} />
            <button onClick={() => book(s)}>Book</button>
          </div>
        ))}
      </div>
    </div>
  );
}