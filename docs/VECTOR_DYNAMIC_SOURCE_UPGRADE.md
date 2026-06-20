# 向量化系统动态源扫描与GUI目录导入升级方案

**日期**: 2026-05-25  
**优先级**: P0 核心功能升级  
**影响范围**: 向量化系统、GUI配置界面、懒同步机制  

---

## 需求概述

### 用户需求
1. ✅ **动态源扫描** - 不仅仅是30+固定源，应该自动发现所有可向量化文件
2. ✅ **GUI目录导入** - 用户通过GUI批量注入知识库（支持多层级中文目录）
3. ✅ **路径选择器改造** - 所有TAB的路径输入改为本地目录选择器
4. ✅ **实时预览** - 选择目录后立即显示可导入文件列表

---

## 架构设计

### 1. 动态源扫描引擎

#### 1.1 扫描规则

```python
class DynamicSourceScanner:
    """动态向量化源扫描器"""
    
    def __init__(self):
        self.supported_extensions = {
            '.md': 'markdown',
            '.txt': 'text',
            '.py': 'code',
            '.json': 'json',
            '.yaml': 'yaml',
        }
        
        self.exclude_patterns = [
            'node_modules',
            '.git',
            '__pycache__',
            '.cache',
            'dist',
            'build',
        ]
    
    def scan_directory(self, dir_path: Path, recursive: bool = True) -> List[Dict]:
        """
        扫描目录，发现所有可向量化文件
        
        Args:
            dir_path: 目录路径
            recursive: 是否递归扫描子目录
            
        Returns:
            文件列表 [{"path": ..., "type": ..., "size": ...}]
        """
        files = []
        
        if recursive:
            iterator = dir_path.rglob('*')
        else:
            iterator = dir_path.glob('*')
        
        for file_path in iterator:
            # 跳过排除目录
            if any(pat in file_path.parts for pat in self.exclude_patterns):
                continue
            
            # 只处理支持的文件类型
            if file_path.suffix.lower() in self.supported_extensions:
                files.append({
                    "path": str(file_path),
                    "relative_path": str(file_path.relative_to(dir_path)),
                    "type": self.supported_extensions[file_path.suffix.lower()],
                    "size": file_path.stat().st_size,
                    "mtime": file_path.stat().st_mtime,
                })
        
        return files
```

#### 1.2 智能分类

```python
def classify_sources(files: List[Dict]) -> Dict[str, List[Dict]]:
    """
    智能分类扫描到的文件
    
    分类规则：
    - 记忆类: MEMORY*.md, LEARNINGS*.md
    - 文档类: DEVELOP.md, ARCHITECTURE.md
    - 技能类: skills/*/SKILL.md
    - 配置类: *.json, *.yaml
    - 代码类: *.py, *.js
    """
    categories = {
        "memory": [],
        "docs": [],
        "skills": [],
        "config": [],
        "code": [],
        "other": []
    }
    
    for file in files:
        path = file["path"].lower()
        
        if "memory" in path or "learnings" in path:
            categories["memory"].append(file)
        elif "develop" in path or "architecture" in path:
            categories["docs"].append(file)
        elif "skill" in path:
            categories["skills"].append(file)
        elif file["type"] in ["json", "yaml"]:
            categories["config"].append(file)
        elif file["type"] == "code":
            categories["code"].append(file)
        else:
            categories["other"].append(file)
    
    return categories
```

---

### 2. GUI目录导入功能

#### 2.1 目录选择器UI

```html
<!-- 向量化TAB - 目录导入卡片 -->
<div style="margin-top: 25px; padding: 20px; background: #f8f9fa; border-radius: 8px;">
    <h4 style="margin-bottom: 15px;">📁 批量导入知识库目录</h4>
    
    <div style="display: grid; gap: 15px;">
        <!-- 目录选择 -->
        <div>
            <label>选择知识库目录:</label>
            <div style="display: flex; gap: 10px;">
                <input type="text" id="import-dir-path" placeholder="目录路径" 
                       style="flex: 1; padding: 10px; border: 1px solid #ddd; border-radius: 6px;">
                <button class="btn btn-primary" onclick="selectDirectory()">📂 选择目录</button>
            </div>
        </div>
        
        <!-- 选项 -->
        <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 15px;">
            <div>
                <label style="display: flex; align-items: center; gap: 10px;">
                    <input type="checkbox" id="import-recursive" checked>
                    <span>递归扫描子目录</span>
                </label>
            </div>
            <div>
                <label style="display: flex; align-items: center; gap: 10px;">
                    <input type="checkbox" id="import-auto-categorize" checked>
                    <span>自动分类</span>
                </label>
            </div>
        </div>
        
        <!-- 预览 -->
        <div id="import-preview" style="display: none;">
            <h5 style="margin-bottom: 10px;">📋 预览（发现 <span id="import-file-count">0</span> 个文件）</h5>
            <div id="import-file-list" style="max-height: 300px; overflow-y: auto; background: white; padding: 15px; border-radius: 6px;">
                <!-- 动态填充 -->
            </div>
        </div>
        
        <!-- 操作按钮 -->
        <div style="display: flex; gap: 10px;">
            <button class="btn btn-primary" onclick="previewDirectory()">👁️ 预览文件</button>
            <button class="btn btn-secondary" onclick="importDirectory()" id="import-btn" disabled>📥 导入向量化</button>
            <button class="btn btn-warning" onclick="clearImport()">清空</button>
        </div>
    </div>
</div>
```

#### 2.2 JavaScript实现

```javascript
// 选择目录（使用原生文件选择器）
async function selectDirectory() {
    // 方案1: 使用<input type="file" webkitdirectory>
    const input = document.createElement('input');
    input.type = 'file';
    input.webkitdirectory = true;  // 允许选择目录
    input.multiple = true;
    
    input.onchange = (e) => {
        const files = Array.from(e.target.files);
        const dirPath = files[0]?.webkitRelativePath?.split('/')[0];
        document.getElementById('import-dir-path').value = dirPath;
        
        // 自动预览
        previewDirectory();
    };
    
    input.click();
}

// 预览目录内容
async function previewDirectory() {
    const dirPath = document.getElementById('import-dir-path').value;
    const recursive = document.getElementById('import-recursive').checked;
    
    if (!dirPath) {
        alert('请先选择目录');
        return;
    }
    
    try {
        const response = await fetch('/api/vector/scan-directory', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                path: dirPath,
                recursive: recursive
            })
        });
        
        const result = await response.json();
        
        if (result.success) {
            // 显示预览
            displayImportPreview(result.files, result.categories);
            document.getElementById('import-btn').disabled = false;
        } else {
            alert('扫描失败: ' + result.message);
        }
    } catch (error) {
        alert('扫描失败: ' + error.message);
    }
}

// 显示预览
function displayImportPreview(files, categories) {
    const preview = document.getElementById('import-preview');
    const fileList = document.getElementById('import-file-list');
    const count = document.getElementById('import-file-count');
    
    count.textContent = files.length;
    
    // 按分类显示
    let html = '';
    for (const [category, catFiles] of Object.entries(categories)) {
        if (catFiles.length === 0) continue;
        
        html += `<div style="margin-bottom: 15px;">
            <h6 style="color: #667eea; margin-bottom: 8px;">📂 ${category} (${catFiles.length}个文件)</h6>
            <div style="padding-left: 15px;">`;
        
        catFiles.slice(0, 10).forEach(file => {  // 只显示前10个
            const size = (file.size / 1024).toFixed(1);
            html += `<div style="font-size: 13px; padding: 3px 0; color: #666;">
                📄 ${file.relative_path} (${size}KB)
            </div>`;
        });
        
        if (catFiles.length > 10) {
            html += `<div style="font-size: 12px; color: #999;">... 还有 ${catFiles.length - 10} 个文件</div>`;
        }
        
        html += `</div></div>`;
    }
    
    fileList.innerHTML = html;
    preview.style.display = 'block';
}

// 导入目录
async function importDirectory() {
    const dirPath = document.getElementById('import-dir-path').value;
    const recursive = document.getElementById('import-recursive').checked;
    const autoCategorize = document.getElementById('import-auto-categorize').checked;
    
    if (!confirm(`确定要导入目录 "${dirPath}" 吗？\n这可能需要几分钟时间。`)) {
        return;
    }
    
    try {
        const response = await fetch('/api/vector/import-directory', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                path: dirPath,
                recursive: recursive,
                auto_categorize: autoCategorize
            })
        });
        
        const result = await response.json();
        
        if (result.success) {
            alert(`✅ 导入成功！\n\n导入文件: ${result.imported_count}\n耗时: ${result.elapsed.toFixed(1)}秒`);
            clearImport();
            loadVectorSources();  // 刷新源列表
        } else {
            alert('导入失败: ' + result.message);
        }
    } catch (error) {
        alert('导入失败: ' + error.message);
    }
}
```

---

### 3. 后端API实现

#### 3.1 扫描目录API

```python
@app.post("/api/vector/scan-directory")
async def vector_scan_directory(body: dict):
    """扫描目录，预览可导入文件"""
    try:
        dir_path = Path(body.get("path", ""))
        recursive = body.get("recursive", True)
        
        if not dir_path.exists():
            return {"success": False, "message": "目录不存在"}
        
        if not dir_path.is_dir():
            return {"success": False, "message": "不是目录"}
        
        # 扫描文件
        scanner = DynamicSourceScanner()
        files = scanner.scan_directory(dir_path, recursive)
        
        # 智能分类
        categories = classify_sources(files)
        
        # 统计
        total_size = sum(f["size"] for f in files)
        
        return {
            "success": True,
            "files": files[:100],  # 只返回前100个预览
            "categories": {k: v[:10] for k, v in categories.items()},  # 每类前10个
            "total_count": len(files),
            "total_size_mb": round(total_size / 1024 / 1024, 2),
            "category_counts": {k: len(v) for k, v in categories.items()}
        }
        
    except Exception as e:
        logger.error(f"扫描目录失败: {e}")
        return {"success": False, "message": str(e)}
```

#### 3.2 导入目录API

```python
@app.post("/api/vector/import-directory")
async def vector_import_directory(body: dict):
    """导入整个目录到向量化系统"""
    try:
        import time
        start_time = time.time()
        
        dir_path = Path(body.get("path", ""))
        recursive = body.get("recursive", True)
        auto_categorize = body.get("auto_categorize", True)
        
        if not dir_path.exists():
            return {"success": False, "message": "目录不存在"}
        
        # 1. 扫描文件
        scanner = DynamicSourceScanner()
        files = scanner.scan_directory(dir_path, recursive)
        
        if not files:
            return {"success": False, "message": "未找到可导入的文件"}
        
        # 2. 添加到向量化配置
        config_file = BASE_DIR / "_vectorize_config.json"
        with open(config_file, 'r', encoding='utf-8') as f:
            config = json.load(f)
        
        imported_count = 0
        for file in files:
            # 生成源ID
            relative_path = file["relative_path"]
            source_id = f"import:{relative_path}"
            
            # 检查是否已存在
            if any(s["id"] == source_id for s in config["sources"]):
                continue
            
            # 添加新源
            config["sources"].append({
                "id": source_id,
                "path": file["path"],
                "enabled": True,
                "parser": get_parser_for_type(file["type"]),
                "source_tag": f"import:{os.path.dirname(relative_path)}",
                "description": f"导入文件: {relative_path}",
                "imported_at": datetime.now().isoformat()
            })
            
            imported_count += 1
        
        # 3. 保存配置
        with open(config_file, 'w', encoding='utf-8') as f:
            json.dump(config, f, ensure_ascii=False, indent=2)
        
        # 4. 触发向量化
        subprocess.run(
            [sys.executable, str(CNX_SCRIPT), "--init"],
            cwd=str(BASE_DIR),
            timeout=300
        )
        
        elapsed = time.time() - start_time
        
        return {
            "success": True,
            "imported_count": imported_count,
            "total_files": len(files),
            "elapsed": elapsed
        }
        
    except Exception as e:
        logger.error(f"导入目录失败: {e}")
        return {"success": False, "message": str(e)}

def get_parser_for_type(file_type: str) -> str:
    """根据文件类型获取解析器"""
    parser_map = {
        "markdown": "section_h2",
        "text": "text_block",
        "code": "code_block",
        "json": "json_doc",
        "yaml": "yaml_doc",
    }
    return parser_map.get(file_type, "text_block")
```

---

### 4. 路径选择器全局改造

#### 4.1 通用目录选择组件

```javascript
// 通用目录选择器
class DirectoryPicker {
    constructor(inputId, options = {}) {
        this.input = document.getElementById(inputId);
        this.onSelect = options.onSelect || null;
        this.recursive = options.recursive !== false;
        this.filter = options.filter || null;
    }
    
    async select() {
        const input = document.createElement('input');
        input.type = 'file';
        input.webkitdirectory = true;
        input.multiple = true;
        
        input.onchange = (e) => {
            const files = Array.from(e.target.files);
            if (files.length === 0) return;
            
            const dirPath = files[0]?.webkitRelativePath?.split('/')[0];
            this.input.value = dirPath;
            
            if (this.onSelect) {
                this.onSelect(dirPath, files);
            }
        };
        
        input.click();
    }
}

// 使用示例
const picker = new DirectoryPicker('vector-source-path', {
    recursive: true,
    onSelect: (dirPath, files) => {
        console.log(`选择了目录: ${dirPath}, 包含 ${files.length} 个文件`);
    }
});

// 绑定到按钮
document.getElementById('select-dir-btn').onclick = () => picker.select();
```

#### 4.2 改造所有TAB的路径输入

**需要改造的TAB**:
1. ✅ TAB 2 向量化 - 源路径输入
2. ✅ TAB 5 向量化配置 - 模型路径
3. ✅ TAB 8 FCG - 导入路径
4. ✅ TAB 10 高级 - 日志路径
5. ✅ TAB 14 备份中心 - 备份路径

**改造前**:
```html
<input type="text" id="source-path" placeholder="输入路径">
```

**改造后**:
```html
<div style="display: flex; gap: 10px;">
    <input type="text" id="source-path" placeholder="选择目录" readonly>
    <button class="btn btn-secondary" onclick="directoryPickers.source.select()">📂 选择</button>
</div>

<script>
const directoryPickers = {
    source: new DirectoryPicker('source-path', {recursive: true})
};
</script>
```

---

### 5. 懒同步升级（全源动态监控）

```python
async def smart_lazy_sync():
    """智能懒同步：动态扫描所有源"""
    try:
        # 1. 加载配置
        config_file = BASE_DIR / "_vectorize_config.json"
        with open(config_file, 'r', encoding='utf-8') as f:
            config = json.load(f)
        
        sources = config.get("sources", [])
        
        # 2. 计算所有源的最大修改时间
        max_mtime = 0
        changed_sources = []
        
        for src in sources:
            if not src.get("enabled", False):
                continue
            
            file_path = Path(src["path"])
            if not file_path.exists():
                continue
            
            mtime = file_path.stat().st_mtime
            last_mtime = last_mtimes.get(src["id"], 0)
            
            if mtime > last_mtime:
                changed_sources.append(src["id"])
                max_mtime = max(max_mtime, mtime)
        
        # 3. 动态扫描导入目录（如果有）
        import_dirs = config.get("import_dirs", [])
        for import_dir in import_dirs:
            dir_path = Path(import_dir["path"])
            if dir_path.exists():
                # 扫描目录内最新文件
                for file in dir_path.rglob('*'):
                    if file.is_file() and file.suffix.lower() in ['.md', '.txt']:
                        mtime = file.stat().st_mtime
                        if mtime > max_mtime:
                            max_mtime = mtime
                            changed_sources.append(f"import_dir:{dir_path.name}")
        
        # 4. 触发向量化
        if changed_sources:
            log(f"🔄 [懒同步] 检测到 {len(changed_sources)} 个源变化")
            await run_vectorize()
        else:
            log("⏸️ [懒同步] 所有源未变化，跳过")
        
        # 5. 更新时间戳
        last_max_mtime = max_mtime
        
    except Exception as e:
        log(f"❌ [懒同步] 失败: {e}")
    
    await asyncio.sleep(600)  # 10分钟
```

---

## 实施步骤

### Phase 1: 核心功能（P0，2天）
- [ ] 创建 `DynamicSourceScanner` 类
- [ ] 实现 `/api/vector/scan-directory` API
- [ ] 实现 `/api/vector/import-directory` API
- [ ] 创建目录选择器UI组件
- [ ] 向量化TAB添加目录导入卡片

### Phase 2: 路径选择器改造（P1，1天）
- [ ] 改造TAB 2 向量化源路径
- [ ] 改造TAB 5 模型路径
- [ ] 改造TAB 8 FCG导入路径
- [ ] 改造TAB 10 日志路径
- [ ] 改造TAB 14 备份路径

### Phase 3: 懒同步升级（P1，1天）
- [ ] 创建 `_lazy_sync.py`
- [ ] 实现全源动态监控
- [ ] 集成到GUI启动流程
- [ ] 添加懒同步配置界面

### Phase 4: 测试优化（P2，1天）
- [ ] 测试多层级中文目录
- [ ] 测试大目录（1000+文件）
- [ ] 性能优化
- [ ] 用户文档

---

## 技术要点

### 1. 中文路径支持

```python
# 确保路径编码正确
import sys
import os

# Windows GBK编码处理
if sys.platform == 'win32':
    os.environ['PYTHONUTF8'] = '1'

# 路径处理
path_str = "D:\\知识库\\技术文档\\Python编程"
path = Path(path_str)

# 确保路径存在
if path.exists():
    print(f"✅ 路径有效: {path}")
```

### 2. 大目录性能优化

```python
def scan_directory_optimized(dir_path: Path, recursive: bool = True) -> List[Dict]:
    """优化版扫描（并行处理）"""
    from concurrent.futures import ThreadPoolExecutor
    
    def scan_single_file(file_path: Path) -> Optional[Dict]:
        """扫描单个文件"""
        if file_path.suffix.lower() not in self.supported_extensions:
            return None
        
        if any(pat in file_path.parts for pat in self.exclude_patterns):
            return None
        
        return {
            "path": str(file_path),
            "relative_path": str(file_path.relative_to(dir_path)),
            "type": self.supported_extensions[file_path.suffix.lower()],
            "size": file_path.stat().st_size,
            "mtime": file_path.stat().st_mtime,
        }
    
    files = []
    with ThreadPoolExecutor(max_workers=4) as executor:
        if recursive:
            iterator = dir_path.rglob('*')
        else:
            iterator = dir_path.glob('*')
        
        futures = [executor.submit(scan_single_file, f) for f in iterator]
        for future in futures:
            result = future.result()
            if result:
                files.append(result)
    
    return files
```

### 3. 进度反馈

```python
@app.post("/api/vector/import-directory")
async def vector_import_directory(body: dict):
    """导入目录（带进度反馈）"""
    # 使用WebSocket推送进度
    async def report_progress(current, total):
        progress = {
            "type": "import_progress",
            "current": current,
            "total": total,
            "percentage": round(current / total * 100, 1)
        }
        await websocket_manager.broadcast(progress)
    
    # 导入过程中定期报告
    for i, file in enumerate(files):
        if i % 10 == 0:
            await report_progress(i, len(files))
        # ... 导入逻辑
```

---

## 用户体验

### 导入流程

```
1. 用户点击"选择目录"按钮
   ↓
2. 弹出系统目录选择器
   ↓
3. 选择知识库目录（如 D:\我的知识库\技术文档）
   ↓
4. 自动扫描并预览（发现156个文件）
   ├── 📂 memory (23个文件)
   ├── 📂 docs (45个文件)
   ├── 📂 skills (67个文件)
   └── 📂 other (21个文件)
   ↓
5. 用户确认导入
   ↓
6. 显示进度条（导入中... 45%）
   ↓
7. 导入完成提示（✅ 成功导入156个文件，耗时12.3秒）
   ↓
8. 自动触发向量化
   ↓
9. 懒同步开始监控新目录
```

---

## 预期效果

### 导入前
```
_vectorize_config.json: 30个固定源
```

### 导入后
```
_vectorize_config.json: 186个源（30固定 + 156导入）
├── 固定源: MEMORY.md, DEVELOP.md, ...
└── 导入源:
    ├── import:技术文档/Python编程.md
    ├── import:技术文档/AI基础.md
    ├── import:项目经验/RTS总结.md
    └── ... (153个)
```

### 懒同步监控
```
监控范围: 186个源文件 + 导入目录
触发条件: 任意文件变化
执行频率: 每10分钟
资源占用: <1% CPU（无变化时跳过）
```

---

**创建日期**: 2026-05-25  
**优先级**: P0 核心功能  
**预计工期**: 5天  
**状态**: 方案已就绪，待实施
