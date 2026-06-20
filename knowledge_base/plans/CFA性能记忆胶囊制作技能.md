---
title: "CFA性能记忆胶囊制作技能"
usage_scenario: []
keywords:
    - "记忆胶囊"
    - "FCG评估"
    - "性能基线"
    - "self_side_effect"
---

## 输入
- 性能监控原始日志或观测数据（含process_count/CPU/memory/thread等指标时间序列）
- 用户对指标常态的认知判断（如'287~303是桌面环境常态'）

## 步骤
1. 提取关键指标的稳定区间（如process_count: 287~303）及变异系数
2. 在经验摘要中明确结论：是否为误报、根因为拟人副作用/环境常态
3. 在关键观测数据中逐项列出指标值+用户认知注释（✅/❌/INFO）
4. 在初步归因中列出3个以内可被FCG验证的根因（静态阈值/缺乏自我认知/抑制缺失）
5. 在建议演化方向中提出3个以内可落地的CFA自主决策方向（动态基线/副作用分级/抖动抑制）
6. 设置YAML头：status=pending_fcg_review + tags=[baseline_offset,perf_jitter,self_side_effect]

## 输出
一个可被FCG自动抓取、解析并触发七道闸门审查的标准化记忆条目文件（.md）

## 注意事项
- 禁止写死阈值（如threshold=300），必须描述常态区间与认知依据
- YAML头字段（id/type/source/status/tags）必须完整且语义准确
- 所有归因和演化方向必须可被FCG量化验证（如变异系数<5%）
