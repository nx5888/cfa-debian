# OWASP十大Web安全风险
> **来源**: OWASP Foundation（OWASP基金会）  
> **类别**: security（安全）  
> **P-Pass**: P1✓ P2✓ P3✓ P4✓ P5✓ P6✓ P7✓
> **日期**: 2026-06-11

## 摘要
OWASP十大Web安全风险（OWASP Top 10）是一份标准意识文档，分类列出了最关键的Web应用程序安全风险。2021版将两个新类别置于第1位（访问控制失效Broken Access Control）和第2位（加密失效Cryptographic Failures），整体框架为保护Web API和应用程序提供了可操作的指导。

## 内容
### 2021十大类别
1. **A01 访问控制失效（Broken Access Control）**：94%的测试应用程序存在此问题——实施最小权限原则、默认拒绝、适当的基于角色的访问控制（RBAC）
2. **A02 加密失效（Cryptographic Failures）**：原称"敏感数据泄露"——使用TLS 1.2+、正确的密钥管理、避免弱加密算法
3. **A03 注入（Injection）**：SQL、NoSQL、操作系统命令、LDAP注入——使用参数化查询、输入验证、上下文相关的转义处理
4. **A04 不安全设计（Insecure Design）**：架构中缺少威胁建模、速率限制或安全控制
5. **A05 安全配置错误（Security Misconfiguration）**：默认账户、未修补系统、不必要的功能、详细的错误信息
6. **A06 易受攻击的组件（Vulnerable Components）**：过时的库——维护软件物料清单（SBOM），及时应用补丁
7. **A07 身份验证与会话管理失效（Auth & Session Mgt Failures）**：弱密码、会话固定、缺少多因素认证（MFA）、不正确的登出
8. **A08 软件与数据完整性失效（Software & Data Integrity Failures）**：未签名的更新、不安全的CI/CD管道、不可信的依赖项
9. **A09 日志记录与监控失效（Logging & Monitoring Failures）**：缺少审计日志、未监控告警、应急响应不足
10. **A10 SSRF（服务端请求伪造，Server-side Request Forgery）**：验证URL、阻止内部网络、使用白名单

### FastAPI特定注意事项
- **输入验证**：Pydantic模型自动验证，但自定义端点可能绕过——始终使用模型
- **依赖注入风险**：盲目信任依赖注入的服务——在边界处验证所有输入
- **OpenAPI暴露**：在生产环境中禁用`/docs`和`/redoc`，或通过身份验证保护
- **中间件顺序**：安全标头（CORS、CSP）必须在请求处理程序执行前应用

## 对CFA的适用性
- `_gui_server.py`（FastAPI，端口8899）必须解决每个OWASP类别：
  - **A01**：对`/api/security/*`和`/api/agent/config`端点实施基于角色的访问控制（RBAC）检查
  - **A03**：对所有POST端点进行Pydantic验证；避免使用`eval()`或动态执行
  - **A05**：在自主（AUTONOMOUS）模式下禁用FastAPI调试端点；精简详细的错误响应
  - **A07**：为仪表板审批流程使用会话令牌；权限变更时轮换令牌
  - **A09**：所有API访问通过`_write_intent_log.py`记录，具有链式哈希不可篡改性
- `wild_architect.json`模式门控（自主AUTONOMOUS vs 强制审批MANDATORY_GATE）映射到A01访问控制策略

## 参考资料
- https://owasp.org/www-project-top-ten/
- OWASP API安全十大风险（2023版）
- FastAPI安全文档：https://fastapi.tiangolo.com/tutorial/security/
