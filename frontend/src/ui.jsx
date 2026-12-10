export const fmt = (iso) =>
  new Date(iso).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });

export function Msg({ msg }) {
  if (!msg) return null;
  return <div className={"msg " + msg.type}>{msg.text}</div>;
}

export function Badge({ status }) {
  return <span className={"badge " + status}>{status.replace("_", " ")}</span>;
}