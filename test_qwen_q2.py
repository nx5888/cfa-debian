#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""千问三问Q2盲点检测 - 基于Q1反馈修改后的方案"""

from urllib.request import Request, urlopen
import json, os, sys

# API配置
API_HOST = "127.0.0.1"
API_PORT = "8080"
API_KEY = "sk-QpaJZdctziX4dRI7hndzrSH11zgwfjX0tuvIzTDs2hGocmO3"

# 修改后的方案（回应Q1的5个风险）
modified_plan = """【修改后方案】CFA数字盘古黑客攻防系统 v2.0

## 一、CFA系统上下文图

```
用户输入 → [输入过滤层] → 盘古AI模型 → [输出验证层] → 执行动作
                                    ↓
                            认知胶囊(向量库) ← [知识写入闸门]
                                    ↓
                          审计日志(不可变存储)
```

**防御组件插入位置**:
- 输入过滤层: 提示词注入防御
- 知识写入闸门: 知识投毒防护
- 输出验证层: 模型劫持检测
- 权限验证: 越权操作防护
- 网络层: 数据泄露防护

## 二、5大防御机制（含触发阈值）

### 1. 提示词注入防御
- **触发阈值**: 意图识别置信度<70% → 拒绝执行
- **误判处理**: 连续3次误判 → 自动加入白名单
- **人工介入**: 置信度50-70% → 转BossR审批
- **延迟影响**: 增加P99延迟<50ms（本地小模型检测）

### 2. 知识投毒防护
- **物理闸门实现**: 不可变审计日志+SHA256链式校验
  - 每批次知识写入签名
  - 事后检测投毒（非实时阻断，避免阻塞生产）
  - 启动时全量校验（5分钟完成）
- **触发阈值**: SHA256不匹配 → 自动隔离+告警
- **来源追溯**: 记录时间/IP/操作者/原始内容（永久保存）

### 3. 模型劫持防御
- **多模型交叉验证**: 仅用于高危操作（文件删除/配置修改）
  - 3个模型投票，分歧>50% → 拒绝执行
  - 降级策略: 模型不可用 → 转人工审批
- **行为基线监控**: 持续监控，偏离2个标准差 → 告警
- **延迟影响**: 普通操作无影响，高危操作增加200ms

### 4. 越权操作防护
- **HMAC-SHA256凭证**: 存储于加密配置文件（仅可读）
- **权限分级**:
  - BossR (autonomous) → 全部权限
  - 普通用户 (manual) → 只读+高危审批
  - 外部AI (restricted) → 仅对话
- **触发阈值**: 任何权限提升 → 强制审批+审计

### 5. 数据泄露防护
- **网络监控**: >10MB/分钟外传 → 告警
- **敏感数据标记**: API Key自动脱敏，认知胶囊加密存储
- **触发阈值**: 异常IP连接 → 自动阻断

## 三、蜜罐系统（含隔离方案）

### 蜜罐与生产环境隔离
- **网络隔离**: 蜜罐运行在独立端口(9999)，与主服务(8899)完全隔离
- **数据脱敏**: 蜜罐使用虚假数据，绝不返回真实业务数据
- **禁止跳板**: 蜜罐进程无外网权限，chroot隔离
- **攻击面控制**: 蜜罐代码独立审查，无执行权限

### 蜜罐类型
1. 虚假API端点 (9999端口) → 记录攻击者特征
2. 虚假凭证 (sk-fake-xxxxx) → 立即告警
3. 蜜罐文件 (config/secret_passwords.txt) → 记录访问者

## 四、AI红蓝对抗（含闭环机制）

### 执行频率
- **每周**: 自动演练1次（周日凌晨3点）
- **每月**: 全面审计1次

### 演练范围
- 提示词注入: 1000+变体
- 知识投毒: 500+样本
- 越权操作: 200+尝试

### 结果度量指标（SLA）
- **攻击成功率**: <5%（超标 → 下周必须修复）
- **检测延迟**: <3秒（超标 → 优化检测规则）
- **误报率**: <2%（超标 → 调整阈值）
- **强制改进**: 任何指标超标 → 48小时内修复

### 反馈修正流程
攻击样本 → 自动更新检测规则 → 下周复测 → 确认修复 → 归档

## 五、三阶段实施计划

### 阶段一（必须，2周）
- 输入过滤（提示词注入防御）
- HMAC权限验证
- 敏感数据标记
- SHA256链式校验

### 阶段二（可并行，3周）
- 行为基线监控
- 越权操作审计日志
- 告警系统

### 阶段三（可选，4周）
- 蜜罐系统（需离线推理场景可接受高延迟）
- 多模型交叉验证（仅高危操作）
- AI红蓝对抗自动化
"""

# Q2系统提示词
system_prompt = """你是一个严格的风险审查员。用户将告诉他修改后的方案。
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
2. 问题：...
   修正：...

如果无盲点，回复格式：
【无盲点】
确认：...
建议：..."""

# 调用API
url = "http://{}:{}/v1/chat/completions".format(API_HOST, API_PORT)
body = json.dumps({
    "model": "deepseek-v4-flash",
    "messages": [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": "检查我的修改方案（已回应Q1的5个风险）：" + modified_plan}
    ],
    "max_tokens": 2000,
    "temperature": 0.4
}).encode('utf-8')

req = Request(url, data=body, headers={
    "Content-Type": "application/json",
    "Authorization": "Bearer " + API_KEY
})

print("=" * 60)
print("千问三问 Q2: 盲点检测")
print("=" * 60)
print("\n提交修改方案...")

try:
    resp = urlopen(req, timeout=60)
    data = json.loads(resp.read())
    text = data['choices'][0]['message']['content']
    
    has_blindspot = "【发现盲点" in text
    
    print("\n结果:")
    print("  发现盲点: {}".format(has_blindspot))
    print("  阶段: Q2")
    
    print("\n" + "=" * 60)
    print("详细分析:")
    print("=" * 60)
    # 处理可能的emoji
    print(text.encode('gbk', 'ignore').decode('gbk'))
    
    # 写入L4_blind_spot.md
    memory_dir = os.path.join(os.path.dirname(__file__), 'memory')
    os.makedirs(memory_dir, exist_ok=True)
    blind_file = os.path.join(memory_dir, 'L4_blind_spot.md')
    
    from datetime import datetime
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    with open(blind_file, 'a', encoding='utf-8') as f:
        f.write("\n### [Blind {}] Q2 盲点发现\n".format(ts))
        f.write("- **来源**: 黑客攻防系统方案v2.0\n")
        f.write("- **盲点详情**:\n{}\n".format(text))
    
    print("\n" + "=" * 60)
    print("已保存到: {}".format(blind_file))
    
except Exception as e:
    print("\n[FAIL] 失败: {}".format(str(e)))
    sys.exit(1)
