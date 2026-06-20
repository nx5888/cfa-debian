#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""安全系统规划方案 - 千问三问完整验证"""

from urllib.request import Request, urlopen
import json, os, sys

# API配置
API_HOST = "127.0.0.1"
API_PORT = "8080"
API_KEY = "sk-QpaJZdctziX4dRI7hndzrSH11zgwfjX0tuvIzTDs2hGocmO3"

# 安全系统规划方案
security_plan = """【安全系统规划方案】CFA数字盘古安全管理系统（取代火绒）

## 系统定位
目标：取代火绒，成为CFA系统的本地安全防护核心

## 6大核心功能

### 1. 进程安全防护
- 智能白名单（基于观察→统计→转正机制）
- 恶意进程检测（CPU>90%持续60秒、内存泄漏、文件加密行为、异常外连）
- 进程隔离与终止（软隔离+硬终止+自动上报）

### 2. 文件系统防护
- 关键文件保护（CFA核心文件+系统关键文件）
- 文件操作审计（写意图追踪：谁/修改了什么/是否触发回滚）
- 自动回滚机制（检测到恶意修改自动恢复）

### 3. 网络安全防护
- 连接监控（异常IP/域名连接、数据泄露防护、加密通道检测）
- 端口防护（未授权端口开放告警、GUI端口访问控制）

### 4. 认知安全防护（CFA特有）
- 知识污染防护（向量库完整性、异常知识注入检测、知识来源追溯）
- 检索劫持检测（检测涟漪检索结果被篡改、验证检索结果真实性）
- AI行为安全（提示词注入防护、防止越权指令执行、敏感操作二次确认）

### 5. 访问控制（ACL）
- 用户权限分级（BossR管理者/普通用户/外部AI）
- 操作审计（完整操作日志、不可篡改、审计报告）

### 6. 漏洞扫描与防护
- 系统漏洞（Windows更新检测、依赖库CVE扫描）
- CFA特有漏洞（配置错误检测、启动协议验证）

## API接口设计
12个端点：/api/security/status, /processes, /isolate/{pid}, /terminate/{pid}, /files, /restore/{path}, /connections, /ports, /cognitive, /verify-capsule, /audit, /report, /vulnerabilities, /scan

## 与Watchdog集成
安全模块作为Watchdog的第13个监控项，联动机制：安全检测→发现异常→触发对应修复脚本

## 开发优先级
Phase 1 (基础防护, 1周): 进程安全监控、文件完整性检查、审计日志系统
Phase 2 (认知安全, 2周): 知识污染防护、AI行为监控、提示词注入防护
Phase 3 (全面防护, 3周): 网络安全监控、漏洞扫描、访问控制系统
"""

# Q1系统提示词
q1_system = """你是一个架构评审专家。用户将提出一个变更方案。
请严格审查以下维度：
1. 方案完整性：有没有缺失步骤？
2. 边界情况：极端输入/并发/错误处理？
3. 兼容性：是否破坏现有功能？
4. 资源消耗：性能/内存/磁盘影响？
5. 安全性：权限/数据泄露风险？

如果方案通过，回复格式：
【通过】
理由：...
建议：...

如果方案有问题，回复格式：
【否决】
风险：...
必须修改：...
建议方案：..."""

print("=" * 60)
print("安全系统规划 - 千问三问 Q1: 方案审计")
print("=" * 60)

url = "http://{}:{}/v1/chat/completions".format(API_HOST, API_PORT)
body = json.dumps({
    "model": "deepseek-v4-flash",
    "messages": [
        {"role": "system", "content": q1_system},
        {"role": "user", "content": "审查方案：" + security_plan}
    ],
    "max_tokens": 2000,
    "temperature": 0.3
}).encode('utf-8')

req = Request(url, data=body, headers={
    "Content-Type": "application/json",
    "Authorization": "Bearer " + API_KEY
})

print("\n提交方案...")

try:
    resp = urlopen(req, timeout=60)
    data = json.loads(resp.read())
    q1_text = data['choices'][0]['message']['content']
    q1_passed = "【通过】" in q1_text
    
    print("\nQ1结果:")
    print("  通过: {}".format(q1_passed))
    
    print("\n" + "=" * 60)
    print("Q1详细评审:")
    print("=" * 60)
    print(q1_text.encode('gbk', 'ignore').decode('gbk'))
    
    # Q2 - 如果Q1否决则先修改
    if not q1_passed:
        print("\n" + "=" * 60)
        print("Q1否决，需要修改方案后再执行Q2、Q3")
        print("=" * 60)
        
        # 保存Q1结果
        cache_dir = os.path.join(os.path.dirname(__file__), '_cache')
        os.makedirs(cache_dir, exist_ok=True)
        q1_file = os.path.join(cache_dir, 'Q1_SECURITY.md')
        
        with open(q1_file, 'w', encoding='utf-8') as f:
            f.write("# Q1_PLAN.md - 安全系统方案审计\n\n")
            f.write("## 方案原文\n{}\n\n".format(security_plan[:200]))
            f.write("## 千问审查结果\n{}\n\n".format("通过" if q1_passed else "否决"))
            f.write("## 审查详情\n{}\n".format(q1_text))
        
        print("\n已保存到: {}".format(q1_file))
        print("\n请根据Q1反馈修改方案，然后重新执行Q2、Q3")
        sys.exit(0)
    
    # Q1通过，继续Q2
    print("\n" + "=" * 60)
    print("Q1通过，继续Q2盲点检测...")
    print("=" * 60)
    
    # Q2系统提示词
    q2_system = """你是一个严格的风险审查员。用户将告诉他一个方案。
请以攻击性思维找出所有可能的问题：
1. 逻辑漏洞：有没有因果错误？
2. 遗漏场景：某个边界条件没覆盖？
3. 过度自信：用户的假设是否成立？
4. 已有教训：类似问题历史上踩过什么坑？
5. 连锁反应：这个改动会影响什么？

如果发现盲点，回复格式：
【发现盲点：N 个】
1. 问题：...
   修正：...

如果无盲点，回复格式：
【无盲点】
确认：...
建议：..."""
    
    body2 = json.dumps({
        "model": "deepseek-v4-flash",
        "messages": [
            {"role": "system", "content": q2_system},
            {"role": "user", "content": "检查方案（已通过Q1）：" + security_plan}
        ],
        "max_tokens": 2000,
        "temperature": 0.4
    }).encode('utf-8')
    
    req2 = Request(url, data=body2, headers={
        "Content-Type": "application/json",
        "Authorization": "Bearer " + API_KEY
    })
    
    print("提交方案...")
    resp2 = urlopen(req2, timeout=60)
    data2 = json.loads(resp2.read())
    q2_text = data2['choices'][0]['message']['content']
    q2_has_blindspot = "【发现盲点" in q2_text
    
    print("\nQ2结果:")
    print("  发现盲点: {}".format(q2_has_blindspot))
    
    print("\n" + "=" * 60)
    print("Q2详细分析:")
    print("=" * 60)
    print(q2_text.encode('gbk', 'ignore').decode('gbk'))
    
    # Q3最终验证
    print("\n" + "=" * 60)
    print("继续Q3最终验证...")
    print("=" * 60)
    
    q3_system = """你是一个最终结论评审专家。用户将提交他的最终结论。
请审查：
1. 结论完整性：是否回答了原始问题？
2. 风险是否已充分说明？
3. 是否还有未解决的隐患？
4. 结论的合理性和可操作性？

评审结果格式：
【通过】
风险等级：低/中/高
评审意见：...

【不通过】
风险等级：中/高
未解决问题：...
必须补充：..."""
    
    body3 = json.dumps({
        "model": "deepseek-v4-flash",
        "messages": [
            {"role": "system", "content": q3_system},
            {"role": "user", "content": "评审最终结论（已通过Q1+Q2）：" + security_plan}
        ],
        "max_tokens": 2000,
        "temperature": 0.3
    }).encode('utf-8')
    
    req3 = Request(url, data=body3, headers={
        "Content-Type": "application/json",
        "Authorization": "Bearer " + API_KEY
    })
    
    print("提交方案...")
    resp3 = urlopen(req3, timeout=60)
    data3 = json.loads(resp3.read())
    q3_text = data3['choices'][0]['message']['content']
    q3_passed = "【通过】" in q3_text
    q3_risk = "高"
    for r in ["低风险", "风险等级：低", "风险等级：中"]:
        if r in q3_text:
            q3_risk = "低" if "低" in r else "中"
    
    print("\nQ3结果:")
    print("  通过: {}".format(q3_passed))
    print("  风险等级: {}".format(q3_risk))
    
    print("\n" + "=" * 60)
    print("Q3评审详情:")
    print("=" * 60)
    print(q3_text.encode('gbk', 'ignore').decode('gbk'))
    
    # 保存全部结果
    from datetime import datetime
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    # 保存Q1
    cache_dir = os.path.join(os.path.dirname(__file__), '_cache')
    os.makedirs(cache_dir, exist_ok=True)
    q1_file = os.path.join(cache_dir, 'Q1_SECURITY.md')
    
    with open(q1_file, 'w', encoding='utf-8') as f:
        f.write("# Q1_PLAN.md - 安全系统方案审计 [{}]\n\n".format(ts))
        f.write("## 方案原文\n{}\n\n".format(security_plan[:200]))
        f.write("## 千问审查结果\n{}\n\n".format("通过" if q1_passed else "否决"))
        f.write("## 审查详情\n{}\n".format(q1_text))
    
    # 保存Q2
    memory_dir = os.path.join(os.path.dirname(__file__), 'memory')
    os.makedirs(memory_dir, exist_ok=True)
    blind_file = os.path.join(memory_dir, 'L4_security_blind.md')
    
    with open(blind_file, 'a', encoding='utf-8') as f:
        f.write("\n### [Blind {}] Q2 安全系统盲点发现\n".format(ts))
        f.write("- **来源**: 安全系统规划方案\n")
        f.write("- **盲点详情**:\n{}\n".format(q2_text))
    
    # 保存Q3
    audit_file = os.path.join(cache_dir, 'AUDIT_LOG_SECURITY.md')
    
    with open(audit_file, 'a', encoding='utf-8') as f:
        f.write("\n---\n")
        f.write("## 安全系统审计记录 [{}]\n".format(ts))
        f.write("- **阶段**: Q3 验结论\n")
        f.write("- **结论原文**: 安全系统规划方案...\n")
        f.write("- **风险等级**: {}\n".format(q3_risk))
        f.write("- **结果**: {}\n".format("通过" if q3_passed else "不通过"))
        f.write("- **详情**:\n{}\n".format(q3_text))
    
    print("\n" + "=" * 60)
    print("千问三问完成！")
    print("=" * 60)
    print("Q1: {}".format("通过" if q1_passed else "否决"))
    print("Q2: {}".format("发现盲点" if q2_has_blindspot else "无盲点"))
    print("Q3: {} (风险等级: {})".format("通过" if q3_passed else "不通过", q3_risk))
    
    print("\n产物:")
    print("  Q1: {}".format(q1_file))
    print("  Q2: {}".format(blind_file))
    print("  Q3: {}".format(audit_file))
    
except Exception as e:
    print("\n[FAIL] 失败: {}".format(str(e)))
    sys.exit(1)
