# 📑 书签收藏夹技能 — 自动归类 & 管理

> **技能 ID**：`bookmark`
> **脚本位置**：`_memory/skills/bookmark/bookmark.py`
> **数据文件**：`_memory/BOOKMARKS.md`
> **触发方式**：① 手动调用 `python bookmark.py` ② 广播链自动捕获 URL

---

## 📋 管理命令

```bash
# 列出所有书签（按分类）
python _memory/skills/bookmark/bookmark.py list

# 列出指定分类
python _memory/skills/bookmark/bookmark.py list --category github

# 添加书签（手动）
python _memory/skills/bookmark/bookmark.py add <url> --name "名称" --category <分类> --note "备注"

# 搜索书签
python _memory/skills/bookmark/bookmark.py search <关键词>

# 查看统计
python _memory/skills/bookmark/bookmark.py stats

# 自动检测：把对话/记忆中发现的全部 URL 自动归类入库
python _memory/skills/bookmark/bookmark.py scan
```

## 🏷️ 分类体系

| 分类 ID | 显示名 | 匹配规则（域名/路径关键词） |
|---------|--------|---------------------------|
| `github` | 📦 GitHub 仓库 | `github.com/`, `github.com/*/*` |
| `docs` | 📖 技术文档 | `docs.*`, `learn.*`, `wiki.*`, `readthedocs`, `apidoc` |
| `tools` | 🛠️ 开发工具 | `npmjs.com`, `pypi.org`, `crates.io`, `maven`, `registry` |
| `service` | 🌐 在线服务 | `api.*`, `chat.*`, `open-dev`, `console.*`, `dashboard` |
| `video` | 🎬 视频教程 | `youtube.com`, `bilibili.com`, `video` |
| `other` | ❓ 其他 | 默认分类，无法匹配以上规则时归入 |

### 分类匹配优先级

1. 显式指定（手动 `add --category`）→ 绝对优先级
2. 域名匹配 → 匹配 `github.com` 等
3. 路径/关键词匹配 → 在 URL 中搜索分类关键词
4. 上下文辅助 → 如果同时写入 BOOKMARKS.md 时有上下文标签，用于辅助分类
5. 以上都不匹配 → `other`

## 🔄 广播链集成（自动捕获）

**触发点**：广播链第④步（结果写入广播）→ 写入完成后的后处理

**伪代码**：
```
for each written content (from step ④):
  find all URLs matching regex: https?://(?!127\.0\.0\.1|localhost|0\.0\.0\.0)[^\s<>"']+
  for each URL found:
    if URL already in BOOKMARKS.md → skip
    else:
      auto-categorize by domain
      append to BOOKMARKS.md with current date
      add to HOT_CACHE 关联映射（升温条件：[普通]）
```

**检测时机**：每次结果写入广播执行后自动运行，不需要额外触发。
**首轮扫描**：`python bookmark.py scan` — 扫描已存在的 `_memory/` 文件，将已发现的 URL 全部归档。

## ⚡ 触发条件延伸

以下场景触发自动写入 BOOKMARKS.md：

| 触发事件 | 操作 | 响应位置 |
|---------|------|---------|
| 对话中出现 `https://` 或 `http://`（非本地） | 自动写入 BOOKMARKS.md 对应分类 | 广播链第④步 |
| 用户说"收藏这个链接"、"记下这个地址" | 优先写入，标记用户显式收藏 | 广播链 L0 |
| 用户提供 GitHub/gitlab 仓库地址 | 自动归入「GitHub 仓库」 | 域名匹配规则 |
| `scan` 命令 | 扫描全部历史记忆文件中的 URL | 手动触发 |
| FCG 循环中涉及 URL 引用 | 追加到 BOOKMARKS.md 对应条目备注 | FCG 第③步 |

## 📝 BOOKMARKS.md 格式说明

文件是纯 Markdown 表格，每分类一个表格，含列：
- `#`：序号（自动编号）
- `名称`：短名称（自动从 URL 提取或用户指定）
- `地址`：完整 URL
- `备注`：用途说明
- `记录时间`：`YYYY-MM-DD` 格式
