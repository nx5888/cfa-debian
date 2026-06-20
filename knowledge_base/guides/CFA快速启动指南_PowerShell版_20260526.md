# 🚀 CFA快速启动指南 (新手友好版)

> **适用**: 新AI首次挂载CFA系统
> **环境**: Windows PowerShell
> **时间**: 5分钟

---

## ⚡ 一键启动(推荐)

**从任意项目目录执行**:

```powershell
# PowerShell语法(使用分号;而非&&)
cd D:\workspace\GDZ_gj; ..\_memory_\deps_tools\python\python.exe ..\_memory_\tools\cfamonitor.py --auto
```

**这会自动完成**:
1. ✅ 加载L0层(身份+铁律)
2. ✅ 加载L1层(共生认知+意识流愿景)
3. ✅ 健康检查
4. ✅ 更新HEARTBEAT.md

---

## 📋 分步启动(手动模式)

### 步骤1: 切换到项目目录

```powershell
# ❌ 错误(无效语法)
cd /d D:\workspace\GDZ_gj
cd D:\workspace\GDZ_gj && dir

# ✅ 正确(PowerShell语法)
Set-Location D:\workspace\GDZ_gj
# 或简写
cd D:\workspace\GDZ_gj
```

### 步骤2: 验证记忆库位置

```powershell
# 确认_memory_目录存在
Test-Path ..\_memory_
# 输出: True

# 查看目录结构
Get-ChildItem ..\_memory_ | Select-Object Name
```

### 步骤3: 检查依赖(可选)

```powershell
# ❌ 错误(CMD语法,会失败)
cd ..\_memory_\deps_tools && _ensure.bat

# ✅ 正确(使用embedded Python直接检查)
..\_memory_\deps_tools\python\python.exe ..\_memory_\deps_tools\_deps_check.py
```

### 步骤4: 修复依赖(如果步骤3失败)

```powershell
# ❌ 错误(CMD语法)
cd ..\_memory_\deps_tools && _ensure.bat

# ✅ 正确(使用embedded Python)
..\_memory_\deps_tools\python\python.exe ..\_memory_\deps_tools\_deps_check.py --fix
```

### 步骤5: 启动CFA

```powershell
# ✅ 推荐: 自动模式(一键完成)
..\_memory_\deps_tools\python\python.exe ..\_memory_\tools\cfamonitor.py --auto

# 或: 手动加载
..\_memory_\deps_tools\python\python.exe ..\_memory_\tools\_layered_loader.py --load L0 L1
```

### 步骤6: 验证启动状态

```powershell
# 查看加载状态
..\_memory_\deps_tools\python\python.exe ..\_memory_\tools\_layered_loader.py --status
```

---

## 🔧 常见问题快速修复

### 问题1: "ModuleNotFoundError: No module named 'chromadb'"

**原因**: 使用了系统Python而非embedded Python

**修复**:
```powershell
# ❌ 错误
python cfamonitor.py --auto  # 使用系统Python

# ✅ 正确
..\_memory_\deps_tools\python\python.exe ..\_memory_\tools\cfamonitor.py --auto
```

### 问题2: "&& 不是可识别的命令"

**原因**: PowerShell不支持`&&`,需要使用分号`;`

**修复**:
```powershell
# ❌ 错误
cd deps_tools && _ensure.bat

# ✅ 正确
cd deps_tools; .\_ensure.bat
# 或直接使用Python
..\_memory_\deps_tools\python\python.exe ..\_memory_\deps_tools\_deps_check.py --fix
```

### 问题3: "cd /d 不是可识别的命令"

**原因**: `cd /d`是CMD语法,PowerShell使用`Set-Location`或`cd`

**修复**:
```powershell
# ❌ 错误
cd /d D:\workspace\GDZ_gj

# ✅ 正确
Set-Location D:\workspace\GDZ_gj
# 或简写
cd D:\workspace\GDZ_gj
```

### 问题4: "knowledge_base/ 不存在"

**原因**: 检测脚本路径错误(已修复)

**验证**:
```powershell
Test-Path ..\_memory_\knowledge_base
# 输出: True (应该存在)

# 查看知识资产数量
(Get-ChildItem ..\_memory_\knowledge_base -Recurse -Filter "*.md" | Where-Object { $_.Name -ne "INDEX.md" }).Count
# 输出: 12 (当前数量)
```

---

## 📝 PowerShell vs CMD 语法对照

| 操作 | CMD语法 | PowerShell语法 |
|------|---------|----------------|
| 切换目录 | `cd /d D:\path` | `cd D:\path` 或 `Set-Location D:\path` |
| 多命令 | `cmd1 && cmd2` | `cmd1; cmd2` |
| 列出目录 | `dir` | `Get-ChildItem` 或 `ls` |
| 检查路径 | `if exist path` | `Test-Path path` |
| 运行批处理 | `script.bat` | `.\script.bat` |

---

## ✅ 启动成功验证

启动后应该看到:

```
[OK] L0层加载成功 (AGENTS_L0.md, 105行)
[OK] L1层加载成功 (AGENTS_L1.md, 66行)
[OK] Phase 0.5: 共生认知灌输完成
[OK] Phase 0.55: 意识流愿景灌输完成
[OK] Phase 1: 行动引擎已加载
[OK] HEARTBEAT.md已更新
[OK] 知识资产: 12个 | 状态: 健康
```

---

## 🎯 快速参考卡

### 一键启动命令(复制粘贴)

```powershell
cd D:\workspace\GDZ_gj; ..\_memory_\deps_tools\python\python.exe ..\_memory_\tools\cfamonitor.py --auto
```

### 依赖修复命令

```powershell
..\_memory_\deps_tools\python\python.exe ..\_memory_\deps_tools\_deps_check.py --fix
```

### 知识资产检查

```powershell
Test-Path ..\_memory_\knowledge_base; (Get-ChildItem ..\_memory_\knowledge_base -Recurse -Filter "*.md" | Where-Object { $_.Name -ne "INDEX.md" }).Count
```

---

## 💡 新手提示

1. **始终使用embedded Python**: `..\_memory_\deps_tools\python\python.exe`
2. **PowerShell使用分号**: `cmd1; cmd2` (不是`&&`)
3. **不需要cd /d**: 直接`cd D:\path`
4. **项目目录不是_memory_**: 从`GDZ_gj`或`RTS-reference`启动
5. **cfamonitor.py --auto**: 一键完成所有启动步骤

---

**版本**: v1.0 (2026-05-26)  
**制定者**: Qoder AI  
**教训来源**: QCLAW新手挂载问题
