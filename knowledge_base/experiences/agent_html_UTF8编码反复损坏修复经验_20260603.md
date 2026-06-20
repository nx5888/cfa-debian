# agent.html UTF-8 编码反复损坏的经验教训

> **归档时间**: 2026-06-03
> **重要性**: critical
> **标签**: UTF-8编码, 文件损坏, Edit工具, PowerShell管道, BOM, Git恢复
> **摘要**: agent.html 中文内容被多次写入操作损坏，根因是 Edit 工具和 PowerShell 管道在读写 UTF-8 文件时产生编码转换，导致 JS 解析错误和页面崩溃

---

## 症状

1. 页面加载后浏览器报 `Missing catch or finally after try`
2. 0 个 Tab 渲染（HTML 结构完整但 JS 未执行）
3. 中文全部变成乱码字节（如 `绂荤嚎` 代替 `离线`、`鉁?代替 `✅`）

## 根因链

**链 1：Edit 工具编码损坏**
- 内置 Edit 工具在读取/写入 UTF-8 文件时可能产生 GBK↔UTF-8 转换
- 经过多次往返编辑，中文字符的字节序被逐步破坏
- 最终 JS 解析器遇到非法字节序列报 `Missing catch`

**链 2：PowerShell 管道编码损坏**
- `git show ... | Out-File -Encoding UTF8` 会给文件添加 BOM（`EF BB BF`）
- BOM 出现在 `<!DOCTYPE` 前面，浏览器无法正确解析 HTML
- 去掉 BOM 后内容已部分损坏

**链 3：`.gitignore` 排除 `tools/dist` 导致提交被静默忽略**
- `tools/dist` 在 `.gitignore` 中
- `git add` 不加 `-f` 会静默跳过 agent.html
- `git commit` 显示成功但实际没有包含文件变更

## 修复过程（5 轮）

| 轮次 | 方法 | 结果 |
|------|------|------|
| 1 | Edit 工具直接改 agent.html | 编码损坏，错误加重 |
| 2 | `git show \| Out-File -Encoding UTF8` | BOM 导致 HTML 无法解析 |
| 3 | Python `subprocess.check_output` → UTF-8 写入 | 编码正确但原始版本就有 JS 错误 |
| 4 | 逐 commit 二分找到干净版本 026a720 | ✅ 找到干净基线 |
| 5 | Python 读取 git → 注入 quickCmd script 标签 → UTF-8 写入 | ✅ 最终修复 |

## 关键教训

### 1. 永远不用 Edit 工具编辑含中文的 UTF-8 文件
**替代方案**：用 Python 脚本读 git → 内存中修改 → `encoding='utf-8'` 写回

### 2. 验证步骤不可跳过
每轮修改后必须用 Playwright 检查：
- 0 个 JS 错误（`page.on('pageerror')`）
- Tab 数量正确（`query_selector_all('.tab-btn')`）
- 关键功能可用（点击测试）

### 3. Git 恢复是先验策略
任何文件损坏后，第一反应不是修，是 `git show <clean-commit>:<path>` 恢复干净版本。

### 4. `.gitignore` 中的文件需 `-f` 强制添加
`tools/dist` 被 gitignore 排除，不加 `-f` 的提交会被静默跳过。

### 5. PowerShell 管道不适合二进制/UTF-8 传输
`git show | Out-File`、`>` 重定向都会引入编码问题。用 Python `subprocess.Popen` + `capture_output=True` 才是可靠方案。
