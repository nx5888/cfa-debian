# DEVELOP.md 保护体系

> **目标**：确保开发文档永不损坏、永不丢失
> **创建时间**：2026-05-27
> **保护级别**：三重防护

---

## 🛡️ 三重防护机制

### 第1重：Git版本控制（已有）

- **仓库位置**：`_memory_/.git/`
- **自动提交**：每次修改都有版本记录
- **回滚能力**：`git checkout <commit> -- DEVELOP.md`

### 第2重：自动备份系统（新增）

- **备份目录**：`_cache/develop_backups/`
- **备份策略**：保留最近10个版本
- **自动触发**：
  - Git commit前自动备份（pre-commit hook）
  - 手动备份：`python tools/verify_develop_health.py --backup`

### 第3重：健康度验证（新增）

- **验证脚本**：`tools/verify_develop_health.py`
- **检查项**：
  1. 文件存在性
  2. 文件大小（10KB-50MB）
  3. UTF-8编码完整性
  4. Markdown结构完整性
  5. 关键章节存在性
  6. 备份新鲜度（7天内）

---

## 📋 使用指南

### 日常使用

#### 1. 修改DEVELOP.md后

```bash
# 正常git commit，会自动触发验证和备份
git add DEVELOP.md
git commit -m "更新xxx章节"

# 如果验证失败，commit会被阻止
# 修复问题后重新commit，或使用 --no-verify 强制提交（不推荐）
```

#### 2. 手动验证

```bash
# Python版本（推荐）
python tools/verify_develop_health.py --backup

# PowerShell版本（待修复语法）
powershell -ExecutionPolicy Bypass -File tools/verify_develop.ps1 -Backup
```

### 紧急恢复

#### 场景1：DEVELOP.md损坏

```bash
# 步骤1：查看所有备份
python tools/rescue_develop.ps1

# 步骤2：恢复最新备份
python tools/rescue_develop.ps1 -Latest

# 步骤3：恢复指定版本
python tools/rescue_develop.ps1 -Timestamp "20260527_220000"
```

#### 场景2：DEVELOP.md丢失

```bash
# 直接恢复最新备份
python tools/rescue_develop.ps1 -Latest
```

#### 场景3：Git回滚

```bash
# 查看所有commit
git log --oneline -- DEVELOP.md

# 回滚到指定commit
git checkout abc123 -- DEVELOP.md

# 或者恢复整个仓库
git reset --hard abc123
```

---

## 🔧 脚本清单

| 脚本 | 功能 | 用法 |
|------|------|------|
| `verify_develop_health.py` | Python版本健康度验证 | `python verify_develop_health.py --backup` |
| `verify_develop.ps1` | PowerShell版本（待修复） | `powershell -File verify_develop.ps1 -Backup` |
| `rescue_develop.ps1` | 紧急恢复脚本 | `powershell -File rescue_develop.ps1 -Latest` |
| `.git/hooks/pre-commit` | Git自动验证hook | 自动触发，无需手动运行 |

---

## 📊 备份管理

### 备份位置

```
_memory_/
└── _cache/
    └── develop_backups/
        ├── DEVELOP_20260527_231232.md  ← 最新备份
        ├── DEVELOP_20260527_220000.md
        ├── DEVELOP_20260527_180000.md
        └── ... (保留10个)
```

### 自动清理

- 每次创建新备份时，自动删除最旧的备份
- 始终保留最近10个版本
- 7天以上的备份会标记为"过期"（但不删除）

### 手动清理

```bash
# 删除所有备份（危险！）
Remove-Item _cache\develop_backups\DEVELOP_*.md

# 只保留最新5个
$Backups = Get-ChildItem _cache\develop_backups\DEVELOP_*.md | Sort-Object Name -Descending
$Backups[5..$Backups.Count] | Remove-Item
```

---

## ⚠️ 注意事项

### 不要做的事

1. ❌ **不要删除`.git`目录**（会丢失所有版本历史）
2. ❌ **不要删除`_cache/develop_backups`**（会丢失所有备份）
3. ❌ **不要跳过验证**（`git commit --no-verify`仅在紧急时使用）
4. ❌ **不要手动修改备份文件**（备份应该是只读的）

### 应该做的事

1. ✅ **每次大改前先备份**
   ```bash
   python tools/verify_develop_health.py --backup
   ```

2. ✅ **定期检查备份新鲜度**
   ```bash
   python tools/verify_develop_health.py
   ```

3. ✅ **修改后运行验证**
   ```bash
   python tools/verify_develop_health.py
   ```

4. ✅ **遇到问题先查日志**
   ```bash
   type _cache\develop_health.log
   ```

---

## 🔍 故障排查

### 问题1：Git commit被拒绝

**现象**：
```
[ERROR] DEVELOP.md验证失败！
拒绝commit，请修复以下问题
```

**解决**：
1. 查看详细错误：`python tools/verify_develop_health.py`
2. 修复DEVELOP.md
3. 重新commit

**强制提交（不推荐）**：
```bash
git commit --no-verify -m "强制提交"
```

### 问题2：备份文件损坏

**现象**：
```
❌ 验证失败：备份过期
```

**解决**：
1. 从Git恢复：`git checkout HEAD -- _cache/develop_backups/`
2. 或手动创建新备份：`python tools/verify_develop_health.py --backup`

### 问题3：DEVELOP.md完全丢失

**解决**：
```bash
# 方法1：从备份恢复
python tools/rescue_develop.ps1 -Latest

# 方法2：从Git恢复
git checkout HEAD -- DEVELOP.md

# 方法3：从最近commit恢复
git checkout HEAD~1 -- DEVELOP.md
```

---

## 📈 监控指标

### 健康度评分

| 指标 | 权重 | 正常范围 | 告警阈值 |
|------|------|----------|----------|
| 文件存在 | 必须 | 存在 | 不存在→阻止commit |
| 文件大小 | 20% | 10KB-50MB | <10KB→阻止，>50MB→警告 |
| UTF-8编码 | 30% | 无错误 | 有替换字符→阻止 |
| Markdown结构 | 20% | H1≥1, H2≥3 | H1=0→阻止，H2<3→警告 |
| 关键章节 | 30% | 6个全在 | 缺失→阻止 |
| 备份新鲜度 | - | <7天 | >7天→警告 |

### 日志查看

```bash
# 查看最近10条日志
Get-Content _cache\develop_health.log -Tail 10

# 查看所有错误
Select-String "ERROR" _cache\develop_health.log

# 查看今天的日志
Get-Content _cache\develop_health.log | Where-Object { $_ -match "2026-05-27" }
```

---

## 🚀 未来增强（规划中）

1. **远程备份**：自动同步到云存储（OneDrive/GitHub）
2. **差异对比**：commit前显示修改差异
3. **自动修复**：检测编码错误时自动转换
4. **通知系统**：验证失败时发送通知
5. **Web界面**：可视化管理备份和版本

---

> **维护者**：思雅（CFA第三代认知Agent）
> **最后更新**：2026-05-27
> **下次审查**：2026-06-27
