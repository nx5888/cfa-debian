# encoding: utf-8
"""诊断2：BGE NaN 根因 — 是否 normalize_embeddings=True 导致零向量除以零？"""
import sys
sys.path.insert(0, r'D:\workspace\_memory\deps_tools\_site')
sys.stdout = open(1, 'w', encoding='utf-8', closefd=False)

from sentence_transformers import SentenceTransformer
import numpy as np, re, math

model = SentenceTransformer(
    r'D:\workspace\_memory\deps_tools\models\bge-small-zh-v1.5',
    device='cpu'
)

# 读取第一条 MEMORY 条目
content = open(r'D:\workspace\_memory\MEMORY.md', 'r', encoding='utf-8').read()
lines = content.split('\n')
entries = []
current_title = ''
current_body = []
for line in lines:
    s = line.strip()
    match = re.match(r'^###\s+(\d+)\.\s+(.*)', s)
    if match:
        if current_title:
            entries.append(f"{current_title}\n" + '\n'.join(current_body).strip())
        current_title = match.group(2).strip()
        current_body = []
    elif current_title and not (s.startswith('### ') or s.startswith('## ') or s.startswith('---')):
        current_body.append(line)
if current_title:
    entries.append(f"{current_title}\n" + '\n'.join(current_body).strip())

# 测试第一条有效和第一条NaN
for idx, label in [(0, '有效(条目1)'), (1, 'NaN(条目2)')]:
    if idx < len(entries):
        doc = entries[idx] if idx < 100 else entries[idx][:200]
        # 不加 normalization
        emb_raw = model.encode(entries[idx], normalize_embeddings=False)
        has_nan_raw = any(math.isnan(float(v)) for v in emb_raw)
        max_v = float(np.max(np.abs(emb_raw)))
        min_v = float(np.min(emb_raw))
        nnz = sum(1 for v in emb_raw if float(v) != 0)
        
        # 加 normalization
        emb_norm = model.encode(entries[idx], normalize_embeddings=True)
        has_nan_norm = any(math.isnan(float(v)) for v in emb_norm)
        
        print(f'{label} (chars={len(entries[idx])}):')
        print(f'  原始: NaN={has_nan_raw}, max={max_v:.6f}, min={min_v:.6f}, nnz={nnz}/{len(emb_raw)}')
        print(f'  L2范数: {float(np.linalg.norm(emb_raw)):.6f}')
        print(f'  归一化后: NaN={has_nan_norm}')
        print()

# 测试短文本
for text, label in [
    ('test', '纯英文'),
    ('你好', '简短中文'),
    ('BGE 模型', '模型名称'),
    ('', '空字符串'),
]:
    e = model.encode(text, normalize_embeddings=False)
    n = model.encode(text, normalize_embeddings=True)
    norm = float(np.linalg.norm(e))
    has_nan_raw = any(math.isnan(float(v)) for v in e)
    has_nan_norm = any(math.isnan(float(v)) for v in n)
    print(f'"{label}": raw_nan={has_nan_raw}, norm={norm:.6f}, norm_nan={has_nan_norm}')
