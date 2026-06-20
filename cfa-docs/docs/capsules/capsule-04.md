# 认知胶囊 04：感知与白名单

> **源文件**: 聊天白名单命令经验, 盘古身份证明, self_awareness.json
> **蒸馏时间**: 2026-06-01

---

## 一、感知层职责

`_perception.py` 基于 psutil 实现系统状态感知：
- 异常端口监听检测（`psutil.net_connections`）
- 进程/CPU/内存/磁盘实时采样
- 进程创建与退出监控

## 二、友军白名单三层次

### 2.1 硬编码白名单（_perception.py）
WXWork.exe, Qoder.exe, OpenCode.exe, python.exe, cfa_agent.py, gate_daemon.py, _gui_server.py

### 2.2 自动学习白名单（auto_whitelist.py）
- 陌生进程出现 → `AutoWhitelist.observe()` 记录
- 观察满 5 次 + 10 分钟内 → 自动晋升
- 晋升后写入 `observed_entities.json` + 写入 ChromaDB（`source=auto_learned`）
- 下次再遇直接放行

### 2.3 聊天命令白名单
- GUI 对话框发送 `白名单 PID` / `放行 PID` / `whitelist PID`
- 盘古解析 PID → 查进程名 → 强制晋升（5 次观察）
- 无需等自动学习，即时生效

## 三、安全规则

```
observe() 过程:
  → _parent_safe: ppid ≤ 1 不记录（非用户启动）
  → _path_safe: 禁止 system32/脚本解释器 进程
  → _has_violation: 查询 gate_violations.json 是否有此进程违规记录
  → 全部通过后计数，满 5 次晋升
```

## 四、运行时保护

| 进程 | 拦截模式 |
|------|----------|
| powershell.exe | -enc, -ep bypass, DownloadString, IEX |
| cmd.exe | certutil -urlcache, bitsadmin, mshta |
| python.exe | 需 hash 校验，禁用 ctypes/subprocess |
| node.exe | child_process.spawn/exec, eval( |
