# _diagnostics/ — CFA 诊断脚本目录

## 用途

本目录存放一次性诊断、排查、调试用的脚本文件。
这些脚本从 tools/ 根目录移入此处以降低认知负荷。

## 判定标准

移入本目录的文件满足以下条件之一：
1. 行数 < 100 行
2. 名称以 _diag_ 或 _fix_ 开头（一次性修复用）
3. 仅用于问题排查，非核心模块

## 不移入的文件

以下类型文件即使行数 < 100 也保留在 tools/：
- RTS 信号管道模块（_rts_*）
- G-E7 执法模块（_g-e7_*）
- 安全模块（_phantom, _red_team）
- 配置模块（_qapi_config）
- 启动模块（_startup）

## 待移入的文件清单

以下文件建议在验证无引用后移入：

_diag_nan.py
_diag_nan2.py
_diag_nan3.py
_diag_weights.py
_fix_model_nan.py
_fix_model_nan2.py
_fix_model_nan3.py
_clean_scan.py
_check2.py
_check_all.py
_check_sources.py
_check_window.py
_check_agent.py
_check_status.py
_check_docs.py
_check_watchdog.py
_check_lazysync.py
_trigger_repair.py
_trigger_approval.py
_do_approval.py
_probe_ui.py
_probe_ui2.py
_parse_result.py
_parse_cfa.py
_full_status.py
_status_check.py
_reset2.py
_reset_and_trigger.py
_wake_plan.py
_warmup_audit.py
_phase2_summary.py
_vector_stats.py
_vector_cleanup.py
_cleanup_develop_backups.py
_update_search_cache.py
_audit_vector.py
_download_model.py
_nas_ssh_tmp.py
_watchdog_external.py

> 注：移动前必须确认没有其他模块 import 这些文件。
> 检查命令：grep -r "import文件名" tools/ --include="*.py"
