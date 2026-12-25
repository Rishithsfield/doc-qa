import { useEffect, useRef, useState } from "react";
import { API, askQuestion, listDocuments, loadHistory, uploadPdf } from "./api";

const ALLOWED = [".pdf", ".docx", ".pptx", ".png", ".jpg", ".jpeg"];
const isAllowed = (name) => ALLOWED.some((ext) => name.toLowerCase().endsWith(ext));
const hasFiles = (event) => event.dataTransfer?.types.includes("Files");

function newSessionId() {
  const id = crypto.randomUUID();
  localStorage.setItem("sessionId", id);
  return id;
}

function Sources({ sources }) {
  if (!sources?.length) return null;
  return (
    <div className="sources">
      {sources.filter((s) => s.image_url).map((s) => (
        <a key={`img-${s.id}`} href={API + s.image_url} target="_blank" rel="noreferrer">
          <img src={API + s.image_url} alt={`Figure from ${s.filename}`} />
        </a>
      ))}
      {sources.map((s) => (
        <details key={s.id} className="source">
          <summary>[{s.id}] {s.filename}{s.page ? ` · page ${s.page}` : ""} · {s.type}</summary>
          <p>{s.text}</p>
        </details>
      ))}
    </div>
  );
}

export default function App() {
  const [sessionId, setSessionId] = useState(
    () => localStorage.getItem("sessionId") || newSessionId()
  );
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploads, setUploads] = useState([]);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState("");
  const [documents, setDocuments] = useState([]);
  const [selected, setSelected] = useState("");
  const endRef = useRef(null);
  const uploadRef = useRef(null);

  useEffect(() => {
    listDocuments().then(setDocuments).catch(() => {});
  }, []);

  useEffect(() => {
    let cancelled = false;
    loadHistory(sessionId)
      .then((data) => !cancelled && setMessages(data))
      .catch(() => !cancelled && setError("Could not reach the server."));
    return () => { cancelled = true; };
  }, [sessionId]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, busy]);

  async function uploadFiles(files) {
    if (!files.length) return;
    if (uploading) {
      setError("Wait for the current upload to finish.");
      return;
    }
    setUploading(true);
    setError("");
    setUploads(files.map((f) => ({
      name: f.name,
      state: isAllowed(f.name) ? "waiting" : "failed",
      detail: isAllowed(f.name) ? "Waiting" : "Unsupported file type",
    })));

    const update = (index, state, detail) =>
      setUploads((list) => list.map((u, i) => (i === index ? { ...u, state, detail } : u)));

    const done = [];
    for (const [index, file] of files.entries()) {  // one at a time
      if (!isAllowed(file.name)) continue;
      update(index, "working", "Indexing…");
      try {
        const r = await uploadPdf(file);
        update(index, "done", `${r.chunks} chunks, ${r.figures} figures`);
        done.push(r.filename);
      } catch (err) {
        update(index, "failed", err.message);
      }
    }

    if (done.length) {
      try {
        setDocuments(await listDocuments());
        setSelected(done.length === 1 ? done[0] : "");
      } catch {
        setError("Uploaded, but the document list could not be refreshed.");
      }
    }
    setUploading(false);
  }

  // keep the drop handler pointing at the latest state
  useEffect(() => {
    uploadRef.current = uploadFiles;
  });

  useEffect(() => {
    let depth = 0;  // dragenter and dleave also fire for child elements

    const enter = (e) => {
      if (!hasFiles(e)) return;
      e.preventDefault();
      depth += 1;
      setDragging(true);
    };
    const over = (e) => hasFiles(e) && e.preventDefault();
    const leave = (e) => {
      if (!hasFiles(e)) return;
      depth = Math.max(0, depth - 1);
      if (!depth) setDragging(false);
    };
    const drop = (e) => {
      if (!hasFiles(e)) return;
      e.preventDefault();  // stops the browser opening the file
      depth = 0;
      setDragging(false);
      uploadRef.current([...e.dataTransfer.files]);
    };

    const events = { dragenter: enter, dragover: over, dragleave: leave, drop };
    Object.entries(events).forEach(([name, fn]) => window.addEventListener(name, fn));
    return () =>
      Object.entries(events).forEach(([name, fn]) => window.removeEventListener(name, fn));
  }, []);

  function handlePick(event) {
    const files = [...event.target.files];
    event.target.value = "";
    uploadFiles(files);
  }

  async function handleSend(event) {
    event.preventDefault();
    const question = input.trim();
    if (!question || busy) return;
    setInput("");
    setError("");
    setBusy(true);
    setMessages((m) => [...m, { role: "user", content: question }]);
    try {
      const r = await askQuestion(sessionId, question, selected);
      setMessages((m) => [...m, { role: "assistant", content: r.answer, sources: r.sources }]);
    } catch (err) {
      setError(err.message);
      setInput(question);
      setMessages((m) => m.slice(0, -1));
    } finally {
      setBusy(false);
    }
  }

  function handleNewChat() {
    setMessages([]);
    setError("");
    setSessionId(newSessionId());
  }

  return (
    <main className="app">
      <header className="glass bar">
        <div>
          <h1>DocLens</h1>
          <span className="muted">Drop files anywhere, then ask</span>
        </div>
        <div className="actions">
          <select className="button" value={selected} onChange={(e) => setSelected(e.target.value)}>
            <option value="">All documents</option>
            {documents.map((d) => <option key={d} value={d}>{d}</option>)}
          </select>
          <label className={`button ${uploading ? "disabled" : ""}`} tabIndex={0}
            onKeyDown={(e) => e.key === "Enter" && e.currentTarget.click()}>
            {uploading ? "Indexing…" : "Upload files"}
            <input type="file" multiple accept={ALLOWED.join(",")} onChange={handlePick}
              disabled={uploading} hidden />
          </label>
          <button className="button" onClick={handleNewChat} disabled={busy}>New chat</button>
        </div>
      </header>

      {uploads.length > 0 && (
        <div className="glass uploads" aria-live="polite">
          {uploads.map((u, i) => (
            <div key={i} className={`upload ${u.state}`}>
              <span>{u.name}</span>
              <span>{u.detail}</span>
            </div>
          ))}
          {!uploading && (
            <button className="button" onClick={() => setUploads([])}>Dismiss</button>
          )}
        </div>
      )}

      <section className="glass chat">
        {!messages.length && !busy && (
          <p className="empty muted">Drag files here or use Upload, then ask a question.</p>
        )}
        {messages.map((m, i) => (
          <div key={i} className={`message ${m.role}`}>
            <div className="text">{m.content}</div>
            <Sources sources={m.sources} />
          </div>
        ))}
        {busy && <div className="message assistant muted pulse">Searching the documents…</div>}
        <div ref={endRef} />
      </section>

      {error && <div className="glass error">{error}</div>}

      <form className="glass composer" onSubmit={handleSend}>
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask a question or a follow-up…"
          maxLength={2000}
        />
        <button className="button primary" disabled={busy || !input.trim()}>Send</button>
      </form>

      {dragging && (
        <div className="drop-overlay">
          <div className="glass drop-box">
            <strong>Drop to upload</strong>
            <span className="muted">PDF, DOCX, PPTX, PNG or JPG</span>
          </div>
        </div>
      )}
    </main>
  );
}