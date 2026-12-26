import tempfile
import threading
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import config
from app.describe import describe_figures
from app.ingest import SUPPORTED_TYPES, parse_document
from app.memory import (attach_document, count_chats_using, delete_chat,
                        detach_document, get_history, get_scope, list_chats,
                        rename_chat, set_scope)
from app.rag import chat
from app.store import (add_document, delete_document, image_paths,
                       list_documents, remove_images)

app = FastAPI(title="Multimodal Document Q&A")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/figures", StaticFiles(directory=config.FIGURE_DIR), name="figures")

ingest_lock = threading.Lock()  # one indexing or deletion at a time


class ChatRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=100)
    question: str = Field(min_length=1, max_length=2000)


class RenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=100)


class ScopeRequest(BaseModel):
    documents: list[str] = []
    use_all: bool = False


def prepare_sources(sources):
    # send the browser a URL, not a path on your laptop
    indexed = set(list_documents()) if sources else set()
    cleaned = []
    for source in sources:
        item = dict(source)
        path = item.pop("image_path", "")
        exists = path and Path(path).exists()
        item["image_url"] = f"/figures/{quote(Path(path).name)}" if exists else None
        item["deleted"] = item["filename"] not in indexed
        cleaned.append(item)
    return cleaned


def same_file(name, data):
    path = config.UPLOAD_DIR / name
    return (path.is_file() and path.stat().st_size == len(data)
            and path.read_bytes() == data)


@app.get("/")
def home():
    return {"status": "running", "docs": "/docs"}


@app.get("/documents")
def documents():
    return [{"name": n, "chats": count_chats_using(n)} for n in list_documents()]


@app.post("/documents")
def upload_document(file: UploadFile = File(...), session_id: str = Form(...),
                    replace: bool = Form(False)):
    name = Path(file.filename or "").name
    if Path(name).suffix.lower() not in SUPPORTED_TYPES:
        raise HTTPException(400, "Upload a PDF, DOCX, PPTX, PNG or JPG file.")
    data = file.file.read()

    with ingest_lock:
        indexed = list_documents()
        for existing in indexed:  # identical contents: reuse, do not re-index
            if same_file(existing, data):
                attach_document(session_id, existing)
                return {"filename": existing, "reused": True}
        if name in indexed and not replace:
            raise HTTPException(409, f"A different file named {name} already exists.")

        old_images = image_paths(name)
        with tempfile.TemporaryDirectory() as folder:
            temporary = Path(folder) / name
            temporary.write_bytes(data)
            try:
                chunks, figures = parse_document(temporary)
                described = describe_figures(figures, chunks)
                stored = add_document(name, chunks + described)
            except Exception as error:
                print("Indexing failed:", error)
                raise HTTPException(500, "Could not index this file.")
        if not stored:
            raise HTTPException(422, "No readable content found in this file.")

        (config.UPLOAD_DIR / name).write_bytes(data)
        remove_images(old_images - image_paths(name))
        attach_document(session_id, name)

    return {"filename": name, "reused": False,
            "chunks": len(chunks), "figures": len(described)}


@app.delete("/documents/{filename}")
def remove_document(filename: str):
    with ingest_lock:
        if filename not in list_documents():
            raise HTTPException(404, "Document not found.")
        delete_document(filename)
        detach_document(filename)
    return {"ok": True}


@app.post("/chat")
def ask(request: ChatRequest):
    try:
        result = chat(request.session_id, request.question.strip())
    except Exception as error:
        print("Chat failed:", error)
        raise HTTPException(502, "Could not get an answer. Please try again.")
    result["sources"] = prepare_sources(result["sources"])
    return result


@app.get("/chat/{session_id}")
def history(session_id: str):
    messages = get_history(session_id)
    for message in messages:
        message["sources"] = prepare_sources(message.get("sources", []))
    return messages


@app.get("/chats")
def all_chats():
    return list_chats()


@app.get("/chats/{session_id}/documents")
def read_scope(session_id: str):
    return get_scope(session_id)


@app.put("/chats/{session_id}/documents")
def write_scope(session_id: str, request: ScopeRequest):
    indexed = set(list_documents())
    names = [n for n in request.documents if n in indexed]
    set_scope(session_id, names, request.use_all)
    return get_scope(session_id)


@app.patch("/chats/{session_id}")
def rename(session_id: str, request: RenameRequest):
    rename_chat(session_id, request.title.strip())
    return {"ok": True}


@app.delete("/chats/{session_id}")
def remove_chat(session_id: str):
    delete_chat(session_id)
    return {"ok": True}