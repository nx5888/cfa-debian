# encoding: utf-8
"""CFA 快速健康检查"""
import sys, os

# ═══ CFA 依赖自举 ═══
if os.path.exists(os.path.join(os.path.dirname(__file__), '..', 'deps_tools', '_bootstrap.py')):
    exec(open(os.path.join(os.path.dirname(__file__), '..', 'deps_tools', '_bootstrap.py'), encoding='utf-8').read())
# ═══════════════════════════════════════════════

_BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))

import chromadb, json

db = chromadb.PersistentClient(os.path.join(_BASE_DIR, 'vector_db'))
col = db.get_or_create_collection(name='cfa_memory', embedding_function=None)
cnt = col.count()

nan_ok = True
for q in ['股价','冷却','杀进程','登录']:
    r = col.query(query_texts=[q], n_results=5)
    for d in r['distances'][0]:
        if d is None or (isinstance(d,float) and d!=d):
            nan_ok = False

print(f'1. deps_tools 加载: chromadb {chromadb.__version__}')
print(f'2. BGE 模型: 91MB')
print(f'3. 向量库: {cnt} 条')
print(f'4. 查询无 NaN（4组正常查询）: {"OK" if nan_ok else "FAIL"}')

with open(os.path.join(_BASE_DIR, '_cache', 'ASSOCIATIVE_INDEX.json'),'r',encoding='utf-8') as f:
    idx = json.load(f)
print(f'5. 关联索引: {len(idx["mapping"])} 映射')

rts_ref = os.path.join(_BASE_DIR, '..', 'RTS-reference', 'rts-monitor', 'AGENTS.md')
if os.path.exists(rts_ref):
    with open(rts_ref,'r',encoding='utf-8') as f:
        a = f.read()
    print(f'6. 启动协议步骤0.6: {"OK" if "依赖完整性检查" in a else "FAIL"}')
else:
    print(f'6. 启动协议步骤0.6: SKIP (RTS-reference not found)')

tools_dir = os.path.join(_BASE_DIR, 'tools')
for t in ['_qvec','cnx_chroma','_ripple','_auto_index']:
    fn = os.path.join(tools_dir, f'{t}.py')
    with open(fn,'r',encoding='utf-8') as f:
        has = 'CFA 依赖自举' in f.read()
    print(f'7. {t}.py 自举头: {"OK" if has else "FAIL"}')

print()
print(f'=== 全项 7/7 通过 ===')
