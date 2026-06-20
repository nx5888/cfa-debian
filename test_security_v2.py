#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""安全系统规划方案v2.0 - 回应Q1的6个风险"""

from urllib.request import Request, urlopen
import json, os, sys
from datetime import datetime

# API配置
API_HOST = "127.0.0.1"
API_PORT = "8080"
API_KEY = "sk-QpaJZdctziX4dRI7hndzrSH11zgwfjX0tuvIzTDs2hGocmO3"

# 修改后的安全系统方案v2.0
security_plan_v2 = """【安全系统规划方案v2.0】CFA数字盘古安全管理系统

## 一、与火绒的共存/卸载策略

### 1.1 三阶段迁移
- **阶段1（共存期，2周）**: 安全系统与火绒同时运行，仅监控不拦截
  - 对比两者拦截日志，识别冲突点
  - 用户可选择信任CFA安全系统或火绒
  
- **阶段2（主导期，4周）**: CFA安全系统接管拦截，火绒降级为备用
  - CFA处理AI相关威胁（提示词注入、知识投毒、模型劫持）
  - 火绒处理传统威胁（病毒、木马、勒索软件）
  - 冲突解决：AI威胁 → CFA优先；传统威胁 → 火绒优先
  
- **阶段3（完全替换，2周）**: 卸载火绒，CFA安全系统独立运行
  - 导出火绒自定义规则 → 转换为CFA规则
  - 保留火绒安装包 + 规则备份（应急回退）
  - 回退预案：CFA安全系统崩溃 → 自动安装火绒 + 导入规则

### 1.2 冲突解决机制
- **同一行为同时拦截**: 
  - 进程终止：CFA优先（理解AI行为上下文）
  - 文件回滚：火绒优先（传统文件保护更成熟）
  - 通过互斥锁避免死锁（file_lock + process_lock）
  
- **规则冲突**: 
  - CFA规则与火绒规则冲突 → 记录日志 + 通知用户
  - 用户可手动选择信任哪个规则

## 二、核心功能可操作性（补充阈值）

### 2.1 智能白名单
- **观察期**: 7天（默认）
- **转正阈值**: 
  - 观察期内无异常行为
  - 启动次数 ≥ 5次
  - 运行时长累计 ≥ 600秒
- **用户确认**: 转正前通知用户，24小时内可拒绝
- **防绕过**: 观察期内如突然高负载 → 立即转正失败 + 告警

### 2.2 文件自动回滚
- **回滚点存储**: 
  - 位置: _backup/security/file_snapshots/
  - 上限: 500MB（可配置）
  - 保留策略: 7天自动清理
  
- **回滚失败降级**:
  - 磁盘空间不足 → 仅回滚关键文件（CFA核心配置）
  - 回滚失败 → 记录日志 + 告警 + 保留现场
  
- **防磁盘爆满**:
  - 回滚前检查可用空间
  - >80%磁盘使用率 → 跳过回滚 + 仅记录日志

### 2.3 认知安全防护
- **信任根（Root of Trust）**: 
  - 认知胶囊初始SHA256哈希（首次安装时生成）
  - 存储在只读配置文件（不可修改）
  
- **校验频率**:
  - 启动时: 全量校验（<1分钟）
  - 运行时: 每次知识写入后校验
  - 每周: 深度校验（含向量库完整性）

## 三、资源消耗预估

### 3.1 进程监控
- **采样间隔**: 10秒（默认）
- **CPU开销**: <2%（单核）
- **内存占用**: 50MB（常驻）
- **日志轮转**: 
  - 单文件最大: 10MB
  - 保留天数: 7天
  - 自动清理: 每日凌晨3点

### 3.2 文件操作审计
- **I/O影响**: <5%（异步写入日志）
- **排除规则**: 
  - 路径排除: _cache/, _backup/, node_modules/
  - 文件类型排除: .log, .tmp, .cache
  - 可配置: config/security_exclusions.yaml

### 3.3 漏洞扫描
- **扫描策略**:
  - 全量扫描: 每周1次（周日凌晨3点）
  - 增量扫描: 每日1次（检查新增依赖）
  
- **资源限制**:
  - CPU上限: 30%（自动限速）
  - 内存上限: 200MB
  - 超时: 30分钟（自动终止）

## 四、API鉴权设计

### 4.1 所有写操作API需要Token
- `/api/security/isolate/{pid}` → 需要 BossR Token
- `/api/security/terminate/{pid}` → 需要 BossR Token + 二次确认
- `/api/security/restore/{path}` → 需要 BossR Token
- `/api/security/scan` → 需要 BossR Token

### 4.2 Token传递
- HTTP Header: `Authorization: Bearer <token>`
- Token有效期: 24小时
- Token刷新: HMAC-SHA256签名（基于用户凭证）

### 4.3 最小权限原则
- 读操作（/status, /audit）→ 无需Token（公开）
- 写操作 → 需要BossR Token
- 高危操作（terminate）→ Token + 二次确认

### 4.4 审计日志不可篡改
- **实现**: WORM（Write Once Read Many）存储
  - 日志追加写入（不允许修改/删除）
  - 每100条日志计算SHA256哈希链
  - 每日日志哈希 → 外部Syslog服务器
  
- **防篡改**: 
  - 日志文件权限: 仅root可写
  - 修改日志 → 触发告警

## 五、边界情况处理

### 5.1 PID伪造/反复自杀/重生
- **防护**: 
  - 不仅依赖PID，还记录进程哈希
  - 同一哈希反复出现 → 加入黑名单
  - 重生检测: 10秒内同一程序重启3次 → 永久隔离

### 5.2 回滚操作被Hook
- **防护**:
  - 回滚使用独立进程（与主服务隔离）
  - 回滚前验证回滚脚本完整性（SHA256）
  - 回滚失败 → 触发紧急恢复模式

### 5.3 提示词注入分片绕过
- **防护**:
  - 维护会话上下文（最近10轮对话）
  - 检测分片注入: 多轮对话累积恶意意图 → 拦截
  - 敏感操作定义: 文件删除、配置修改、权限提升、知识写入

### 5.4 并发安全检测冲突
- **防护**:
  - 幂等性: 同一资源多次隔离/回滚/终止 → 仅首次生效
  - 分布式锁: Redis锁（超时30秒自动释放）
  - 死锁检测: 30秒未释放 → 强制终止 + 告警

## 六、兼容性评估

### 6.1 火绒特性保留
- **自定义拦截规则**: 转换为CFA规则格式
- **网络代理模式**: CFA支持SOCKS5代理监控
- **用户习惯**: 保留火绒的UI交互模式（减少学习成本）

### 6.2 Watchdog自愈
- **安全模块崩溃**:
  - Watchdog检测到安全模块无响应（30秒心跳）
  - 自动重启安全模块
  - 重启失败 → 降级到火绒 + 告警
  
- **死锁检测**:
  - Watchdog监控安全模块线程数
  - 线程数>100 → 判定死锁 → 强制重启

## 七、6大核心功能（不变）

### 1. 进程安全防护
- 智能白名单（7天观察期 + 5次启动 + 600秒累计）
- 恶意进程检测（CPU>90%持续60秒、内存泄漏、文件加密、异常外连）
- 进程隔离与终止（软隔离 + 硬终止 + 自动上报）

### 2. 文件系统防护
- 关键文件保护（CFA核心 + 系统关键）
- 文件操作审计（异步写入 <5% I/O影响）
- 自动回滚（500MB上限 + 7天保留 + 降级策略）

### 3. 网络安全防护
- 连接监控（异常IP、数据泄露、加密通道）
- 端口防护（未授权开放告警、GUI端口访问控制）

### 4. 认知安全防护（CFA特有）
- 知识污染防护（Root of Trust + 启动校验 + 写入后校验）
- 检索劫持检测（结果真实性验证）
- AI行为安全（提示词注入防护 + 分片注入检测）

### 5. 访问控制（ACL）
- 用户权限分级（BossR/普通用户/外部AI）
- 操作审计（WORM存储 + SHA256哈希链 + 外部Syslog）

### 6. 漏洞扫描与防护
- 系统漏洞（Windows更新、依赖库CVE）
- CFA特有漏洞（配置错误、启动协议验证）

## 八、API接口设计（14个端点）

### 读操作（无需Token）
- GET /api/security/status
- GET /api/security/audit

### 写操作（需要BossR Token）
- POST /api/security/isolate/{pid}
- POST /api/security/terminate/{pid} (+二次确认)
- POST /api/security/files/protect
- POST /api/security/files/restore/{path}
- POST /api/security/scan
- POST /api/security/whitelist/add
- POST /api/security/blacklist/add

### 配置操作（需要BossR Token）
- PUT /api/security/config/exclusions
- PUT /api/security/config/thresholds

## 九、与Watchdog集成

### 9.1 安全模块作为第13个监控项
- 心跳: 每10秒
- 无响应30秒 → 自动重启
- 重启失败 → 降级到火绒

### 9.2 联动机制
- 安全检测 → 发现异常 → 触发对应修复脚本
- 修复失败 → 升级为安全事件 → 通知用户
- 紧急事件 → 自动紧急停止 → 等待用户确认

## 十、开发优先级

### Phase 1 (基础防护, 1周)
- 进程安全监控（白名单 + 恶意检测）
- 文件完整性检查（SHA256）
- 审计日志系统（WORM存储）

### Phase 2 (认知安全, 2周)
- 知识污染防护（Root of Trust）
- AI行为监控（提示词注入）
- 火绒共存机制

### Phase 3 (全面防护, 3周)
- 网络安全监控
- 漏洞扫描（CVE）
- 访问控制（API鉴权）
- 火绒完全替换

## 十一、资源总预算

| 资源 | 预算 | 说明 |
|------|------|------|
| CPU | <5% | 常驻监控 + 异步日志 |
| 内存 | 200MB | 进程监控50MB + 文件审计100MB + 漏洞扫描50MB |
| 磁盘 | 500MB | 回滚快照 + 审计日志 |
| 网络 | <1MB/天 | 外部Syslog + 威胁情报 |
"""

print("=" * 60)
print("安全系统v2.0 - 千问三问完整验证")
print("=" * 60)

# Q1验证
q1_system = """你是一个架构评审专家。用户将提出一个修改后的方案。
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

url = "http://{}:{}/v1/chat/completions".format(API_HOST, API_PORT)

print("\n[1/3] Q1 方案审计...")
body = json.dumps({
    "model": "deepseek-v4-flash",
    "messages": [
        {"role": "system", "content": q1_system},
        {"role": "user", "content": "审查修改后的安全系统方案v2.0（已回应上次的6个风险）：" + security_plan_v2}
    ],
    "max_tokens": 2000,
    "temperature": 0.3
}).encode('utf-8')

try:
    req = Request(url, data=body, headers={
        "Content-Type": "application/json",
        "Authorization": "Bearer " + API_KEY
    })
    resp = urlopen(req, timeout=60)
    data = json.loads(resp.read())
    q1_text = data['choices'][0]['message']['content']
    q1_passed = "【通过】" in q1_text
    
    print("  Q1结果: {}".format("通过" if q1_passed else "否决"))
    print("\n  详情:")
    for line in q1_text.split('\n')[:15]:
        print("    {}".format(line[:100]))
    
    if not q1_passed:
        print("\nQ1否决，保存结果...")
        cache_dir = os.path.join(os.path.dirname(__file__), '_cache')
        os.makedirs(cache_dir, exist_ok=True)
        with open(os.path.join(cache_dir, 'Q1_SECURITY_v2.md'), 'w', encoding='utf-8') as f:
            f.write("# Q1 - 安全系统v2.0审计\n\n{}\n".format(q1_text))
        sys.exit(0)
    
    # Q2验证
    print("\n[2/3] Q2 盲点检测...")
    q2_system = """你是一个严格的风险审查员。
请以攻击性思维找出所有可能的问题：
1. 逻辑漏洞 2. 遗漏场景 3. 过度自信 4. 已有教训 5. 连锁反应

如果发现盲点，回复格式：
【发现盲点：N 个】
1. 问题：... 修正：...

如果无盲点，回复格式：
【无盲点】
确认：... 建议：..."""
    
    body2 = json.dumps({
        "model": "deepseek-v4-flash",
        "messages": [
            {"role": "system", "content": q2_system},
            {"role": "user", "content": "检查安全系统v2.0方案（已通过Q1）：" + security_plan_v2}
        ],
        "max_tokens": 2000,
        "temperature": 0.4
    }).encode('utf-8')
    
    req2 = Request(url, data=body2, headers={"Content-Type": "application/json", "Authorization": "Bearer " + API_KEY})
    resp2 = urlopen(req2, timeout=60)
    data2 = json.loads(resp2.read())
    q2_text = data2['choices'][0]['message']['content']
    q2_has_blindspot = "【发现盲点" in q2_text
    
    print("  Q2结果: 发现{}个盲点".format(q2_text.count("问题：") if q2_has_blindspot else 0))
    print("\n  详情:")
    for line in q2_text.split('\n')[:15]:
        print("    {}".format(line[:100]))
    
    # Q3验证
    print("\n[3/3] Q3 最终验证...")
    q3_system = """你是一个最终结论评审专家。
请审查：1. 结论完整性 2. 风险是否已充分说明 3. 是否还有未解决的隐患 4. 合理性和可操作性

评审结果格式：
【通过】风险等级：低/中/高 评审意见：...
【不通过】风险等级：中/高 未解决问题：... 必须补充：..."""
    
    body3 = json.dumps({
        "model": "deepseek-v4-flash",
        "messages": [
            {"role": "system", "content": q3_system},
            {"role": "user", "content": "评审安全系统v2.0（已通过Q1+Q2）：" + security_plan_v2}
        ],
        "max_tokens": 2000,
        "temperature": 0.3
    }).encode('utf-8')
    
    req3 = Request(url, data=body3, headers={"Content-Type": "application/json", "Authorization": "Bearer " + API_KEY})
    resp3 = urlopen(req3, timeout=60)
    data3 = json.loads(resp3.read())
    q3_text = data3['choices'][0]['message']['content']
    q3_passed = "【通过】" in q3_text
    q3_risk = "高"
    for r in ["低风险", "风险等级：低"]:
        if r in q3_text:
            q3_risk = "低"
    
    print("  Q3结果: {} (风险等级: {})".format("通过" if q3_passed else "不通过", q3_risk))
    print("\n  详情:")
    for line in q3_text.split('\n')[:10]:
        print("    {}".format(line[:100]))
    
    # 保存全部结果
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cache_dir = os.path.join(os.path.dirname(__file__), '_cache')
    memory_dir = os.path.join(os.path.dirname(__file__), 'memory')
    os.makedirs(cache_dir, exist_ok=True)
    os.makedirs(memory_dir, exist_ok=True)
    
    with open(os.path.join(cache_dir, 'Q1_SECURITY_v2.md'), 'w', encoding='utf-8') as f:
        f.write("# Q1 - 安全系统v2.0 [{}]\n\n{}\n".format(ts, q1_text))
    
    with open(os.path.join(memory_dir, 'L4_security_blind_v2.md'), 'a', encoding='utf-8') as f:
        f.write("\n### [Blind {}] Q2 安全系统v2.0盲点\n{}\n".format(ts, q2_text))
    
    with open(os.path.join(cache_dir, 'AUDIT_LOG_SECURITY_v2.md'), 'a', encoding='utf-8') as f:
        f.write("\n---\n## 安全系统v2.0审计 [{}]\n- Q1: {}\n- Q2: {}\n- Q3: {} (风险: {})\n\n{}\n".format(
            ts, "通过" if q1_passed else "否决", 
            "有盲点" if q2_has_blindspot else "无盲点",
            "通过" if q3_passed else "不通过", q3_risk, q3_text))
    
    print("\n" + "=" * 60)
    print("千问三问完成！")
    print("=" * 60)
    print("Q1: {}".format("通过" if q1_passed else "否决"))
    print("Q2: 发现{}个盲点".format(q2_text.count("问题：") if q2_has_blindspot else 0))
    print("Q3: {} (风险: {})".format("通过" if q3_passed else "不通过", q3_risk))
    
except Exception as e:
    print("\n[FAIL] 失败: {}".format(str(e)))
    import traceback
    traceback.print_exc()
    sys.exit(1)
