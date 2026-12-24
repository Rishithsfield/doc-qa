import time
from app import config
from langchain_google_genai import ChatGoogleGenerativeAI

tests = [
    (config.GEMINI_MODEL, "low"),
    ("gemini-3.5-flash-lite", "minimal"),
]

for model, level in tests:
    llm = ChatGoogleGenerativeAI(model=model, thinking_level=level)
    for run in range(1, 4):
        start = time.perf_counter()
        try:
            llm.invoke("Explain what an inverter does in two sentences.")
            print(f"{model} ({level}) run {run}: {time.perf_counter() - start:.1f}s")
        except Exception as error:
            print(f"{model} ({level}) failed: {error}")
            break