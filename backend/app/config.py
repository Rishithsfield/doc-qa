import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

GEMINI_MODEL = os.getenv("GEMINI_MODEL")
EMBED_MODEL = os.getenv("EMBED_MODEL")
MONGO_URI = os.getenv("MONGO_URI")

UPLOAD_DIR = BASE_DIR / "data" / "uploads"
FIGURE_DIR = BASE_DIR / "data" / "figures"
CHROMA_DIR = BASE_DIR / "data" / "chroma"

THINKING_LEVEL = os.getenv("THINKING_LEVEL", "low")
COLUMN_MODE = os.getenv("COLUMN_MODE", "auto")  # "off" disables reordering
DESCRIPTIONS_FILE = BASE_DIR / "data" / "descriptions.json"

for folder in (UPLOAD_DIR, FIGURE_DIR, CHROMA_DIR):
    folder.mkdir(parents=True, exist_ok=True)
