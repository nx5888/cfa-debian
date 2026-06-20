# encoding: utf-8
"""诊断4：检查模型权重中是否已含 NaN"""
import sys
sys.path.insert(0, r'D:\workspace\_memory\deps_tools\_site')
sys.stdout = open(1, 'w', encoding='utf-8', closefd=False)

import torch, safetensors, math
from safetensors.torch import load_file

model_path = r'D:\workspace\_memory\deps_tools\models\bge-small-zh-v1.5'
st_file = f'{model_path}/model.safetensors'

weights = load_file(st_file)
print(f'模型共 {len(weights)} 个参数张量')
print(f'文件大小: {__import__("os").path.getsize(st_file)//1048576}MB')

# 检查每个张量中是否有 NaN 或 Inf
nan_tensors = []
for name, tensor in weights.items():
    if torch.isnan(tensor).any():
        nan_ratio = torch.isnan(tensor).sum().item() / tensor.numel()
        nan_tensors.append((name, tensor.shape, f'{nan_ratio*100:.2f}%'))
    elif torch.isinf(tensor).any():
        nan_tensors.append((name, tensor.shape, 'inf'))

if nan_tensors:
    print(f'\n⚠️ 发现 {len(nan_tensors)} 个含 NaN/Inf 的参数:')
    for name, shape, ratio in nan_tensors[:20]:
        print(f'  {name}: {shape} → {ratio}')
    print(f'  ...前20条显示')
else:
    print('\n✅ 所有权重正常，无 NaN/Inf')

# 检查第一个 attention 层的权重统计
for name in ['bert.encoder.layer.0.attention.self.query.weight',
             'bert.encoder.layer.0.attention.self.key.weight',
             'bert.encoder.encoder.layer.0.attention.output.dense.weight']:
    for n in weights:
        if 'layer.0.attention' in n and 'weight' in n and 'LayerNorm' not in n:
            w = weights[n]
            print(f'{n}: range=[{w.min().item():.4f}, {w.max().item():.4f}], mean={w.mean().item():.4f}, std={w.std().item():.4f}')
            break
