---
name: dual-brain-repair
description: 双脑互搏修复术 — DOER(实现者)+CHECKER(审计者)逐轮博弈至零阻塞。所有核心代码修改必须经过此流程：改真实代码→py_compile→差异文档→送审(千问三问)→根据审计结果修复→上线。带有 Must-Fix 的审计结论每轮只修 blockers 不扩大 scope。包含: 四层检索/L1关键词/L2语义/L3涟漪两跳/L4元认知/G1-G7闸门映射/FCG认知循环/P1-P7外部输入过滤。
---

# 双脑互搏修复术

> 完整参考: knowledge_base/experiences/双脑互搏修复术-20260616-思雅.md
> 浓缩版: knowledge_base/rules/双脑互搏修复术-浓缩版.md
> 使用独立封装技能实现双脑互搏：dual_brain_repair，送审脚本submit_audit.py。互搏对象10.0.0.11:8080 Qwen3.7-Max
## 角色定义

| 角色 | 职责 | 代表 |
|:-----|:------|:------|
| DOER | 读代码、写代码、落地修复方案 | 当前AI(思雅) |
| CHECKER | 审方案、找盲点、验风险 | Qwen3.7-Max(千问三问审计) |

## 标准流程

DOER发现断裂 -> 修改真实代码 -> py_compile验证 -> 构造差异文档
  | 送审(千问三问)
CHECKER -> Q1(方案审查) -> Q2(盲点检测) -> Q3(风险评估)
  |
  |-- REJECTED(有Must-Fix) -> DOER修复 -> 下一轮
  |-- Conditional(无blocker) -> DOER修复建议项 -> 下一轮
  |-- APPROVED(零阻塞) -> 上线 -> P1-P7过滤 -> 知识归档

## DOER约束
1. 不抢修: 每轮只修CHECKER指出的blockers,不主动扩大scope
2. 用真实代码送审: 直接改源文件->py_compile->差异文档
3. 审计意见也要被审计: 经P1-P7过滤后方可执行
4. 知识资产化优先: 每轮blocker归档到knowledge_base/+INDEX.md
5. 互搏技巧：外部方案落地前必须经过 P1-P7 清洗适配过程中互搏必须逐步收敛，避免陷入无限互搏

## 涟漪两跳检查
- 一跳: 改A->B直接受影响?
- 二跳: 改A->B->C,C才是真风险?

## P1-P7上线过滤(APPROVED后必做)
P1合法性: 是否符合CFA架构原则(stdlib only,同步架构)
P2语法性: py_compile通过
P3安全性: 无异常吞噬/路径注入; except:pass零容忍
P4逻辑一致性: 时间戳用同一时钟源
P5测试验证: 有对应测试覆盖
P6知识落盘: blocker对应知识记录
P7上线批准: 用户确认

## 不适用场景
- 纯add-only新增功能(无回归风险)
- UI/文案修改
- 紧急热修复(先灭火审计后补)
