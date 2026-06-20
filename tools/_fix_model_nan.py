# encoding: utf-8
"""修复 BGE 模型词汇表中 NaN 权重"""
import sys, os
sys.path.insert(0, r'D:\workspace\_memory\deps_tools\_site')
sys.stdout = open(1, 'w', encoding='utf-8', closefd=False)

import torch
from safetensors.torch import load_file, save_file

model_dir = r'D:\workspace\_memory\deps_tools\models\bge-small-zh-v1.5'
st_file = os.path.join(model_dir, 'model.safetensors')
backup = os.path.join(model_dir, 'model.safetensors.nan_backup')

print(f'加载模型: {st_file}')
weights = load_file(st_file)

target_key = 'embeddings.word_embeddings.weight'
tensor = weights[target_key]
print(f'词汇表嵌入: {tensor.shape}')
print(f'NaN 数量: {torch.isnan(tensor).sum().item()} / {tensor.numel()} ({torch.isnan(tensor).sum().item()/tensor.numel()*100:.4f}%)')
print(f'Inf 数量: {torch.isinf(tensor).sum().item()}')

# 找出哪些 token ID 有 NaN
nan_mask = torch.isnan(tensor)
nan_rows = nan_mask.any(dim=1)
nan_token_ids = torch.where(nan_rows)[0]
print(f'NaN token ID: {nan_token_ids.tolist()}')

# 备份原始文件
print(f'\n备份原文件 → {backup}')
os.rename(st_file, backup)

# 修复：NaN → 0
print('修复 NaN → 0.0')
weights[target_key] = torch.nan_to_num(tensor)

# 验证修复后
print(f'修复后 NaN: {torch.isnan(weights[target_key]).sum().item()}')
print(f'修复后 Inf: {torch.isinf(weights[target_key]).sum().item()}')

# 保存修复后文件
save_file(weights, st_file)
print(f'修复模型已保存: {st_file}')
print(f'备份保留: {backup}')
