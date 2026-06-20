#!/usr/bin/env python3
"""
GUI文档自动生成工具 v2.0
从GUI代码自动生成DEVELOP.md中的3.19章节

功能:
  1. 解析TAB列表(从config.html)
  2. 解析API端点(从_gui_server.py和所有API文件)
  3. 解析知识资产统计(从INDEX.md)
  4. 自动生成完整文档章节
  5. 更新DEVELOP.md

使用方式:
  python _memory_/tools/_sync_gui_docs.py --auto-generate

自动触发:
  - 修改GUI代码后运行
  - Git pre-commit hook
  - FCG循环自动触发
"""

import re
import sys
from pathlib import Path
from datetime import datetime

BASE_DIR = Path(__file__).parent.parent
DEVELOP_FILE = BASE_DIR / "DEVELOP.md"
GUI_SERVER = BASE_DIR / "tools" / "_gui_server.py"
CONFIG_HTML = BASE_DIR / "tools" / "dist" / "gui" / "config.html"
INDEX_MD = BASE_DIR / "knowledge_base" / "INDEX.md"
API_FILES_DIR = BASE_DIR / "tools"


def parse_tabs_from_html():
    """从config.html解析TAB列表"""
    if not CONFIG_HTML.exists():
        return []
    
    content = CONFIG_HTML.read_text(encoding='utf-8')
    
    # 匹配TAB按钮
    pattern = r'<button class="tab-btn" onclick="switchTab\(\'([^\']+)\',\s*event\)">([^<]+)</button>'
    matches = re.findall(pattern, content)
    
    tabs = []
    for i, (tab_id, tab_name) in enumerate(matches, 1):
        # 过滤emoji
        clean_name = ''.join(c for c in tab_name.strip() if '\u4e00' <= c <= '\u9fff' or '\u0020' <= c <= '\u007e' or c == '-')
        tabs.append({
            'index': i,
            'id': tab_id,
            'name': clean_name
        })
    
    return tabs


def parse_api_files():
    """解析所有API文件,提取端点"""
    apis = []
    
    # 1. 解析_gui_server.py
    if GUI_SERVER.exists():
        content = GUI_SERVER.read_text(encoding='utf-8')
        # 匹配直接定义的路由
        pattern = r'@app\.(get|post|put|delete)\([\'"](/api/[^\'"]+)[\'"]\)'
        for method, path in re.findall(pattern, content):
            apis.append({
                'method': method.upper(),
                'path': path,
                'file': '_gui_server.py'
            })
    
    # 2. 解析所有*_fastapi.py文件
    for api_file in API_FILES_DIR.glob('*_fastapi.py'):
        content = api_file.read_text(encoding='utf-8')
        # 匹配路由器定义: @xxx_router.get('/path') 或 @xxx_router.post('/path')
        router_pattern = r'@(\w+)\.(get|post|put|delete)\([\'"]([^\'"]+)[\'"]\)'
        for _, method, path in re.findall(router_pattern, content):
            apis.append({
                'method': method.upper(),
                'path': path,
                'file': api_file.name
            })
    
    return apis


def parse_stats_from_index():
    """从INDEX.md解析知识资产统计"""
    if not INDEX_MD.exists():
        return {'total_files': 0, 'categories_covered': 0, 'total_categories': 12}
    
    content = INDEX_MD.read_text(encoding='utf-8')
    
    total_match = re.search(r'\*\*知识资产总数\*\*:\s*(\d+)', content)
    category_match = re.search(r'\*\*分类覆盖\*\*:\s*(\d+)/(\d+)', content)
    
    return {
        'total_files': int(total_match.group(1)) if total_match else 0,
        'categories_covered': int(category_match.group(1)) if category_match else 0,
        'total_categories': int(category_match.group(2)) if category_match else 12
    }


def parse_categories_from_index():
    """从INDEX.md解析12分类详情"""
    if not INDEX_MD.exists():
        return []
    
    content = INDEX_MD.read_text(encoding='utf-8')
    
    # 匹配分类表格行
    pattern = r'\|\s*([^|]+)\s*\|\s*`([^/]+)/`\s*\|\s*([^|]+)\s*\|\s*([^|]+)\s*\|'
    matches = re.findall(pattern, content)
    
    categories = []
    for name, directory, desc, files in matches:
        # 提取文件数
        file_count = re.search(r'(\d+)', files).group(1) if re.search(r'(\d+)', files) else '0'
        
        categories.append({
            'name': name.strip(),
            'directory': directory.strip(),
            'description': desc.strip(),
            'file_count': file_count.strip()
        })
    
    return categories


def generate_gui_section(tabs, apis, stats, categories):
    """生成完整的3.19章节文档"""
    today = datetime.now().strftime('%Y-%m-%d')
    
    # 分类API端点
    knowledge_archive_apis = [api for api in apis if api['file'] == '_gui_knowledge_archive_fastapi.py']
    other_apis = [api for api in apis if api['file'] != '_gui_knowledge_archive_fastapi.py']
    
    section = f"""### 3.19 CFA-GUI配置中心

**位置**：
- 后端: `_memory/tools/_gui_server.py` (FastAPI服务)
- 前端: `_memory/tools/dist/gui/config.html` (主页面)
- TAB页面: `_memory/tools/dist/gui/tab-*.html` ({len(tabs)}个TAB)
- API文件: `_memory/tools/*_fastapi.py` ({len(set(api['file'] for api in apis))}个API文件)

**版本**: v2.1 ({today})  
**职责**: CFA系统的Web配置中心,提供可视化的系统监控、配置管理、知识资产浏览等功能

**架构设计**:
```
CFA-GUI配置中心
  ├─ 后端: FastAPI (异步Web框架)
  │   ├─ _gui_server.py (主服务)
  │   ├─ _gui_knowledge_archive_fastapi.py (知识资产归档API)
  │   └─ WebSocket实时推送
  ├─ 前端: HTML5 + CSS3 + JavaScript
  │   ├─ config.html (主页面,{len(tabs)}个TAB)
  │   ├─ tab-knowledge-archive.html (知识资产TAB)
  │   └─ knowledge-base-viewer.html (知识资产浏览器)
  └─ 托盘: _gui_tray.py (系统托盘图标)
```

**启动方式**:
```bash
# 方式1: 直接启动
python _memory_/tools/_gui_server.py --port 8900

# 方式2: 通过托盘启动
python _memory_/tools/_gui_tray.py

# 方式3: 自动模式(推荐)
python _memory_/tools/cfamonitor.py --auto
```

**TAB列表** ({len(tabs)}个):

| 序号 | TAB名称 | ID | 状态 |
|------|---------|-----|------|
"""
    
    for tab in tabs:
        section += f"| {tab['index']} | {tab['name']} | `{tab['id']}` | ✅ |\n"
    
    section += f"""
**API端点** (共{len(apis)}个):

#### 知识资产归档API ({len(knowledge_archive_apis)}个)

| 方法 | 路径 | 说明 |
|------|------|------|
"""
    
    for api in knowledge_archive_apis:
        desc = get_api_description(api['path'])
        section += f"| {api['method']} | `{api['path']}` | {desc} |\n"
    
    section += f"""
#### 其他API ({len(other_apis)}个)

| 方法 | 路径 | 文件 |
|------|------|------|
"""
    
    for api in other_apis[:10]:  # 只显示前10个
        section += f"| {api['method']} | `{api['path']}` | {api['file']} |\n"
    
    if len(other_apis) > 10:
        section += f"| ... | ... | ... |\n"
    
    section += f"""
**知识资产归档系统** (TAB {len(tabs)}):

**功能**:
- 统计卡片: 总资产/今日归档/分类覆盖/本月增长
- 配置面板: 自动归档开关/12分类复选框
- 关键词管理: 12分类关键词自定义
- 日志查看: 归档操作历史
- 快捷操作: 测试归档/重建索引/查看归档库

**{len(categories)}分类归档系统**:

| 分类 | 目录 | 说明 | 文件数 |
|------|------|------|--------|
"""
    
    for cat in categories:
        section += f"| {cat['name']} | `{cat['directory']}/` | {cat['description']} | {cat['file_count']} |\n"
    
    section += f"""
**知识资产统计**:
- 总知识资产: {stats['total_files']}个
- 分类覆盖: {stats['categories_covered']}/{stats['total_categories']}
- 最后更新: {today}

**知识资产浏览器** (`knowledge-base-viewer.html`):
- 独立页面,通过"查看归档库"按钮打开
- 显示4个统计卡片
- 按分类展示所有知识资产
- 重要性标签(critical/high/medium/low)
- 响应式设计,支持移动端

**技术栈**:
- FastAPI: 异步Web框架
- APIRouter: 路由模块化
- WebSocket: 实时推送
- HTML5: 语义化标签
- CSS3: Grid/Flexbox布局
- JavaScript: Fetch API/异步加载

**集成文档**: 
- 完整GUI开发文档: `docs/CFA_GUI独立开发文档.md` (655行)
- 知识资产归档集成指南: `knowledge_base/documents/CFA-GUI知识资产归档功能集成指南_20260526_1510.md`

**注意事项**:
- ⚠️ 端口8899/8900可能被占用,启动前检查
- ⚠️ Flask模块不存在,已迁移到FastAPI APIRouter
- ⚠️ `file://`协议被浏览器阻止,使用Web版知识资产浏览器
- ⚠️ 知识资产数据内置在前端,需手动更新INDEX.md同步

**自动生成**: 本文档由`_sync_gui_docs.py`自动生成,最后生成时间: {today}
"""
    
    return section


def get_api_description(path):
    """根据API路径返回说明"""
    descriptions = {
        '/config': '获取/保存配置',
        '/stats': '获取统计信息',
        '/logs': '获取归档日志',
        '/test': '测试归档',
        '/detect': '检测并归档文档',
        '/rebuild-index': '重建索引',
        '/migrate': '迁移历史文档'
    }
    
    for key, desc in descriptions.items():
        if key in path:
            return desc
    
    return 'API端点'


def update_develop_section(new_section):
    """更新DEVELOP.md中的3.19章节"""
    if not DEVELOP_FILE.exists():
        print("  [FAIL] DEVELOP.md不存在")
        return False
    
    content = DEVELOP_FILE.read_text(encoding='utf-8')
    
    # 找到3.19章节的起止位置
    start_pattern = r'### 3\.19 CFA-GUI配置中心'
    end_pattern = r'### 3\.20 '
    
    start_match = re.search(start_pattern, content)
    end_match = re.search(end_pattern, content)
    
    if not start_match:
        print("  [WARN] 未找到3.19章节,将追加到3.18之后")
        # 找到3.18章节的结束位置
        section_318_end = re.search(r'### 3\.18 .*?\n\n(?=###)', content, re.DOTALL)
        if section_318_end:
            insert_pos = section_318_end.end()
            content = content[:insert_pos] + '\n' + new_section + '\n\n' + content[insert_pos:]
        else:
            print("  [FAIL] 未找到插入位置")
            return False
    else:
        # 替换现有章节
        start_pos = start_match.start()
        end_pos = end_match.start() if end_match else len(content)
        
        content = content[:start_pos] + new_section + '\n\n' + content[end_pos:]
    
    # 写回文件(明确指定UTF-8编码,避免Windows GBK乱码)
    DEVELOP_FILE.write_text(content, encoding='utf-8')
    print("  [OK] DEVELOP.md已更新")
    return True


def main():
    """主函数"""
    print("=" * 70)
    print("CFA-GUI文档自动生成工具 v2.0")
    print("=" * 70)
    
    # 1. 解析TAB列表
    print("\n[1/5] 解析TAB列表...")
    tabs = parse_tabs_from_html()
    print(f"  [OK] 找到 {len(tabs)} 个TAB")
    
    # 2. 解析API端点
    print("\n[2/5] 解析API端点...")
    apis = parse_api_files()
    print(f"  [OK] 找到 {len(apis)} 个API端点")
    
    # 3. 解析知识资产统计
    print("\n[3/5] 解析知识资产统计...")
    stats = parse_stats_from_index()
    print(f"  [OK] 知识资产总数: {stats['total_files']}")
    print(f"  [OK] 分类覆盖: {stats['categories_covered']}/{stats['total_categories']}")
    
    # 4. 解析分类详情
    print("\n[4/5] 解析分类详情...")
    categories = parse_categories_from_index()
    print(f"  [OK] 找到 {len(categories)} 个分类")
    
    # 5. 生成并更新文档
    print("\n[5/5] 生成并更新文档...")
    new_section = generate_gui_section(tabs, apis, stats, categories)
    success = update_develop_section(new_section)
    
    if success:
        print("\n" + "=" * 70)
        print("文档自动生成完成!")
        print("=" * 70)
        
        # 生成报告
        ka_apis = [a for a in apis if a['file'] == '_gui_knowledge_archive_fastapi.py']
        other_apis_count = len(apis) - len(ka_apis)
        
        report = f"""
生成报告 - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
{'='*70}
TAB列表: {len(tabs)} 个
API端点: {len(apis)} 个
  - 知识资产归档API: {len(ka_apis)} 个
  - 其他API: {other_apis_count} 个
知识资产: {stats['total_files']} 个
分类覆盖: {stats['categories_covered']}/{stats['total_categories']}
分类详情: {len(categories)} 个

下次生成: 修改GUI代码后自动触发
{'='*70}
"""
        print(report)
        return 0
    else:
        print("\n[FAIL] 文档更新失败")
        return 1


if __name__ == "__main__":
    sys.exit(main())
