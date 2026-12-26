import sys
from types import ModuleType

# Stand-ins, so tests need no API key, Ollama or vector database
gemini = ModuleType("langchain_google_genai")
gemini.ChatGoogleGenerativeAI = lambda **kwargs: None
sys.modules["langchain_google_genai"] = gemini

store = ModuleType("app.store")
store.search = store.get_document = store.list_documents = lambda *a, **k: []
sys.modules["app.store"] = store