export const API = "http://localhost:8000";

async function request(path, options) {
  const res = await fetch(API + path, options);
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const detail = data?.detail;
    const error = new Error(typeof detail === "string" ? detail : "Something went wrong.");
    error.status = res.status;
    throw error;
  }
  return data;
}

const send = (path, method, body) =>
  request(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body && JSON.stringify(body),
  });

export function uploadFile(file, sessionId, replace = false) {
  const body = new FormData();
  body.append("file", file);
  body.append("session_id", sessionId);
  body.append("replace", replace);
  return request("/documents", { method: "POST", body });
}

export const askQuestion = (sessionId, question) =>
  send("/chat", "POST", { session_id: sessionId, question });

export const listDocuments = () => request("/documents");
export const deleteDocument = (name) => send(`/documents/${encodeURIComponent(name)}`, "DELETE");
export const loadScope = (id) => request(`/chats/${id}/documents`);
export const saveScope = (id, scope) => send(`/chats/${id}/documents`, "PUT", scope);
export const loadHistory = (id) => request(`/chat/${id}`);
export const listChats = () => request("/chats");
export const renameChat = (id, title) => send(`/chats/${id}`, "PATCH", { title });
export const deleteChat = (id) => send(`/chats/${id}`, "DELETE");