# CFA核心规则：相对路径强制规范

**规则等级**: 🔴🔴🔴 (最高优先级 - 架构级规则)  
**生效范围**: CFA所有工具脚本、技能、配置文件  
**规则类型**: 迁移保护 / 架构约束

---

## 规则定义

**CFA中所有依赖严禁使用绝对路径，必须使用相对路径，以保证程序迁移后能正常使用。**

这是CFA架构的核心设计原则之一，直接关系到CFA的"零代码迁移"能力和跨平台兼容性。

---

## 违规等级与后果

| 等级 | 描述 | 后果 |
|------|------|------|
| 🔴🔴 | 硬编码绝对路径（如 `D:\workspace\...`） |  迁移后直接失效，必须人工修复 |
| 🔴🔴 | 环境变量依赖（如 `$HOME/...`） | ⚠️ 跨平台可能失效 |
| ✅ | 相对路径（如 `../_memory_/...`） | ✅ 零代码迁移，开箱即用 |

---

## 正确实践

### 1. 工具脚本路径

**❌ 错误**：
```python
MEMORY_PATH = "D:/workspace/_memory_/MEMORY.md"
SKILLS_DIR = "D:/workspace/_memory_/skills"
```

**✅ 正确**：
```python
import os
MEMORY_DIR = os.path.dirname(os.path.abspath(__file__))
MEMORY_PATH = os.path.join(MEMORY_DIR, "MEMORY.md")
SKILLS_DIR = os.path.join(MEMORY_DIR, "skills")
```

### 2. 技能调用路径

**❌ 错误**：
```bash
python D:\workspace\_memory_\skills\qwen_api\qwen.py "问题"
```

**✅ 正确**：
```bash
# 方式1：相对路径
cd _memory_/skills/qwen_api
python qwen.py "问题"

# 方式2：动态路径
python ../skills/qwen_api/qwen.py "问题"
```

### 3. 配置文件路径

**❌ 错误**：
```json
{
  "path": "D:/workspace/_memory_/DEVELOP.md"
}
```

**✅ 正确**：
```json
{
  "path": "DEVELOP.md"  // 相对于 _memory_/ 目录
}
```

### 4. 模型文件路径

**❌ 错误**：
```python
MODEL_PATH = "D:/workspace/_memory_/skills/Umi-OCR-dev/models/rec_ch_PP-OCRv4_infer.onnx"
```

**✅ 正确**：
```python
ENGINE_DIR = os.path.dirname(os.path.abspath(__file__))
MODELS_DIR = os.path.join(ENGINE_DIR, "models")
MODEL_PATH = os.path.join(MODELS_DIR, "rec_ch_PP-OCRv4_infer.onnx")
```

---

## 强制检查机制

### 1. 代码审查闸门 (Q4)

在Q4代码审查阶段，必须检查：
- ✅ 是否存在硬编码绝对路径
- ✅ 路径是否使用 `os.path` 或 `pathlib` 构建
- ✅ 是否使用相对路径引用

**审查命令**：
```bash
grep -r "D:\\\\workspace" _memory_/tools/
grep -r "C:\\\\Users" _memory_/skills/
```

### 2. Git Pre-commit Hook

在提交前自动检查绝对路径：

```bash
#!/bin/bash
# .git/hooks/pre-commit

# 检查绝对路径
if grep -rE "(D:\\\\|C:\\\\Users|/home/)" _memory_/; then
    echo "❌ 检测到绝对路径！请使用相对路径。"
    exit 1
fi
```

### 3. 启动协议检查

在 `_startup_check.py` 的Phase 0阶段，检查核心脚本是否存在绝对路径：

```python
def check_absolute_paths():
    """检查工具脚本是否包含绝对路径"""
    import re
    abs_pattern = re.compile(r'[A-Z]:\\\\[^\\s"]+')
    
    for script in ['tools/_qvec.py', 'tools/cnx_chroma.py']:
        with open(script, 'r', encoding='utf-8') as f:
            content = f.read()
            if abs_pattern.search(content):
                print(f"⚠️ {script} 包含绝对路径！")
                return False
    return True
```

---

## 历史教训

### 教训 #23: Umi-OCR模型路径问题 (2026-05-21)

**问题**：第一任Agent适配的Umi-OCR-dev技能中，模型路径配置错误导致OCR失败
**原因**：模型参数中错误地添加了 `models/` 前缀，导致路径重复 `models/models/...`
**修复**：使用 `os.path.join(ENGINE_DIR, "models", filename)` 动态构建路径
**影响**：OCR功能完全失效，需要人工干预修复

**关键决策**：
> CFA中的所有依赖均严禁写绝对路径，正确的应该是写出相对路径，以保证程序迁移后能正常使用。

---

## 相关架构文档

- **迁移指南**: `DEVELOP.md` 第9节 - 迁移指南
- **启动协议**: `CHEATSHEET.md` - L0启动清单
- **代码审查**: `AGENTS.md` ④.5 - Q4代码审查网关
- **闸门机制**: `DEVELOP.md` 第3.12节 - 统一闸门强制检查器

---

## 执行优先级

此规则优先级：
1. **写入前检查**：修改任何路径前，必须确认使用相对路径
2. **提交前检查**：Pre-commit hook自动拦截绝对路径
3. **启动时检查**：Phase 0容错检查验证核心脚本路径规范
4. **定期审计**：每周cron任务扫描全库，检测绝对路径违规

---

**版本**: v1.0 (2026-05-21)  
**制定者**: BossR  
**批准**: CFA架构委员会  
**下次审查**: 2026-06-21
