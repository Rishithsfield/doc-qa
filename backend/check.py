from app import config
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_ollama import OllamaEmbeddings
from pymongo import MongoClient

llm = ChatGoogleGenerativeAI(model=config.GEMINI_MODEL)
print("Gemini:", llm.invoke("Reply with OK").text)

embeddings = OllamaEmbeddings(model=config.EMBED_MODEL)
print("Embedding size:", len(embeddings.embed_query("search_query: test")))

MongoClient(config.MONGO_URI).admin.command("ping")
print("MongoDB: connected")