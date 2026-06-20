# -*- coding: utf-8 -*-
"""
RTS裁决信息子系统改造方案 v2.2 - 千问三问送审脚本（第3轮终审）
"""
import requests, sys, os

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    print("正在调用 LLM（RTS v2.2 改造方案终审审计）...", file=sys.stderr)
    
    # 读取v2.2改造方案文件
    v22_path = os.path.join(BASE, 'knowledge_base', 'designs', 
        'RTS裁决信息子系统改造方案_6大维度补强_v2.2_千问审计修正版.md')
    with open(v22_path, encoding='utf-8') as f:
        scheme_content = f.read()
    
    print(f"已读取方案文件 ({len(scheme_content)} 字节)", file=sys.stderr)
    
    # 构造审计prompt（增加对v2.2特别关注点的审计要求）
    audit_prompt = f"""请执行千问三问审计（Q1方案审查+Q2盲点检测+Q3最终验证）。

## 方案背景
这是CFA股票量化系统（RTS）的裁决信息子系统改造方案 v2.2。
这是经过前3轮审计修正后的终版方案。当前已修复所有已知问题。

## v2.2 关键修正声明
本方案基于实际代码审查结果，对v2.1设计文档进行了以下关键修正：
1. 代码现状诚实声明：v2.1声称"I已实现P1-P6"但实际代码并未实现
2. 修复缓存设计冲突（Must-fix 1）：DataProvider移除自有缓存，委托AntiCrawlSession
3. 增加数据契约防御（Must-fix 2）：全部dict.get(key,default)安全访问
4. 移除无依据的预期收益数字
5. 影子模式提前到Phase 1

## 送审方案

{scheme_content}

## 审计要求

这是涉及真实交易的量化系统改造，必须零缺陷，设计阶段完全闭环不留坑。

审计重点：
1. **缓存设计冲突是否真正解决？** DataProvider是否彻底移除了自有缓存？
2. **数据契约防御是否完整？** 所有字典访问是否都使用了.get()安全模式？
3. **10维度权重分配是否合理？** 是否存在过度拟合风险？
4. **大盘趋势闸门机制是否可靠？** 软阻断（负分制）vs硬阻断的优劣？
5. **实施计划是否可行？** Phase 1-3是否从当前代码现状出发？
6. **回退方案是否完备？**
7. **代码现状声明是否诚实？** 方案是否清楚区分"目标代码"和"已实现代码"？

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
                {'role': 'system', 'content': '你是量化交易系统架构师和技术审计专家。请执行千问三问审计，验证RTS裁决信息子系统改造方案v2.2的技术可行性、完整性和风险控制。'},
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
    
    # 保存审计结果
    output_path = os.path.join(BASE, '千问三问审计_RTS改造方案v2.2_第3轮终审.txt')
    with open(output_path, 'w', encoding='utf-8-sig') as f:
        f.write(result)
    
    print(f"千问三问审计（v2.2终审）完成！结果已保存", file=sys.stderr)
    print("="*60)
    print(result)
    print("="*60)
    
except Exception as e:
    print(f"错误: {e}", file=sys.stderr)
    import traceback
    traceback.print_exc()
    sys.exit(1)
