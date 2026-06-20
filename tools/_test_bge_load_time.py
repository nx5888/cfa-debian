#!/usr/bin/env python3
# encoding: utf-8
"""测试BGE模型加载耗时"""
import sys
import os
import time

# 设置stdout编码为UTF-8
if sys.platform == 'win32':
    sys.stdout = open(1, 'w', encoding='utf-8', closefd=False)

# 记录开始时间
start_time = time.time()

print("=== BGE模型加载耗时测试 ===")
print(f"Python版本: {sys.version}")
print(f"开始时间: {time.strftime('%H:%M:%S')}")

# Step 1: 加载bootstrap
print("\n[Step 1] 加载bootstrap...")
step1_start = time.time()
_boot = os.path.join(os.path.dirname(__file__), '..', 'deps_tools', '_bootstrap.py')
if os.path.exists(_boot):
    with open(_boot, encoding='utf-8') as f:
        exec(f.read())
step1_end = time.time()
print(f"Bootstrap加载耗时: {step1_end - step1_start:.2f}秒")

# Step 2: 导入sentence_transformers
print("\n[Step 2] 导入sentence_transformers...")
step2_start = time.time()
from sentence_transformers import SentenceTransformer
step2_end = time.time()
print(f"sentence_transformers导入耗时: {step2_end - step2_start:.2f}秒")

# Step 3: 加载BGE模型
print("\n[Step 3] 加载BGE模型...")
step3_start = time.time()
model_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'deps_tools', 'models', 'bge-small-zh-v1.5'))
print(f"模型路径: {model_path}")
print(f"模型存在: {os.path.exists(model_path)}")
print(f"model.safetensors存在: {os.path.exists(os.path.join(model_path, 'model.safetensors'))}")

model = SentenceTransformer(model_path)
step3_end = time.time()
print(f"BGE模型加载耗时: {step3_end - step3_start:.2f}秒")

# Step 4: 测试embedding
print("\n[Step 4] 测试embedding...")
step4_start = time.time()
embedding = model.encode("测试文本")
step4_end = time.time()
print(f"Embedding测试耗时: {step4_end - step4_start:.2f}秒")
print(f"Embedding维度: {len(embedding)}")
print(f"Embedding是否有NaN: {any(v != v for v in embedding)}")

# 总耗时
end_time = time.time()
total_time = end_time - start_time
print(f"\n=== 总计 ===")
print(f"总耗时: {total_time:.2f}秒")
print(f"  - Bootstrap: {step1_end - step1_start:.2f}秒")
print(f"  - 导入sentence_transformers: {step2_end - step2_start:.2f}秒")
print(f"  - 加载BGE模型: {step3_end - step3_start:.2f}秒")
print(f"  - Embedding测试: {step4_end - step4_start:.2f}秒")
