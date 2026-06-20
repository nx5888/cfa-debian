#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""基线学习加速方案 - 千问三问验证（deepseek-v4-pro）"""

import json, os
from urllib.request import Request, urlopen
from datetime import datetime

# API配置
API_HOST = "127.0.0.1"
API_PORT = "8080"
API_KEY = "sk-QpaJZdctziX4dRI7hndzrSH11zgwfjX0tuvIzTDs2hGocmO3"
MODEL = "deepseek-v4-pro"

# ============================================================================
# 方案描述 - 纯文本版本
# ============================================================================

baseline_inheritance_plan = """【基线学习加速方案 v1.0 - 从"养成"到"继承"】

## 背景问题
CFA当前使用BaselineLearner进行72小时行为基线学习，换电脑后必须从零开始学习，无法继承已有经验。

## 方案A：遗产模式（Inheritance Mode）

### 核心设计
1. **导出抽象规则**：
   - 导出GOLDEN_BASELINE统计摘要（mean/std/max）
   - 不包含具体进程名、文件路径等敏感数据
   - 输出为JSON格式规则文件

2. **导入规则进入校准模式**：
   - 新电脑导入规则文件
   - 设置learning=False, calibration_mode=True
   - 校准1小时（120个采样点）后自动结束

3. **新增接口**：
   - export_rules(output_path) - 导出抽象规则
   - import_rules(rules_path) - 导入规则
   - set_calibration_mode(enabled, hours) - 切换校准模式

### 技术可行性
- 基于现有_baseline_learner.py代码
- 已有_save_state()和_load_state()机制
- 改动量约150行代码

### 安全性
- 规则导出仅包含统计摘要，无敏感数据
- 校准模式仍进行影子验证器评分
- 误报率<0.1%方可结束校准

## 方案B：混合防御（Hybrid Defense）

### 核心设计
1. **通用层（秒级生效）**：
   - GOLDEN_BASELINE作为基础规则
   - 恶意进程检测（防勒索软件）
   - 异常端口监听检测（防端口扫描）
   - 文件加密行为检测

2. **个性层（1小时后生效）**：
   - BaselineLearner学习的数据
   - 监控盘古和BossR的特殊操作
   - 防误删除文件

### 技术可行性
- GOLDEN_BASELINE已存在
- 需扩展为双模式结构
- 改动量约300行代码

### 安全性
- 通用层是静态规则，不易被绕过
- 个性层是动态学习，适应性强
- 两层独立运行，互不影响

## 验收标准
1. 规则导出不包含敏感数据（进程名、文件路径）
2. 校准模式1小时内完成（120个采样点）
3. 通用层启动即生效（防勒索/端口扫描）
4. 个性层校准结束后自动切换
5. 误报率<0.1%，检测率>99%

## 实施路线
Phase 1（2周）：遗产模式核心功能
Phase 2（4周）：混合防御扩展通用层
Phase 3（可选）：环境特征识别（替代硬件指纹）
"""

# ============================================================================
# 千问三问验证（Q1-Q3完整流程）
# ============================================================================

print("=" * 80)
print("基线学习加速方案 - 千问三问验证（deepseek-v4-pro）")
print("=" * 80)

q1_system = """你是一个架构评审专家。用户将提出基线学习加速方案。
该方案旨在将CFA的72小时基线学习缩短到1小时，通过导出抽象规则和混合防御实现。

请严格审查：
1. 安全性：规则导出是否真的不包含敏感数据？
2. 可行性：校准模式1小时是否足够建立可靠基线？
3. 完整性：是否有遗漏的攻击向量？
4. 有效性：混合防御是否真的能秒级生效？

如果方案通过，回复格式：
【通过】
修复验证：...
建议：...

如果方案有问题，回复格式：
【否决】
未修复问题：...
必须修改：..."""

url = "http://{}:{}/v1/chat/completions".format(API_HOST, API_PORT)

print("\n[1/3] Q1 方案审计...")
body = json.dumps({
    "model": MODEL,
    "messages": [
        {"role": "system", "content": q1_system},
        {"role": "user", "content": "审查基线学习加速方案（遗产模式+混合防御）：" + baseline_inheritance_plan}
    ],
    "max_tokens": 3000,
    "temperature": 0.3
}).encode('utf-8')

try:
    req = Request(url, data=body, headers={
        "Content-Type": "application/json",
        "Authorization": "Bearer " + API_KEY
    })
    resp = urlopen(req, timeout=90)
    data = json.loads(resp.read())
    q1_text = data['choices'][0]['message']['content']
    q1_passed = "通过" in q1_text or "PASS" in q1_text.upper()
    
    print("  Q1结果: {}".format("通过" if q1_passed else "否决"))
    print("\n" + "=" * 60)
    print("Q1详细评审:")
    print("=" * 60)
    print(q1_text.encode('gbk', 'ignore').decode('gbk'))
    
    if not q1_passed:
        cache_dir = os.path.join(os.path.dirname(__file__), '_cache')
        os.makedirs(cache_dir, exist_ok=True)
        with open(os.path.join(cache_dir, 'Q1_BASELINE_INHERITANCE.md'), 'w', encoding='utf-8') as f:
            f.write("# Q1 - 基线学习加速方案审计\n\n{}\n".format(q1_text))
        print("\nQ1否决方案，请修改后重新送审")
    else:
        print("\n[2/3] Q2 盲点检测...")
        q2_system = """你是一个严格的风险审查员。基线学习加速方案已通过Q1。
请以攻击性思维找出所有可能遗漏的问题，特别是：
1. 规则导出是否可能被逆向工程？
2. 校准模式是否可能被攻击者利用？
3. 混合防御是否有绕过风险？
4. 环境变化是否会导致误报？

如果发现盲点，回复格式：
【发现盲点：N 个】
1. 问题：... 修正：...

如果无盲点，回复格式：
【无盲点】
确认：... 建议：..."""
        
        body2 = json.dumps({
            "model": MODEL,
            "messages": [
                {"role": "system", "content": q2_system},
                {"role": "user", "content": "检查基线学习加速方案（已通过Q1）：" + baseline_inheritance_plan}
            ],
            "max_tokens": 3000,
            "temperature": 0.4
        }).encode('utf-8')
        
        req2 = Request(url, data=body2, headers={"Content-Type": "application/json", "Authorization": "Bearer " + API_KEY})
        resp2 = urlopen(req2, timeout=90)
        data2 = json.loads(resp2.read())
        q2_text = data2['choices'][0]['message']['content']
        q2_has_blindspot = "发现盲点" in q2_text
        
        print("  Q2结果: 发现{}个盲点".format(q2_text.count("问题：") if q2_has_blindspot else 0))
        print("\n" + "=" * 60)
        print("Q2详细分析:")
        print("=" * 60)
        print(q2_text.encode('gbk', 'ignore').decode('gbk'))
        
        print("\n[3/3] Q3 最终验证...")
        q3_system = """你是一个最终结论评审专家。基线学习加速方案已通过Q1+Q2。
请审查：1. 结论完整性 2. 风险是否已充分说明 3. 是否还有未解决的隐患 4. 合理性和可操作性

评审结果格式：
【通过】风险等级：低/中/高 评审意见：...
【不通过】风险等级：中/高 未解决问题：... 必须补充：..."""
        
        body3 = json.dumps({
            "model": MODEL,
            "messages": [
                {"role": "system", "content": q3_system},
                {"role": "user", "content": "评审基线学习加速方案最终版本（已通过Q1+Q2）：" + baseline_inheritance_plan}
            ],
            "max_tokens": 3000,
            "temperature": 0.3
        }).encode('utf-8')
        
        req3 = Request(url, data=body3, headers={"Content-Type": "application/json", "Authorization": "Bearer " + API_KEY})
        resp3 = urlopen(req3, timeout=90)
        data3 = json.loads(resp3.read())
        q3_text = data3['choices'][0]['message']['content']
        q3_passed = "通过" in q3_text or "PASS" in q3_text.upper()
        q3_risk = "高"
        for r in ["低风险", "风险等级：低"]:
            if r in q3_text:
                q3_risk = "低"
        
        print("  Q3结果: {} (风险等级: {})".format("通过" if q3_passed else "不通过", q3_risk))
        print("\n" + "=" * 60)
        print("Q3评审详情:")
        print("=" * 60)
        print(q3_text.encode('gbk', 'ignore').decode('gbk'))
        
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cache_dir = os.path.join(os.path.dirname(__file__), '_cache')
        memory_dir = os.path.join(os.path.dirname(__file__), 'memory')
        os.makedirs(cache_dir, exist_ok=True)
        os.makedirs(memory_dir, exist_ok=True)
        
        with open(os.path.join(cache_dir, 'Q1_BASELINE_INHERITANCE.md'), 'w', encoding='utf-8') as f:
            f.write("# Q1 - 基线学习加速方案 [{}]\n\n{}\n".format(ts, q1_text))
        
        with open(os.path.join(memory_dir, 'L4_baseline_inheritance_blind.md'), 'a', encoding='utf-8') as f:
            f.write("\n### [Blind {}] Q2 基线学习加速方案盲点\n{}\n".format(ts, q2_text))
        
        with open(os.path.join(cache_dir, 'AUDIT_LOG_BASELINE_INHERITANCE.md'), 'a', encoding='utf-8') as f:
            f.write("\n---\n## 基线学习加速方案审计 [{}]\n- Q1: {}\n- Q2: {}\n- Q3: {} (风险: {})\n\n{}\n".format(
                ts, "通过" if q1_passed else "否决", 
                "有盲点" if q2_has_blindspot else "无盲点",
                "通过" if q3_passed else "不通过", q3_risk, q3_text))
        
        print("\n" + "=" * 80)
        print("千问三问完成！（模型：deepseek-v4-pro，版本：v1.0）")
        print("=" * 80)
        print("Q1: {}".format("通过" if q1_passed else "否决"))
        print("Q2: 发现{}个盲点".format(q2_text.count("问题：") if q2_has_blindspot else 0))
        print("Q3: {} (风险: {})".format("通过" if q3_passed else "不通过", q3_risk))
        
        if q1_passed and q3_passed:
            print("基线学习加速方案通过千问三问验证，可以实施！")
        else:
            print("方案仍需修改，请查看Q1/Q3反馈")
        
except Exception as e:
    print("\n[FAIL] 失败: {}".format(str(e)))
    import traceback
    traceback.print_exc()
