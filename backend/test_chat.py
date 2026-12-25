import sys
import uuid

from app.rag import chat

session_id = sys.argv[1] if len(sys.argv) > 1 else str(uuid.uuid4())
print("Session:", session_id)

while True:
    question = input("\nYou (or 'exit'): ").strip()
    if question.lower() == "exit":
        break
    if not question:
        continue
    result = chat(session_id, question)
    print("Searched for:", result["standalone_question"])
    print("Answer:", result["answer"])