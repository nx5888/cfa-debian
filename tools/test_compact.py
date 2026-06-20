"""测试 compact 模式"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import _qvec

results = _qvec.vector_search("memory", n_results=3)

print("\n=== 原始结果 ===")
for r in results:
    print(f"  {r.get('score'):.2f} | {r.get('id')} | {r.get('title', '')[:30]}")

print("\n=== Compact 格式 ===")
for r in results[:3]:
    sid = r.get('id', '?')
    score = r.get('score', 0)
    source = r.get('source', '?')
    title = r.get('title', '')[:30]
    snippet = r.get('content_snippet', '')[:20]
    summary = f"{title} {snippet}"[:50].strip()
    print(f"  {score:.2f} | {sid} | {source} | {summary}")