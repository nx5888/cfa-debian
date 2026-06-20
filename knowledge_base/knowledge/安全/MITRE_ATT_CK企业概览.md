# MITRE ATT&CK企业攻击矩阵概述
> **来源**: attack.mitre.org  
> **类别**: security（安全）  
> **P-Pass**: P1✓ P2✓ P3✓ P4✓ P5✓ P6✓ P7✓
> **日期**: 2026-06-11

## 摘要
MITRE ATT&CK企业攻击矩阵（Enterprise Matrix）是一个全球可访问的对手战术与技术知识库，基于真实世界观测数据。v18/v19版本涵盖14项战术（Tactics）、216+项技术（Techniques）和475+项子技术（Sub-techniques），覆盖企业环境，包括Windows、Linux、macOS、云平台、网络和容器平台。

## 内容
### 结构
- **14项战术**：侦察（Reconnaissance）、资源开发（Resource Development）、初始访问（Initial Access）、执行（Execution）、持久化（Persistence）、权限提升（Privilege Escalation）、防御规避（Defense Evasion）、凭据访问（Credential Access）、发现（Discovery）、横向移动（Lateral Movement）、收集（Collection）、命令与控制（Command and Control）、渗出（Exfiltration）、影响（Impact）
- **技术（216+项）**：每项技术有唯一ID（例如T1059命令与脚本解释器Command and Scripting Interpreter），包含详细的检测、缓解措施和数据源映射
- **子技术（475+项）**：细粒度分解（例如T1059.001 PowerShell）
- **数据源**：进程创建日志、文件监控、网络流、注册表、Windows事件日志
- **缓解措施**：M1040–M1054，涵盖行为预防、隔离、过滤

### 使用ATT&CK进行防御
- **威胁建模（Threat modeling）**：映射与CFA部署面相关的攻击路径
- **检测缺口分析（Detection gap analysis）**：将遥测覆盖范围与技术数据源进行对比
- **控制验证（Control validation）**：验证现有安全控制是否覆盖已确定优先级的技术
- **紫队演练（Purple team exercises）**：使用已知技术ID设计测试场景

## 对CFA的适用性
- CFA的`_perception.py`操作系统监控模块映射到发现（T1083, T1057）、执行（T1059）和持久化（T1547）
- `_honeypot.py`为初始访问（T1190）、侦察（T1046）和横向移动（T1021）提供检测能力
- `_language_module.py`注入关键词与防御规避（T1564, T1055）和执行技术相对应
- `cfa_agent.py`中的事件日志可使用ATT&CK技术ID进行丰富，实现标准化告警
- 未来的检测规则应标记ATT&CK技术ID，以遵循行业标准报告格式

## 参考资料
- https://attack.mitre.org
- MITRE ATT&CK v19发布说明
- 《企业中的ATT&CK》—— MITRE白皮书
- 威胁信息防御中心（CTID）分析报告
