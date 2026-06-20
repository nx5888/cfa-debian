# CFA v2.3 稳定版交付经验总结

> **归档时间**: 2026-06-06 06:00
> **重要性**: critical
> **标签**: 稳定版, v2.3, 经验总结, G-E7, 盘古控制台, RTS进程, 知识明细
> **摘要**: 从系统崩溃到准稳定版的全过程经验——agent.html韧性加固、G-E7知识归档闭环、RTS进程管理、前端JS隔离方法论。

---

## 一、agent.html 修复方法论

### 核心教训：括号平衡诊断三步法
1. `opens = js.count('{'); closes = js.count('}')` — 快速扫描
2. 逐函数闭合检查 —— `re.finditer(r'function\s+(\w+)', js)` 找未闭合函数
3. 精准修复 —— 根据缺失深度补 `}`

### 双重函数架构问题
agent.html 有大量重复函数定义（`loadAuth`/`loadProcess`/`loadRTSStatus` 各有2份），旧的在前、新的在后。编辑时常修复了一份、遗漏另一份。解决方案：在 `loadAll()` 添加新逻辑绕过重复函数。

### try-catch TAB隔离
`loadCurrentTab()` 加 try-catch 包裹，单TAB崩溃不影响其他。

## 二、G-E7 知识归档门控

### 从时间驱动到事件驱动
- 初版：绝对时间窗口（4h/8h）→ 太刚性
- 终版：纯事件驱动——连续未归档次数决定四级响应
- 结果导向：只看 `knowledge_base/` 盘上有没有文件 + INDEX.md 是否更新

### 四级响应
L1提醒 → L2警告 → L3限制 → L4熔断。黄灯不扣分，仅红灯扣分。

### 跨平台设计
不依赖任何AI平台API，只监控文件系统+git。盘古后端独立巡检。

## 三、RTS进程管理

- `data_server.py` 按需启动（不随开机拉起）
- `_check_subprocess_health()` 崩溃检测+自动重启
- 双份 `get_status`/`full_status` handler 都需加RTS条目

## 四、前端编辑铁律

- Edit工具空oldString会吞整个文件
- `??` 运算符老浏览器不认，用 `!= null ? :`
- 中文文件用Python脚本写，不用Edit工具
- 改完必须用视觉测试验证

## 五、告警系统

- 阈值修正：内存256MB→2048MB，备份24h→168h
- 过期告警自动清理（7天）
- 缓存100→5000条

## 六、门神自动推送

- `gate_daemon.py`：commit后自动push（静默，失败不阻塞）
- `git reset -- _cache/` 排除缓存垃圾

## 七、盘古对话上下文注入

- 12类查询关键词自动注入实时数据
- 问什么答什么，带具体数字
