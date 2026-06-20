# encoding: utf-8
"""彻底修复 BGE 模型词汇表 NaN/Inf"""
import sys, os
sys.path.insert(0, r'D:\workspace\_memory\deps_tools\_site')
sys.stdout = open(1, 'w', encoding='utf-8', closefd=False)

import torch
from safetensors.torch import load_file, save_file

model_dir = r'D:\workspace\_memory\deps_tools\models\bge-small-zh-v1.5'
backup = os.path.join(model_dir, 'model.safetensors.nan_backup')
st_file = os.path.join(model_dir, 'model.safetensors')

# 如果有之前的零替换文件，先清理
bad_tmp = st_file + '.tmp_bad'
if os.path.exists(bad_tmp):
    os.remove(bad_tmp)

# 从备份恢复原始文件
if os.path.exists(backup):
    if os.path.exists(st_file):
        os.replace(st_file, bad_tmp)
    os.rename(backup, st_file)
    print('从备份恢复原始文件')
else:
    print('无备份，直接处理当前文件')

# 加载
print(f'加载: {st_file}')
weights = load_file(st_file)
t = weights['embeddings.word_embeddings.weight'].float()
print(f'形状: {t.shape}')
print(f'原始 NaN: {torch.isnan(t).sum().item()}, Inf: {torch.isinf(t).sum().item()}')

# 统计正常 valency：所有有限值
finite = torch.isfinite(t)
valid_rows = finite.all(dim=1)
n_valid = valid_rows.sum().item()
n_total = t.shape[0]
print(f'完全有效行（有限值）: {n_valid}/{n_total} ({n_valid/n_total*100:.1f}%)')

if n_valid == n_total:
    print('✅ 模型已完全正常，无需修复')
    os.rename(st_file, backup)
    save_file(weights, st_file)
    print(f'已保留原始文件')
    sys.exit(0)

# 只保留有效行的统计信息
valid_emb = t[valid_rows]
mean_emb = valid_emb.mean(dim=0)
std_emb = valid_emb.std(dim=0)
print(f'有效行均值: mean={mean_emb.mean().item():.6f}, var_mean={std_emb.mean().item():.6f}')

# 对每一行全面修复：NaN/Inf → 均值+噪声
for i in range(n_total):
    row = t[i]
    if not torch.isfinite(row).all():
        noise = torch.randn(512, dtype=t.dtype) * std_emb * 0.05
        weights['embeddings.word_embeddings.weight'][i] = (mean_emb + noise).to(weights['embeddings.word_embeddings.weight'].dtype)

# 最终验证
t2 = weights['embeddings.word_embeddings.weight']
norms = t2.norm(dim=1)
print(f'\n修复后:')
print(f'  NaN: {torch.isnan(t2).sum().item()}, Inf: {torch.isinf(t2).sum().item()}')
print(f'  Norm: min={norms.min().item():.4f}, max={norms.max().item():.4f}, mean={norms.mean().item():.4f}')
print(f'  Token 0 top5: {t2[0,:5].tolist()}')

# 备份原始，保存修复
os.rename(st_file, backup)
save_file(weights, st_file)
print(f'\n备份: {backup}')
print(f'修复后: {st_file}')
