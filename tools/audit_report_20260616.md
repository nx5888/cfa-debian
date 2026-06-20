我是量化交易系统架构师与技术审计专家。针对《CFA Dashboard 四大功能补充》技术方案，我已执行千问三问审计。以下是详细审计报告：

---

# 🔍 CFA Dashboard 功能补充技术审计报告

**审计对象**：向量统计挂接、健康失分明细、监控目录排除、UI 布局优化
**审计结论**：⚠️ **有条件批准 (Conditional Approval)**
**核心风险**：健康分计算逻辑存在“影子计分”一致性风险；路径排除算法存在性能与误杀隐患；向量统计缺乏线程安全保护。

---

## Q1 方案审查（找新工程风险）

### 1. [严重] 健康分 Breakdown 与总分 `h` 的“双轨制”风险
*   **问题描述**：方案中 `breakdown` 字典是**重新硬编码**计算的，而不是从计算总分 `h` 的过程中提取的。
    *   代码片段：`"memory": {"score": (5 if memory_exists else 0) + ...}`
    *   风险：如果未来修改了总分 `h` 的计算权重（例如 memory 改为 20 分），但忘记同步修改 `breakdown` 中的硬编码逻辑，Dashboard 显示的“失分明细”将与实际健康分**数学上不守恒**。用户会看到“所有分项都满分，但总分只有 80”的灵异现象。
*   **修复建议**：**禁止重复计算**。必须在计算 `h` 的过程中累积各维度得分，最后将累积结果直接赋值给 `breakdown`。
    ```python
    # 推荐模式
    scores = {}
    mem_score = (5 if memory_exists else 0) + (5 if memory_files > 0 else 0)
    scores['memory'] = {'score': mem_score, 'total': 10, ...}
    h += mem_score
    # ... 其他维度同理
    breakdown = scores # 直接使用计算过程中的快照
    ```

### 2. [中等] 向量统计 `record_hit/miss` 线程安全缺失
*   **问题描述**：`query()` 函数通常在多线程/异步并发环境下被调用。`from _vector_stats import record_hit` 虽然被 try/except 包裹，但 `record_hit()` 内部若涉及全局计数器累加（如 `global_hits += 1`），在 CPython GIL 下虽原子但在高并发或未来迁移到 free-threading 时存在竞态条件。且 `import` 语句在热路径中反复执行有微小开销。
*   **修复建议**：
    1.  将 `import` 移至模块顶部或函数外部缓存。
    2.  确认 `_vector_stats` 内部使用 `threading.Lock` 或 `atomic` 操作。
    3.  若仅为监控指标，建议使用 Prometheus Client 等线程安全的度量库，而非自研计数器。

### 3. [低] GUI 基础设施注册原则合规性检查
*   **审查结果**：✅ **通过**。所有改动均在现有 `index.html`, `config.html` 及 `_gui_server.py` 内完成，未新建独立页面或 Tab，符合“不增加导航熵”的架构原则。

---

## Q2 盲点检测（发现遗漏）

### 1. [严重] `_filter_excluded` 路径遍历与误杀盲点
*   **问题描述**：
    ```python
    parts = set(str(p).replace("\\", "/").split("/"))
    for part in parts:
        if fnmatch.fnmatch(part, ex): ...
    ```
    *   **误杀风险**：若用户输入排除模式 `test`，路径 `/data/testbed/file.md` 中的 `testbed` 不会匹配，但 `/data/latest/file.md` 也不会。然而，若用户输入 `lib`，路径 `/usr/lib/python3.9/...` 会被排除，这符合预期。但如果文件名为 `my_lib_v2.py`，`fnmatch("my_lib_v2.py", "lib")` 为 False，安全。**真正的盲点是**：如果排除模式是 `*.log`，而某个**目录名**叫 `backup.log`，该目录下所有文件都会被误杀。
    *   **性能盲点**：对每个文件的每个路径分段都执行 `fnmatch`，复杂度为 O(N * M * K)。当监控目录包含数万文件且排除规则较多时，GET `/api/vector/watched-dirs` 响应将显著延迟。
*   **修复建议**：
    1.  区分“文件名排除”和“目录名排除”语法（如 `dir:node_modules` vs `*.tmp`）。
    2.  预编译排除规则或使用 `pathspec` 库替代原生 `fnmatch`。
    3.  在扫描阶段（walk）就剪枝，而不是列出所有文件后再过滤。

### 2. [中等] Breakdown 渲染 XSS 注入风险
*   **问题描述**：JS 代码 `hbHtml += ... ${labels[key]||key} ...` 中，`key` 来自后端 JSON。虽然当前 key 是受控枚举，但 `item.detail` 字段包含动态内容（如 `f"{agent_metrics['working_set_mb']:.0f}MB"`）。若未来 detail 中包含用户可控字符串（如文件路径、错误信息），直接 innerHTML 将导致 XSS。
*   **修复建议**：对所有插入 HTML 的动态值进行转义，或使用 `textContent` 分离结构与数据。

### 3. [低] 移动端 Grid 布局溢出
*   **问题描述**：`.memory-row { grid-template-columns: 1fr 1fr; }` 在极窄屏幕（<360px）下，两个内存条并排可能导致文字换行混乱或进度条过短不可读。
*   **修复建议**：添加媒体查询 `@media (max-width: 600px) { .memory-row { grid-template-columns: 1fr; } }`。

---

## Q3 最终验证（风险评估与建议）

### 综合评估
该方案功能闭环，UI/UX 改进合理，但**后端计分逻辑的工程健壮性不足**。作为量化系统的监控面板，数据的**绝对可信度**高于功能丰富度。当前的“双轨计分”是必须消除的缺陷。

### 审计决议：⚠️ 修正后批准

| 优先级 | 问题项 | 处置要求 | 验证标准 |
| :--- | :--- | :--- | :--- |
| **P0** | Breakdown 双轨计分 | **重构**：改为单次计算、结果复用 | 单元测试：修改任一权重，breakdown 与 total 自动同步 |
| **P0** | 路径过滤性能与语义 | **优化**：引入 pathspec 或预处理剪枝 | 1万文件+10条规则过滤耗时 < 50ms；无目录名误杀测试用例 |
| **P1** | 向量统计线程安全 | **确认**：检查 _vector_stats 实现 | 并发压测 100 QPS 无计数丢失/异常 |
| **P2** | XSS 防护 | **加固**：detail 字段转义 | 构造 `<script>` 标签作为 detail 值，页面无执行 |
| **P2** | 移动端适配 | **补充**：响应式 CSS | Chrome DevTools 320px 宽度下布局正常 |

### 特别提示
> 在量化交易系统中，监控面板本身就是“交易员信心”的一部分。**宁可显示“数据暂不可用”，也不能显示“错误的归因分析”**。请务必在合并前完成 P0 项的重构与回归测试。

---
**审计人**：AI Quant Architect
**时间**：2026-06-16 19:41 CST