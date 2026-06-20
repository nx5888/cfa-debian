# Context Handoff — 2026-06-18 全链路修复完成

## 会话总结
- 时长：~16 小时
- 修复：4 大领域 16 项问题
- 文件：23 个（含测试）
- 双脑互搏：12 轮
- UI-verify：6 次

## 当前系统状态
| 组件 | 状态 | 说明 |
|:-----|:------|:------|
| ZMQ | ✅ async + Lock 单飞 | `_ensure_zmq` 异步化，不阻塞事件循环 |
| MG 模式 | ✅ 开关反转 | MG 模式→OFF，野生→ON，action API 切换 |
| G-E1 | ✅ ok=True | 编码三环修复 |
| 审批历史 | ✅ 持久化+分页 | WriteIntent 回填 |
| RTS eastmoney | ✅ 熔断中 | 300s 冷却，breaker-status API |
| 蜜罐 | ✅ 可运行 | `return→break` + `for...else` 已修复 |
| cleanup-scan | ⚠️ 需重启 | Chroma 单例已修复 |

## 核心交付流程（禁止跳级）
```
py_compile → 真实代码送审 CHECKER → UI-verify (5项) → 提交+重启
```
跳过验证 → 崩的不是 CFA，是整个 Windows 系统。已经遭过多次。

## 新增知识库条目
- `知识库/CFA系统全链路修复总结_20260618.md` — 完整修复全景
- `教训_AI代码语法错误率与UI验证必要性_20260618.md` — 60%+ AI 语法错误率的实证

## 设计决策
- MG 开关显示反转（OFF=MG 模式，ON=野生模式），通过 action API 而非 config 切换
- RTS 数据源熔断使用单调时钟 `time.monotonic()` + `asyncio.Lock` 单飞模式
- 活动日志改为后端原子追加，前端只发 `{action, desc}`

## 已踩的坑
- `_wild_architect.py` 中 `logger.warning()` 未 import → action API 500
- `config.html` 中 `if (data.success) {` 缺闭合 `}` → 整个 `<script>` 挂掉，TAB 不可点
- `_honeypot.py` 中 `return` 代替 `break` → 蜜罐线程绑完就退
- 配置保存不处理 `enabled` 字段 → 永远无法激活野生模式
- Windows 路径 `\` vs `/` 导致分类提取 bug

## 本次新增修复
- **知识库浏览器双源污染**：`knowledge-base-viewer.html` 去掉 `/api/knowledge-ref/list` 依赖，只用 `/api/knowledge-archive/list` 单一数据源。tab 栏不再有英文+中文两套分类
- **缓存命中率算法**：`_fetch_health_sync()` + `_fetch_cache_sync()` 分母从日期正则(22条)改为 `count("| L2 |")`(3条)，和 `_hot_cache_loader.py` 算法对齐。缓存命中率 14% → 100%，得分 10/15 → 15/15
- **进程架构澄清**：`start_gui.py`（API服务器）和 `cfa_agent.py`（Agent后台）是两个独立进程，修改 `_gui_server.py` 后必须重启 `start_gui.py` 才生效
- **对话寿命重构**：从单文件 `CONVERSATION_BIRTH.md` 改为 `_cache/conversation_births.json` 多对话独立存储。每个 dialog_id 独立 birth_ts，年龄各自计算。API 响应增加 `dialog_id` 字段，支持多 AI 并行挂载互不干扰

## 已踩的坑（新增）
- 修改 `_gui_server.py` 后杀了 `cfa_agent.py`（PID 768），但 API 服务器是 `start_gui.py`（PID 12268），没重启
- PowerShell 内联 Python `-c` 中的 `|` 字符被解释为管道符，必须用独立 `.py` 脚本文件避免
- `_cfa_write.py write` 传递大文件内容时 subprocess 参数会被截断/转义，需用 Python 直接写文件 + 手工验证编码
- HOT_CACHE.md 的 🔴 核心铁律区块（22行含日期）不应计入缓存分母，只有动态条目才归 hot_cache_loader 管

## 未完成的探索
- CHECKER 指出的 ZMQ Lock 竞争压力测试
- Action API 错误回滚机制（切换失败时 UI 恢复）
- 多 AI 实例各自独立模式（当前全局单一模式）

## 待归档经验
- [x] 教训_ZMQ冷启动熔断_进程隔离_20260618.md
- [x] 教训_RTS数据源熔断器_20260618.md
- [x] 教训_AI代码语法错误率与UI验证必要性_20260618.md
- [x] 验证_20260618全链路修复结果.md

## 本次会话重点工作 — pytdx 全量接入 DataSourceAdapter (v3.0)
- **4 个维度 pytdx primary**: 大盘趋势(get_index_bars), 基本面(get_finance_info+price), 资金流(get_history_transaction_data), 板块轮动(get_and_parse_block_info+batch quotes)
- **_tdx_query 通用助手**：server failover + auto connect/disconnect
- **tdx_servers.json 升级**: 84 servers (10 verified), 60.191.117.167:7709 首选
- **已验证 8/8 通过**: market_trend 1.2s, fundamental 0.6s, moneyflow 0.3s, sector 2.3s
- **知识归档**: 教训_Pytdx全量接入_DataSourceAdapter_20260618.md
- **仍无备份的维度**: sentiment, northbound (eastmoney 永久不可达)

### 经验教训
- **第 1 课先读全文档再动手**：pytdx 官方文档已含 `pytdx.pool` 的 M/H/P 三体架构（`TdxHqPool_API` + `AvailableIPPool`），我们几乎重造了轮子。虽然实现等价，但如果有先读文档可直接使用官方实现。
- **第 2 课**已下载全量 pytdx 文档 → `knowledge_base/documents/pytdx官方文档全量.md`

### 元宝建议已实施
- **M/H/P 三体架构**（TdxSessionManager）：M(60.191.117.167:7709) + H(115.238.90.165:7709) + P(82台)
- 黑名单：3次失败→300s跳过，白名单10台豁免
- 板块混合采样：2权重+3中位股消除幸存者偏差
- 资金流符号校准：`RTS_MONEYFLOW_SIGN_REVERSE=1`
- **性能**：重复查询 200ms→57ms(3.5x)，大盘趋势 1.2s→168ms(7x)

## 用户偏好/工作习惯
- 使用 Playwright 做 UI-verify，不用 OCR（OCR 引擎路径不对）
- 真实代码必须送审 CHECKER 后再部署
- 修改 HTML/JS 后 py_compile 不够，必须 UI-verify
