import hashlib
import json
import re
from pathlib import Path

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_ollama import OllamaEmbeddings
from rank_bm25 import BM25Okapi

from app import config

STOPWORDS = {"a", "an", "and", "are", "did", "do", "does", "in", "is", "it",
             "of", "on", "the", "to", "was", "were", "what", "when", "where",
             "which", "who"}


class NomicEmbeddings(OllamaEmbeddings):
    # nomic-embed-text expects these prefixes
    def embed_documents(self, texts):
        return super().embed_documents([f"search_document: {t}" for t in texts])

    def embed_query(self, text):
        return super().embed_documents([f"search_query: {text}"])[0]


db = Chroma(
    collection_name="documents",
    embedding_function=NomicEmbeddings(model=config.EMBED_MODEL),
    persist_directory=str(config.CHROMA_DIR),
    collection_metadata={"hnsw:space": "cosine"},
)


def add_document(filename, items):
    if not items:
        return 0
    old = db.get(where={"filename": filename})["ids"]
    if old:
        db.delete(ids=old)  # prevents duplicates on re-indexing
    db.add_texts(
        texts=[i["text"] for i in items],
        metadatas=[{
            "filename": filename,
            "page": i["page"],
            "type": i["type"],
            "image_path": i.get("image_path", ""),
        } for i in items],
        ids=[f"{filename}-{n}" for n in range(len(items))],
    )
    return len(items)


def image_paths(filename):
    data = db.get(where={"filename": filename})
    return {m["image_path"] for m in data["metadatas"] if m.get("image_path")}


def remove_images(paths):
    saved = {}
    if config.DESCRIPTIONS_FILE.exists():
        saved = json.loads(config.DESCRIPTIONS_FILE.read_text(encoding="utf-8"))
    for path in map(Path, paths):
        if path.exists():
            saved.pop(hashlib.sha256(path.read_bytes()).hexdigest(), None)
            path.unlink()
    if config.DESCRIPTIONS_FILE.exists():
        config.DESCRIPTIONS_FILE.write_text(json.dumps(saved, indent=2), encoding="utf-8")


def delete_document(filename):
    images = image_paths(filename)
    ids = db.get(where={"filename": filename})["ids"]
    if ids:
        db.delete(ids=ids)
    remove_images(images)
    (config.UPLOAD_DIR / filename).unlink(missing_ok=True)


def tokenize(text):
    words = re.findall(r"\w+(?:\.\d+)?", text.lower())
    return [w for w in words if w not in STOPWORDS]


def keyword_search(question, k, where=None):
    data = db.get(where=where)
    if not data["ids"]:
        return []
    bm25 = BM25Okapi([tokenize(t) for t in data["documents"]])
    scores = bm25.get_scores(tokenize(question))
    best = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:k]
    return [
        Document(page_content=data["documents"][i], metadata=data["metadatas"][i])
        for i in best if scores[i] > 0
    ]


def search(question, k=10, filenames=None):
    # filenames=None searches every document
    where = {"filename": {"$in": filenames}} if filenames else None
    vector_docs = db.similarity_search(question, k=20, filter=where)
    keyword_docs = keyword_search(question, 20, where)

    scores, docs = {}, {}
    for results in (vector_docs, keyword_docs):
        for rank, doc in enumerate(results, start=1):
            key = (doc.metadata["filename"], doc.page_content)
            docs[key] = doc
            scores[key] = scores.get(key, 0) + 1 / (60 + rank)  # rank fusion

    best = sorted(scores, key=scores.get, reverse=True)[:k]
    return [(docs[key], scores[key]) for key in best]


def list_documents():
    return sorted({m["filename"] for m in db.get()["metadatas"]})


def get_document(filename):
    # every item of one document, in page order
    data = db.get(where={"filename": filename})
    rows = sorted(
        zip(data["ids"], data["documents"], data["metadatas"]),
        key=lambda r: (r[2]["page"], int(r[0].rsplit("-", 1)[1])),
    )
    return [Document(page_content=t, metadata=m) for _, t, m in rows]