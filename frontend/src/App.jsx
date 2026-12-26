import { useEffect, useRef, useState } from "react";
import {
  API, askQuestion, deleteChat, deleteDocument, listChats, listDocuments,
  loadHistory, loadScope, renameChat, saveScope, uploadFile,
} from "./api";

const ALLOWED = [".pdf", ".docx", ".pptx", ".png", ".jpg", ".jpeg"];
const isAllowed = (name) => ALLOWED.some((ext) => name.toLowerCase().endsWith(ext));
const hasFiles = (event) => event.dataTransfer?.types.includes("Files");
const SUGGESTIONS = ["Summarize the file", "Show me the figures", "List the main topics"];

const NO_SCOPE = { documents: [], use_all: false };

function newSessionId() {
  const id = crypto.randomUUID();
  localStorage.setItem("sessionId", id);
  return id;
}

function Answer({ message, onCite }) {
  const sources = message.sources || [];
  const figures = sources.filter((s) => s.image_url);
  const parts = message.content.split(/(\[[\d,\s]+\])/g);
  return (
    <>
      <div className="text">
        {parts.map((part, i) => {
          if (!/^\[[\d,\s]+\]$/.test(part)) return part;
          return part.match(/\d+/g).map((n) => (
            <button key={`${i}-${n}`} className="cite" onClick={() => onCite(sources, Number(n))}>
              {n}
            </button>
          ));
        })}
      </div>
      {figures.length > 0 && (
        <div className="figures">
          {figures.map((s) => (
            <button key={s.id} className="figure" onClick={() => onCite(sources, s.id)}>
              <img src={API + s.image_url} alt={`Figure from page ${s.page}`} loading="lazy" />
              <span>{s.page ? `Page ${s.page}` : s.filename}</span>
            </button>
          ))}
        </div>
      )}
      {sources.length > 0 && (
        <button className="chip" onClick={() => onCite(sources)}>
          {sources.length} {sources.length === 1 ? "source" : "sources"}
        </button>
      )}
    </>
  );
}

function SourcePanel({ panel, onClose }) {
  const activeRef = useRef(null);
  useEffect(() => {
    activeRef.current?.scrollIntoView({ block: "nearest" });
  }, [panel]);

  return (
    <aside className="panel glass">
      <header>
        <h2>Sources</h2>
        <button className="icon" onClick={onClose} aria-label="Close sources">✕</button>
      </header>
      <div className="scroll">
        {panel.sources.map((s) => (
          <article key={s.id} ref={s.id === panel.active ? activeRef : null}
            className={`card ${s.id === panel.active ? "active" : ""}`}>
            <h3>[{s.id}] {s.filename}</h3>
            <small>{s.page ? `Page ${s.page} · ` : ""}{s.type}</small>
            {s.image_url && (
              <a href={API + s.image_url} target="_blank" rel="noreferrer">
                <img src={API + s.image_url} alt={`Source ${s.id}`} />
              </a>
            )}
            {s.deleted && <em className="deleted">Source deleted</em>}
            <p>{s.text}</p>
          </article>
        ))}
      </div>
    </aside>
  );
}

export default function App() {
  const [sessionId, setSessionId] = useState(
    () => localStorage.getItem("sessionId") || newSessionId()
  );
  const [messages, setMessages] = useState([]);
  const [chats, setChats] = useState([]);
  const [documents, setDocuments] = useState([]);
  const [scope, setScope] = useState(NO_SCOPE);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploads, setUploads] = useState([]);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState("");
  const [panel, setPanel] = useState(null);
  const [sidebar, setSidebar] = useState(() => window.innerWidth > 800);
  const endRef = useRef(null);
  const fileRef = useRef(null);
  const uploadRef = useRef(null);
  const currentRef = useRef(sessionId);  // chat on screen right now

  const refreshChats = () => listChats().then(setChats).catch(() => {});
  const refreshDocuments = () => listDocuments().then(setDocuments).catch(() => {});

  useEffect(() => {
    refreshDocuments();
    refreshChats();
  }, []);

  useEffect(() => {
    let cancelled = false;
    currentRef.current = sessionId;
    loadScope(sessionId)
      .then((data) => !cancelled && setScope(data))
      .catch(() => {});
    loadHistory(sessionId)
      .then((data) => !cancelled && setMessages(data))
      .catch(() => !cancelled && setError("Could not reach the server."));
    return () => { cancelled = true; };
  }, [sessionId]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, busy]);

  function openChat(id) {
    if (busy) return;
    if (window.innerWidth <= 800) setSidebar(false);
    if (id === sessionId) return;
    localStorage.setItem("sessionId", id);
    setMessages([]);
    setScope(NO_SCOPE);
    setPanel(null);
    setError("");
    setSessionId(id);
  }

  const startChat = () => openChat(newSessionId());

  async function handleRename(chat) {
    const title = window.prompt("Rename chat", chat.title)?.trim();
    if (!title) return;
    try {
      await renameChat(chat.session_id, title);
      refreshChats();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleDelete(chat) {
    if (!window.confirm(`Delete "${chat.title}"?`)) return;
    try {
      await deleteChat(chat.session_id);
      if (chat.session_id === sessionId) startChat();
      refreshChats();
      refreshDocuments();
    } catch (err) {
      setError(err.message);
    }
  }

  async function updateScope(next) {
    setScope(next);
    try {
      await saveScope(sessionId, next);
      refreshDocuments();
      refreshChats();
    } catch (err) {
      setError(err.message);
    }
  }

  function toggleDocument(name) {
    const attached = scope.documents.includes(name);
    updateScope({
      use_all: false,
      documents: attached
        ? scope.documents.filter((d) => d !== name)
        : [...scope.documents, name],
    });
  }

  async function handleDeleteDocument({ name, chats: count }) {
    const used = count ? ` It is attached to ${count} chat(s).` : "";
    if (!window.confirm(`Delete "${name}" for good?${used}`)) return;
    try {
      await deleteDocument(name);
      setPanel(null);
      refreshDocuments();
      refreshChats();
      setScope(await loadScope(sessionId));
      setMessages(await loadHistory(sessionId));
    } catch (err) {
      setError(err.message);
    }
  }

  async function ask(question) {
    if (!question || busy || uploading) return;
    setInput("");
    setError("");
    setBusy(true);
    setMessages((m) => [...m, { role: "user", content: question }]);
    try {
      const r = await askQuestion(sessionId, question);
      setMessages((m) => [...m, { role: "assistant", content: r.answer, sources: r.sources }]);
      refreshChats();
    } catch (err) {
      setError(err.message);
      setInput(question);
      setMessages((m) => m.slice(0, -1));
    } finally {
      setBusy(false);
    }
  }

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

    const target = sessionId;  // files belong to the chat they were added in
    for (const [index, file] of files.entries()) {
      if (!isAllowed(file.name)) continue;
      update(index, "working", "Indexing…");
      try {
        let r;
        try {
          r = await uploadFile(file, target);
        } catch (err) {
          if (err.status !== 409 || !window.confirm(`${err.message} Replace it?`)) throw err;
          r = await uploadFile(file, target, true);
        }
        update(index, "done", r.reused
          ? `Already indexed as ${r.filename}, attached`
          : `${r.chunks} chunks, ${r.figures} figures`);
      } catch (err) {
        update(index, "failed", err.message);
      }
    }
    await refreshDocuments();
    refreshChats();
    if (currentRef.current === target) {
      await loadScope(target).then(setScope).catch(() => {});
    }
    setUploading(false);
  }

  useEffect(() => {
    uploadRef.current = uploadFiles;
  });

  useEffect(() => {
    let depth = 0;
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
      e.preventDefault();
      depth = 0;
      setDragging(false);
      uploadRef.current([...e.dataTransfer.files]);
    };
    const events = { dragenter: enter, dragover: over, dragleave: leave, drop };
    Object.entries(events).forEach(([name, fn]) => window.addEventListener(name, fn));
    return () =>
      Object.entries(events).forEach(([name, fn]) => window.removeEventListener(name, fn));
  }, []);

  const composer = (
    <form className="composer glass" onSubmit={(e) => { e.preventDefault(); ask(input.trim()); }}>
      {(scope.use_all || scope.documents.length > 0) && (
        <div className="attached">
          {scope.use_all ? (
            <span className="tag">All documents
              <button type="button" aria-label="Stop using all documents"
                onClick={() => updateScope({ ...scope, use_all: false })}>✕</button>
            </span>
          ) : scope.documents.map((name) => (
            <span key={name} className="tag" title={name}>
              <b>{name}</b>
              <button type="button" aria-label={`Remove ${name}`}
                onClick={() => toggleDocument(name)}>✕</button>
            </span>
          ))}
        </div>
      )}
      <textarea
        value={input}
        rows={1}
        maxLength={2000}
        placeholder="Ask about your documents…"
        aria-label="Question"
        onChange={(e) => setInput(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault();
            ask(input.trim());
          }
        }}
      />
      <div className="row">
        <button type="button" className="icon" disabled={uploading}
          onClick={() => fileRef.current.click()} aria-label="Upload files">＋</button>
        <select value="" aria-label="Add existing document"
          onChange={(e) => {
            const value = e.target.value;
            if (value === "*") updateScope({ ...scope, use_all: true });
            else if (value) toggleDocument(value);
          }}>
          <option value="">Add existing…</option>
          {!scope.use_all && <option value="*">All documents</option>}
          {documents.filter((d) => !scope.documents.includes(d.name)).map((d) => (
            <option key={d.name} value={d.name}>{d.name}</option>
          ))}
        </select>
        <button className="send" disabled={busy || uploading || !input.trim()} aria-label="Send">↑</button>
      </div>
    </form>
  );

  const empty = !messages.length && !busy;

  return (
    <div className="layout">
      {sidebar && (
        <nav className="sidebar glass">
          <header>
            <span className="brand"><i /> DocLens</span>
            <button className="icon" onClick={() => setSidebar(false)} aria-label="Hide sidebar">⟨</button>
          </header>
          <button className="new" onClick={startChat} disabled={busy}>＋ New chat</button>

          <div className="scroll">
            <h2>Chats</h2>
            {!chats.length && <p className="hint">No saved chats yet.</p>}
            {chats.map((c) => (
              <div key={c.session_id} className={`item ${c.session_id === sessionId ? "active" : ""}`}>
                <button className="label" onClick={() => openChat(c.session_id)} disabled={busy}>
                  {c.title}
                </button>
                <button className="icon tool" onClick={() => handleRename(c)} aria-label="Rename chat">✎</button>
                <button className="icon tool" onClick={() => handleDelete(c)} disabled={busy}
                  aria-label="Delete chat">✕</button>
              </div>
            ))}

            <h2>Documents</h2>
            {!documents.length && <p className="hint">Drop a file to begin.</p>}
            {documents.map((d) => (
              <div key={d.name}
                className={`item ${scope.documents.includes(d.name) ? "active" : ""}`}>
                <button className="label" title={`Attach or remove ${d.name}`}
                  onClick={() => toggleDocument(d.name)}>
                  {d.name}
                </button>
                <button className="icon tool" onClick={() => handleDeleteDocument(d)}
                  disabled={busy || uploading} aria-label="Delete document">✕</button>
              </div>
            ))}
          </div>
        </nav>
      )}

      <main className={empty ? "empty" : ""}>
        {!sidebar && (
          <button className="icon menu glass" onClick={() => setSidebar(true)} aria-label="Show sidebar">☰</button>
        )}

        {empty ? (
          <div className="welcome">
            <h1>What would you like to know?</h1>
            <p>Drop a file anywhere, then ask. Answers cite their sources.</p>
          </div>
        ) : (
          <section className="thread">
            <div className="column">
              {messages.map((m, i) => (
                <div key={i} className={`message ${m.role}`}>
                  {m.role === "user"
                    ? <div className="text">{m.content}</div>
                    : <Answer message={m} onCite={(sources, active) => setPanel({ sources, active })} />}
                </div>
              ))}
              {busy && <div className="thinking"><i /> Reading your documents…</div>}
              <div ref={endRef} />
            </div>
          </section>
        )}

        <div className="column dock">
          {error && <div className="notice error" role="alert">{error}</div>}
          {composer}
          {empty && !scope.use_all && scope.documents.length === 1 && (
            <div className="suggestions">
              {SUGGESTIONS.map((s) => (
                <button key={s} className="chip" onClick={() => ask(s)}>{s}</button>
              ))}
            </div>
          )}
        </div>
      </main>

      {panel && <SourcePanel panel={panel} onClose={() => setPanel(null)} />}

      {uploads.length > 0 && (
        <div className="toast glass" aria-live="polite">
          {uploads.map((u, i) => (
            <div key={i} className={u.state}>
              <span>{u.name}</span>
              <small>{u.detail}</small>
            </div>
          ))}
          {!uploading && <button className="chip" onClick={() => setUploads([])}>Dismiss</button>}
        </div>
      )}

      {dragging && (
        <div className="overlay">
          <div className="glass">
            <strong>Drop to upload</strong>
            <span>PDF, DOCX, PPTX, PNG or JPG</span>
          </div>
        </div>
      )}

      <input ref={fileRef} type="file" multiple hidden accept={ALLOWED.join(",")}
        onChange={(e) => {
          const files = [...e.target.files];
          e.target.value = "";
          uploadFiles(files);
        }} />
    </div>
  );
}