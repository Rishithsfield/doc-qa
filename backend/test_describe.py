import sys
import time

from app.describe import describe_figures
from app.ingest import parse_pdf

chunks, figures = parse_pdf(sys.argv[1])

start = time.perf_counter()
described = describe_figures(figures, chunks)
print(f"Described {len(described)} of {len(figures)} figures "
      f"in {time.perf_counter() - start:.1f}s")

for figure in described:
    print(f"\n--- page {figure['page']}: {figure['image_path']} ---")
    print(figure["text"])