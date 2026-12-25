import threading
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import config
from app.describe import describe_figures
from app.ingest import parse_pdf
from app.memory import get_history
from app.rag import chat
from app.store import add_document

app = FastAPI(title="Multimodal Document Q&A")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/figures", StaticFiles(directory=config.FIGURE_DIR), name="figures")

ingest_lock = threading.Lock()  # index one PDF at a time


class ChatRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=100)
    question: str = Field(min_length=1, max_length=2000)


def add_image_urls(sources):
    # send the browser a URL, not a path on your laptop
    cleaned = []
    for source in sources:
        item = dict(source)
        path = item.pop("image_path", "")
        item["image_url"] = f"/figures/{quote(Path(path).name)}" if path else None
        cleaned.append(item)
    return cleaned


@app.post("/documents")
def upload_document(file: UploadFile = File(...)):
    name = Path(file.filename or "").name
    if not name.lower().endswith(".pdf"):
        raise HTTPException(400, "Please upload a PDF file.")

    path = config.UPLOAD_DIR / name
    path.write_bytes(file.file.read())

    with ingest_lock:
        try:
            chunks, figures = parse_pdf(path)
            described = describe_figures(figures, chunks)
            stored = add_document(name, chunks + described)
        except Exception as error:
            print("Indexing failed:", error)
            raise HTTPException(500, "Could not index this PDF.")

    if not stored:
        raise HTTPException(422, "No readable content found in this PDF.")
    return {"filename": name, "chunks": len(chunks), "figures": len(described)}


@app.post("/chat")
def ask(request: ChatRequest):
    try:
        result = chat(request.session_id, request.question.strip())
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

@app.get("/")
def home():
    return {"status": "running", "docs": "/docs"}