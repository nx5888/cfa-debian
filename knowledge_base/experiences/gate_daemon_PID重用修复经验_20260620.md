# gate_daemon PID 重用导致无限重启的修复经验

> **2026-06-20** | **涉及**: `gate_daemon.py` | **根因类型**: PID 重用竞态

---

## 问题

gate_daemon 进程启动后立即退出（code=0），cfa_agent 每 30 秒重新启动，形成无限循环。系统功能不受影响但日志噪音大。

## 根因分析

```
旧 gate_daemon (PID 98) → 写入 PID 文件 → 进程退出
                                        ↓
PID 98 被 OS 回收为 `xfwm4` 窗口管理器线程
                                        ↓
新 gate_daemon 启动 → 读 PID 文件 (98)
                   → os.kill(98, 0) ✅ (PID 98 存活)
                   → "已有实例运行" → sys.exit(0)
                                        ↓
cfa_agent 检测到退出 → restart → 无限循环
```

**根因**: `ensure_single_instance()` 仅用 `os.kill(pid, 0)` 检测 PID 存活，未验证该 PID 是否真的是 gate_daemon 进程。PID 被 OS 回收后，`os.kill(pid, 0)` 对任何进程都返回成功，导致误判。

## 修复

在 `ensure_single_instance()` 中增加 `/proc/[pid]/cmdline` 二次确认：

```python
os.kill(old_pid, 0)  # 信号0检测存活

# 二次确认：检查 cmdline 是否为 gate_daemon.py
cmdline = open(f"/proc/{old_pid}/cmdline", "rb").read()
if 'gate_daemon.py' in cmdline:
    sys.exit(0)  # 真是 gate_daemon 实例
else:
    # PID 已被回收为非 gate_daemon 进程，继续启动
```

## 验证

- 修复前：gate_daemon 启动即退出，日志 `已有 gate_daemon 运行中 (PID 98)，本实例退出`
- 修复后：**PID 114840 自 11:39 起持续运行 >7 分钟无退出**（已超原 30s 重启周期 14 倍）

## 关键教训

1. **`os.kill(pid, 0)` 不可靠**：仅检测进程存活，不检测进程身份。PID 被 OS 回收后必然误判
2. **Linux `/proc/[pid]/cmdline` 是最可靠的进程身份验证方式**：容器环境下可能受限，需 fallback
3. **PID 重用竞态是经典 bug 模式**：在守护进程、PID 文件、信号检测等场景中极易出现
4. **无限重启的日志噪音会掩盖真实告警**：gate_daemon 每 30s 的退出日志淹没关键告警

## 受影响文件

- `tools/gate_daemon.py` — `ensure_single_instance()` 函数

## 相关文档

- `knowledge_base/analyses/双脑互搏_最终结论_GUI稳定性修复_20260620.md`
