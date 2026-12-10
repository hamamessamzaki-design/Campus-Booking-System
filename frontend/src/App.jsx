import { useEffect, useState, useCallback } from "react";
import { api, getToken } from "./api";
import Auth from "./Auth.jsx";
import Browse from "./Browse.jsx";
import Appointments from "./Appointments.jsx";
import StaffSlots from "./Staff.jsx";
import Admin from "./Admin.jsx";
import Notifications from "./Notifications.jsx";

const TABS = {
  student: [["browse", "Book a slot"], ["appts", "My appointments"]],
  staff: [["slots", "My availability"], ["appts", "Appointments"]],
  admin: [["stats", "Statistics"], ["users", "Users"], ["services", "Services"]],
};

export default function App() {
  const [user, setUser] = useState(null);
  const [ready, setReady] = useState(false);
  const [tab, setTab] = useState(null);
  const [notes, setNotes] = useState([]);

  useEffect(() => {
    if (!getToken()) { setReady(true); return; }
    api("/auth/me").then(setUser).catch(() => localStorage.removeItem("token")).finally(() => setReady(true));
  }, []);

  useEffect(() => { if (user) setTab(TABS[user.role][0][0]); }, [user]);

  const loadNotes = useCallback(() => {
    if (user) api("/notifications").then(setNotes).catch(() => {});
  }, [user]);
  useEffect(() => {
    loadNotes();
    const t = setInterval(loadNotes, 15000);
    return () => clearInterval(t);
  }, [loadNotes]);

  const logout = () => { localStorage.removeItem("token"); setUser(null); setNotes([]); };

  if (!ready) return <p className="center">Loading…</p>;
  if (!user) return <Auth onLogin={setUser} />;

  const unread = notes.filter((n) => !n.read_status).length;
  const tabs = TABS[user.role];

  return (
    <>
      <header>
        <strong>Campus Booking</strong>
        <nav>
          {tabs.map(([key, label]) => (
            <button key={key} className={tab === key ? "active" : ""} onClick={() => setTab(key)}>{label}</button>
          ))}
          <button className={tab === "notes" ? "active" : ""} onClick={() => setTab("notes")}>
            Notifications{unread > 0 && <span className="count">{unread}</span>}
          </button>
        </nav>
        <span className="who">{user.name} ({user.role}) <button className="small secondary" onClick={logout}>Log out</button></span>
      </header>
      <main>
        {tab === "browse" && <Browse key="b" />}
        {tab === "appts" && <Appointments role={user.role} />}
        {tab === "slots" && <StaffSlots />}
        {["stats", "users", "services"].includes(tab) && <Admin me={user} view={tab} />}
        {tab === "notes" && <Notifications items={notes} reload={loadNotes} />}
      </main>
    </>
  );
}