# encoding: utf-8
"""修复 BGE 模型词汇表 NaN 权重（用均值替换而非 0）"""
import sys, os
sys.path.insert(0, r'D:\workspace\_memory\deps_tools\_site')
sys.stdout = open(1, 'w', encoding='utf-8', closefd=False)

import torch
from safetensors.torch import load_file, save_file
import numpy as np

model_dir = r'D:\workspace\_memory\deps_tools\models\bge-small-zh-v1.5'
st_file = os.path.join(model_dir, 'model.safetensors')

# 先从备份恢复（如果存在）
backup = os.path.join(model_dir, 'model.safetensors.nan_backup')
if os.path.exists(backup) and not os.path.samefile(backup, st_file):
    print(f'从备份恢复原始文件')
    os.replace(st_file, st_file + '.tmp_zero_fixed')
    os.rename(backup, st_file)

print(f'加载模型: {st_file}')
weights = load_file(st_file)

target_key = 'embeddings.word_embeddings.weight'
tensor = weights[target_key]
print(f'词汇表嵌入: {tensor.shape}')
print(f'NaN 数量: {torch.isnan(tensor).sum().item()} / {tensor.numel()}')

# 找出 NaN 行
nan_mask = torch.isnan(tensor)
nan_rows = nan_mask.any(dim=1)
nan_token_ids = torch.where(nan_rows)[0]
print(f'NaN token IDs 数量: {len(nan_token_ids)}')

# 计算非 NaN 行的均值
valid_mask = ~nan_rows
valid_tokens = tensor[valid_mask]
mean_emb = valid_tokens.mean(dim=0)
std_emb = valid_tokens.std(dim=0)
print(f'有效嵌入均值: mean={mean_emb.mean().item():.6f}, std={std_emb.mean().item():.6f}')
print(f'均值向量统计: shape={mean_emb.shape}, min={mean_emb.min().item():.6f}, max={mean_emb.max().item():.6f}')

# 用均值替换 NaN 行，并添加小随机噪声
for tid in nan_token_ids:
    noise = torch.randn(512) * std_emb * 0.05  # 5% 随机噪声
    tensor[tid] = mean_emb + noise

# 验证修复后
print(f'\n修复后 NaN: {torch.isnan(tensor).sum().item()}')
print(f'修复后 Inf: {torch.isinf(tensor).sum().item()}')
print(f'修复后 token 1550 前5值: {tensor[1550, :5].tolist()}')

# 备份原始文件（如果还没有备份）
if not os.path.exists(backup):
    os.rename(st_file, backup)
    print(f'备份原文件 → {backup}')

# 保存修复后文件
save_file(weights, st_file)
print(f'修复模型已保存: {st_file}')
