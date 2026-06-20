# 教训：BGE 主进程加载导致 VM 68GB 爆炸 — 子进程隔离修复

## 现象
- `start_gui.py` PID 12500: VM=68.83 GB, WS=292 MB
- 系统提交限制 77 GB，已用 70.9 GB，仅剩 6.2 GB
- 其他程序无法启动、Agent 崩溃、浏览器断网

## 根因
`_gui_server.py` 的 `_vectorize_all_sources_to_collection()` 在 **主进程内** 调用：
```python
from _vector_index_task import _load_embedding_fn as _load_bge
_bge_fn, _bge_dim = _load_bge()  # ← PyTorch 在主进程加载
```

`_load_bge()` 调用 `SentenceTransformer()` → PyTorch 内部 `VirtualAlloc MEM_COMMIT` 分配约 68 GB 虚拟地址空间。  
PyTorch 没有提供运行时释放 API。`VirtualFree` 对 CPU 堆是未定义行为。  
**唯一可靠的释放方式：进程退出。**

## 修复方案：子进程隔离

### 原则
- BGE/PyTorch 等重型依赖永远不在 GUI 主进程加载
- 进程退出 = 100% VM 释放（Windows 内核保证）
- 优先用 `asyncio.create_subprocess_exec`（非 subprocess.run）以避免阻塞事件循环

### 实现结构

```
_gui_server.py (_vectorize_all_sources_to_collection)
  │  asyncio.create_subprocess_exec()
  │  cwd=MEMORY_DIR, stdout=PIPE, stderr=PIPE
  │  wait_for(timeout=1800)
  ▼
_vectorize_sources_cli.py (独立进程)
  ├── CFA bootstrap
  ├── _load_embedding_fn()  ← BGE/PyTorch 在这里加载
  ├── ChromaDB 连接+写入
  ├── 日志 → stderr（父进程流式转发）
  └── 退出码：0=成功, 1=全部失败, 2=BGE错误, 3=ChromaDB错误
```

### 关键实现细节

1. **环境变量**: 子进程必须 `os.environ.setdefault("CFA_USE_BGE", "1")`（原 in-process 版本由 `start_gui.py` 设置，子进程不继承）
2. **路径推断**: 子进程用 `Path(__file__).resolve().parent.parent` 推断 MEMORY_DIR（与 `_gui_server.py` 一致）
3. **同步调用**: CLI 脚本用同步操作（无 asyncio），`bge_fn(batch_texts)` 直接调用
4. **流式日志**: 父进程用 `asyncio.create_task(_pipe_reader(proc.stderr, ...))` 实时读取 stderr
5. **超时保护**: `asyncio.wait_for(proc.wait(), timeout=1800)` + `proc.kill()` 兜底
6. **错误传播**: 子进程退出码 → 父进程 `task_info["status"]="failed"` + `raise RuntimeError`

### 错误传播协议

| 退出码 | 含义 | 父进程处理 |
|--------|------|-----------|
| 0 | 成功 | `task_info["total_docs"]="由子进程完成"` |
| 1 | 全部文档失败 | `task_info["status"]="failed"` + raise |
| 2 | BGE 加载失败 | 同上 |
| 3 | ChromaDB 错误 | 同上 |

### 涟漪影响
- **L1**: BGE 加载点 `_gui_server.py:L6233` → 已移出
- **L2**: `_bge_fn` 调用点 L6357/L6373 → 随整函数迁移到子进程，自动安全
- **L3**: _do_parallel_rebuild L6138-6141 的 cnx_chroma.py --init 子进程 → 顺序执行，无冲突

## 适用范围
- 所有 PyTorch 重型模型加载（不仅仅是 BGE）
- 所有需大量 VirtualAlloc 的操作（模型推理、大数据处理）
- Windows 平台因 COMMIT 限制更敏感

## 相关文件
- `tools/_vectorize_sources_cli.py` — 新建 CLI 入口
- `tools/_gui_server.py` L6226-6298 — 修改后的 `_vectorize_all_sources_to_collection`
- `buffer/fix_vm_bge_subprocess_diff.md` — 差异文档
