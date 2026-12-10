import { useState } from "react";
import { api } from "./api";
import { Msg } from "./ui";

export default function Auth({ onLogin }) {
  const [mode, setMode] = useState("login");
  const [form, setForm] = useState({
    name: "", email: "", password: "", role: "student", university_id: "",
    department: "", academic_level: "", staff_title: "", office_location: "", specialization: "",
  });
  const [msg, setMsg] = useState(null);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setMsg(null);
    try {
      if (mode === "register") {
        await api("/auth/register", "POST", form);
        setMsg({ type: "ok", text: "Account created. You can log in now." });
        setMode("login");
        return;
      }
      localStorage.removeItem("token");
      const data = await api("/auth/login", "POST", { email: form.email, password: form.password });
      localStorage.setItem("token", data.token);
      onLogin(data.user);
    } catch (err) {
      setMsg({ type: "error", text: err.message });
    }
  };

  return (
    <div className="auth">
      <h1>Campus Appointment Booking</h1>
      <h2>{mode === "login" ? "Log in" : "Create an account"}</h2>
      <Msg msg={msg} />
      <form onSubmit={submit}>
        {mode === "register" && (
          <>
            <label>Full name</label>
            <input value={form.name} onChange={set("name")} required />
            <label>I am a</label>
            <select value={form.role} onChange={set("role")}>
              <option value="student">Student</option>
              <option value="staff">Staff member</option>
            </select>
            <label>University ID</label>
            <input value={form.university_id} onChange={set("university_id")} />
            {form.role === "student" ? (
              <>
                <label>Department</label>
                <input value={form.department} onChange={set("department")} />
                <label>Academic level (1-8)</label>
                <input type="number" min="1" max="8" value={form.academic_level} onChange={set("academic_level")} />
              </>
            ) : (
              <>
                <label>Title (e.g. Academic Advisor)</label>
                <input value={form.staff_title} onChange={set("staff_title")} />
                <label>Office location</label>
                <input value={form.office_location} onChange={set("office_location")} />
                <label>Specialization</label>
                <input value={form.specialization} onChange={set("specialization")} />
              </>
            )}
          </>
        )}
        <label>Email</label>
        <input type="email" value={form.email} onChange={set("email")} required />
        <label>Password</label>
        <input type="password" value={form.password} onChange={set("password")} minLength={6} required />
        <button type="submit">{mode === "login" ? "Log in" : "Register"}</button>
      </form>
      <p className="switch">
        {mode === "login" ? "No account yet? " : "Already registered? "}
        <a href="#" onClick={(e) => { e.preventDefault(); setMsg(null); setMode(mode === "login" ? "register" : "login"); }}>
          {mode === "login" ? "Register" : "Log in"}
        </a>
      </p>
    </div>
  );
}