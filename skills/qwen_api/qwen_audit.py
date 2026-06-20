# -*- coding: utf-8 -*-
"""
千问三问送审技能 - CFA Agent专用

功能：将技术方案送审到DeepSeek V4 Pro，执行千问三问审计（Q1+Q2+Q3）
API：127.0.0.1:8080 (Chat2API)
模型：Qwen3.7-Max
API Key：sk-8xhm9pelODv6fxA94LJmGZY8UAZ0Y4dCPqdcezXjYoc7gef6

用法：
  from skills.qwen_api.qwen_audit import send_to_audit
  
  # 方式1：送审方案文件
  result = send_to_audit(
      scheme_file="D:/workspace/_memory_/plans/CFA-RTS_V6_方案.md",
      output_file="D:/workspace/_memory_/analyses/千问三问审计报告.md"
  )
  
  # 方式2：直接送审文本
  result = send_to_audit(
      scheme_text="方案内容...",
      output_file="D:/workspace/_memory_/analyses/审计报告.md"
  )
  
  print(result)  # 审计结果
"""

import sys
import os
from typing import Optional

# 添加tools路径
_TOOLS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'tools')
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

import requests

# API配置
API_HOST = "127.0.0.1"
API_PORT = "8080"
API_KEY = "sk-8xhm9pelODv6fxA94LJmGZY8UAZ0Y4dCPqdcezXjYoc7gef6"
API_URL = f"http://{API_HOST}:{API_PORT}/v1/chat/completions"

# 审计System Prompt
AUDIT_SYSTEM_PROMPT = """你是量化交易系统架构师和技术审计专家，负责执行千问三问审计。

你必须严格按照以下步骤审计技术方案：
1. Q1 方案审查（找新工程风险）- 检查架构设计、公式逻辑、安全机制
2. Q2 盲点检测（发现遗漏）- 检查边界情况、异常处理、监控机制
3. Q3 最终验证（风险评估）- 综合评估可行性，给出批准/修正/拒绝建议

审计标准：
- 涉及真实交易，必须零缺陷
- 设计阶段完全闭环，不留任何坑
- 所有假设必须验证，不能凭空推断
- 所有公式必须有数学依据
- 所有安全机制必须有实际代码保护

输出要求：
- 必须按Q1→Q2→Q3顺序输出
- 每个问题必须标注严重度（致命/高危/中危/低危）
- 必须给出明确的修复建议
- 必须给出最终的批准/拒绝结论"""


def send_to_audit(
    scheme_file: Optional[str] = None,
    scheme_text: Optional[str] = None,
    output_file: Optional[str] = None,
    model: str = "Qwen3.7-Max",
    max_tokens: int = 8000,
    temperature: float = 0.1
) -> str:
    """
    送审技术方案到Qwen3.7-Max
    
    Args:
        scheme_file: 方案文件路径（优先使用）
        scheme_text: 方案文本内容
        output_file: 审计结果输出文件路径（可选）
        model: 模型名称
        max_tokens: 最大token数
        temperature: 温度参数
        
    Returns:
        审计结果文本
        
    Raises:
        ValueError: 参数错误
        requests.RequestException: API调用失败
    """
    # 1. 获取方案内容
    if scheme_file:
        if not os.path.exists(scheme_file):
            raise FileNotFoundError(f"方案文件不存在: {scheme_file}")
        with open(scheme_file, 'r', encoding='utf-8') as f:
            scheme_content = f.read()
    elif scheme_text:
        scheme_content = scheme_text
    else:
        raise ValueError("必须提供scheme_file或scheme_text参数")
    
    # 2. 构造审计prompt
    audit_prompt = f"""请执行千问三问审计（Q1方案审查+Q2盲点检测+Q3最终验证）。

## 送审方案

{scheme_content}

## 审计要求

涉及真实交易，必须零缺陷，设计阶段完全闭环不留坑。

请按以下结构输出完整审计报告：

### Q1 方案审查（找新工程风险）
- 架构设计是否有重大风险？
- 公式逻辑是否正确？
- 安全机制是否可靠？
- 指出所有潜在工程风险

### Q2 盲点检测（发现遗漏）
- 是否遗漏关键设计？
- 边界情况是否处理？
- 安全防护是否充分？
- 监控机制是否完整？

### Q3 最终验证（风险评估）
- 综合评估方案可行性
- 评估残余风险
- 给出是否批准实施的建议
- 列出必须修正项（阻塞实施）
- 列出建议优化项（不阻塞实施）
"""
    
    # 3. 调用API
    print(f"[送审] 正在调用 {model}...", file=sys.stderr)
    
    try:
        response = requests.post(
            API_URL,
            json={
                'model': model,
                'messages': [
                    {'role': 'system', 'content': AUDIT_SYSTEM_PROMPT},
                    {'role': 'user', 'content': audit_prompt}
                ],
                'max_tokens': max_tokens,
                'temperature': temperature
            },
            headers={
                'Authorization': f'Bearer {API_KEY}',
                'Content-Type': 'application/json'
            },
            timeout=180  # 3分钟超时
        )
        
        response.raise_for_status()
        data = response.json()
        
        # 4. 提取审计结果
        if 'choices' not in data or len(data['choices']) == 0:
            raise ValueError(f"API返回异常: {data}")
        
        audit_result = data['choices'][0]['message']['content']
        
        print(f"[送审] API响应成功，结果长度: {len(audit_result)} 字符", file=sys.stderr)
        
        # 5. 保存到文件（可选）
        if output_file:
            output_dir = os.path.dirname(output_file)
            if output_dir and not os.path.exists(output_dir):
                os.makedirs(output_dir, exist_ok=True)
            
            with open(output_file, 'w', encoding='utf-8') as f:
                f.write(audit_result)
            
            print(f"[送审] 审计结果已保存到: {output_file}", file=sys.stderr)
        
        return audit_result
        
    except requests.exceptions.Timeout:
        error_msg = "API调用超时（180秒）"
        print(f"[送审] ❌ {error_msg}", file=sys.stderr)
        raise
    except requests.exceptions.RequestException as e:
        error_msg = f"API调用失败: {e}"
        print(f"[送审] ❌ {error_msg}", file=sys.stderr)
        raise
    except Exception as e:
        error_msg = f"未知错误: {e}"
        print(f"[送审] ❌ {error_msg}", file=sys.stderr)
        raise


# 便捷函数：送审方案文件并打开结果
def audit_file(scheme_file: str, output_dir: str = None) -> str:
    """
    送审方案文件并自动保存到默认路径
    
    Args:
        scheme_file: 方案文件路径
        output_dir: 输出目录（默认使用方案文件同级的analyses目录）
        
    Returns:
        审计结果文件路径
    """
    if not output_dir:
        output_dir = os.path.join(os.path.dirname(scheme_file), '..', 'analyses')
        output_dir = os.path.normpath(output_dir)
    
    # 生成输出文件名
    base_name = os.path.splitext(os.path.basename(scheme_file))[0]
    output_file = os.path.join(output_dir, f"千问三问审计_{base_name}.md")
    
    # 送审
    result = send_to_audit(
        scheme_file=scheme_file,
        output_file=output_file
    )
    
    return output_file


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="千问三问送审工具")
    parser.add_argument("scheme_file", help="方案文件路径")
    parser.add_argument("-o", "--output", help="输出文件路径（可选）")
    parser.add_argument("-m", "--model", default="Qwen3.7-Max", help="模型名称")
    
    args = parser.parse_args()
    
    try:
        output_file = audit_file(args.scheme_file, args.output)
        print(f"✅ 审计完成！结果已保存到: {output_file}")
    except Exception as e:
        print(f"❌ 审计失败: {e}")
        sys.exit(1)
