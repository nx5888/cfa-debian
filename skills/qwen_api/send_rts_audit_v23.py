# -*- coding: utf-8 -*-
"""
RTS裁决信息子系统改造方案 v2.3 - 千问三问送审脚本（第5轮终审）
综合修复第3轮+第4轮审计全部6个BLOCK + 8个OPT
"""
import requests, sys, os

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    print("正在调用 LLM（RTS v2.3 综合修正版终审审计）...", file=sys.stderr)
    
    v23_path = os.path.join(BASE, 'knowledge_base', 'designs', 
        'RTS裁决信息子系统改造方案_6大维度补强_v2.3_综合审计修正版.md')
    with open(v23_path, encoding='utf-8') as f:
        scheme_content = f.read()
    
    print(f"已读取方案文件 ({len(scheme_content)} 字节)", file=sys.stderr)
    
    audit_prompt = f"""请执行千问三问审计（Q1方案审查+Q2盲点检测+Q3最终验证）。

## 方案背景
这是CFA股票量化系统（RTS）的裁决信息子系统改造方案 v2.3（综合审计修正版）。
这是经过第1-4轮审计后的综合修正方案。当前已修复所有已知BLOCK和OPT。

## 前4轮审计概要
- 第1轮（v1.0）：发现8大工程风险，要求解耦+闸门软化+监控+API安全
- 第2轮（v2.0）：发现6个问题（market_penalty作用域/未实现fetch返回None/缓存双写等）
- 第3轮终审（v2.1）：发现2 BLOCK（数据时效性校验/影子模式状态污染）+ 5 OPT
- 第4轮（v2.2）：发现4 BLOCK（伪分层/接口不全/缓存熔断器归属/数据标准化）+ 3 OPT

## v2.3 关键修正
v2.3 对所有 6 个 BLOCK 和 6/8 个 OPT 进行了针对性修复：

1. **四层架构真实落地**：
   - DataProvider 禁止直接 import _rts_source（B-01）
   - 新增 DataSourceAdapter 层补齐5个缺失接口（B-02）
   - 熔断器下沉到 DataSourceAdapter + 缓存上提到 DataProvider（B-03）
   - DataSourceAdapter 返回标准化dict，屏蔽原始字段（B-04）
2. **缓存时效性校验**：缓存命中后校验数据内部timestamp（B-05）
3. **影子模式 dry_run**：纯计算不写日志/ChromaDB/stats（B-06）
4. **全局超时控制**：fetch_all_dimensions 加 timeout=10s（O-01）
5. **大盘惩罚强度**：risk状态乘衰减因子0.3而非简单减法（O-05）
6. **裁决质量监控**：BLOCKED/ERROR占比超阈值触发告警（O-02）
7. **主备源切换**：所有6个接口均支持主备降级（O-03）

## 送审方案

{scheme_content}

## 审计要求

这是第5轮终审。v2.3 目标是获得**无有条件通过**（即所有阻塞项全部消除）。

审计重点：
1. **四层分离是否彻底**？DataProvider 是否完全禁用了对 _rts_source 的直接调用？
2. **缓存和熔断器归属是否合理**？Cache 是否只属于 DataProvider？CircuitBreaker 是否下沉到了 DataSourceAdapter？
3. **数据标准化契约是否完善**？DataSourceAdapter 是否完全屏蔽了原始字段（f72/f78等）？
4. **时效性校验机制是否有效**？能否防止使用过期缓存数据？
5. **dry_run 是否真的无副作用**？是否完全隔离了 ChromaDB/日志/stats？
6. **还有没有遗漏的工程风险**？
7. **是否还有阻塞项未解决**？

请按以下结构输出完整审计报告：

### Q1 方案审查（验证v2.3修正）
- 是否彻底解决前4轮审计的所有问题？
- 架构设计是否有新的重大风险？
- 指出所有潜在工程风险

### Q2 盲点检测（发现遗漏）
- 是否遗漏关键设计？
- 边界情况是否处理？
- 安全防护、监控机制是否完整？
- 回退方案是否完备？

### Q3 最终验证（风险评估）
- 综合评估方案可行性
- 评估残余风险（仅允许低风险残留）
- 给出是否批准实施的建议
- 如果仍有阻塞项，列出必须修正项
- 如果没有阻塞项，明确批准Phase 1实施
"""

    resp = requests.post(
        'http://127.0.0.1:8080/v1/chat/completions',
        json={
            'model': 'deepseek-v4-pro',
            'messages': [
                {'role': 'system', 'content': '你是量化交易系统架构师和技术审计专家。请执行千问三问审计，验证RTS裁决信息子系统改造方案v2.3的技术可行性、完整性和风险控制。这是第5轮终审，请严格把关。'},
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
    
    output_path = os.path.join(BASE, '千问三问审计_RTS改造方案v2.3_第5轮终审.txt')
    with open(output_path, 'w', encoding='utf-8-sig') as f:
        f.write(result)
    
    print(f"千问三问审计（v2.3第5轮终审）完成！", file=sys.stderr)
    print("="*60)
    print(result)
    print("="*60)
    
except Exception as e:
    print(f"错误: {e}", file=sys.stderr)
    import traceback
    traceback.print_exc()
    sys.exit(1)
