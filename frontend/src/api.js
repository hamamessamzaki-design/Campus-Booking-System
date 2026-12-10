const BASE = import.meta.env.VITE_API_URL || "http://localhost:5000/api";
export const getToken = () => localStorage.getItem("token");

export async function api(path, method = "GET", body) {
  const token = getToken();
  const res = await fetch(BASE + path, {
    method,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: "Bearer " + token } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  let data = null;
  try {
    data = await res.json();
  } catch {
    /* empty body */
  }
  if (res.status === 401 && token && path !== "/auth/login") {
    // token expired or invalid: go back to the login screen
    localStorage.clear();
    window.location.reload();
  }
  if (!res.ok) {
    throw new Error((data && (data.error || data.msg)) || "Request failed");
  }
  return data;
}