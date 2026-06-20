# 临时文件管理规则

## 核心原则
**根目录必须保持整洁，这是开发人员的基本素养。**

## 禁止行为
1. ❌ 在根目录创建 `_test_*.py`、`_debug_*.py`、`_fix_*.py` 等临时脚本
2. ❌ 在根目录创建 `.bak`、`.tmp`、`.log` 备份文件
3. ❌ 在根目录创建一次性调试/检查脚本

## 正确做法
1. ✅ 临时脚本统一放到 `_temp/` 目录
2. ✅ 备份文件统一放到 `_trash/` 目录（不直接删除）
3. ✅ 历史归档放到 `_memory_/L4_BUFFER/old_memory/`

## 自动清理规则
### DEVELOP.md 更新后
- 每次更新后自动清理旧备份
- 仅保留最近5个 `.bak` 文件
- 多余备份自动删除

### 临时脚本
- 执行完毕后立即移动到 `_trash/`
- 不保留在根目录

### 根目录允许的文件
**仅保留以下核心文件：**
- 启动协议：AGENTS.md, SOUL.md, USER.md, MEMORY.md, TOOLS.md
- 系统文件：BOOTSTRAP.md, HEARTBEAT.md, IDENTITY.md
- 开发文档：TASK.md, DEVELOP.md, CHEATSHEET.md
- 启动脚本：start_gui.bat, start_gui_tray.bat
- 加密文件：vault.json.enc

## 违规处理
发现违规文件 → 立即移动到 `_trash/` → 记录到当日记忆

---
**创建时间**: 2026-05-23
**最后更新**: 2026-05-23
