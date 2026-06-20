#!/usr/bin/env python3
"""
📑 书签收藏夹管理脚本 — CFA v2.1

用途：
  - 增/删/查/统计 BOOKMARKS.md 中的书签
  - 自动归类 URL（基于域名）
  - 扫描记忆文件，提取已有 URL 入库

用法：
  python bookmark.py list [--category <分类ID>]
  python bookmark.py add <url> [--name NAME] [--category CAT] [--note NOTE]
  python bookmark.py search <keyword>
  python bookmark.py stats
  python bookmark.py scan          # 扫描 _memory/ 下全部文件中的 URL
"""

import re
import sys
import os
import argparse
from datetime import date
from pathlib import Path

# ============================================================
# Windows GBK 控制台 emoji 降级
# ============================================================
try:
    if os.name == "nt":
        sys.stdout = open(sys.stdout.fileno(), mode='w', encoding='utf-8', buffering=1, closefd=False)
except Exception:
    pass

# ============================================================
# 路径
# ============================================================
MEMORY_ROOT = Path(__file__).resolve().parent.parent.parent  # _memory/
BOOKMARKS_FILE = MEMORY_ROOT / "BOOKMARKS.md"

# ============================================================
# URL 正则（过滤本地地址 + 模板地址）
# ============================================================
URL_RE = re.compile(
    r'https?://(?!127\.0\.0\.1|localhost|0\.0\.0\.0|'
    r'[a-zA-Z]*\.local[^\s]*|10\.\d+\.\d+\.\d+)'
    r'[^\s<>"\'\)\]}。，、；：）】」』＞]+'
)

# 已知非用户书签的模板/示例域名（扫描时跳过）
SKIP_DOMAINS = {
    "example.com", "provider.com", "placeholder.com",
    "img.alicdn.com", "alicdn.com",
}

# 已知非用户书签的模板路径（扫描时跳过包含这些路径的文件）
SKIP_FILE_PATTERNS = [
    "node_modules", ".git", "__pycache__",
    "target", "dist", "build",
]

# 扫描时跳过这些目录下的 .md 文件（包含模板 URL）
SKIP_DIR_MARKERS = [
    "skills/",       # SKILL.md 包含大量模板 URL
    ".backup/",
    "_cache/",
    "_audit/",
]

# 扫描时跳过这些文件名
SKIP_FILENAMES = {
    "HOT_CACHE.md", "BOOKMARKS.md", "SKILL.md",
    "DEVELOPMENT.md",
}

# ============================================================
# 分类体系
# ============================================================
CATEGORIES = {
    "github": {
        "title": "📦 GitHub 仓库",
        "match": lambda url: "github.com/" in url and "/" in url.split("github.com/")[1][:40],
        "priority": 90,
    },
    "docs": {
        "title": "📖 技术文档",
        "match": lambda url: any(d in url for d in ["docs.", "learn.", "wiki.", "readthedocs", "apidoc", "spec."]),
        "priority": 70,
    },
    "tools": {
        "title": "🛠️ 开发工具",
        "match": lambda url: any(d in url for d in ["npmjs.com", "pypi.org", "crates.io",
                                                       "maven", "registry.npm", "registry."]),
        "priority": 70,
    },
    "service": {
        "title": "🌐 在线服务 / API",
        "match": lambda url: any(d in url for d in ["api.", "chat.", "open-dev",
                                                       "console.", "dashboard",
                                                       "openai.com", "qianwen.com",
                                                       "dingtalk.com"]),
        "priority": 60,
    },
    "video": {
        "title": "🎬 视频教程",
        "match": lambda url: any(d in url for d in ["youtube.com", "bilibili.com",
                                                       "youku.com", "video."]),
        "priority": 70,
    },
}

CATEGORY_ORDER = ["github", "tools", "service", "docs", "video", "other"]


def auto_categorize(url: str) -> str:
    """根据 URL 自动归类。返回分类 ID。"""
    url_lower = url.lower()
    best_cat = "other"
    best_priority = 0

    for cat_id, cat_info in CATEGORIES.items():
        try:
            if cat_info["match"](url_lower):
                if cat_info["priority"] > best_priority:
                    best_priority = cat_info["priority"]
                    best_cat = cat_id
        except Exception:
            continue

    return best_cat


def extract_name_from_url(url: str) -> str:
    """从 URL 提取短名称。"""
    # 去掉 protocol
    cleaned = re.sub(r'^https?://', '', url)
    # 去掉尾部 /
    cleaned = cleaned.rstrip('/')

    # GitHub 仓库：提取 owner/repo
    if "github.com/" in cleaned:
        parts = cleaned.split("github.com/")[1].split("/")
        if len(parts) >= 2:
            return f"{parts[0]}/{parts[1]}"

    # 取主域名
    domain_match = re.match(r'([a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+)', cleaned)
    if domain_match:
        domain = domain_match.group(1)
        # 去掉 www. 前缀
        domain = re.sub(r'^www\.', '', domain)
        # 取二级域名
        parts = domain.split('.')
        if len(parts) >= 2:
            return parts[-2].capitalize()
    return url


# ============================================================
# BOOKMARKS.md 读写
# ============================================================

def read_bookmarks() -> dict:
    """解析 BOOKMARKS.md，返回 {分类ID: [条目list]}"""
    if not BOOKMARKS_FILE.exists():
        return {}

    text = BOOKMARKS_FILE.read_text(encoding="utf-8")
    bookmarks: dict = {}
    current_cat = None

    for line in text.splitlines():
        # 检测分类标题行
        for cat_id, cat_info in CATEGORIES.items():
            if cat_info["title"] in line:
                current_cat = cat_id
                if current_cat not in bookmarks:
                    bookmarks[current_cat] = []
                break
        else:
            if "❓ 其他" in line:
                current_cat = "other"
                if current_cat not in bookmarks:
                    bookmarks[current_cat] = []

        # 检测表格内容行（以 | 开头，含 http，不是分隔行）
        if (line.strip().startswith("|") and "http" in line and 
            "---" not in line and "#" not in line):
            cells = [c.strip() for c in line.split("|")]
            # 标准表格: | # | 名称 | 地址 | 备注 | 记录时间 |
            # cells = ['', '#', '名称', '地址', '备注', '记录时间', '']
            if len(cells) >= 6 and current_cat:
                name = cells[2] if cells[2] and cells[2] != "#" else ""
                url_cell = cells[3]
                note = cells[4] if len(cells) > 4 else ""
                # 从单元格提取 URL
                url_match = re.search(r'https?://[^\s<>"\'\]\)}。，、；：]+', url_cell)
                if url_match:
                    url = url_match.group(0).rstrip(".,;:!?)'\"`]")
                else:
                    continue
                if url and url not in [e["url"] for e in bookmarks.get(current_cat, [])]:
                    bookmarks.setdefault(current_cat, []).append({
                        "url": url,
                        "name": name,
                        "note": note,
                    })

    return bookmarks


def is_url_in_bookmarks(url: str) -> bool:
    """检查 URL 是否已存在。"""
    bookmarks = read_bookmarks()
    for cat_id, entries in bookmarks.items():
        for entry in entries:
            if entry["url"].rstrip('/') == url.rstrip('/'):
                return True
    return False


def _ensure_bookmark_header():
    """确保 BOOKMARKS.md 文件头和分类存在。"""
    if not BOOKMARKS_FILE.exists():
        today = date.today().isoformat()
        header = f"""# 📑 书签收藏夹

> **归属**：CFA v2.1 记忆存储库
> **自动归类**：broadcast URL catcher
> **管理脚本**：`python _memory/skills/bookmark/bookmark.py`

---

"""
        for cat_id in CATEGORY_ORDER:
            if cat_id == "other":
                continue
            cat_info = CATEGORIES.get(cat_id, {})
            title = cat_info.get("title", cat_id)
            header += f"""## {title}

| # | 名称 | 地址 | 备注 | 记录时间 |
|---|------|------|------|---------|
| | | | | |

"""

        header += """## ❓ 其他

| # | 名称 | 地址 | 备注 | 记录时间 |
|---|------|------|------|---------|
| | | | | |
"""
        BOOKMARKS_FILE.write_text(header, encoding="utf-8")


def add_bookmark(url: str, name: str = "", category: str = "", note: str = ""):
    """添加书签。"""
    _ensure_bookmark_header()

    if is_url_in_bookmarks(url):
        print(f"[跳过] 已存在: {url}")
        return

    if not category:
        category = auto_categorize(url)

    if not name:
        name = extract_name_from_url(url)

    today = date.today().isoformat()
    new_row = f"| | {name} | {url} | {note} | {today} |"

    # 找到对应分类位置插入
    cat_title = CATEGORIES.get(category, {}).get("title", "❓ 其他")
    if category == "other":
        cat_title = "❓ 其他"

    text = BOOKMARKS_FILE.read_text(encoding="utf-8")
    lines = text.splitlines()

    # 定位分类标题行
    insert_idx = -1
    table_end_idx = -1
    found_cat = False
    for i, line in enumerate(lines):
        if cat_title in line:
            found_cat = True
            continue
        if found_cat:
            # 找到表格空行或连续分隔行后的第一个空行
            if line.strip().startswith("| |") or line.strip() == "| | | | | |":
                insert_idx = i
                break
            if line.strip().startswith("|---"):
                continue
            if line.strip() == "":
                # 空行，找到分类后第一个空行表示表格结束
                if not found_cat:
                    continue
                # 检查后续是否有新分类
                for j in range(i + 1, min(i + 5, len(lines))):
                    if any(cat_info["title"] in lines[j] for cat_info in CATEGORIES.values()) or "❓ 其他" in lines[j]:
                        # 下一个分类开始，在此插入
                        table_end_idx = i
                        break
                if table_end_idx > 0:
                    insert_idx = table_end_idx
                    break
                insert_idx = i
                break

    if insert_idx >= 0:
        lines.insert(insert_idx, new_row)
    else:
        # fallback: append to end
        lines.append(new_row)

    BOOKMARKS_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[添加] [{category}] {name} → {url}")

    # 自动注册关键词到 HOT_CACHE 关联映射
    register_bookmark_in_hotcache(url, name, category, note)


# ============================================================
# HOT_CACHE 关键词自动注册（自适应机制核心）
# ============================================================

HOTCACHE_FILE = MEMORY_ROOT / "_cache" / "HOT_CACHE.md"


def extract_keywords(name: str, url: str, category: str, note: str) -> list[str]:
    """从书签信息中提取关键词列表（涟漪检索用）。"""
    keywords = set()

    # 1. 从 URL 域名提取
    domain_match = re.search(r'https?://([^/]+)', url)
    if domain_match:
        domain = domain_match.group(1)
        domain = re.sub(r'^www\.', '', domain)
        parts = domain.split('.')
        for p in parts:
            if len(p) > 2 and p not in ('com', 'cn', 'org', 'net', 'io', 'ai'):
                keywords.add(p.lower())

    # 2. 从 category 提取
    if category and category != "other":
        keywords.add(category)

    # 3. 从 name 提取中文/英文词
    #    去除常见后缀
    clean_name = re.sub(r'[（(].*?[）)]', '', name)  # 去掉括号注
    clean_name = clean_name.replace('（', ' ').replace('）', ' ')
    #    提取中文词组
    chinese_words = re.findall(r'[\u4e00-\u9fff]{2,}', clean_name)
    for w in chinese_words:
        keywords.add(w)
    #    提取英文词
    eng_words = re.findall(r'[a-zA-Z][a-zA-Z0-9-]{1,}', clean_name)
    for w in eng_words:
        if len(w) > 2 and w.lower() not in ('com', 'http', 'https'):
            keywords.add(w.lower())

    # 4. 从 URL 路径提取有意义的词
    path_match = re.search(r'https?://[^/]+/(.+)', url)
    if path_match:
        path = path_match.group(1)
        segs = re.split(r'[/\-_]', path)
        for s in segs:
            if len(s) > 3 and s.lower() not in ('api', 'v1', 'v2'):
                keywords.add(s.lower())

    # 5. 从 note 提取中文词
    if note:
        note_words = re.findall(r'[\u4e00-\u9fff]{2,}', note)
        for w in note_words:
            keywords.add(w)

    # 6. 从 URL 提取 owner/repo 等 GitHub 特定词
    if 'github.com' in url:
        parts = url.split('github.com/')[1].split('/')
        if len(parts) >= 2:
            # owner 和 repo 名
            for p in parts[:2]:
                p_clean = re.sub(r'[^a-zA-Z0-9]', '', p)
                if len(p_clean) > 2:
                    keywords.add(p_clean.lower())
                    # 加横线版本
                    keywords.add(p.lower())

    # 排序取稳定的列表
    result = sorted(k for k in keywords if len(k) > 1)
    return result


def register_bookmark_in_hotcache(url: str, name: str, category: str, note: str = ""):
    """将书签关键词注册到 HOT_CACHE.md 的 BOOKMARKS 关联映射表。"""
    if not HOTCACHE_FILE.exists():
        return

    # 提取关键词
    keywords = extract_keywords(name, url, category, note)
    if not keywords:
        return

    # 构建关联行：关键词合并为逗号分隔
    kw_str = "、".join(keywords[:6])  # 最多6个关键词
    name_short = name[:30]
    url_short = url[:60]
    link_str = f"{name_short} → {url_short}"

    new_row = f"| {kw_str} | {link_str} | {category} | auto |"

    # 读 HOT_CACHE
    text = HOTCACHE_FILE.read_text(encoding="utf-8")
    lines = text.splitlines()

    # 找到 BOOKMARKS 书签关联 表格段
    section_marker = "### 📑 BOOKMARKS 书签关联（自适应）"
    in_section = False
    found_header = False
    insert_idx = -1

    for i, line in enumerate(lines):
        if section_marker in line:
            in_section = True
            continue
        if in_section:
            # 跳过标题行 (|---|)
            if line.strip().startswith("|---"):
                found_header = True
                continue
            if found_header and line.strip().startswith("|"):
                # 检查是否已存在（同URL）
                if url_short in line or url in line:
                    # 已存在，更新关键词
                    lines[i] = new_row if len(new_row) > len(lines[i]) else lines[i]
                    HOTCACHE_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
                    print(f"  [HOT_CACHE] 更新关键词: {kw_str}")
                    return
            if found_header and (line.strip() == "" or line.strip().startswith("##")):
                # 表格结束，记录插入点
                insert_idx = i
                break

    if insert_idx >= 0:
        lines.insert(insert_idx, new_row)
        HOTCACHE_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"  [HOT_CACHE] 注册关键词: {kw_str}")


def list_bookmarks(category: str = ""):
    """列出书签。"""
    bookmarks = read_bookmarks()
    for cat_id in CATEGORY_ORDER:
        if category and cat_id != category:
            continue
        entries = bookmarks.get(cat_id, [])
        if not entries:
            continue
        cat_info = CATEGORIES.get(cat_id, {})
        title = cat_info.get("title", cat_id)
        if cat_id == "other":
            title = "❓ 其他"
        print(f"\n## {title} ({len(entries)} 条)")
        for i, entry in enumerate(entries, 1):
            print(f"  {i}. {entry['name']} — {entry['url']}")
            if entry.get("note"):
                print(f"     💬 {entry['note']}")


def search_bookmarks(keyword: str):
    """搜索书签。"""
    bookmarks = read_bookmarks()
    found = []
    for cat_id, entries in bookmarks.items():
        for entry in entries:
            if keyword.lower() in entry["name"].lower() or \
               keyword.lower() in entry["url"].lower() or \
               keyword.lower() in entry.get("note", "").lower():
                found.append((cat_id, entry))
    if found:
        print(f"找到 {len(found)} 条结果:\n")
        for cat_id, entry in found:
            cat_info = CATEGORIES.get(cat_id, {})
            title = cat_info.get("title", cat_id)
            if cat_id == "other":
                title = "❓ 其他"
            print(f"  [{title}] {entry['name']}")
            print(f"    {entry['url']}")
    else:
        print("未找到匹配书签。")


def show_stats():
    """显示书签统计。"""
    bookmarks = read_bookmarks()
    total = sum(len(v) for v in bookmarks.values())
    print(f"\n📊 书签统计 — 共 {total} 条\n")
    for cat_id in CATEGORY_ORDER:
        entries = bookmarks.get(cat_id, [])
        if not entries:
            continue
        cat_info = CATEGORIES.get(cat_id, {})
        title = cat_info.get("title", cat_id)
        if cat_id == "other":
            title = "❓ 其他"
        print(f"  {title}: {len(entries)} 条")
    print()


def clean_url(raw: str) -> str | None:
    """清理 URL，去除尾部噪音。返回 None 表示应跳过。"""
    # 先修剪首尾空白
    url = raw.strip()

    # 如果包含空格，取第一个空格前的内容（URL 不含空格）
    if " " in url:
        url = url.split(" ")[0]

    # 去除尾部中文/英文符号、反引号、括号等
    url = re.sub(r'[。，、；：）】」』＞\.,;:!?)\'\"`\]}]+$', '', url)
    # 去除尾部 /
    url = url.rstrip("/")

    # 检查是否已知要跳过的域名
    for domain in SKIP_DOMAINS:
        if domain in url:
            return None

    # 检查格式：必须有 . 且至少一个字母
    if not re.search(r'\.[a-zA-Z]{2,}', url):
        return None

    # 纯数字 IP 跳过
    if re.match(r'https?://\d+\.\d+\.\d+\.\d+', url):
        return None

    # 检查是否以 http:// 或 https:// 开头
    if not url.startswith(("http://", "https://")):
        return None

    # 检查是否是模板 URL（包含 ${）
    if "${" in url:
        return None

    return url


def is_skip_file(filepath: Path) -> bool:
    """判断是否应跳过此文件（模板/缓存/构建产物）。"""
    rel = filepath.relative_to(MEMORY_ROOT).as_posix()
    # 跳过已知文件名
    if filepath.name in SKIP_FILENAMES:
        return True
    # 跳过包含标记的目录
    for marker in SKIP_DIR_MARKERS:
        if marker in rel:
            return True
    # 跳过构建/缓存目录
    for pattern in SKIP_FILE_PATTERNS:
        if pattern in rel:
            return True
    return False


# ============================================================
# 主入口
# ============================================================
def scan_memory_files():
    """扫描 _memory/ 下历史文件，提取 URL 入库。"""
    count = 0

    for fpath in MEMORY_ROOT.rglob("*.md"):
        if is_skip_file(fpath):
            continue
        try:
            text = fpath.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue

        raw_urls = URL_RE.findall(text)
        seen = set()
        for raw_url in raw_urls:
            url = clean_url(raw_url)
            if url is None or url in seen:
                continue
            seen.add(url)

            if is_url_in_bookmarks(url):
                continue

            cat = auto_categorize(url)
            name = extract_name_from_url(url)
            add_bookmark(url, name=name, category=cat, note=f"从 {fpath.name} 发现")
            count += 1

    print(f"\n扫描完成，新增 {count} 条书签。")


def main():
    parser = argparse.ArgumentParser(description="📑 书签收藏夹管理")
    subparsers = parser.add_subparsers(dest="command", help="子命令")

    # list
    p_list = subparsers.add_parser("list", help="列出书签")
    p_list.add_argument("--category", "-c", default="", help="分类 ID（github/docs/tools/service/video/other）")

    # add
    p_add = subparsers.add_parser("add", help="添加书签")
    p_add.add_argument("url", help="URL 地址")
    p_add.add_argument("--name", "-n", default="", help="短名称")
    p_add.add_argument("--category", "-c", default="", help="分类 ID")
    p_add.add_argument("--note", "-m", default="", help="备注")

    # search
    p_search = subparsers.add_parser("search", help="搜索书签")
    p_search.add_argument("keyword", help="搜索关键词")

    # stats
    subparsers.add_parser("stats", help="查看统计")

    # scan
    subparsers.add_parser("scan", help="扫描记忆文件中的 URL")

    args = parser.parse_args()

    if args.command == "list":
        list_bookmarks(args.category)
    elif args.command == "add":
        add_bookmark(args.url, name=args.name, category=args.category, note=args.note)
    elif args.command == "search":
        search_bookmarks(args.keyword)
    elif args.command == "stats":
        show_stats()
    elif args.command == "scan":
        scan_memory_files()
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
