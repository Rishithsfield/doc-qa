import sys
import time

from app.rag import answer

start = time.perf_counter()
result = answer(sys.argv[1])

print(result["answer"])
print(f"\nTime: {time.perf_counter() - start:.1f}s")
for s in result["sources"]:
    print(f"[{s['id']}] {s['filename']}, page {s['page']} ({s['type']})")