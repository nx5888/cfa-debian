# -*- coding: utf-8 -*-
"""
RTS裁决信息子系统改造方案 - 千问三问送审脚本
"""
import requests, sys

try:
    print("正在调用DeepSeek V4 Pro（RTS改造方案审计）...", file=sys.stderr)
    
    # 读取改造方案文件
    with open('D:/workspace/_memory_/knowledge_base/designs/RTS裁决信息子系统改造方案_6大维度补强_v1.md', encoding='utf-8') as f:
        scheme_content = f.read()
    
    # 构造审计prompt
    audit_prompt = f"""请执行千问三问审计（Q1方案审查+Q2盲点检测+Q3最终验证）。

## 方案背景
这是CFA股票量化系统（RTS）的裁决信息子系统改造方案。
当前问题：裁决信息源过于单一，仅4维度（fusion 45% + FCG 25% + news 10% + history 20%），缺少6大关键维度环境验证。

## 送审方案

{scheme_content}

## 审计要求

这是涉及真实交易的量化系统改造，必须零缺陷，设计阶段完全闭环不留坑。

审计重点：
1. 10维度权重分配是否合理？是否存在过度拟合风险？
2. 6大维度数据源接口设计是否完整？是否遗漏关键接口？
3. 大盘趋势闸门机制是否可靠？降级策略是否充分？
4. 时间衰减公式优化是否科学？
5. 实施计划（Phase 1-3）是否可行？风险控制是否充分？
6. 回退方案是否完备？

请按以下结构输出完整审计报告：

### Q1 方案审查（找新工程风险）
- 架构设计是否有重大风险？
- 10维度裁决公式权重是否合理？
- 6大维度数据源接口设计是否完整？
- 大盘趋势闸门机制是否可靠？
- 指出所有潜在工程风险

### Q2 盲点检测（发现遗漏）
- 是否遗漏关键设计？
- 边界情况是否处理？（数据源不可用、API超时、缓存失效等）
- 安全防护是否充分？（反爬、降级、熔断）
- 监控机制是否完整？（性能监控、质量监控）
- 回退方案是否完备？

### Q3 最终验证（风险评估）
- 综合评估方案可行性
- 评估残余风险
- 给出是否批准实施的建议
- 列出必须修正项（阻塞实施）
- 列出建议优化项（不阻塞实施）
"""
    
    resp = requests.post(
        'http://127.0.0.1:8080/v1/chat/completions',
        json={
            'model': 'deepseek-v4-pro',
            'messages': [
                {'role': 'system', 'content': '你是量化交易系统架构师和技术审计专家。请执行千问三问审计，验证RTS裁决信息子系统改造方案的技术可行性、完整性和风险控制。'},
                {'role': 'user', 'content': audit_prompt}
            ],
            'max_tokens': 8000,
            'temperature': 0.1
        },
        headers={'Authorization': 'Bearer sk-QpaJZdctziX4dRI7hndzrSH11zgwfjX0tuvIzTDs2hGocmO3'},
        timeout=180
    )
    
    print(f"API响应状态: {resp.status_code}", file=sys.stderr)
    data = resp.json()
    result = data['choices'][0]['message']['content']
    
    # 用UTF-8-BOM保存，保护中文不被损坏
    with open('D:/workspace/_memory_/千问三问审计_RTS裁决信息子系统改造方案.txt', 'w', encoding='utf-8-sig') as f:
        f.write(result)
    
    print("✅ 千问三问审计完成！结果已保存到 千问三问审计_RTS裁决信息子系统改造方案.txt", file=sys.stderr)
    print(result)
    
except Exception as e:
    print(f"❌ 错误: {e}", file=sys.stderr)
    sys.exit(1)
