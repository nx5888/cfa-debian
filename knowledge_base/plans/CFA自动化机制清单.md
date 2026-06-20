# CFA 自动化机制清单

> 生成时间: 2026-05-30  
> 扫描范围: `_memory/tools/` 下所有自动/定时/触发类脚本

---

## 一、核心自动化机制（必须监控）

| 序号 | 脚本 | 用途 | 触发方式 | 建议间隔 | 元监控 |
|------|------|------|---------|---------|--------|
| 1 | `_detect_stale_tasks.py` | 智能任务清理 | 手动/定时 | 每日 | ✅ 已接入 |
| 2 | `_archive_tasks.py` | 已完成任务归档 | 手动/定时 | 每日 | ⚠️ 待接入 |
| 3 | `_separate_overdue_tasks.py` | 超期任务分离 | 手动/定时 | 每日 | ⚠️ 待接入 |
| 4 | `_auto_index.py` | 自动索引钩子 | 文件变更触发 | 实时 | ⚠️ 待接入 |
| 5 | `_auto_archive.py` | 知识资产自动归档 | 会话结束触发 | 实时 | ⚠️ 待接入 |
| 6 | `_lazy_sync.py` | 懒同步向量化 | 文件变更触发 | 实时 | ⚠️ 待接入 |
| 7 | `_sync_documents.py` | 文档同步 | 手动/定时 | 每日 | ⚠️ 待接入 |
| 8 | `gate_daemon.py` | 闸门守护进程 | 常驻进程 | 持续 | ⚠️ 待接入 |
| 9 | `_gate_checker.py` | 闸门状态检查 | 定时 | 每日 | ⚠️ 待接入 |
| 10 | `_fcg_gate.py` | FCG循环闸门 | 任务完成触发 | 实时 | ⚠️ 待接入 |
| 11 | `cfamonitor.py` | 健康监控 | 启动时 | 每次启动 | ⚠️ 待接入 |

---

## 二、辅助检查工具（定期运行）

| 序号 | 脚本 | 用途 | 建议频率 |
|------|------|------|---------|
| 1 | `_check_all.py` | 全量检查 | 每周 |
| 2 | `_check_encoding_health.py` | 编码健康检查 | 每月 |
| 3 | `_check_lazysync.py` | 懒同步状态检查 | 每周 |
| 4 | `_check_sources.py` | 向量化来源检查 | 每周 |
| 5 | `_check_status.py` | 状态检查 | 按需 |
| 6 | `_audit_vector.py` | 向量库审计 | 每月 |
| 7 | `_knowledge_base_check.py` | 知识库检查 | 每周 |
| 8 | `_verify_archive_system.py` | 归档系统验证 | 每月 |

---

## 三、验证与测试工具（按需运行）

| 序号 | 脚本 | 用途 |
|------|------|------|
| 1 | `_test_full.py` | 全覆盖测试 |
| 2 | `_quick_test.py` | 快速健康检查 |
| 3 | `_test_mg_gate.py` | MG闸门测试 |
| 4 | `_test_q4_full.py` | Q4代码审查测试 |
| 5 | `_test_search.py` | 搜索功能测试 |
| 6 | `_test_sync_performance.py` | 同步性能测试 |
| 7 | `_verify_phase2.py` | Phase2验证 |

---

## 四、智能辅助工具（被动触发）

| 序号 | 脚本 | 用途 | 触发方式 |
|------|------|------|---------|
| 1 | `_predictive_memory.py` | 预测性记忆 | 检索时 |
| 2 | `_predictive_maintenance.py` | 预测性维护 | 定时检查 |
| 3 | `_self_healing.py` | 自我修复 | 异常触发 |
| 4 | `_meta_cognition.py` | 元认知层 | 决策时 |
| 5 | `_trend_analyzer.py` | 趋势分析 | 定时分析 |
| 6 | `_importance_scorer.py` | 重要性评分 | 写入时 |
| 7 | `_user_preference.py` | 用户偏好 | 交互时 |

---

## 五、安全与权限工具

| 序号 | 脚本 | 用途 |
|------|------|------|
| 1 | `_license_enforcer.py` | 授权强制执行 |
| 2 | `_license_checker.py` | 授权验证 |
| 3 | `_anti_tamper.py` | 防篡改 |
| 4 | `_data_encryption.py` | 数据加密 |
| 5 | `_memory_obfuscation.py` | 记忆混淆 |
| 6 | `redline_gate.py` | 红线文件保护 |
| 7 | `gate_signer.py` | 闸门签名 |

---

## 六、元监控状态汇总

### 已接入元监控（11个）
- `_detect_stale_tasks.py` ✅
- `_archive_tasks.py` ✅
- `_separate_overdue_tasks.py` ✅
- `_auto_index.py` ✅
- `_auto_archive.py` ✅
- `_lazy_sync.py` ✅
- `_sync_documents.py` ✅
- `gate_daemon.py` ✅
- `_gate_checker.py` ✅
- `_fcg_gate.py` ✅
- `cfamonitor.py` ✅

---

## 七、自动化机制运行状态

### 每日必须运行
| 脚本 | 最后运行 | 状态 |
|------|---------|------|
| `_detect_stale_tasks.py` | 2026-05-30 03:25 | ✅ 正常 |
| `_archive_tasks.py` | 从未 | ❓ 未知 |
| `_separate_overdue_tasks.py` | 从未 | ❓ 未知 |
| `_gate_checker.py` | 从未 | ❓ 未知 |

### 实时触发（需确认是否正常）
| 脚本 | 触发条件 | 状态 |
|------|---------|------|
| `_auto_index.py` | 文件变更 | ❓ 需验证 |
| `_auto_archive.py` | 会话结束 | ❓ 需验证 |
| `_lazy_sync.py` | 文件变更 | ❓ 需验证 |

### 常驻进程
| 脚本 | 状态 | 检查方式 |
|------|------|---------|
| `gate_daemon.py` | ❓ 未运行 | `sc query gate_daemon` |

---

## 八、建议的元监控扩展

### 方案 A：脚本内嵌记录（推荐）
在各脚本结束时调用：
```python
from _meta_monitor import record_run
record_run("script_name")
```

### 方案 B：外部包装器
创建 `run_with_monitor.py`：
```python
def run_script(script_name):
    result = subprocess.run([sys.executable, script_name])
    record_run(script_name)
    return result.returncode
```

### 方案 C：定时任务调度
创建 `cfa_scheduler.py`：
```python
# 每日凌晨 3:00
schedule.every().day.at("03:00").do(run_daily_tasks)

# 每小时
schedule.every().hour.do(run_hourly_checks)
```

---

## 九、下一步行动

### 优先级 🔴 高
1. 将 `_archive_tasks.py` 接入元监控
2. 将 `_separate_overdue_tasks.py` 接入元监控
3. 验证 `_auto_index.py` 是否正常触发

### 优先级 🟡 中
4. 将 `_gate_checker.py` 接入元监控
5. 验证 `_lazy_sync.py` 是否正常触发
6. 验证 `_auto_archive.py` 是否正常触发

### 优先级 🟢 低
7. 创建定时任务调度器
8. 生成自动化机制健康仪表盘

---

*文档版本: v1.0*  
*最后更新: 2026-05-30*
