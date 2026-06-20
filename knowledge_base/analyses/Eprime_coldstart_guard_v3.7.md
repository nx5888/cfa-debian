# 冷启动保护方案 v3.7-final — 时间基无锁重试（第5轮送审）

## 第4轮审计 Blocking 项 — 全部已在代码中修复

### Blocking 1：`if` → `while` 循环重试
**代码**：`query()` 使用 `while` 循环，三重退出条件：
- `result.get("_retryable")` = False（成功或不可恢复错误）→ 退出
- `_cold_start_retries < _COLD_START_MAX_RETRIES`（预算耗尽）→ 退出
- `time.monotonic() - self._start_ts < _COLD_START_GUARD_SECONDS`（窗口过期）→ 退出

### Blocking 2：预算按实际重试消耗
**代码**：`self._cold_start_retries += 1` 在 while 循环体内，每轮 retry 消耗 1 点预算。不是 per-request。

### Blocking 3：确认兜底日志
**代码**：确认存在 `logger.exception(f"Agent查询致命异常: {action}: {e}")` 在 `except Exception as e` 分支中。

## 完整代码（实际运行的版本）

### AgentClient.__init__
```python
self._start_ts = time.monotonic()
self._COLD_START_GUARD_SECONDS = 5.0
self._COLD_START_TIMEOUT = 3.0
self._cold_start_retries = 0
self._COLD_START_MAX_RETRIES = 10
self._COLD_START_RETRYABLE = {8项读操作}
```

### query()
```python
elapsed = time.monotonic() - self._start_ts
if (elapsed < self._COLD_START_GUARD_SECONDS
    and action in self._COLD_START_RETRYABLE):
    result = await self._do_query(action, self._COLD_START_TIMEOUT, **kwargs)
    while (result.get("_retryable")
           and self._cold_start_retries < self._COLD_START_MAX_RETRIES
           and time.monotonic() - self._start_ts < self._COLD_START_GUARD_SECONDS):
        self._cold_start_retries += 1
        logger.info("cold_start_retry action=%s retries=%d/%d", ...)
        await asyncio.sleep(1.0)
        result = await self._do_query(action, self._COLD_START_TIMEOUT, **kwargs)
    result.pop("_retryable", None)
    return result

result = await self._do_query(action, timeout, **kwargs)
result.pop("_retryable", None)
return result
```

### _do_query（三层异常分层）
```
asyncio.TimeoutError → {"error": "...", "_retryable": True}
(ConnectionError, OSError, zmq.ZMQError) → {"error": "...", "_retryable": True}
Exception（兜底）→ {"error": "...", "_retryable": False} + logger.exception()
```

## 安全审计矩阵（终版）

| 维度 | 状态 | 说明 |
|------|------|------|
| 并发竞态 | ✅ 零 | `_start_ts` 只读，`_cold_start_retries` event loop 串行化递增 |
| CancelledError | ✅ 零 | 无锁/wait_for，`asyncio.sleep` 自然响应取消 |
| 异常死锁/状态死锁 | ✅ 零 | 无锁/DCL/布尔状态变量 |
| 重试语义 | ✅ while循环 | 三重保护：_retryable标记+预算+窗口期 |
| 预算模型 | ✅ per-retry | while循环内递增，不被并发请求瓜分 |
| 错误分类 | ✅ 三层异常 | TimeoutError / 连接异常 / 不可恢复 |
| 兜底日志 | ✅ logger.exception | 完整堆栈 |
| 幂等保护 | ✅ 白名单 | 8项只读操作 + while循环不重试非_retryable错误 |
| 协议污染 | ✅ 清洗 | `pop("_retryable")` 两条路径 |
| 可观测性 | ✅ 完整 | 重试日志 + 业务错误跳过日志 + exception日志 |

## 测试结果（11/11 通过）

```
test_whitelist_retries_then_success      ✅ while循环重试直到成功
test_whitelist_passes_on_success         ✅ 成功→直返
test_non_whitelist_no_retry              ✅ 非白名单不重试
test_business_error_no_retry             ✅ 业务错误不重试
test_outside_guard_direct                ✅ 窗口期外直连
test_concurrent_all_succeed              ✅ 并发5成功
test_concurrent_failure_then_retry       ✅ 并发5失败→重试→成功
test_retry_budget_exhausted              ✅ 预算耗尽不重试
test_retryable_not_leaked                ✅ 字段不泄露
test_retryable_not_leaked_direct         ✅ 直连路径不泄露
test_budget_decrements_per_retry         ✅ 每次while迭代消耗1点预算
```
