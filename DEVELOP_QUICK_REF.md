# DEVELOP.md 保护 - 快速参考

## 🚨 紧急恢复（3步）

```bash
# 1. 查看备份
python tools/rescue_develop.ps1

# 2. 恢复最新
python tools/rescue_develop.ps1 -Latest

# 3. 验证恢复
python tools/verify_develop_health.py
```

---

## ✅ 日常使用

### 修改后
```bash
git add DEVELOP.md
git commit -m "更新内容"
# 自动验证+备份
```

### 手动验证
```bash
python tools/verify_develop_health.py --backup
```

### 查看日志
```bash
type _cache\develop_health.log
```

---

## 📁 文件位置

| 文件 | 位置 |
|------|------|
| **主文件** | `DEVELOP.md` |
| **备份目录** | `_cache/develop_backups/` |
| **验证脚本** | `tools/verify_develop_health.py` |
| **恢复脚本** | `tools/rescue_develop.ps1` |
| **Git Hook** | `.git/hooks/pre-commit` |
| **健康日志** | `_cache/develop_health.log` |
| **保护文档** | `DEVELOP_PROTECTION.md` |

---

## ⚠️ 常见问题

| 问题 | 解决 |
|------|------|
| Commit被拒绝 | 运行`verify_develop_health.py`查看错误 |
| 文件损坏 | `rescue_develop.ps1 -Latest` |
| 编码错误 | 用UTF-8重新保存 |
| 强制提交 | `git commit --no-verify`（不推荐） |

---

**完整文档**：`DEVELOP_PROTECTION.md`
