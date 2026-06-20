# CFA跨平台开发规范

**日期**: 2026-05-25  
**级别**: P0 强制规范  
**状态**: 立即生效

---

## 核心原则

**CFA项目必须支持跨平台和跨系统运行，禁止使用任何平台专用脚本或重量级独立守护进程。**

这是与意向客户演示的基本要求，违反此规范将直接影响项目商业价值。

---

## 禁止事项（❌ 严禁）

### 1. 平台专用脚本
- ❌ **禁止创建`.bat`文件**（Windows专用）
- ❌ **禁止创建`.ps1`文件**（PowerShell专用）
- ❌ **禁止创建`.cmd`文件**（Windows命令提示符专用）

**替代方案**：
- ✅ 使用Python脚本（`.py`）
- ✅ 使用Shell脚本（`.sh`，仅限Linux/macOS辅助）
- ✅ 优先Python实现（三平台通用）

### 2. 硬编码平台路径
- ❌ **禁止硬编码Windows路径**：`D:\Program Files\...`
- ❌ **禁止硬编码Linux路径**：`/usr/local/bin/...`
- ❌ **禁止硬编码macOS路径**：`/Applications/...`

**替代方案**：
- ✅ 使用`config/settings.json`统一管理
- ✅ 使用`_settings.py`加载器动态获取
- ✅ 使用`pathlib.Path`跨平台路径处理

### 3. 平台特定依赖
- ❌ **禁止使用`pywin32`**（Windows专用）
- ❌ **禁止使用`pyobjc`**（macOS专用）
- ❌ **禁止使用`gnomekeyring`**（Linux专用）

**替代方案**：
- ✅ 使用跨平台库（`os`, `platform`, `pathlib`）
- ✅ 平台特定功能使用条件导入

### 4. 编码假设
- ❌ **禁止假设终端编码为UTF-8**（Windows默认GBK）
- ❌ **禁止假设路径分隔符为`/`**（Windows使用`\`）
- ❌ **禁止假设换行符为`\n`**（Windows使用`\r\n`）

**替代方案**：
- ✅ 使用`_encoding.py`统一编码处理
- ✅ 使用`os.path.sep`或`pathlib`
- ✅ 使用`os.linesep`

---

## 强制要求（✅ 必须）

### 1. 所有脚本必须跨平台
```python
# ✅ 正确：Python跨平台实现
#!/usr/bin/env python3
# _ensure.py - 跨平台依赖安装

import platform
from pathlib import Path

system = platform.system().lower()
if system == "windows":
    python_exe = Path("python/python.exe")
else:
    python_exe = Path("python/bin/python3")
```

### 2. 所有路径必须使用pathlib
```python
# ✅ 正确：pathlib跨平台
from pathlib import Path

base_dir = Path(__file__).resolve().parent
config_file = base_dir / "config" / "settings.json"  # 自动处理分隔符
```

### 3. 所有编码必须显式指定
```python
# ✅ 正确：显式编码
with open(file_path, 'r', encoding='utf-8') as f:
    content = f.read()

# ✅ 正确：使用_encoding.py
from _encoding import safe_print, read_file_safe

safe_print("✅ 成功")  # Windows自动过滤emoji
content = read_file_safe(file_path)  # 自动处理编码
```

### 4. 所有配置必须外部化
```python
# ✅ 正确：从配置读取
from _settings import get_platform_path

qwenpaw_cmd = get_platform_path('qwenpaw_cmd')  # 自动选择当前平台路径
```

---

## 已修复的违规项

### 1. 依赖安装脚本
**违规**：`deps_tools/_ensure.bat`（Windows专用）

**修复**：
- ✅ 创建`deps_tools/_ensure.py`（跨平台Python实现）
- ✅ 创建`deps_tools/_ensure.sh`（Linux/macOS辅助）
- ✅ 功能完全一致，三平台兼容

### 2. 编码处理
**违规**：各脚本手动处理编码，Windows GBK崩溃

**修复**：
- ✅ 创建`deps_tools/_encoding.py`（统一编码工具类）
- ✅ 自动检测终端编码
- ✅ Emoji过滤（Windows兼容）
- ✅ 安全读写文件

### 3. 路径配置
**违规**：硬编码`D:\Program Files\QwenPaw\qwenpaw.cmd`

**修复**：
- ✅ 迁移到`config/settings.json`
- ✅ 支持三平台路径配置
- ✅ 环境变量覆盖支持

---

## 待修复的违规项

### P0 紧急（必须立即修复）

| 文件 | 违规类型 | 修复方案 | 状态 |
|------|----------|----------|------|
| `tools/build_exe.bat` | .bat脚本 | 改为`build_exe.py` | ⏳ 待修复 |
| `tools/start_cfa_gui.bat` | .bat脚本 | 改为`start_cfa_gui.py` | ⏳ 待修复 |
| `tools/restart_gui.bat` | .bat脚本 | 合并到`start_cfa_gui.py` | ⏳ 待修复 |
| `setup_cron.bat` | .bat脚本 | 改为`setup_cron.py` | ⏳ 待修复 |
| `skills/qwen_api/qwen.bat` | .bat脚本 | 改为`qwen.py` | ⏳ 待修复 |

### P1 重要（本周内修复）

| 文件 | 违规类型 | 修复方案 | 状态 |
|------|----------|----------|------|
| `agent_worker.py` L476 | Windows专用函数 | 添加跨平台替代 | ⏳ 待修复 |
| `_gui_server.py` L720 | Windows路径分隔符 | 使用pathlib | ⏳ 待修复 |
| 文档中"Windows优先"描述 | 架构文档错误 | 更新为"跨平台优先" | ⏳ 待修复 |

---

## 验证清单

在提交代码前，必须通过以下检查：

- [ ] **无`.bat`/`.ps1`/`.cmd`文件**（除第三方库外）
- [ ] **无硬编码平台路径**（使用config/settings.json）
- [ ] **所有路径使用pathlib**（禁止`os.path.join`）
- [ ] **所有文件读写指定编码**（默认utf-8）
- [ ] **终端输出使用_encoding.py**（safe_print/log）
- [ ] **Python脚本添加shebang**（`#!/usr/bin/env python3`）
- [ ] **Python脚本设置执行权限**（`chmod +x *.py`）

---

## 自动化检查工具

创建`.github/workflows/cross-platform-check.yml`（或本地检查脚本）：

```bash
#!/bin/bash
# 检查跨平台合规性

echo "=== 跨平台合规检查 ==="

# 1. 检查.bat文件
bat_files=$(find . -name "*.bat" -o -name "*.ps1" -o -name "*.cmd" | grep -v "deps_tools/python" | grep -v "node_modules")
if [ -n "$bat_files" ]; then
    echo "❌ 发现平台专用脚本:"
    echo "$bat_files"
    exit 1
fi

# 2. 检查硬编码路径
hardcoded_paths=$(grep -r "D:\\\\|C:\\\\|/usr/local/bin|/Applications" --include="*.py" . | grep -v "config/" | grep -v "# ")
if [ -n "$hardcoded_paths" ]; then
    echo "❌ 发现硬编码路径:"
    echo "$hardcoded_paths"
    exit 1
fi

echo "✅ 跨平台合规检查通过"
```

---

## 违规后果

1. **代码审查不通过**：PR/MR将被拒绝
2. **构建失败**：CI/CD流水线将拦截
3. **客户演示失败**：直接影响商业机会
4. **技术债务累积**：后续修复成本呈指数增长

---

## 历史教训

**2026-05-25事件**：
- **问题**：意向客户询问"系统是否跨平台"时，发现`_ensure.bat`等Windows专用脚本
- **影响**：严重损害项目可信度
- **教训**：跨平台不是"支持"，而是"必须"，从第一行代码开始遵守

---

## 相关文档

- `config/settings.json` - 统一配置文件
- `deps_tools/_ensure.py` - 跨平台依赖安装
- `deps_tools/_encoding.py` - 跨平台编码处理
- `docs/CONFIG_MIGRATION.md` - 配置外部化指南

---

**规范版本**: 1.0  
**生效日期**: 2026-05-25  
**维护者**: CFA野生架构师  
**强制级别**: P0（违反将阻止代码合并）
