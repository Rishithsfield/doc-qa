import threading
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import config
from app.describe import describe_figures
from app.ingest import SUPPORTED_TYPES, parse_document
from app.memory import delete_chat, get_history, list_chats, rename_chat
from app.rag import chat
from app.store import add_document, list_documents

app = FastAPI(title="Multimodal Document Q&A")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/figures", StaticFiles(directory=config.FIGURE_DIR), name="figures")

ingest_lock = threading.Lock()  # index one file at a time


class ChatRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=100)
    question: str = Field(min_length=1, max_length=2000)
    filename: str | None = None


def add_image_urls(sources):
    # send the browser a URL, not a path on your laptop
    cleaned = []
    for source in sources:
        item = dict(source)
        path = item.pop("image_path", "")
        item["image_url"] = f"/figures/{quote(Path(path).name)}" if path else None
        cleaned.append(item)
    return cleaned


@app.get("/")
def home():
    return {"status": "running", "docs": "/docs"}


@app.get("/documents")
def documents():
    return list_documents()


@app.post("/documents")
def upload_document(file: UploadFile = File(...)):
    name = Path(file.filename or "").name
    if Path(name).suffix.lower() not in SUPPORTED_TYPES:
        raise HTTPException(400, "Upload a PDF, DOCX, PPTX, PNG or JPG file.")

    path = config.UPLOAD_DIR / name
    path.write_bytes(file.file.read())

    with ingest_lock:
        try:
            chunks, figures = parse_document(path)
            described = describe_figures(figures, chunks)
            stored = add_document(name, chunks + described)
        except Exception as error:
            print("Indexing failed:", error)
            raise HTTPException(500, "Could not index this file.")

    if not stored:
        raise HTTPException(422, "No readable content found in this file.")
    return {"filename": name, "chunks": len(chunks), "figures": len(described)}


@app.post("/chat")
def ask(request: ChatRequest):
    try:
        result = chat(request.session_id, request.question.strip(), request.filename)
    except Exception as error:
        print("Chat failed:", error)
        raise HTTPException(502, "Could not get an answer. Please try again.")
    result["sources"] = add_image_urls(result["sources"])
    return result


@app.get("/chat/{session_id}")
def history(session_id: str):
    messages = get_history(session_id)
    for message in messages:
        message["sources"] = add_image_urls(message.get("sources", []))
    return messages

class RenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=100)


@app.get("/chats")
def chats():
    return list_chats()


@app.patch("/chats/{session_id}")
def rename(session_id: str, request: RenameRequest):
    rename_chat(session_id, request.title.strip())
    return {"ok": True}


@app.delete("/chats/{session_id}")
def remove(session_id: str):
    delete_chat(session_id)
    return {"ok": True}