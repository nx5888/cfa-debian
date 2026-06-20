## 启动协议整改方案

### 现状痛点
每次新会话执行启动协议要读 5-6 份文件合计 2000+ 行。启动协议步骤 1-3 全量加载 MEMORY.md / AGENTS.md / CHEATSHEET.md，大量内容（AGENTS 广播链、CHEATSHEET 命令表、MEMORY 历史教训）其实在库里有向量副本，每次重复加载浪费 token。

### 整改方案 A：SESSION_CACHE.md 摘要缓存（推荐）
在启动协议步骤 0 和步骤 1 之间插入新步骤，读取 _cache/SESSION_CACHE.md 而非全量文件。SESSION_CACHE.md 由 _bootstrap.py 懒同步在文件改动后自动维护，包含每个启动协议文件的 mtime 和 hash。启动协议读取缓存 → 对比文件 mtime → 仅读有改动的文件全文。

### 代码改动
1. cnx_chroma.py：新增 --gen-session-cache 标志，扫描三个启动协议文件（MEMORY.md/AGENTS.md/CHEATSHEET.md）生成 SESSION_CACHE.md 摘要缓存
2. _bootstrap.py：_lazy_sync() 中文件有改动时自动调用 --gen-session-cache（在 --update-source 之后）
3. AGENTS.md 启动协议：步骤 1-3 改为先读 SESSION_CACHE.md 再对比 mtime，无变化则跳过全量加载

### 风险
- 缓存可能过时 → mtime 硬校验 + hash 对比做 fallback
- 首次部署无 SESSION_CACHE.md → 自动回退当前全量行为（已有逻辑，无需额外代码）
