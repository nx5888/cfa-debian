# encoding: utf-8
"""诊断3：绕过 Normalize，直接检查 Pooling 输出是否已有 NaN"""
import sys
sys.path.insert(0, r'D:\workspace\_memory\deps_tools\_site')
sys.stdout = open(1, 'w', encoding='utf-8', closefd=False)

from sentence_transformers import SentenceTransformer, models
import torch, re, math

# 手动构建模型：只加载 Transformer + Pooling，不加 Normalize
transformer = models.Transformer(
    r'D:\workspace\_memory\deps_tools\models\bge-small-zh-v1.5',
    max_seq_length=512
)
pooling = models.Pooling(
    transformer.get_word_embedding_dimension(),
    pooling_mode_cls_token=True,
    pooling_mode_mean_tokens=False,
    pooling_mode_max_tokens=False
)

model = SentenceTransformer(modules=[transformer, pooling])

# 读取 MEMORY 条目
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

# 对前 20 条测试：跳过 Normalize
for idx in range(min(20, len(entries))):
    tokens = model.tokenize([entries[idx]])
    out = model.forward(tokens)
    emb = out['sentence_embedding'].detach().numpy()[0]
    has_nan = any(math.isnan(float(v)) for v in emb)
    norm = float(torch.norm(out['sentence_embedding']).item())
    print(f'  {"NaN" if has_nan else "OK"}: 条目{idx+1} (raw norm={norm:.6f}, chars={len(entries[idx])})')
    if idx == 0 and not has_nan:
        print(f'    前5值: {[float(emb[i]) for i in range(5)]}')
