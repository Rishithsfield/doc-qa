import sys
from pathlib import Path

from app.store import add_document, search

command, value = sys.argv[1], sys.argv[2]

if command == "index":
    from app.describe import describe_figures
    from app.ingest import parse_pdf

    chunks, figures = parse_pdf(value)
    items = chunks + describe_figures(figures, chunks)
    print("Stored:", add_document(Path(value).name, items))
else:
    for doc, distance in search(value):
        m = doc.metadata
        print(f"\n--- page {m['page']} ({m['type']}), score {score:.4f} ---")
        print(doc.page_content[:400])