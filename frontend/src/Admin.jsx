import { useEffect, useState } from "react";
import { api } from "./api";
import { fmt, Msg, Badge } from "./ui";

function Bars({ items, labelKey }) {
  const max = Math.max(1, ...items.map((x) => x.count));
  if (items.length === 0) return <p className="empty">No data yet.</p>;
  return items.map((x) => (
    <div className="bar" key={x[labelKey]}>
      <span>{x[labelKey]}</span><i style={{ width: (x.count / max) * 100 + "%" }} /><em>{x.count}</em>
    </div>
  ));
}

function ReportView({ c }) {
  return (
    <div className="card">
      {c.no_show_rate !== undefined && <p>No-show rate: <b>{c.no_show_rate}%</b></p>}
      {c.by_status && <p>By status: {Object.entries(c.by_status).map(([k, v]) => `${k} ${v}`).join(", ") || "none"}</p>}
      {c.total_appointments !== undefined && <p>Total appointments: <b>{c.total_appointments}</b></p>}
      {c.busiest_hours && <><h3>Busiest hours</h3><Bars items={c.busiest_hours} labelKey="hour" /></>}
      {c.busiest_days && <><h3>Busiest days</h3><Bars items={c.busiest_days} labelKey="day" /></>}
    </div>
  );
}

function Reports() {
  const [list, setList] = useState([]);
  const [form, setForm] = useState({ report_type: "usage_summary", period: "all_time" });
  const [open, setOpen] = useState(null);
  const [msg, setMsg] = useState(null);
  const load = () => api("/admin/reports").then(setList);
  useEffect(() => { load(); }, []);

  const generate = async (e) => {
    e.preventDefault();
    try {
      const r = await api("/admin/reports", "POST", form);
      setOpen(r);
      setMsg({ type: "ok", text: "Report generated and saved." });
    } catch (err) {
      setMsg({ type: "error", text: err.message });
    }
    load();
  };

  return (
    <div>
      <h2>Reports</h2>
      <Msg msg={msg} />
      <form className="row" onSubmit={generate}>
        <select value={form.report_type} onChange={(e) => setForm({ ...form, report_type: e.target.value })}>
          <option value="usage_summary">Usage summary</option>
          <option value="busiest_times">Busiest times</option>
          <option value="no_show_rate">No-show rate</option>
        </select>
        <select value={form.period} onChange={(e) => setForm({ ...form, period: e.target.value })}>
          <option value="all_time">All time</option>
          <option value="last_7_days">Last 7 days (and upcoming)</option>
          <option value="last_30_days">Last 30 days (and upcoming)</option>
          <option value="last_90_days">Last 90 days (and upcoming)</option>
        </select>
        <button type="submit">Generate report</button>
      </form>
      {open && <ReportView c={open.content} />}
      {list.length > 0 && (
        <table>
          <thead><tr><th>#</th><th>Type</th><th>Period</th><th>Generated</th><th></th></tr></thead>
          <tbody>
            {list.map((r) => (
              <tr key={r.report_id}>
                <td>{r.report_id}</td><td>{r.report_type.replace("_", " ")}</td>
                <td>{r.period.replaceAll("_", " ")}</td><td>{fmt(r.generated_at + "Z")}</td>
                <td><button className="small" onClick={async () => setOpen(await api(`/admin/reports/${r.report_id}`))}>View</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

function Stats() {
  const [s, setS] = useState(null);
  useEffect(() => { api("/admin/stats").then(setS).catch(() => {}); }, []);
  if (!s) return <p>Loading…</p>;
  return (
    <div>
      <h2>Usage statistics</h2>
      <div className="grid">
        <div className="card stat"><b>{s.total_appointments}</b><span>Total appointments</span></div>
        <div className="card stat"><b>{s.no_show_rate}%</b><span>No-show rate</span></div>
        <div className="card stat"><b>{s.open_slots}</b><span>Open slots</span></div>
        <div className="card stat"><b>{s.total_users}</b><span>Users</span></div>
        <div className="card stat"><b>{s.total_services}</b><span>Services</span></div>
      </div>
      <h3>Appointments by status</h3>
      <p>{Object.keys(s.by_status).length === 0 ? "No appointments yet." :
        Object.entries(s.by_status).map(([k, v]) => <span key={k}><Badge status={k} /> {v}&nbsp;&nbsp;</span>)}</p>
      <div className="two">
        <div><h3>Busiest hours</h3><Bars items={s.busiest_hours} labelKey="hour" /></div>
        <div><h3>Busiest days</h3><Bars items={s.busiest_days} labelKey="day" /></div>
      </div>
      <p className="hint">The no-show rate counts only appointments that staff marked as completed or no-show.</p>
      <Reports />
    </div>
  );
}

const details = (u) =>
  u.role === "student" ? [u.department, u.academic_level ? "Level " + u.academic_level : ""].filter(Boolean).join(", ")
  : u.role === "staff" ? [u.staff_title, u.specialization].filter(Boolean).join(", ")
  : u.admin_level;

function Users({ me }) {
  const blank = { name: "", email: "", password: "", role: "student", university_id: "", department: "", staff_title: "" };
  const [users, setUsers] = useState([]);
  const [form, setForm] = useState(blank);
  const [msg, setMsg] = useState(null);
  const load = () => api("/admin/users").then(setUsers);
  useEffect(() => { load(); }, []);

  const run = async (fn, ok) => {
    try { await fn(); setMsg({ type: "ok", text: ok }); } catch (e) { setMsg({ type: "error", text: e.message }); }
    load();
  };
  const f = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  return (
    <div>
      <h2>Manage users</h2>
      <Msg msg={msg} />
      <form className="row" onSubmit={(e) => { e.preventDefault(); run(async () => { await api("/admin/users", "POST", form); setForm(blank); }, "User created."); }}>
        <input placeholder="Name" value={form.name} onChange={f("name")} required />
        <input type="email" placeholder="Email" value={form.email} onChange={f("email")} required />
        <input type="password" placeholder="Password" value={form.password} onChange={f("password")} required minLength={6} />
        <input placeholder="University ID" value={form.university_id} onChange={f("university_id")} />
        <select value={form.role} onChange={f("role")}>
          <option value="student">Student</option><option value="staff">Staff</option><option value="admin">Admin</option>
        </select>
        {form.role === "student" && <input placeholder="Department" value={form.department} onChange={f("department")} />}
        {form.role === "staff" && <input placeholder="Title" value={form.staff_title} onChange={f("staff_title")} />}
        <button type="submit">Add user</button>
      </form>
      <table>
        <thead><tr><th>Name</th><th>University ID</th><th>Email</th><th>Role</th><th>Details</th><th>Status</th><th>Actions</th></tr></thead>
        <tbody>
          {users.map((u) => (
            <tr key={u.user_id}>
              <td>{u.name}</td>
              <td>{u.university_id || "-"}</td>
              <td>{u.email}</td>
              <td>
                <select value={u.role} disabled={u.user_id === me.user_id}
                  onChange={(e) => run(() => api(`/admin/users/${u.user_id}`, "PUT", { role: e.target.value }), "Role updated.")}>
                  <option value="student">student</option><option value="staff">staff</option><option value="admin">admin</option>
                </select>
              </td>
              <td>{details(u)}</td>
              <td><Badge status={u.status} /></td>
              <td>
                {u.user_id !== me.user_id && (
                  u.status === "active"
                    ? <button className="small danger" onClick={() => run(() => api(`/admin/users/${u.user_id}`, "DELETE"), "User disabled.")}>Disable</button>
                    : <button className="small" onClick={() => run(() => api(`/admin/users/${u.user_id}`, "PUT", { status: "active" }), "User re-enabled.")}>Enable</button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Services() {
  const blank = { name: "", category: "", description: "", duration: 30 };
  const [items, setItems] = useState([]);
  const [form, setForm] = useState(blank);
  const [edit, setEdit] = useState(null);
  const [msg, setMsg] = useState(null);
  const load = () => api("/services").then(setItems);
  useEffect(() => { load(); }, []);

  const run = async (fn, ok) => {
    try { const r = await fn(); setMsg({ type: "ok", text: (r && r.message) || ok }); } catch (e) { setMsg({ type: "error", text: e.message }); }
    load();
  };
  const f = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  const g = (k) => (e) => setEdit({ ...edit, [k]: e.target.value });

  return (
    <div>
      <h2>Manage services</h2>
      <Msg msg={msg} />
      <form className="row" onSubmit={(e) => { e.preventDefault(); run(async () => { await api("/services", "POST", { ...form, duration: Number(form.duration) }); setForm(blank); }, "Service created."); }}>
        <input placeholder="Service name" value={form.name} onChange={f("name")} required />
        <input placeholder="Category" value={form.category} onChange={f("category")} />
        <input placeholder="Description" value={form.description} onChange={f("description")} />
        <input type="number" min="5" step="5" title="Duration (minutes)" value={form.duration} onChange={f("duration")} />
        <button type="submit">Add service</button>
      </form>
      <table>
        <thead><tr><th>Name</th><th>Category</th><th>Description</th><th>Minutes</th><th>Status</th><th>Actions</th></tr></thead>
        <tbody>
          {items.map((s) =>
            edit && edit.service_id === s.service_id ? (
              <tr key={s.service_id}>
                <td><input value={edit.name} onChange={g("name")} /></td>
                <td><input value={edit.category} onChange={g("category")} /></td>
                <td><input value={edit.description} onChange={g("description")} /></td>
                <td><input type="number" value={edit.duration} onChange={g("duration")} /></td>
                <td><Badge status={s.active ? "active" : "disabled"} /></td>
                <td>
                  <button className="small" onClick={() => run(async () => { await api(`/services/${s.service_id}`, "PUT", { name: edit.name, category: edit.category, description: edit.description, duration: Number(edit.duration) }); setEdit(null); }, "Service updated.")}>Save</button>{" "}
                  <button className="small secondary" onClick={() => setEdit(null)}>Cancel</button>
                </td>
              </tr>
            ) : (
              <tr key={s.service_id}>
                <td>{s.name}</td><td>{s.category}</td><td>{s.description}</td><td>{s.duration}</td>
                <td><Badge status={s.active ? "active" : "disabled"} /></td>
                <td>
                  <button className="small" onClick={() => setEdit({ ...s })}>Edit</button>{" "}
                  <button className="small secondary" onClick={() => run(() => api(`/services/${s.service_id}`, "PUT", { active: !s.active }), s.active ? "Service deactivated." : "Service activated.")}>{s.active ? "Deactivate" : "Activate"}</button>{" "}
                  <button className="small danger" onClick={() => { if (window.confirm("Delete this service?")) run(() => api(`/services/${s.service_id}`, "DELETE"), "Service deleted."); }}>Delete</button>
                </td>
              </tr>
            )
          )}
        </tbody>
      </table>
    </div>
  );
}

export default function Admin({ me, view }) {
  if (view === "users") return <Users me={me} />;
  if (view === "services") return <Services />;
  return <Stats />;
}