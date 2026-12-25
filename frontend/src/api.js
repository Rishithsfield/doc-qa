export const API = "http://localhost:8000";

async function request(path, options) {
  const res = await fetch(API + path, options);
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const detail = data?.detail;
    throw new Error(typeof detail === "string" ? detail : "Something went wrong.");
  }
  return data;
}

export function uploadPdf(file) {
  const body = new FormData();
  body.append("file", file);
  return request("/documents", { method: "POST", body });
}

export function askQuestion(sessionId, question, filename) {
  return request("/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ session_id: sessionId, question, filename: filename || null }),
  });
}

export const listDocuments = () => request("/documents");

export const loadHistory = (sessionId) => request(`/chat/${sessionId}`);