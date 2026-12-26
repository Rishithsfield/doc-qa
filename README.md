# DocLens: Multimodal Document Q&A

![CI](https://github.com/Rishithsfield/doc-qa/actions/workflows/ci.yml/badge.svg)

Ask questions about your documents, including their tables and figures, and get answers with cited sources.

![DocLens screenshot](docs/screenshot.png)

## Features
- Upload PDF, DOCX, PPTX, PNG or JPG files, by button or drag and drop
- Tables are kept as Markdown, and figures are described so they can be searched
- Hybrid search: vector similarity and BM25, merged with reciprocal rank fusion
- Follow-up questions and questions about the chat itself
- Each chat has its own documents; chats and documents can be deleted
- General knowledge, when used, is labelled separately from document content

## How it works

```mermaid
flowchart LR
  U[Upload] --> P[Docling parsing and chunking]
  P --> D[Gemini figure descriptions]
  P --> E[nomic-embed-text via Ollama]
  D --> E
  E --> C[(ChromaDB)]
  Q[Question] --> R[Follow-up rewrite]
  R --> S[Vector + BM25 search]
  C --> S
  S --> G[Gemini answer with sources]
  M[(MongoDB chat history)] --> R
  G --> M
```

## Tech stack
| Part | Tools |
|---|---|
| Frontend | React, Vite |
| Backend | FastAPI, LangChain |
| Parsing | Docling |
| Embeddings | nomic-embed-text (local, Ollama) |
| Generation and vision | Gemini API |
| Storage | ChromaDB, MongoDB |
| CI | GitHub Actions |

## Setup
Developed on Windows 11. Needs Python 3.12, Node.js 24, Docker, [Ollama](https://ollama.com) and a Gemini API key.

**1. Services**
```powershell
docker run -d --name docqa-mongo -p 127.0.0.1:27017:27017 -v docqa-mongo-data:/data/db mongo:8
ollama pull nomic-embed-text
```

**2. Backend**
```powershell
cd backend
py -3.12 -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

Create `backend/.env`:
```
GOOGLE_API_KEY=your_key
GEMINI_MODEL=gemini-3.5-flash-lite
THINKING_LEVEL=minimal
EMBED_MODEL=nomic-embed-text
MONGO_URI=mongodb://localhost:27017
```

```powershell
uvicorn app.main:app --reload --reload-dir app --port 8000
```

**3. Frontend** (in a second terminal)
```powershell
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173. The first run downloads parsing models, so it takes longer.

## Tests
```powershell
cd backend
python -m pytest tests -q
```
The tests cover request routing and fallback replies. They do not measure parsing, retrieval or answer quality.

## Privacy
Files, embeddings and chat history are stored on your machine. Retrieved text and figures are sent to the Gemini API, so avoid uploading confidential documents.

## Known limitations
- No OCR for scanned PDFs
- Column detection is rule-based and can misorder complex layouts
- Search can miss facts that share few words with the question
- Questions about the chat are detected partly by keywords
- Single user, no login; built to run locally