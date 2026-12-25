import base64
import hashlib
import json
from pathlib import Path

from langchain_core.messages import HumanMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from app import config

llm = ChatGoogleGenerativeAI(
    model=config.GEMINI_MODEL,
    thinking_level=config.THINKING_LEVEL,
    max_retries=3,
)

PROMPT = """Describe this figure from a document so it can be found by search.
State what type of figure it is, then list its visible labels, values, error codes and connections.
Use only what you can see. Do not guess unreadable text.
If it is only a logo or decoration, reply with exactly: SKIP
Keep Greek letters and symbols exact; use the page text to tell θ from 0.
Leave out categories that are not present, such as error codes.
Include all readable text in the image, keeping its wording.

Text from the same page, for context:
{context}"""


def load_saved():
    if config.DESCRIPTIONS_FILE.exists():
        return json.loads(config.DESCRIPTIONS_FILE.read_text(encoding="utf-8"))
    return {}


def describe_one(image_bytes, context):
    data = base64.b64encode(image_bytes).decode()
    message = HumanMessage(content=[
        {"type": "text", "text": PROMPT.format(context=context)},
        {"type": "image_url", "image_url": f"data:image/png;base64,{data}"},
    ])
    return llm.invoke([message]).text.strip()


def describe_figures(figures, chunks):
    saved = load_saved()
    results = []
    for figure in figures:
        image_bytes = Path(figure["image_path"]).read_bytes()
        key = hashlib.sha256(image_bytes).hexdigest()

        if key not in saved:
            context = "\n".join(
                c["text"] for c in chunks if c["page"] == figure["page"]
            )[:1500]
            try:
                saved[key] = describe_one(image_bytes, context)
            except Exception as error:
                print(f"Could not describe {figure['image_path']}: {error}")
                continue
            config.DESCRIPTIONS_FILE.write_text(
                json.dumps(saved, indent=2), encoding="utf-8"
            )

        if saved[key] != "SKIP":
            text = f"{figure.get('caption', '')}\n{saved[key]}".strip()
            results.append({**figure, "text": text, "type": "figure"})
    return results