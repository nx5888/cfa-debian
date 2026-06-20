# RTS 6维度信息源 Playwright 兜底修复计划

## 总体原则
1. 所有修复先读备份版（E:\_memory_\）的对应文件确认代码上下文
2. 每个修复执行后必须 `py_compile` 通过
3. 每个修复执行后写 WriteIntent 审计
4. 修复顺序：P0 → P1 → P2（按风险降序）

---

## 修复 1（P0）：删除 Playwright 浏览器兜底

### 目标文件
`D:\workspace\_memory_\tools\_rts_source.py`

### 步骤
1. 读取文件，找到 `_fetch_via_browser()` 方法
2. 删除或注释整个 `_fetch_via_browser()` 方法（约 15 行）
3. 找到 `_get_browser()` 类方法，删除或注释（约 8 行）
4. 找到 `AntiCrawlSession.get()` 方法末尾的 Playwright 兜底调用
   ```python
   # 兜底：用 Playwright 浏览器引擎
   try:
       return self._fetch_via_browser(url)
   except Exception as _be:
       pass
   ```
   替换为直接 `raise ConnectionError(...)` 或直接 `return None`
5. 删除 `AntiCrawlSession` 中的 `_browser_instance`, `_playwright`, `_context_instance` 类变量
6. 检查是否还有 `from playwright.sync_api import sync_playwright` 导入，删除

### 验证方法
- `py_compile _rts_source.py` 通过
- 确认无残留的 `_fetch_via_browser` 或 `playwright` 引用

---

## 修复 2（P0）：_load_state() 加配置开关检查

### 目标文件
`D:\workspace\_memory_\tools\_rts_pangu_adapter.py`

### 步骤
1. 读取文件，找到 `_load_state()` 方法（第 76-86 行）
2. 在 `self.start()` 调用前加配置检查：
   ```python
   def _load_state(self):
       try:
           if self._state_file.exists():
               import json
               state = json.loads(self._state_file.read_text(encoding="utf-8"))
               if state.get("running") and not self._running:
                   # 检查 rts.enabled 配置开关
                   try:
                       import json as _cfg_json
                       _cfg_path = Path(__file__).parent.parent / "config" / "settings.json"
                       if _cfg_path.exists():
                           _cfg = _cfg_json.loads(_cfg_path.read_text(encoding="utf-8"))
                           if not _cfg.get("rts", {}).get("enabled", False):
                               logger.info("Pangu: rts.enabled=false, not restoring running state")
                               return
                   except Exception:
                       pass
                   logger.info("Pangu: restoring previous running state from disk")
                   self.start()
       except Exception:
           pass
   ```

### 验证方法
- `py_compile _rts_pangu_adapter.py` 通过
- 手动设置 `rts_adapter_state.json` 为 `{"running": true}`，确认 `_load_state()` 在 `rts.enabled=false` 时不启动线程

---

## 修复 3（P1）：AntiCrawlSession.get() 加硬超时

### 目标文件
`D:\workspace\_memory_\tools\_rts_source.py`

### 步骤
1. 读取文件，找到 `AntiCrawlSession.get()` 方法
2. 在方法入口加总超时：
   ```python
   def get(self, url: str, source_name: str = "http", params: dict = None) -> dict:
       deadline = time.time() + 30.0  # 总超时 30 秒
       self._consume_token()
       domains_tried = 0
       while domains_tried <= len(self._eastmoney_domains):
           if time.time() > deadline:
               raise ConnectionError(f"{source_name} total timeout (30s)")
           ...
   ```
3. 在每个重试循环内也加超时检查：
   ```python
   for attempt in range(self.cfg["backoff_attempts"]):
       if time.time() > deadline:
           raise ConnectionError(f"{source_name} total timeout (30s)")
   ```

### 验证方法
- `py_compile _rts_source.py` 通过
- 确认超时后抛出 `ConnectionError` 而非无限等待

---

## 修复 4（P1）：_call_source() 使用本地 session

### 目标文件
`D:\workspace\_memory_\tools\_rts_data_source_adapter.py`

### 步骤
1. 读取文件，找到 `_call_source()` 方法（第 158-175 行）
2. 当前代码通过 `mod.get_session()` 获取全局 session 并临时修改其配置：
   ```python
   session = mod.get_session()
   old_to = session.cfg.get('timeout_seconds')
   ...
   session.cfg['timeout_seconds'] = ...
   session.cfg['backoff_attempts'] = ...
   try:
       return fn(*args, **kwargs)
   finally:
       session.cfg['timeout_seconds'] = old_to
       session.cfg['backoff_attempts'] = old_ba
   ```
3. 改为使用本 adapter 自己的 `self.session`：
   ```python
   # 直接用本地 session 的配置，不碰全局 session
   # 通过给 _rts_source 的函数传自定义 session 参数（如果支持）
   # 或者创建独立的 session 副本
   import importlib
   mod = importlib.import_module('_rts_source')
   fn = getattr(mod, func_name, None)
   if fn is None:
       raise ValueError(f"_rts_source.{func_name} not found")
   # 用自己的 session 配置调用
   return fn(*args, **kwargs)
   ```
4. 如果 `_rts_source` 中的函数不支持自定义 session，则需要修改那些函数使其支持可选 session 参数

### 验证方法
- `py_compile _rts_data_source_adapter.py` 通过
- 确认不再调用 `mod.get_session()` 修改全局配置

---

## 修复 5（P2）：arbitrate() 加总超时

### 目标文件
`D:\workspace\_memory_\tools\_rts_arbitration.py`

### 步骤
1. 读取文件，找到 `arbitrate()` 方法（第 128 行）
2. 在方法入口记录开始时间，外层 try 前加超时检查：
   ```python
   def arbitrate(self, signal: dict, mode: str = "live") -> dict:
       _arb_start = time.time()
       _arb_timeout = 15.0  # 总超时 15 秒
       ...
       # 在每个耗时操作前检查
       if time.time() - _arb_start > _arb_timeout:
           raise TimeoutError(f"arbitration timeout ({_arb_timeout}s)")
   ```
3. 或者在 `_fetch_dimension` 中传 deadline 参数

### 验证方法
- `py_compile _rts_arbitration.py` 通过
- 模拟超时场景确认返回 MEDIUM fallback 而非阻塞

---

## 验证链

### 基础检查
1. `py_compile` 全部 5 个修改文件
2. `_code_validation` 符号检查
3. WriteIntent 审计记录 5 条（每个修复一条）

### 功能验证
4. 设置 `rts.enabled=false`，启动 GUI → 确认 RTS 线程不启动
5. 设置 `rts.enabled=true`，启动 GUI → 确认 RTS 线程运行但不调用 Playwright
6. 断网后启动 GUI → 确认 6 维度数据返回 fallback 值（不崩溃、不启动浏览器）

### 系统级验证
7. GUI 连续运行 30 分钟 → 检查渲染层正常（无白屏）
8. `netstat -ano` 检查 ZMQ 端口稳定（5555/5556/5558 持续 LISTENING）

---

## 回滚方案

如果某个修复导致功能异常：
1. 单文件回滚：从 git 恢复原始文件
   ```bash
   git checkout -- tools/_rts_source.py
   ```
2. 全量回滚：
   ```bash
   git reset --hard HEAD
   ```

注意：修复 1（删除 Playwright）不可逆——如果后续需要 Playwright 兜底功能，需要重新实现。

---

## 三问链审核意见（Qwen3.7-Max）

### 审核结论
| 维度 | 结论 | 
|------|------|
| 根因定位 | ✅ **通过** — "根因分析质量极高，逻辑严密，证据链完整" |
| 修复计划 | ⚠️ **需修改** — 见下方 7 项修改项 |
| 风险遗漏 | ⚠️ **需修改** — 见下方 7 项修改项 |

### 7 项修改项（实施前必须全部反映在修复代码中）

| # | 来源 | 问题 | 修改要求 |
|---|------|------|---------|
| ① | 修复计划 | Playwright 删除后如果返回裸 None，上游 arbitrate() 可能 KeyError | `AntiCrawlSession.get()` 失败时返回 `{"status": "unavailable", "data": null}` 结构化 Fallback，而非直接 `return None` |
| ② | 修复计划 | 修复 4（_call_source 使用本地 session）涉修改 _rts_source 函数签名，范围过大 | 改为线程局部存储（TLS/contextvars）传配置；或降级为"加锁保护全局 session 修改"，P1 先保不崩 |
| ③ | 修复计划 | 缺少业务降级语义说明 | 明确：API 不可达时→静默使用缓存/默认值+上报告警，不阻塞、不启动浏览器 |
| ④ | 验证方案 | 缺少资源泄漏压力测试 | 增加：模拟 API 间歇性超时场景下的 GDI 对象/句柄计数监控（`psutil.Process().num_handles()`），断言不单调递增 |
| ⑤ | 验证方案 | _load_state() 的状态文件可能损坏 | 增加：状态文件读取失败时重置/备份逻辑 |
| ⑥ | 风险遗漏 | RTS 后台线程与 uvicorn 同进程的设计隐患 | 标注 P3 架构债务："RTS 采集循环应拆分为独立子进程或 Worker 服务" |
| ⑦ | 风险遗漏 | 回滚基准源不明确 | 明确：D 盘工作区 git 回滚；若 git 不可用，从 E:\_memory_\ 对应文件手动拷贝恢复 |

### 审核意见原文
详细审核意见见 `knowledge_base/experiences/三问链审核结果_RTS6维度Playwright兜底分析_20260613.md`
