import sys
import time

from app.ingest import parse_pdf

start = time.perf_counter()
chunks, figures = parse_pdf(sys.argv[1])

print(f"Chunks: {len(chunks)}, figures: {len(figures)}")
print(f"Time: {time.perf_counter() - start:.1f}s")

for number, chunk in enumerate(chunks, start=1):
    print(f"\n--- chunk {number}, page {chunk['page']} ({chunk['type']}) ---")
    print(chunk["text"])