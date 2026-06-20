# encoding: utf-8
"""诊断：BGE 模型对 MEMORY.md 条目的嵌入是否真的产生 NaN"""
import sys
sys.path.insert(0, r'D:\workspace\_memory\deps_tools\_site')
sys.stdout = open(1, 'w', encoding='utf-8', closefd=False)

from sentence_transformers import SentenceTransformer
import numpy as np, re, math

model = SentenceTransformer(
    r'D:\workspace\_memory\deps_tools\models\bge-small-zh-v1.5',
    device='cpu'
)

# 读取 MEMORY.md 的前几条
content = open(r'D:\workspace\_memory\MEMORY.md', 'r', encoding='utf-8').read()
lines = content.split('\n')

entries = []
current_title = ''
current_body = []
in_entry = False
entry_num = 0
for line in lines:
    s = line.strip()
    match = re.match(r'^###\s+(\d+)\.\s+(.*)', s)
    if match:
        if current_title:
            entries.append(f"{current_title}\n" + '\n'.join(current_body).strip())
        current_title = match.group(2).strip()
        current_body = []
        in_entry = True
    elif in_entry:
        if s.startswith('### ') or s.startswith('## ') or s.startswith('---'):
            in_entry = False
        else:
            current_body.append(line)

if current_title:
    entries.append(f"{current_title}\n" + '\n'.join(current_body).strip())

print(f'MEMORY.md 共 {len(entries)} 条')
nan_count = 0
valid_count = 0
for i, doc in enumerate(entries):
    emb = model.encode(doc, normalize_embeddings=True)
    has_nan = any(math.isnan(float(v)) for v in emb)
    if has_nan:
        nan_count += 1
        print(f'  NaN: 条目 {i+1} (len={len(doc)} chars)')
    else:
        valid_count += 1
        if i < 3:
            norm = float(np.linalg.norm(emb))
            print(f'  OK:  条目 {i+1} (norm={norm:.4f}, dims={sum(1 for v in emb if v!=0)})')

print(f'\n结果: {valid_count} 有效, {nan_count} NaN')

# 同样检查 BOOKMARKS
bookmarks = open(r'D:\workspace\_memory\BOOKMARKS.md', 'r', encoding='utf-8').read()
bm_entries = []
for line in bookmarks.split('\n'):
    if '|' in line and line.strip().startswith('|'):
        parts = [p.strip() for p in line.split('|') if p.strip()]
        if len(parts) >= 3 and not any(x in parts[0] for x in ['---', '书名', '']):
            bm_entries.append(' | '.join(parts))
print(f'\nBOOKMARKS.md 共 {len(bm_entries)} 条')
for i, doc in enumerate(bm_entries):
    emb = model.encode(doc, normalize_embeddings=True)
    has_nan = any(math.isnan(float(v)) for v in emb)
    print(f'  {"NaN" if has_nan else "OK"}: 书签 {i+1} (len={len(doc)})')
