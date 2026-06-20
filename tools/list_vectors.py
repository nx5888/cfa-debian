import sys, os
import argparse

# ═══ CFA 依赖自举 ═══
if os.path.exists(os.path.join(os.path.dirname(__file__), '..', 'deps_tools', '_bootstrap.py')):
    exec(open(os.path.join(os.path.dirname(__file__), '..', 'deps_tools', '_bootstrap.py'), encoding='utf-8').read())
# ═══════════════════════════════════════════════

from cnx_chroma import get_client, get_or_create_collection

parser = argparse.ArgumentParser(description='列出向量库内容')
parser.add_argument('--source', '-s', default='', help='源过滤关键词（如 repo_wiki, MEMORY）')
parser.add_argument('--limit', '-n', type=int, default=0, help='限制数量，0=全部')
parser.add_argument('--output', '-o', default='', help='输出到文件')
args = parser.parse_args()

client = get_client()
collection = get_or_create_collection(client)

results = collection.get(include=["metadatas", "documents"])

lines = []
total = 0
filtered = 0

for meta, doc in zip(results["metadatas"], results["documents"]):
    total += 1

    # 源过滤
    source = meta.get("source", "")
    if args.source and args.source.lower() not in source.lower():
        continue

    filtered += 1
    title = meta.get("title", "")[:60]
    section = meta.get("section", "")[:40]
    doc_preview = doc[:300].replace("\n", " ") if doc else ""

    lines.append(f"\n### {title}")
    lines.append(f"**来源**: {source} | **章节**: {section}")
    lines.append(f"**摘要**: {doc_preview}...")

    if args.limit and filtered >= args.limit:
        break

output = f"# 向量库内容 ({filtered}/{total} 条)"
if args.source:
    output += f" - 过滤: {args.source}"
output += "\n" + "\n".join(lines)

if args.output:
    with open(args.output, 'w', encoding='utf-8') as f:
        f.write(output)
    print(f"已保存到: {args.output}")
else:
    print(output)