# 相对路径改造后首次启动验证：webbrowser打开IE崩溃 + Gate守护进程多实例

## 日期
2026-06-13

## 场景
将 E:\_memory_\（移动硬盘版 CFA）中所有 `D:\workspace\_memory_` 硬编码路径批量改为相对路径后，首次启动验证。

## 修改清单
参见 CONTEXT_HANDOFF.md 及对应修复批次。

## 启动结果

### ✅ 成功：Python 层面全线稳定
- Agent (PID 13008) 正常启动，ZMQ 端口 5555/5556/5558 全部监听
- GUI (PID 14692) 在 8899 端口监听
- 所有 Python 进程使用相对路径启动，无 ModuleNotFoundError
- **P0-P1-P2 阶段修复全部有效**：无 Playwright 拉起、无 ctx.term() 调用、无事件总线双重连接

### ❌ 问题 1：iexplore.exe 0xc000012d 崩溃

**现象**：启动后 iexplore.exe 进程崩溃，错误码 `0xc000012d`（STATUS_INVALID_IMAGE_HASH）

**根因**：
- `_gui_server.py:main()` 第 8459 行调用 `webbrowser.open(f"http://localhost:{actual_port}")`
- `webbrowser.open()` → `os.startfile()` → Edge 打开 → Edge 检测到 localhost 触发 **IE 兼容模式（IE Mode）** → 调用 iexplore.exe
- iexplore.exe 二进制文件哈希与数字签名不匹配 → STATUS_INVALID_IMAGE_HASH → 崩溃
- 注：之前同一代码能开 Edge 是因为 Edge 未触发 IE 模式（页面响应快或缓存命中），本次启动时机不同导致 IE mode 激活

**性质**：服务端代码中 `webbrowser.open()` 是设计隐患——不应假设有桌面环境

### ❌ 问题 2：Gate daemon 启动 4 个实例

**现象**：`gate_daemon.py` 同时运行 4 个进程（PID 2932、3536、6804、15488）

**根因**：
- `gate_daemon.py` 没有进程互斥机制（无 PID 文件、无命名互斥体）
- 三条路径同时触发启动：Dashboard → gate_start、GUI startup_event → `_start_gate_daemon()`、Agent 自启动
- 三者无协调，各自独立执行

**影响**：功能正常，仅 CPU/内存浪费

## 修复（P3-3 + P3-4 同步落地）

### P3-3：自动打开浏览器改为 opt-in（`--browser` 参数）

**文件**：`_gui_server.py`
- 新增 `--browser` 参数（action="store_true"，默认 False）
- `_open_browser()` 改为仅在 `args.browser` 为 True 时执行
- 启动脚本默认不传 `--browser`，不自动打开浏览器

### P3-4：Gate daemon 单例加锁（PID 文件互斥）

**文件**：`gate_daemon.py`
- 新增 `PID_FILE = CACHE_DIR / "gate_daemon.pid"`
- 新增 `ensure_single_instance()` 函数：
  1. 检测已有 PID 文件 → tasklist 查存活 → 存活则 exit(0)
  2. 当前进程写入 PID 文件
- `daemon_loop()` 入口调用 `ensure_single_instance()`
- 退出（Ctrl+C/异常）时清理 PID 文件

## 经验教训
1. 相对路径改造采用三层方案：
   - `.bat` → `%~dp0`
   - `.ps1` → `$PSScriptRoot`
   - `.py` → `os.path.dirname(os.path.abspath(__file__))`
   - 三者均能正确定位脚本所在目录，与驱动器盘符解耦
2. `_vectorize_config.json` 中的 D:\ 路径是**历史数据快照**（_cache 内容），不应修改
3. `knowledge_base/exports/` 下的导出 JSON 包含用户对话历史中的代码片段，内含 D:\ 路径——这些是**用户数据**，不应修改
4. `webbrowser.open()` 在服务端代码中是设计隐患——Edge 的 IE 兼容模式可能调用损坏的 iexplore.exe，且不应在无 GUI 环境的服务器上使用
5. Gate daemon 重复启动是渐进式问题：新增调用路径时没检查已有实例。PID 文件互斥是轻量有效方案
