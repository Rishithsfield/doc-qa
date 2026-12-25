from langchain_chroma import Chroma
from langchain_ollama import OllamaEmbeddings
import re

from langchain_core.documents import Document
from rank_bm25 import BM25Okapi
from app import config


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


def tokenize(text):
    return re.findall(r"\w+(?:\.\d+)?", text.lower())


def keyword_search(question, k):
    data = db.get()
    if not data["ids"]:
        return []
    bm25 = BM25Okapi([tokenize(t) for t in data["documents"]])
    scores = bm25.get_scores(tokenize(question))
    best = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:k]
    return [
        Document(page_content=data["documents"][i], metadata=data["metadatas"][i])
        for i in best if scores[i] > 0
    ]


def search(question, k=6):
    vector_docs = db.similarity_search(question, k=20)
    keyword_docs = keyword_search(question, 20)

    scores, docs = {}, {}
    for results in (vector_docs, keyword_docs):
        for rank, doc in enumerate(results, start=1):
            key = doc.page_content
            docs[key] = doc
            scores[key] = scores.get(key, 0) + 1 / (60 + rank)  # rank fusion

    best = sorted(scores, key=scores.get, reverse=True)[:k]
    return [(docs[key], scores[key]) for key in best]