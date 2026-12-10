import { useEffect, useState } from "react";
import { api } from "./api";
import { fmt, Msg, Badge } from "./ui";

// Staff publish, edit and remove their availability (FR-04)
export default function StaffSlots() {
  const [slots, setSlots] = useState([]);
  const [services, setServices] = useState([]);
  const [form, setForm] = useState({ service_id: "", start_at: "", end_at: "", location: "" });
  const [edit, setEdit] = useState(null);
  const [msg, setMsg] = useState(null);

  const load = async () => {
    try {
      setSlots(await api("/slots?mine=1"));
    } catch (e) {
      setMsg({ type: "error", text: e.message });
    }
  };
  useEffect(() => {
    api("/services").then(setServices);
    load();
  }, []);

  const create = async (e) => {
    e.preventDefault();
    try {
      await api("/slots", "POST", { ...form, service_id: Number(form.service_id) });
      setMsg({ type: "ok", text: "Slot published." });
      setForm({ service_id: "", start_at: "", end_at: "", location: "" });
    } catch (err) {
      setMsg({ type: "error", text: err.message });
    }
    load();
  };

  const saveEdit = async () => {
    try {
      await api(`/slots/${edit.slot_id}`, "PUT", {
        service_id: Number(edit.service_id), start_at: edit.start_at, end_at: edit.end_at, location: edit.location,
      });
      setMsg({ type: "ok", text: "Slot updated." });
      setEdit(null);
    } catch (err) {
      setMsg({ type: "error", text: err.message });
    }
    load();
  };

  const remove = async (id) => {
    if (!window.confirm("Remove this slot?")) return;
    try {
      await api(`/slots/${id}`, "DELETE");
      setMsg({ type: "ok", text: "Slot removed." });
    } catch (err) {
      setMsg({ type: "error", text: err.message });
    }
    load();
  };

  const toInput = (iso) => iso.slice(0, 16);

  return (
    <div>
      <h2>My availability</h2>
      <Msg msg={msg} />
      <form className="row" onSubmit={create}>
        <select value={form.service_id} onChange={(e) => setForm({ ...form, service_id: e.target.value })} required>
          <option value="">Service…</option>
          {services.map((s) => <option key={s.service_id} value={s.service_id}>{s.name}</option>)}
        </select>
        <input type="datetime-local" value={form.start_at} onChange={(e) => setForm({ ...form, start_at: e.target.value })} required />
        <input type="datetime-local" value={form.end_at} onChange={(e) => setForm({ ...form, end_at: e.target.value })} required />
        <input placeholder="Location (optional)" value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} />
        <button type="submit">Publish slot</button>
      </form>
      {slots.length === 0 && <p className="empty">You have no upcoming slots.</p>}
      <table>
        <thead><tr><th>Service</th><th>Start</th><th>End</th><th>Location</th><th>Status</th><th>Actions</th></tr></thead>
        <tbody>
          {slots.map((s) =>
            edit && edit.slot_id === s.slot_id ? (
              <tr key={s.slot_id}>
                <td>
                  <select value={edit.service_id} onChange={(e) => setEdit({ ...edit, service_id: e.target.value })}>
                    {services.map((v) => <option key={v.service_id} value={v.service_id}>{v.name}</option>)}
                  </select>
                </td>
                <td><input type="datetime-local" value={edit.start_at} onChange={(e) => setEdit({ ...edit, start_at: e.target.value })} /></td>
                <td><input type="datetime-local" value={edit.end_at} onChange={(e) => setEdit({ ...edit, end_at: e.target.value })} /></td>
                <td><input value={edit.location} onChange={(e) => setEdit({ ...edit, location: e.target.value })} /></td>
                <td><Badge status={s.status} /></td>
                <td>
                  <button className="small" onClick={saveEdit}>Save</button>{" "}
                  <button className="small secondary" onClick={() => setEdit(null)}>Cancel</button>
                </td>
              </tr>
            ) : (
              <tr key={s.slot_id}>
                <td>{s.service_name}</td>
                <td>{fmt(s.start_at)}</td>
                <td>{fmt(s.end_at)}</td>
                <td>{s.location}</td>
                <td><Badge status={s.status} /></td>
                <td>
                  {s.status === "available" ? (
                    <>
                      <button className="small" onClick={() => setEdit({ slot_id: s.slot_id, service_id: s.service_id, start_at: toInput(s.start_at), end_at: toInput(s.end_at), location: s.location || "" })}>Edit</button>{" "}
                      <button className="small danger" onClick={() => remove(s.slot_id)}>Remove</button>
                    </>
                  ) : (
                    <span className="hint">Booked – manage it in Appointments</span>
                  )}
                </td>
              </tr>
            )
          )}
        </tbody>
      </table>
    </div>
  );
}