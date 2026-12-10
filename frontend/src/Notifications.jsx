import { api } from "./api";
import { fmt } from "./ui";

// In-app notifications (FR-11)
export default function Notifications({ items, reload }) {
  const read = async (id) => { await api(`/notifications/${id}/read`, "PUT"); reload(); };
  const readAll = async () => { await api("/notifications/read-all", "PUT"); reload(); };
  return (
    <div>
      <h2>Notifications</h2>
      {items.length > 0 && <button className="small secondary" onClick={readAll}>Mark all as read</button>}
      {items.length === 0 && <p className="empty">You have no notifications.</p>}
      <ul className="notes">
        {items.map((n) => (
          <li key={n.notification_id} className={n.read_status ? "read" : "unread"}>
            <div>
              <p>{n.message}</p>
              <small>{fmt(n.sent_at + "Z")}</small>
            </div>
            {!n.read_status && <button className="small" onClick={() => read(n.notification_id)}>Mark read</button>}
          </li>
        ))}
      </ul>
    </div>
  );
}